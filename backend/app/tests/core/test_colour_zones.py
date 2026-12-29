"""Unit tests for deterministic colour-zone extraction."""

import io
from pathlib import Path

import pytest
from PIL import Image

from app.services.colour_zones import (
    ExtractionRecipe,
    extract_zones,
    normalize_source,
)

FIXTURE = Path(__file__).parent.parent / "fixtures" / "colour_zones" / "waves-vase.jpg"


def _source() -> tuple[bytes, int, int]:
    return normalize_source(FIXTURE.read_bytes())


def _recipe() -> ExtractionRecipe:
    return ExtractionRecipe.model_validate({
        "zones": [
            {"id": "rim", "label": "Rim", "samples": [{"x": 0.5, "y": 0.03}], "tolerance": 1.0},
            {"id": "waves", "label": "Dark waves", "samples": [{"x": 0.3, "y": 0.2}, {"x": 0.3, "y": 0.5}], "tolerance": 1.0},
            {"id": "base", "label": "White waves", "samples": [{"x": 0.5, "y": 0.5}], "tolerance": 0.6},
        ]
    })


def test_normalize_source_downscales_and_validates() -> None:
    png, width, height = _source()
    assert (width, height) == (768, 1024)
    image = Image.open(io.BytesIO(png))
    assert image.format == "PNG"
    assert image.mode == "RGB"


def test_normalize_source_rejects_garbage() -> None:
    with pytest.raises(ValueError, match="decoded"):
        normalize_source(b"not an image")


def test_normalize_source_rejects_empty() -> None:
    with pytest.raises(ValueError, match="smaller"):
        normalize_source(b"")


def test_extract_zones_separates_three_zones() -> None:
    png, _, _ = _source()
    result = extract_zones(png, _recipe())
    coverage = result["coverage"]

    # The rim is a thin band, the waves cover most of the surface.
    assert 0.01 < coverage["rim"] < 0.15
    assert 0.2 < coverage["waves"] < 0.6
    assert coverage["base"] > 0.3
    # Every pixel belongs somewhere at these tolerances.
    assert result["unassigned_fraction"] < 0.05

    for zone_file in result["files"].values():
        mask = Image.open(io.BytesIO(zone_file))
        assert mask.format == "PNG"
        assert mask.mode == "RGBA"


def test_extract_zones_rim_mask_is_at_the_top() -> None:
    png, width, height = _source()
    result = extract_zones(png, _recipe())
    mask = Image.open(io.BytesIO(result["files"]["rim"])).getchannel("A")
    top = mask.crop((0, 0, width, height // 10))
    bottom = mask.crop((0, height * 9 // 10, width, height))
    top_mean = sum(top.getdata()) / (top.width * top.height)
    bottom_mean = sum(bottom.getdata()) / (bottom.width * bottom.height)
    assert top_mean > 10 * bottom_mean


def test_extract_zones_requires_samples() -> None:
    png, _, _ = _source()
    recipe = ExtractionRecipe.model_validate({
        "zones": [{"id": "empty", "label": "Empty", "samples": [], "tolerance": 1.0}]
    })
    with pytest.raises(ValueError, match="no sample points"):
        extract_zones(png, recipe)


def test_extract_zones_tighter_tolerance_increases_unassigned() -> None:
    png, _, _ = _source()
    loose = extract_zones(png, _recipe())
    tight_recipe = ExtractionRecipe.model_validate({
        "zones": [
            {"id": "rim", "label": "Rim", "samples": [{"x": 0.5, "y": 0.03}], "tolerance": 0.2},
            {"id": "waves", "label": "Dark waves", "samples": [{"x": 0.3, "y": 0.2}], "tolerance": 0.2},
            {"id": "base", "label": "White waves", "samples": [{"x": 0.5, "y": 0.5}], "tolerance": 0.2},
        ]
    })
    tight = extract_zones(png, tight_recipe)
    assert tight["unassigned_fraction"] > loose["unassigned_fraction"]

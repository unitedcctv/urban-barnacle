import io
import uuid
from unittest.mock import MagicMock

import numpy as np
import pytest
from PIL import Image
from pydantic import ValidationError

from app.colour_picker_models import Point, Recipe, Region, Stroke
from app.core import storage
from app.services.colour_picker import extract, fingerprint, normalize_source, png_bytes


@pytest.mark.parametrize("name", ["fixed", "protect", "shadows", "highlights"])
def test_reserved_region_ids(name):
    with pytest.raises(ValidationError):
        Recipe(regions=[Region(id=name, label=name)])


def test_disconnected_regions_protection_and_brush_assignment():
    image = Image.new("RGBA", (40, 40), (0, 40, 220, 255))
    image.putpixel((10, 10), (240, 20, 20, 255))
    image.putpixel((30, 30), (240, 20, 20, 255))
    recipe = Recipe(
        boundary=[0, 0, 0],
        regions=[
            Region(id="blue", label="Blue", zone="all", samples=[Point(x=0, y=.5)]),
            Region(id="red", label="Red", zone="all", samples=[Point(x=10/39, y=10/39)]),
        ],
        strokes=[
            Stroke(target="protect", points=[Point(x=.5, y=.5)], radius=.1),
            Stroke(target="red", points=[Point(x=.5, y=.5)], radius=.1),
        ],
    )
    result = extract(png_bytes(image), recipe)
    red = np.asarray(Image.open(io.BytesIO(result["files"]["red"])))
    blue = np.asarray(Image.open(io.BytesIO(result["files"]["blue"])))
    fixed = np.asarray(Image.open(io.BytesIO(result["files"]["fixed"])))
    assert red[10, 10, 3] >= 200 and red[30, 30, 3] >= 200
    assert red[20, 20, 3] == blue[20, 20, 3] == 0
    assert tuple(fixed[20, 20]) == (0, 40, 220, 255)
    assert np.all(red[..., 3].astype(int) + blue[..., 3].astype(int) <= 256)


def test_neutral_colours_and_black_recolouring():
    image = Image.new("RGBA", (40, 40), (25, 25, 25, 255))
    image.paste((230, 230, 230, 255), (20, 0, 40, 40))
    recipe = Recipe(regions=[
        Region(id="dark", label="Dark", zone="all", samples=[Point(x=.1, y=.5)]),
        Region(id="light", label="Light", zone="all", samples=[Point(x=.9, y=.5)]),
    ])
    result = extract(png_bytes(image), recipe)
    assert .45 < result["coverage"]["dark"] < .55
    shadows = Image.open(io.BytesIO(result["files"]["shadows"]))
    assert shadows.getpixel((5, 20))[3] == 0


def test_source_limits_and_opaque_outline():
    with pytest.raises(ValueError):
        normalize_source(b"not an image")
    image = Image.new("RGBA", (100, 100))
    image.paste((20, 40, 180, 255), (30, 20, 70, 80))
    _, width, height, opaque = normalize_source(png_bytes(image))
    assert width < 100 and height < 100 and not opaque
    recipe = Recipe(regions=[Region(id="body", label="Body", zone="all", fill_zone=True)])
    content = png_bytes(Image.new("RGB", (20, 20), "white"))
    with pytest.raises(ValueError, match="outline"):
        extract(content, recipe, needs_outline=True)


def test_palette_changes_do_not_invalidate_masks():
    recipe = Recipe(regions=[Region(id="body", label="Body")])
    previous = fingerprint("source", recipe)
    recipe.regions[0].label = "Main colour"
    recipe.regions[0].palette_mode = "selected"
    assert fingerprint("source", recipe) == previous
    recipe.boundary = [.1, .2, .1]
    assert fingerprint("source", recipe) != previous


def test_logo_and_background_are_original_after_recolouring():
    image = Image.new("RGBA", (61, 61), "green")
    image.paste((255, 0, 0, 175), (20, 20, 42, 42))
    recipe = Recipe(
        regions=[Region(id="seat", label="Seat", fill_zone=True, zone="all")],
        foreground=[Point(x=.1, y=.1), Point(x=.9, y=.1), Point(x=.5, y=.9)],
        logo_bounds=[.4, .4, .6, .6],
        logo_samples=[Point(x=.5, y=.5)],
    )
    files = extract(png_bytes(image), recipe)["files"]
    fixed = Image.open(io.BytesIO(files["fixed"]))
    assert fixed.getpixel((30, 30)) == image.getpixel((30, 30))
    assert fixed.getpixel((0, 0)) == image.getpixel((0, 0))
    assert fixed.getpixel((30, 15))[3] == 0


def test_managed_cdn_png_round_trip(monkeypatch):
    monkeypatch.setattr(storage.settings, "ENVIRONMENT", "staging")
    monkeypatch.setattr(storage.settings, "BUNNYCDN_STORAGE_ZONE", "example")
    monkeypatch.setattr(storage.settings, "BUNNYCDN_API_KEY", "fixture")
    http = MagicMock()
    monkeypatch.setattr(storage, "requests", http)
    image = png_bytes(Image.new("RGBA", (4, 4), (12, 34, 56, 128)))
    http.put.return_value.status_code = 201
    response = http.get.return_value.__enter__.return_value
    response.status_code = 200
    response.iter_content.return_value = [image]
    http.delete.return_value.status_code = 204
    asset = storage.picker_asset(uuid.uuid4())
    storage.write_picker_asset(asset, image)
    assert http.put.call_args.kwargs["data"] == image
    assert storage.read_managed_raster(storage.gallery_raster_key(asset.url)) == image
    storage.delete_picker_asset(asset.key)
    for method in [http.get, http.put, http.delete]:
        assert method.call_args.kwargs["timeout"]
        assert not method.call_args.kwargs["allow_redirects"]

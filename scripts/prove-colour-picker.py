"""Generate review sheets for supplied photos with reproducible guided recipes.

Run from backend: uv run python ../scripts/prove-colour-picker.py
Writes developer review artifacts to /tmp/colour-picker-proof.
"""

import io
import time
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

from app.colour_picker_models import Point, Recipe, Region
from app.services.colour_picker import extract, normalize_source

FIXTURES = Path(__file__).resolve().parents[1] / "backend/app/tests/fixtures/colour_picker"
OUTPUT = Path("/tmp/colour-picker-proof")
DESIGNS = [
    ("splash", [0.08, 0.115, 0.085], ["#60c020", "#c8df00", "#e82210"]),
    ("colour-waves", [0.13, 0.19, 0.14], ["#bd7c90", "#254cbe", "#f44721"]),
    ("mono-waves", [0.19, 0.30, 0.21], ["#0863aa", "#e0d9bf", "#292b28"]),
    ("spots", [0.22, 0.36, 0.23], ["#bc2308", "#e4d7b4", "#197caf"]),
    ("skyline", [0.13, 0.20, 0.13], ["#b6cb00", "#2c4a67", "#ff7800"]),
    ("face", [0.15, 0.22, 0.16], ["#4ccc19", "#152726", "#dc2012", "#dddcd1", "#a79360"]),
]


def proof() -> None:
    OUTPUT.mkdir(exist_ok=True)
    sheet = Image.new("RGB", (240 * 6, 680), "#f3f1ec")
    matching = sheet.copy()
    for position, (name, boundary, pigments) in enumerate(DESIGNS):
        png, width, height, opaque = normalize_source((FIXTURES / f"{name}.png").read_bytes())
        original = Image.open(io.BytesIO(png))
        rgba = np.asarray(original)
        yy, xx = np.mgrid[:height, :width]
        regions = []
        for index, pigment in enumerate(pigments):
            target = np.array([int(pigment[n:n + 2], 16) for n in (1, 3, 5)])
            eligible = (
                (rgba[..., 3] > 250) & (xx > width * 0.2) & (xx < width * 0.8) &
                ((yy < height * min(boundary) * 0.7) if index == 0 else (yy > height * max(boundary)))
            )
            distance = ((rgba[..., :3].astype(float) - target) ** 2).sum(axis=2)
            distance[~eligible] = np.inf
            y, x = np.unravel_index(distance.argmin(), distance.shape)
            regions.append(Region(
                id=["top", "body", "pattern", "eyes", "bands"][index],
                label=["Top", "Body", "Pattern", "Eyes and teeth", "Bands"][index],
                zone="top" if index == 0 else "body",
                fill_zone=index == 0,
                samples=[Point(x=float(x / (width - 1)), y=float(y / (height - 1)))],
                tolerance=0.50 if index == 0 else 0.46,
            ))
        logo_bottom = min(boundary) * 0.85
        roi = (xx > width * .28) & (xx < width * .72) & (yy > height * .02) & (yy < height * logo_bottom)
        logo_colour = np.array(
            [25, 80, 110] if name in {"spots", "skyline"} else [120, 60, 35]
        )
        values = ((rgba[..., :3].astype(float) - logo_colour) ** 2).sum(axis=2)
        values[~roi] = np.inf
        y, x = np.unravel_index(values.argmin(), values.shape)
        recipe = Recipe(
            boundary=boundary, regions=regions,
            logo_bounds=[.28, .02, .72, logo_bottom],
            logo_samples=[Point(x=float(x / (width - 1)), y=float(y / (height - 1)))],
            logo_tolerance=.12, logo_reviewed=True,
        )
        start = time.perf_counter()
        result = extract(png, recipe, opaque)
        print(name, f"{time.perf_counter() - start:.3f}s", result["coverage"], "fixed", result["unassigned_fraction"])
        (OUTPUT / f"{name}.json").write_text(recipe.model_dump_json(indent=2))
        (OUTPUT / f"{name}-source.png").write_bytes(png)
        colours = ["#326295", "#e6d6ae", "#dd6848", "#e9e8e5", "#625342"]
        colour_sum = np.zeros((height, width, 3))
        total = np.zeros((height, width))
        for region, colour in zip(regions, colours, strict=False):
            mask = np.asarray(Image.open(io.BytesIO(result["files"][region.id])))[..., 3] / 255
            target = np.array([int(colour[n:n + 2], 16) for n in (1, 3, 5)])
            colour_sum += mask[..., None] * target
            total += mask
        rendered = np.zeros((height, width, 4), dtype=np.uint8)
        rendered[..., :3] = np.round(colour_sum / np.maximum(total[..., None], .001)).astype(np.uint8)
        rendered[..., 3] = np.round(np.minimum(total, 1) * 255).astype(np.uint8)
        preview = Image.fromarray(rendered)
        for layer in ("shadows", "highlights", "fixed"):
            preview = Image.alpha_composite(preview, Image.open(io.BytesIO(result["files"][layer])))
        preview.save(OUTPUT / f"{name}-preview.png")
        pale = Image.new("RGBA", (width, height), "#e6d6ae")
        pale.putalpha(Image.fromarray(rendered[..., 3]))
        for layer in ("shadows", "highlights", "fixed"):
            pale = Image.alpha_composite(pale, Image.open(io.BytesIO(result["files"][layer])))
        pale.thumbnail((228, 610))
        matching.paste(pale, (position * 240 + (240 - pale.width) // 2, 45), pale)
        preview.thumbnail((228, 610))
        sheet.paste(preview, (position * 240 + (240 - preview.width) // 2, 45), preview)
        ImageDraw.Draw(sheet).text((position * 240 + 8, 15), name, fill="black")
    sheet.save(OUTPUT / "sheet.png")
    matching.save(OUTPUT / "matching.png")


if __name__ == "__main__":
    proof()

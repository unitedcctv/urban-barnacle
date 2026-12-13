"""Prepare masks for the supplied splash stool photo (requires Pillow).

Usage: python3 scripts/prepare-stool-photo.py path/to/original.png
This treatment is specific to the photographed design and camera angle.
"""

import sys
from pathlib import Path

from PIL import Image, ImageDraw

DEST = Path(__file__).resolve().parents[1] / "frontend/public/assets/stools/splash"


def clamp(value: float) -> float:
    return max(0, min(1, value))


def prepare(source: Path) -> None:
    original = Image.open(source).convert("RGBA")
    if original.size != (768, 1024):
        raise ValueError("This mask treatment expects the original 768 × 1024 photo.")
    DEST.mkdir(parents=True, exist_ok=True)
    original.save(DEST / "original.png", optimize=True)
    box = (191, 201, 571, 885)
    photo = original.crop(box)
    layers = {
        name: Image.new("RGBA", photo.size)
        for name in ("top", "body", "pattern", "shadows", "highlights", "details")
    }
    for y in range(photo.height):
        for x in range(photo.width):
            r, g, b, alpha = photo.getpixel((x, y))
            if not alpha:
                continue
            px, py = x + box[0], y + box[1]
            # The curved lower edge of the green top rim.
            rim_y = 282 - 20 * ((px - 382) / 178) ** 2
            top = clamp(rim_y - py + 0.5)
            red = clamp((0.8 - g / max(r, 1)) / 0.4)
            weights = {
                "top": top,
                "body": (1 - top) * (1 - red),
                "pattern": (1 - top) * red,
            }
            for name, weight in weights.items():
                layers[name].putpixel((x, y), (255, 255, 255, round(alpha * weight)))
            # Normalize illumination independently of the original pigment.
            value = max(r, g, b)
            reference = 235 * (1 - top) + 190 * top
            shadow = clamp(1 - value / reference)
            highlight = clamp((value - reference) / (255 - reference)) * 0.35
            layers["shadows"].putpixel((x, y), (0, 0, 0, round(alpha * shadow)))
            layers["highlights"].putpixel(
                (x, y), (255, 255, 255, round(alpha * highlight))
            )
            # Retain the printed emblem, excluding the surrounding green top.
            if 302 < px < 463 and 216 < py < 242:
                detail = clamp((1.3 - g / max(r, 1)) / 0.3)
                layers["details"].putpixel((x, y), (r, g, b, round(alpha * detail)))
    for name, image in layers.items():
        image.save(DEST / f"{name}.png", optimize=True)

    # A local proof sheet is a generated review artifact, not a shipped asset.
    combinations = [
        ("Original colours", ("#65df12", "#d4ee08", "#ef3026")),
        ("Blue / cream / coral", ("#275d92", "#eee2bf", "#e56c53")),
        ("Light / dark", ("#fafafa", "#161616", "#e8e8e8")),
        ("All cream", ("#eee2bf", "#eee2bf", "#eee2bf")),
    ]
    proof = Image.new("RGB", (photo.width * 4, photo.height + 44), "#f3f1ec")
    for index, (label, colours) in enumerate(combinations):
        preview = Image.new("RGBA", photo.size)
        # Add the exclusive masked fills before applying the lighting layers.
        for y in range(photo.height):
            for x in range(photo.width):
                weights = [
                    layers[n].getpixel((x, y))[3] / 255
                    for n in ("top", "body", "pattern")
                ]
                total = sum(weights)
                if not total:
                    continue
                rgb = [
                    round(
                        sum(
                            int(c[1 + channel * 2 : 3 + channel * 2], 16) * w
                            for c, w in zip(colours, weights, strict=True)
                        )
                        / total
                    )
                    for channel in range(3)
                ]
                preview.putpixel((x, y), (*rgb, round(clamp(total) * 255)))
        for name in ("shadows", "highlights", "details"):
            preview = Image.alpha_composite(preview, layers[name])
        proof.paste(preview, (index * photo.width, 36), preview)
        ImageDraw.Draw(proof).text(
            (index * photo.width + 12, 12), label, fill="#222222"
        )
    proof.save("/tmp/stool-colour-proof.png")


if __name__ == "__main__":
    prepare(Path(sys.argv[1]))

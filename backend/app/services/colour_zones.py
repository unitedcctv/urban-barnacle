"""Deterministic click-guided colour-zone extraction. No external AI calls.

The admin clicks sample points for each zone; pixels are assigned to the zone
whose samples they are closest to in colour space (hue/chroma for pigmented
samples, brightness for neutral ones), provided the distance is within the
zone's tolerance. Zone edges are feathered slightly so recolouring blends
smoothly. Ported and simplified from the removed colour_picker service.
"""

import io
import warnings

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageOps
from pydantic import BaseModel, Field

MAX_BYTES = 20 * 1024 * 1024
MAX_PIXELS = 20_000_000
MAX_EDGE = 2048

MAX_ZONES = 5


class SamplePoint(BaseModel):
    x: float = Field(ge=0, le=1)  # normalized coordinates
    y: float = Field(ge=0, le=1)


class ZoneRecipe(BaseModel):
    id: str = Field(min_length=1, max_length=50)
    label: str = Field(min_length=1, max_length=100)
    samples: list[SamplePoint] = Field(default_factory=list, max_length=50)
    tolerance: float = Field(default=1.0, gt=0, le=5)


class ExtractionRecipe(BaseModel):
    zones: list[ZoneRecipe] = Field(min_length=1, max_length=MAX_ZONES)
    foreground: list[SamplePoint] = Field(default_factory=list, max_length=100)


def png_bytes(image: Image.Image) -> bytes:
    output = io.BytesIO()
    image.save(output, format="PNG")
    return output.getvalue()


def normalize_source(content: bytes) -> tuple[bytes, int, int]:
    """Validate, orient and downscale an uploaded photo. Returns PNG bytes."""
    if not content or len(content) > MAX_BYTES:
        raise ValueError("Upload a raster image smaller than 20 MB.")
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", Image.DecompressionBombWarning)
            image = Image.open(io.BytesIO(content))
            if image.format not in {"PNG", "WEBP", "JPEG"} or getattr(image, "n_frames", 1) != 1:
                raise ValueError("Use a single-frame PNG, WebP or JPEG image.")
            if image.width * image.height > MAX_PIXELS:
                raise ValueError("Images must be at most 20 megapixels.")
            image = ImageOps.exif_transpose(image)
            # Flatten any transparency onto white — product photos are opaque.
            rgba = image.convert("RGBA")
            background = Image.new("RGBA", rgba.size, (255, 255, 255, 255))
            image = Image.alpha_composite(background, rgba).convert("RGB")
            image.thumbnail((MAX_EDGE, MAX_EDGE), Image.Resampling.LANCZOS)
            return png_bytes(image), image.width, image.height
    except (OSError, Image.DecompressionBombWarning, Image.DecompressionBombError) as error:
        raise ValueError("The image could not be decoded safely.") from error


def _distances(rgb: np.ndarray, samples: list[SamplePoint]) -> np.ndarray:
    """Hue/chroma for pigmented samples, brightness for neutral samples."""
    height, width = rgb.shape[:2]
    if not samples:
        return np.full((height, width), np.inf, dtype=np.float32)
    maximum = rgb.max(axis=2)
    minimum = rgb.min(axis=2)
    saturation = (maximum - minimum) / np.maximum(maximum, 0.01)
    chroma = rgb / np.maximum(maximum[..., None], 0.01)
    distance = np.full((height, width), np.inf, dtype=np.float32)
    for sample in samples:
        y, x = round(sample.y * (height - 1)), round(sample.x * (width - 1))
        pigment = rgb[y, x]
        peak = float(pigment.max())
        sample_sat = (peak - float(pigment.min())) / max(peak, 0.01)
        if sample_sat < 0.22:
            current = np.abs(maximum - peak) + saturation * 0.65
        else:
            current = np.sqrt(np.mean(
                (chroma - pigment / max(peak, 0.01)) ** 2, axis=2
            )) + np.abs(saturation - sample_sat) * 0.12
        distance = np.minimum(distance, current)
    return distance


def extract_zones(content: bytes, recipe: ExtractionRecipe) -> dict:
    """Produce one feathered alpha-mask PNG per zone plus coverage stats."""
    image = Image.open(io.BytesIO(content)).convert("RGB")
    width, height = image.size
    if max(width, height) > MAX_EDGE:
        raise ValueError("Normalize the source before processing.")
    for zone in recipe.zones:
        if not zone.samples:
            raise ValueError(f"Zone '{zone.label}' has no sample points.")
    rgb = np.asarray(image, dtype=np.float32) / 255

    if len(recipe.foreground) >= 3:
        outline = Image.new("L", (width, height))
        ImageDraw.Draw(outline).polygon(
            [(p.x * (width - 1), p.y * (height - 1)) for p in recipe.foreground],
            fill=255,
        )
        inside = np.asarray(outline) > 0
    else:
        inside = np.ones((height, width), dtype=bool)

    best = np.full((height, width), np.inf, dtype=np.float32)
    labels = np.full((height, width), -1, dtype=np.int16)
    for index, zone in enumerate(recipe.zones):
        score = _distances(rgb, zone.samples) / zone.tolerance
        eligible = inside & (score <= 1) & (score < best)
        labels[eligible] = index
        best[eligible] = score[eligible]
    del best, score, eligible

    # Feather zone boundaries slightly for smooth recolouring.
    weights = []
    total = np.zeros((height, width), dtype=np.float32)
    for index in range(len(recipe.zones)):
        mask = Image.fromarray(((labels == index) * 255).astype(np.uint8))
        weight = np.asarray(mask.filter(ImageFilter.GaussianBlur(0.6)), dtype=np.float32) / 255
        weights.append(weight)
        total += weight
    normalizer = np.maximum(total, 1)
    for weight in weights:
        weight /= normalizer

    files = {}
    coverage = {}
    pixel_count = float(height * width)
    for zone, weight in zip(recipe.zones, weights, strict=True):
        coverage[zone.id] = round(float(weight.sum()) / pixel_count, 5)
        mask = np.full((height, width, 4), 255, dtype=np.uint8)
        mask[..., 3] = np.round(weight * 255).astype(np.uint8)
        files[zone.id] = png_bytes(Image.fromarray(mask))
    return {
        "files": files,
        "coverage": coverage,
        "unassigned_fraction": round(float((1 - np.minimum(total, 1)).sum()) / pixel_count, 5),
    }

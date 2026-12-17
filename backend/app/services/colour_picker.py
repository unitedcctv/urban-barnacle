"""Deterministic, guided colour-region extraction. No external AI calls."""

import hashlib
import io
import json
import warnings

import numpy as np
from PIL import Image, ImageCms, ImageDraw, ImageFilter, ImageOps

from app.colour_picker_models import Point, Recipe

MAX_BYTES = 20 * 1024 * 1024
MAX_PIXELS = 20_000_000
MAX_EDGE = 2048


def png_bytes(image: Image.Image) -> bytes:
    output = io.BytesIO()
    image.save(output, format="PNG")
    return output.getvalue()


def normalize_source(content: bytes) -> tuple[bytes, int, int, bool]:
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
            alpha = image.convert("RGBA").getchannel("A")
            if image.info.get("icc_profile"):
                profile = ImageCms.ImageCmsProfile(io.BytesIO(image.info["icc_profile"]))
                image = ImageCms.profileToProfile(
                    image.convert("RGB"), profile, ImageCms.createProfile("sRGB"),
                    outputMode="RGB",
                )
            image = image.convert("RGBA")
            image.putalpha(alpha)
            bbox = alpha.getbbox()
            if not bbox:
                raise ValueError("The image is completely transparent.")
            opaque = alpha.getextrema()[0] == 255
            if not opaque:
                left, top, right, bottom = bbox
                pad = max(4, round(max(right - left, bottom - top) * 0.01))
                image = image.crop((
                    max(0, left - pad), max(0, top - pad),
                    min(image.width, right + pad), min(image.height, bottom + pad),
                ))
            image.thumbnail((MAX_EDGE, MAX_EDGE), Image.Resampling.LANCZOS)
            return png_bytes(image), image.width, image.height, opaque
    except (OSError, Image.DecompressionBombWarning, Image.DecompressionBombError) as error:
        raise ValueError("The image could not be decoded safely.") from error


def default_recipe() -> Recipe:
    return Recipe(regions=[
        {"id": "top", "label": "Top", "zone": "top", "fill_zone": True},
        {"id": "body", "label": "Body", "zone": "body"},
        {"id": "pattern", "label": "Pattern", "zone": "body"},
    ])


def fingerprint(source_id: str, recipe: Recipe) -> str:
    settings = recipe.model_dump(mode="json")
    for region in settings["regions"]:
        for key in ("label", "palette_mode", "filament_ids", "default_filament_id"):
            region.pop(key)
    settings.pop("logo_reviewed")
    return hashlib.sha256(
        json.dumps([3, source_id, settings], sort_keys=True).encode()
    ).hexdigest()


def _distances(rgb: np.ndarray, samples: list[Point]) -> np.ndarray:
    """Hue/chroma for pigments, brightness for neutral samples."""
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


def extract(content: bytes, recipe: Recipe, needs_outline: bool = False) -> dict:
    image = Image.open(io.BytesIO(content)).convert("RGBA")
    width, height = image.size
    if max(width, height) > MAX_EDGE:
        raise ValueError("Normalize the source before processing.")
    rgba = np.asarray(image, dtype=np.float32) / 255
    rgb, alpha = rgba[..., :3], rgba[..., 3].copy()
    if needs_outline and len(recipe.foreground) < 3:
        raise ValueError("Mark the stool outline for this opaque photograph.")
    if recipe.foreground:
        outline = Image.new("L", (width, height))
        ImageDraw.Draw(outline).polygon(
            [(p.x * (width - 1), p.y * (height - 1)) for p in recipe.foreground],
            fill=255,
        )
        alpha *= np.asarray(outline, dtype=np.float32) / 255
    x = np.linspace(0, 1, width, dtype=np.float32)[None, :]
    y = np.linspace(0, 1, height, dtype=np.float32)[:, None]
    left, middle, right = recipe.boundary
    curve = left * 2 * (x - 0.5) * (x - 1) - middle * 4 * x * (x - 1) + right * 2 * x * (x - 0.5)
    zones = {"top": y <= curve, "body": y > curve, "all": alpha > 0}
    best = np.full((height, width), np.inf, dtype=np.float32)
    labels = np.full((height, width), -1, dtype=np.int16)
    for index, region in enumerate(recipe.regions):
        score = (
            np.full((height, width), 0.99, dtype=np.float32) if region.fill_zone
            else _distances(rgb, region.samples) / region.tolerance
        )
        eligible = zones[region.zone] & (alpha > 0) & (score <= 1) & (score < best)
        labels[eligible] = index
        best[eligible] = score[eligible]
    del zones, best, score, eligible
    x0, y0, x1, y1 = recipe.logo_bounds
    protected = (
        (x >= x0) & (x <= x1) & (y >= y0) & (y <= y1) &
        (_distances(rgb, recipe.logo_samples) <= recipe.logo_tolerance)
    )
    region_ids = [r.id for r in recipe.regions]
    for stroke in recipe.strokes:
        brush = Image.new("L", (width, height))
        draw = ImageDraw.Draw(brush)
        radius = stroke.radius * min(width, height)
        points = [(p.x * (width - 1), p.y * (height - 1)) for p in stroke.points]
        if len(points) > 1:
            draw.line(points, fill=255, width=max(1, round(radius * 2)), joint="curve")
        for px, py in points:
            draw.ellipse((px - radius, py - radius, px + radius, py + radius), fill=255)
        selected = np.asarray(brush) > 0
        if stroke.target == "protect":
            protected[selected] = True
        elif stroke.target == "fixed":
            protected[selected] = False
            labels[selected] = -1
        else:
            labels[selected & ~protected] = region_ids.index(stroke.target)
    labels[protected | (alpha == 0)] = -1

    # Feather editable boundaries slightly. Restore protection exactly afterward.
    weights = []
    total = np.zeros_like(alpha)
    for index in range(len(recipe.regions)):
        mask = Image.fromarray(((labels == index) * 255).astype(np.uint8))
        weight = np.asarray(mask.filter(ImageFilter.GaussianBlur(0.35)), dtype=np.float32) / 255
        weight[protected] = 0
        weights.append(weight)
        total += weight
    normalizer = np.maximum(total, 1)
    for weight in weights:
        weight /= normalizer
    np.minimum(total, 1, out=total)
    del normalizer
    files = {}
    brightness = rgb.max(axis=2)
    shadow = np.zeros_like(alpha)
    highlight = np.zeros_like(alpha)
    coverage = {}
    foreground_size = max(float(alpha.sum()), 1)
    for region, weight in zip(recipe.regions, weights, strict=True):
        weighted = weight * alpha
        coverage[region.id] = round(float(weighted.sum()) / foreground_size, 5)
        mask = np.full((height, width, 4), 255, dtype=np.uint8)
        mask[..., 3] = np.round(weighted * 255).astype(np.uint8)
        files[region.id] = png_bytes(Image.fromarray(mask))
        values = brightness[(weight > 0.7) & (alpha > 0.5)]
        if values.size:
            reference = float(np.percentile(values, 85))
            shadow += weight * np.clip((reference - brightness) / max(reference, 0.04), 0, 1)
            highlight += weight * np.clip(
                (brightness - reference) / max(1 - reference, 0.05), 0, 1
            ) * 0.35
    fixed = np.round(rgba * 255).astype(np.uint8)
    fixed[..., 3] = np.round((rgba[..., 3] - alpha * total) * 255).clip(0, 255).astype(np.uint8)
    files["fixed"] = png_bytes(Image.fromarray(fixed))
    for name, values, colour in (("shadows", shadow, 0), ("highlights", highlight, 255)):
        layer = np.full((height, width, 4), colour, dtype=np.uint8)
        layer[..., 3] = np.round(
            values * alpha * recipe.shading * 255
        ).astype(np.uint8)
        files[name] = png_bytes(Image.fromarray(layer))
    return {
        "files": files,
        "coverage": coverage,
        "unassigned_fraction": round(float(((1 - total) * alpha).sum()) / foreground_size, 5),
    }

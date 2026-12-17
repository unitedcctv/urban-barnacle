"""Validated editor recipes and public manifests; independent of database models."""

import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator


class PickerModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Point(PickerModel):
    x: float = Field(ge=0, le=1)
    y: float = Field(ge=0, le=1)


class Region(PickerModel):
    id: str = Field(pattern=r"^[a-zA-Z0-9_-]{1,40}$")
    label: str = Field(min_length=1, max_length=40)
    zone: Literal["top", "body", "all"] = "body"
    fill_zone: bool = False
    samples: list[Point] = Field(default_factory=list, max_length=20)
    tolerance: float = Field(default=0.28, ge=0.01, le=1)
    palette_mode: Literal["all_approved", "selected"] = "all_approved"
    filament_ids: list[uuid.UUID] = Field(default_factory=list, max_length=200)
    default_filament_id: uuid.UUID | None = None


class Stroke(PickerModel):
    target: str = Field(max_length=40)
    points: list[Point] = Field(min_length=1, max_length=500)
    radius: float = Field(gt=0, le=0.15)


class Recipe(PickerModel):
    schema_version: Literal[1] = 1
    # Heights at left edge, centre and right edge of the normalized source.
    boundary: list[float] = Field(default=[0.16, 0.2, 0.16], min_length=3, max_length=3)
    foreground: list[Point] = Field(default_factory=list, max_length=100)
    regions: list[Region] = Field(min_length=1, max_length=8)
    logo_bounds: list[float] = Field(
        default=[0.28, 0.02, 0.72, 0.12], min_length=4, max_length=4
    )
    logo_samples: list[Point] = Field(default_factory=list, max_length=20)
    logo_tolerance: float = Field(default=0.22, ge=0.01, le=1)
    logo_reviewed: bool = False
    strokes: list[Stroke] = Field(default_factory=list, max_length=500)
    shading: float = Field(default=0.7, ge=0, le=1)

    @model_validator(mode="after")
    def validate_geometry(self) -> "Recipe":
        if any(not 0 <= value <= 1 for value in self.boundary + self.logo_bounds):
            raise ValueError("Geometry must be within the normalized image.")
        x0, y0, x1, y1 = self.logo_bounds
        if x0 >= x1 or y0 >= y1:
            raise ValueError("Logo bounds must have positive width and height.")
        ids = [region.id for region in self.regions]
        if len(ids) != len(set(ids)) or {"fixed", "protect", "shadows", "highlights"} & set(ids):
            raise ValueError("Region IDs must be unique and cannot be reserved names.")
        if any(stroke.target not in {*ids, "fixed", "protect"} for stroke in self.strokes):
            raise ValueError("Brush strokes must reference an existing region.")
        if sum(len(stroke.points) for stroke in self.strokes) > 20000:
            raise ValueError("Too many brush points; save a shorter recipe.")
        if self.foreground and len(self.foreground) < 3:
            raise ValueError("A foreground outline requires at least three points.")
        return self


class Asset(PickerModel):
    id: uuid.UUID
    key: str
    url: str


class Source(PickerModel):
    asset: Asset
    width: int
    height: int
    needs_outline: bool


class Generated(PickerModel):
    fingerprint: str
    masks: dict[str, Asset]
    fixed: Asset
    shadows: Asset
    highlights: Asset
    coverage: dict[str, float]
    unassigned_fraction: float


class Draft(PickerModel):
    source: Source
    recipe: Recipe
    generated: Generated | None = None


class Published(PickerModel):
    published_at: datetime | None = None
    version: int
    source: Source
    regions: list[Region]
    generated: Generated


class ColourOption(PickerModel):
    id: uuid.UUID
    colour: str
    colour_hex: str
    manufacturer: str
    material: str


class PublicRegion(PickerModel):
    id: str
    label: str
    mask_url: str
    palette: list[ColourOption]
    default_filament_id: uuid.UUID | None


class ColourPickerPublic(PickerModel):
    version: int
    width: int
    height: int
    original_url: str
    fixed_url: str
    shadows_url: str
    highlights_url: str
    regions: list[PublicRegion]


class DraftResponse(PickerModel):
    revision: int = 0
    draft: Draft | None = None
    published: ColourPickerPublic | None = None
    generated_is_current: bool = False


class RevisionRequest(PickerModel):
    revision: int = Field(ge=0)


class SaveDraftRequest(RevisionRequest):
    recipe: Recipe


class GallerySourceRequest(RevisionRequest):
    image_id: uuid.UUID

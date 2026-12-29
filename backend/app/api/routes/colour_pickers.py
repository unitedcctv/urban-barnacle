"""Colour-zone picker: admin mask generation and public picker config.

The admin uploads a product photo once, clicks sample points per zone in the
editor, and posts the recipe here. Extraction is deterministic colour
similarity (app/services/colour_zones.py) — no external AI calls. Customers
use the public GET to recolour zones client-side.
"""

import json
import uuid
from datetime import datetime
from logging import getLogger
from typing import Any

import requests
from fastapi import APIRouter, File, Form, HTTPException, UploadFile
from sqlmodel import select

from app.api.deps import CurrentUser, SessionDep
from app.core.config import CDNFolder
from app.core.storage import save_bytes
from app.models import (
    Item,
    ItemColourPicker,
    ItemColourPickerPublic,
)
from app.services.colour_zones import (
    ExtractionRecipe,
    extract_zones,
    normalize_source,
)

router = APIRouter(prefix="/colour-pickers", tags=["colour-pickers"])

logger = getLogger(__name__)


def _require_superuser(current_user) -> None:
    if "superuser" not in (current_user.permissions or ""):
        raise HTTPException(status_code=403, detail="Not enough permissions")


def _to_public(picker: ItemColourPicker) -> ItemColourPickerPublic:
    return ItemColourPickerPublic(
        item_id=picker.item_id,
        source_url=picker.source_path,
        width=picker.width,
        height=picker.height,
        zones=picker.zones or [],
        recipe=picker.recipe or {},
        updated_at=picker.updated_at,
    )


def _fetch_source_bytes(url: str) -> bytes:
    """Re-download a previously stored source image (works for CDN and local)."""
    try:
        response = requests.get(url, timeout=30)
    except requests.RequestException as error:
        raise HTTPException(
            status_code=422,
            detail="The stored source image is unreachable; upload it again.",
        ) from error
    if response.status_code != 200 or not response.content:
        raise HTTPException(
            status_code=422,
            detail="The stored source image is unreachable; upload it again.",
        )
    return response.content


@router.get("/{item_id}", response_model=ItemColourPickerPublic)
def read_colour_picker(
    session: SessionDep, item_id: uuid.UUID
) -> Any:
    """Public picker configuration for an item (404 when none exists)."""
    picker = session.exec(
        select(ItemColourPicker).where(ItemColourPicker.item_id == item_id)
    ).first()
    if not picker:
        raise HTTPException(status_code=404, detail="No colour picker for this item")
    return _to_public(picker)


@router.post("/{item_id}/generate", response_model=ItemColourPickerPublic)
def generate_colour_picker(
    *,
    session: SessionDep,
    current_user: CurrentUser,
    item_id: uuid.UUID,
    recipe: str = Form(...),
    file: UploadFile | None = File(default=None),
) -> Any:
    """Create or regenerate an item's colour-zone masks.

    Multipart form: `recipe` is the JSON ExtractionRecipe (zones with sample
    points and tolerances); `file` is the source photo, required the first
    time and optional afterwards (the stored source is reused).
    """
    _require_superuser(current_user)
    if not session.get(Item, item_id):
        raise HTTPException(status_code=404, detail="Item not found")

    try:
        extraction_recipe = ExtractionRecipe.model_validate(json.loads(recipe))
    except ValueError as error:
        raise HTTPException(status_code=422, detail=f"Invalid recipe: {error}") from error

    picker = session.exec(
        select(ItemColourPicker).where(ItemColourPicker.item_id == item_id)
    ).first()

    if file is not None:
        try:
            source_bytes, width, height = normalize_source(file.file.read())
        except ValueError as error:
            raise HTTPException(status_code=422, detail=str(error)) from error
    elif picker:
        source_bytes = _fetch_source_bytes(picker.source_path)
        width, height = picker.width, picker.height
    else:
        raise HTTPException(
            status_code=422, detail="Upload a source image for the first generation."
        )

    try:
        result = extract_zones(source_bytes, extraction_recipe)
    except ValueError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error

    picker_id = picker.id if picker else uuid.uuid4()
    folder = CDNFolder.COLOUR_PICKER

    if file is not None:
        source_path = save_bytes(source_bytes, folder, uuid.uuid4())
    else:
        source_path = picker.source_path  # type: ignore[union-attr]

    zones = []
    for zone in extraction_recipe.zones:
        mask_url = save_bytes(result["files"][zone.id], folder, uuid.uuid4())
        zones.append({"id": zone.id, "label": zone.label, "mask_url": mask_url, "product": zone.product})

    recipe_store = json.loads(extraction_recipe.model_dump_json())
    recipe_store["stats"] = {
        "coverage": result["coverage"],
        "unassigned_fraction": result["unassigned_fraction"],
    }

    now = datetime.utcnow()
    if picker:
        picker.source_path = source_path
        picker.width = width
        picker.height = height
        picker.zones = zones
        picker.recipe = recipe_store
        picker.updated_at = now
    else:
        picker = ItemColourPicker(
            id=picker_id,
            item_id=item_id,
            source_path=source_path,
            width=width,
            height=height,
            zones=zones,
            recipe=recipe_store,
            created_at=now,
            updated_at=now,
        )
    session.add(picker)
    session.commit()
    session.refresh(picker)
    logger.info(
        "Colour picker generated for item %s: %d zones, unassigned %.3f",
        item_id, len(zones), result["unassigned_fraction"],
    )
    return _to_public(picker)


@router.delete("/{item_id}")
def delete_colour_picker(
    *, session: SessionDep, current_user: CurrentUser, item_id: uuid.UUID
) -> dict[str, str]:
    """Delete an item's colour picker. Asset deletion is best-effort."""
    _require_superuser(current_user)
    picker = session.exec(
        select(ItemColourPicker).where(ItemColourPicker.item_id == item_id)
    ).first()
    if not picker:
        raise HTTPException(status_code=404, detail="No colour picker for this item")
    session.delete(picker)
    session.commit()
    return {"message": "Colour picker deleted"}

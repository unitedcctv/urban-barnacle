"""Persistence and palette helpers shared by item detail and editor routes."""

import logging
import uuid
from datetime import datetime, timezone

from fastapi import HTTPException
from sqlalchemy.dialects.postgresql import insert
from sqlmodel import Session, col, select

from app.colour_picker_models import (
    Asset, ColourOption, ColourPickerPublic, Draft, DraftResponse, Published,
    PublicRegion,
)
from app.core.db import engine
from app.core.storage import delete_picker_asset
from app.models import ColourPickerGarbage, Filament, Item, ItemColourPicker, User
from app.services.colour_picker import fingerprint

logger = logging.getLogger(__name__)


def editor_item(session: Session, item_id: uuid.UUID, user: User, lock: bool = False) -> Item:
    statement = select(Item).where(Item.id == item_id)
    if lock:
        statement = statement.with_for_update()
    item = session.exec(statement).first()
    if item is None:
        raise HTTPException(404, "Item not found.")
    if item.owner_id != user.id and "superuser" not in user.permissions:
        raise HTTPException(403, "You cannot edit this item's colour picker.")
    return item


def assets(draft: Draft | None, published: Published | None) -> dict[uuid.UUID, Asset]:
    result = {}
    for document in (draft, published):
        if document is None:
            continue
        result[document.source.asset.id] = document.source.asset
        if document.generated:
            generated = document.generated
            for asset in [
                *generated.masks.values(), generated.fixed,
                generated.shadows, generated.highlights,
            ]:
                result[asset.id] = asset
    return result


def row_assets(row: ItemColourPicker) -> dict[uuid.UUID, Asset]:
    return assets(
        Draft.model_validate(row.draft) if row.draft else None,
        Published.model_validate(row.published) if row.published else None,
    )


def queue_cleanup(session: Session, keys: list[str]) -> None:
    if keys:
        session.execute(insert(ColourPickerGarbage).values(
            [{"key": key} for key in set(keys)]
        ).on_conflict_do_nothing())


def drain_cleanup(session: Session, limit: int = 30) -> None:
    for garbage in session.exec(
        select(ColourPickerGarbage).limit(limit).with_for_update(skip_locked=True)
    ).all():
        try:
            delete_picker_asset(garbage.key)
        except Exception:
            logger.warning("Picker asset cleanup pending: %s", garbage.key)
        else:
            session.delete(garbage)
    session.commit()


def run_cleanup() -> None:
    with Session(engine) as session:
        drain_cleanup(session)


def public_picker(session: Session, document: Published | None) -> ColourPickerPublic | None:
    if document is None:
        return None
    filaments = session.exec(select(Filament).where(
        col(Filament.available_for_stools).is_(True),
        col(Filament.colour_hex).regexp_match(r"^#[0-9A-Fa-f]{6}$"),
    ).order_by(Filament.colour, Filament.manufacturer, Filament.material, Filament.id)).all()
    choices = [ColourOption(
        id=f.id, colour=f.colour, colour_hex=f.colour_hex,
        manufacturer=f.manufacturer, material=f.material,
    ) for f in filaments]
    regions = []
    for region in document.regions:
        palette = [
            choice for choice in choices
            if region.palette_mode == "all_approved" or choice.id in region.filament_ids
        ]
        default = next(
            (c.id for c in palette if c.id == region.default_filament_id),
            palette[0].id if palette else None,
        )
        regions.append(PublicRegion(
            id=region.id, label=region.label,
            mask_url=document.generated.masks[region.id].url,
            palette=palette, default_filament_id=default,
        ))
    return ColourPickerPublic(
        version=document.version, width=document.source.width,
        height=document.source.height, original_url=document.source.asset.url,
        fixed_url=document.generated.fixed.url,
        shadows_url=document.generated.shadows.url,
        highlights_url=document.generated.highlights.url, regions=regions,
    )


def draft_response(session: Session, row: ItemColourPicker | None) -> DraftResponse:
    if row is None:
        return DraftResponse()
    draft = Draft.model_validate(row.draft) if row.draft else None
    return DraftResponse(
        revision=row.revision, draft=draft,
        published=public_picker(
            session, Published.model_validate(row.published) if row.published else None,
        ),
        generated_is_current=bool(
            draft and draft.generated and
            draft.generated.fingerprint == fingerprint(str(draft.source.asset.id), draft.recipe)
        ),
    )


def save_row(session: Session, row: ItemColourPicker, old_assets: dict[uuid.UUID, Asset]) -> None:
    row.revision += 1
    row.updated_at = datetime.now(timezone.utc)
    remaining = row_assets(row)
    queue_cleanup(session, [asset.key for key, asset in old_assets.items() if key not in remaining])
    session.add(row)
    session.commit()

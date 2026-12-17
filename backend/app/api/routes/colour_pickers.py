import logging
import uuid
from datetime import datetime, timezone
from threading import BoundedSemaphore

from fastapi import APIRouter, BackgroundTasks, Form, HTTPException, UploadFile
from fastapi.responses import Response
from sqlmodel import select

from app.api.deps import CurrentUser, SessionDep
from app.colour_picker_models import (
    Draft, DraftResponse, GallerySourceRequest, Generated, Published,
    RevisionRequest, SaveDraftRequest, Source,
)
from app.core.storage import (
    gallery_raster_key, picker_asset, read_managed_raster, write_picker_asset,
)
from app.models import ItemColourPicker, ItemImage
from app.services.colour_picker import (
    MAX_BYTES, default_recipe, extract, fingerprint, normalize_source,
)
from app.services.colour_picker_state import (
    draft_response, editor_item, public_picker, queue_cleanup, run_cleanup as cleanup,
    row_assets, save_row,
)

router = APIRouter(prefix="/items/{item_id}/colour-picker", tags=["colour-pickers"])
logger = logging.getLogger(__name__)
# Limit peak raster memory per worker without tying up threads waiting for a slot.
processing = BoundedSemaphore(1)


def locked_row(session, item_id, user, revision) -> ItemColourPicker:
    editor_item(session, item_id, user, lock=True)
    row = session.exec(
        select(ItemColourPicker).where(ItemColourPicker.item_id == item_id)
        .execution_options(populate_existing=True)
    ).first()
    if (row.revision if row else 0) != revision:
        raise HTTPException(409, "This picker changed in another tab. Reload before saving.")
    return row or ItemColourPicker(item_id=item_id)


def failed_assets(session, created) -> None:
    session.rollback()
    queue_cleanup(session, [asset.key for asset in created])
    session.commit()


@router.get("/draft", response_model=DraftResponse)
def read_draft(
    item_id: uuid.UUID, session: SessionDep, current_user: CurrentUser,
    background_tasks: BackgroundTasks,
):
    editor_item(session, item_id, current_user)
    background_tasks.add_task(cleanup)
    return draft_response(session, session.get(ItemColourPicker, item_id))


def replace_source(item_id, revision, content, session, user, tasks):
    row = locked_row(session, item_id, user, revision)
    session.commit()  # Do not hold an item lock during image processing/storage I/O.
    if not processing.acquire(blocking=False):
        raise HTTPException(503, "Image processing is busy. Please retry shortly.")
    try:
        png, width, height, needs_outline = normalize_source(content)
    except ValueError as error:
        raise HTTPException(422, str(error)) from error
    finally:
        processing.release()
    asset = picker_asset(uuid.uuid4())
    try:
        write_picker_asset(asset, png)
        row = locked_row(session, item_id, user, revision)
        old = row_assets(row)
        row.draft = Draft(
            source=Source(
                asset=asset, width=width, height=height, needs_outline=needs_outline,
            ),
            recipe=default_recipe(),
        ).model_dump(mode="json")
        save_row(session, row, old)
    except Exception as error:
        failed_assets(session, [asset])
        if isinstance(error, HTTPException):
            raise
        logger.exception("Picker source write failed")
        raise HTTPException(503, "Could not save the source. Please retry.") from error
    tasks.add_task(cleanup)
    return draft_response(session, row)


@router.post("/source", response_model=DraftResponse)
def upload_source(
    item_id: uuid.UUID, session: SessionDep, current_user: CurrentUser,
    background_tasks: BackgroundTasks, file: UploadFile,
    revision: int = Form(ge=0),
):
    editor_item(session, item_id, current_user)
    return replace_source(
        item_id, revision, file.file.read(MAX_BYTES + 1),
        session, current_user, background_tasks,
    )


@router.post("/source/from-image", response_model=DraftResponse)
def select_source(
    item_id: uuid.UUID, body: GallerySourceRequest, session: SessionDep,
    current_user: CurrentUser, background_tasks: BackgroundTasks,
):
    editor_item(session, item_id, current_user)
    image = session.get(ItemImage, body.image_id)
    if not image or image.item_id != item_id:
        raise HTTPException(404, "Image not found for this item.")
    try:
        content = read_managed_raster(gallery_raster_key(image.path))
    except (ValueError, OSError) as error:
        raise HTTPException(422, str(error)) from error
    return replace_source(
        item_id, body.revision, content, session, current_user, background_tasks,
    )


@router.get("/assets/{asset_id}")
def read_asset(
    item_id: uuid.UUID, asset_id: uuid.UUID,
    session: SessionDep, current_user: CurrentUser,
):
    editor_item(session, item_id, current_user)
    row = session.get(ItemColourPicker, item_id)
    asset = row_assets(row).get(asset_id) if row else None
    if not asset:
        raise HTTPException(404, "Picker asset not found.")
    try:
        content = read_managed_raster(asset.key)
    except (ValueError, OSError) as error:
        raise HTTPException(503, "Could not read the preview asset.") from error
    return Response(content, media_type="image/png", headers={"Cache-Control": "private, no-store"})


@router.put("/draft", response_model=DraftResponse)
def update_draft(
    item_id: uuid.UUID, body: SaveDraftRequest, session: SessionDep,
    current_user: CurrentUser,
):
    row = locked_row(session, item_id, current_user, body.revision)
    if not row.draft:
        raise HTTPException(409, "Upload a source image first.")
    old = row_assets(row)
    draft = Draft.model_validate(row.draft)
    draft.recipe = body.recipe
    row.draft = draft.model_dump(mode="json")
    save_row(session, row, old)
    return draft_response(session, row)


@router.post("/generate", response_model=DraftResponse)
def generate(
    item_id: uuid.UUID, body: RevisionRequest, session: SessionDep,
    current_user: CurrentUser, background_tasks: BackgroundTasks,
):
    row = locked_row(session, item_id, current_user, body.revision)
    if not row.draft:
        raise HTTPException(409, "Upload a source image first.")
    draft = Draft.model_validate(row.draft)
    session.commit()
    if not processing.acquire(blocking=False):
        raise HTTPException(503, "Image processing is busy. Please retry shortly.")
    try:
        result = extract(
            read_managed_raster(draft.source.asset.key), draft.recipe,
            draft.source.needs_outline,
        )
    except (ValueError, OSError) as error:
        raise HTTPException(422, str(error)) from error
    finally:
        processing.release()
    created = []
    output = {}
    try:
        for name, content in result["files"].items():
            asset = picker_asset(uuid.uuid4())
            created.append(asset)
            write_picker_asset(asset, content)
            output[name] = asset
        row = locked_row(session, item_id, current_user, body.revision)
        old = row_assets(row)
        draft.generated = Generated(
            fingerprint=fingerprint(str(draft.source.asset.id), draft.recipe),
            masks={r.id: output[r.id] for r in draft.recipe.regions},
            fixed=output["fixed"], shadows=output["shadows"],
            highlights=output["highlights"], coverage=result["coverage"],
            unassigned_fraction=result["unassigned_fraction"],
        )
        row.draft = draft.model_dump(mode="json")
        save_row(session, row, old)
    except Exception as error:
        failed_assets(session, created)
        if isinstance(error, HTTPException):
            raise
        logger.exception("Picker generation could not be saved")
        raise HTTPException(503, "Could not save the generated preview. Please retry.") from error
    background_tasks.add_task(cleanup)
    return draft_response(session, row)


@router.post("/publish", response_model=DraftResponse)
def publish(
    item_id: uuid.UUID, body: RevisionRequest, session: SessionDep,
    current_user: CurrentUser, background_tasks: BackgroundTasks,
):
    row = locked_row(session, item_id, current_user, body.revision)
    state = draft_response(session, row)
    draft = state.draft
    if not draft or not draft.generated or not state.generated_is_current:
        raise HTTPException(422, "Generate a preview from the current region settings first.")
    if not draft.recipe.logo_reviewed:
        raise HTTPException(422, "Review and confirm the protected logo first.")
    if any(draft.generated.coverage[r.id] < 0.0001 for r in draft.recipe.regions):
        raise HTTPException(422, "Every editable region needs a non-empty mask.")
    published = Published(
        published_at=datetime.now(timezone.utc),
        version=row.revision + 1, source=draft.source,
        regions=draft.recipe.regions, generated=draft.generated,
    )
    public = public_picker(session, published)
    for region, resolved in zip(published.regions, public.regions, strict=True):
        if not region.default_filament_id or region.default_filament_id not in {c.id for c in resolved.palette}:
            raise HTTPException(422, f"Choose an available default colour for {region.label}.")
    old = row_assets(row)
    row.published = published.model_dump(mode="json")
    save_row(session, row, old)
    background_tasks.add_task(cleanup)
    return draft_response(session, row)


@router.post("/unpublish", response_model=DraftResponse)
def unpublish(
    item_id: uuid.UUID, body: RevisionRequest, session: SessionDep,
    current_user: CurrentUser, background_tasks: BackgroundTasks,
):
    row = locked_row(session, item_id, current_user, body.revision)
    old = row_assets(row)
    row.published = None
    save_row(session, row, old)
    background_tasks.add_task(cleanup)
    return draft_response(session, row)


@router.delete("/")
def remove(
    item_id: uuid.UUID, revision: int, session: SessionDep,
    current_user: CurrentUser, background_tasks: BackgroundTasks,
):
    row = locked_row(session, item_id, current_user, revision)
    queue_cleanup(session, [a.key for a in row_assets(row).values()])
    if session.get(ItemColourPicker, item_id):
        session.delete(row)
    session.commit()
    background_tasks.add_task(cleanup)
    return {"message": "Colour picker removed."}

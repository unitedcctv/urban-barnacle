import uuid
from datetime import datetime, timezone
from typing import Any

import httpx
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.dialects.postgresql import insert
from sqlmodel import col, func, select

from app.api.deps import SessionDep, get_current_active_superuser
from app.models import (
    BambuProductKey,
    Filament,
    FilamentCreate,
    FilamentImportRequest,
    FilamentImportResult,
    FilamentPublic,
    FilamentsPublic,
    FilamentStockAdjustment,
    FilamentUpdate,
    MaterialColourPublic,
    Message,
    StoolColourPublic,
)
from app.services.bambu_filaments import (
    BAMBU_PRODUCTS,
    CatalogueError,
    HexTableError,
    fetch_hex_codes,
    fetch_product_page,
    parse_catalogue,
)

router = APIRouter(
    prefix="/filaments",
    tags=["filaments"],
    dependencies=[Depends(get_current_active_superuser)],
)

palette_router = APIRouter(prefix="/filaments", tags=["filaments"])


@palette_router.get("/palette", response_model=list[StoolColourPublic])
def read_stool_palette(session: SessionDep) -> Any:
    """Only explicitly approved, previewable colours are offered to customers."""
    filaments = session.exec(
        select(Filament)
        .where(
            col(Filament.available_for_stools).is_(True),
            col(Filament.colour_hex).regexp_match(r"^#[0-9A-Fa-f]{6}$"),
        )
        .order_by(Filament.colour, Filament.manufacturer, Filament.material, Filament.id)
    ).all()
    return [StoolColourPublic.model_validate(filament) for filament in filaments]


_AVAILABILITY_RANK = {"ubdm": 0, "eu": 1, "unavailable": 2}


def _colour_availability(filament: Filament) -> str:
    if (filament.spools or 0) > 0 or (filament.refills or 0) > 0:
        return "ubdm"
    if any(
        option and option.get("availability") == "InStock"
        for option in (filament.supplier_variants or {}).values()
    ):
        return "eu"
    return "unavailable"


@palette_router.get("/material-colours", response_model=list[MaterialColourPublic])
def read_material_colours(
    session: SessionDep, products: list[BambuProductKey] = Query(...)
) -> Any:
    """Colours available for the given Bambu products, with current availability.

    One entry per colour hex within each product; when several rows share a hex
    the best availability wins (local stock, then EU stock, then none).
    """
    if not products:
        return []
    names = [BAMBU_PRODUCTS[key].name for key in products]
    key_by_name = {p.name: k for k, p in BAMBU_PRODUCTS.items()}
    filaments = session.exec(
        select(Filament)
        .where(
            col(Filament.product_name).in_(names),
            col(Filament.colour_hex).regexp_match(r"^#[0-9A-Fa-f]{6}$"),
        )
        .order_by(Filament.product_name, Filament.colour)
    ).all()
    best: dict[tuple[str, str], MaterialColourPublic] = {}
    for filament in filaments:
        key = (filament.product_name or "", (filament.colour_hex or "").upper())
        availability = _colour_availability(filament)
        entry = best.get(key)
        if entry is None or _AVAILABILITY_RANK[availability] < _AVAILABILITY_RANK[entry.availability]:
            best[key] = MaterialColourPublic(
                product=key_by_name[filament.product_name or ""],
                colour=filament.colour,
                colour_hex=filament.colour_hex or "",
                availability=availability,
            )
    return list(best.values())


@router.get("/", response_model=FilamentsPublic)
def read_filaments(session: SessionDep) -> Any:
    """
    Retrieve filament inventory ordered by manufacturer, material, colour.
    """
    count_statement = select(func.count()).select_from(Filament)
    count = session.exec(count_statement).one()
    # Stock updates can change PostgreSQL's physical row order. Include variant
    # fields and a unique tie-breaker so the controls stay on the same row after
    # refetching, even for duplicate colours or manually entered variants.
    statement = select(Filament).order_by(
        Filament.manufacturer,
        Filament.material,
        Filament.colour,
        Filament.product_name,
        Filament.id,
    )
    filaments = session.exec(statement).all()
    return FilamentsPublic(
        data=[FilamentPublic.model_validate(f) for f in filaments], count=count
    )


@router.post("/", response_model=FilamentPublic)
def create_filament(*, session: SessionDep, filament_in: FilamentCreate) -> Any:
    """
    Add a new filament to the inventory.
    """
    filament = Filament.model_validate(filament_in)
    session.add(filament)
    session.commit()
    session.refresh(filament)
    return FilamentPublic.model_validate(filament)


def _not_listed(
    variants: dict[str, Any] | None, keep: frozenset[str] = frozenset()
) -> dict[str, Any]:
    """Keep options the supplier stopped listing, marked as no longer listed."""
    return {
        kind: {**option, "availability": "NotListed"}
        for kind, option in (variants or {}).items()
        if option and kind not in keep
    }


@router.post("/import-bambu-eu", response_model=FilamentImportResult)
def import_bambu_eu(
    session: SessionDep, body: FilamentImportRequest | None = None
) -> FilamentImportResult:
    """Refresh supplier data and Bambu's official hex codes for one product.

    One row per colour; local spool and refill counts are never changed.
    """
    product = BAMBU_PRODUCTS[(body.product if body else "petg-basic")]
    try:
        html = fetch_product_page(product)
        filaments = parse_catalogue(html, product)
    except (httpx.HTTPError, CatalogueError) as exc:
        raise HTTPException(
            status_code=502,
            detail="Could not retrieve valid Bambu Lab EU stock. Nothing was changed. Please try again later.",
        ) from exc
    # Stock is still refreshed if only the hex table is unavailable.
    hex_codes: dict[str, str] = {}
    hex_error = None
    try:
        hex_codes = fetch_hex_codes(html, product)
    except (httpx.HTTPError, HexTableError):
        hex_error = "Bambu's hex code table could not be read; existing hex codes were kept."
    checked_at = datetime.now(timezone.utc)
    codes = [filament.supplier_colour_code for filament in filaments]
    # Create missing colours first; the unique key keeps concurrent imports safe.
    for filament in filaments:
        session.execute(
            insert(Filament)
            .values(
                id=uuid.uuid4(),
                created_at=datetime.utcnow(),
                **filament.model_dump(exclude={"id", "created_at"}),
            )
            .on_conflict_do_nothing(
                index_elements=["product_name", "supplier_colour_code"]
            )
        )
    rows = {
        row.supplier_colour_code: row
        for row in session.exec(
            select(Filament)
            .where(
                Filament.product_name == product.name,
                col(Filament.supplier_colour_code).in_(codes),
            )
            .with_for_update()
        ).all()
    }
    hex_updated = 0
    for filament in filaments:
        row = rows[filament.supplier_colour_code]
        current = {k: v for k, v in filament.supplier_variants.items() if v}
        for key in (
            "colour",
            "material",
            "manufacturer",
            "price",
            "purchase_url",
            "supplier_data",
        ):
            setattr(row, key, getattr(filament, key))
        row.supplier_variants = {
            **_not_listed(row.supplier_variants, frozenset(current)),
            **current,
        }
        row.supplier_checked_at = checked_at
        official = hex_codes.get(filament.supplier_colour_code)
        if official:
            hex_updated += row.colour_hex != official
            row.colour_hex = official
        session.add(row)
    missing = session.exec(
        select(Filament).where(
            Filament.product_name == product.name,
            col(Filament.supplier_colour_code).is_not(None),
            col(Filament.supplier_colour_code).not_in(codes),
        )
    ).all()
    for filament in missing:
        filament.supplier_variants = _not_listed(filament.supplier_variants)
        filament.supplier_checked_at = checked_at
        session.add(filament)
    session.commit()
    return FilamentImportResult(
        imported=len(filaments),
        checked_at=checked_at,
        hex_updated=hex_updated,
        hex_error=hex_error,
        product_name=product.name,
    )


@router.post("/{id}/stock", response_model=FilamentPublic)
def adjust_local_stock(
    *, session: SessionDep, id: uuid.UUID, adjustment: FilamentStockAdjustment
) -> Any:
    """Adjust local spools or refills under a row lock so simultaneous additions aren't lost."""
    filament = session.exec(
        select(Filament).where(Filament.id == id).with_for_update()
    ).first()
    if not filament:
        raise HTTPException(status_code=404, detail="Filament not found")
    field = "refills" if adjustment.variant == "refill" else "spools"
    setattr(filament, field, max(0, round(getattr(filament, field) + adjustment.delta, 2)))
    session.add(filament)
    session.commit()
    session.refresh(filament)
    return FilamentPublic.model_validate(filament)


@router.patch("/{id}", response_model=FilamentPublic)
def update_filament(
    *, session: SessionDep, id: uuid.UUID, filament_in: FilamentUpdate
) -> Any:
    """
    Update a filament entry.
    """
    filament = session.get(Filament, id)
    if not filament:
        raise HTTPException(status_code=404, detail="Filament not found")
    update_dict = filament_in.model_dump(exclude_unset=True)
    filament.sqlmodel_update(update_dict)
    session.add(filament)
    session.commit()
    session.refresh(filament)
    return FilamentPublic.model_validate(filament)


@router.delete("/{id}")
def delete_filament(session: SessionDep, id: uuid.UUID) -> Message:
    """
    Delete a filament entry.
    """
    filament = session.get(Filament, id)
    if not filament:
        raise HTTPException(status_code=404, detail="Filament not found")
    session.delete(filament)
    session.commit()
    return Message(message="Filament deleted successfully")

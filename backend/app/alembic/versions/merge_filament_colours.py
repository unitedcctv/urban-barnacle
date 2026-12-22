"""Merge Bambu refill/spool filament rows into one row per colour.

Each supplier colour keeps separate local counts: ``spools`` (with spool) and
``refills``. Colour pickers that referenced a merged row are remapped to the
remaining row. Rows that cannot be matched to a colour are kept unchanged as
manual filaments, so the migration never fails on unexpected data.
"""

import re
import uuid

import sqlalchemy as sa
from alembic import op

revision = "merge_filament_colours"
down_revision = "add_item_subheadings"
branch_labels = None
depends_on = None

PACKAGING = {
    "Nachfüllpackung": "refill",
    "Refill": "refill",
    "Filament mit Spule": "spool",
    "Filament with spool": "spool",
}

filament = sa.table(
    "filament",
    sa.column("id", sa.Uuid()),
    sa.column("colour", sa.String()),
    sa.column("colour_hex", sa.String()),
    sa.column("available_for_stools", sa.Boolean()),
    sa.column("spools", sa.Float()),
    sa.column("refills", sa.Float()),
    sa.column("price", sa.Float()),
    sa.column("purchase_url", sa.String()),
    sa.column("product_name", sa.String()),
    sa.column("variant_name", sa.String()),
    sa.column("supplier_sku", sa.String()),
    sa.column("supplier_availability", sa.String()),
    sa.column("supplier_checked_at", sa.DateTime(timezone=True)),
    sa.column("supplier_data", sa.JSON()),
    sa.column("supplier_colour_code", sa.String()),
    sa.column("supplier_variants", sa.JSON()),
)
picker = sa.table(
    "itemcolourpicker",
    sa.column("item_id", sa.Uuid()),
    sa.column("draft", sa.JSON()),
    sa.column("published", sa.JSON()),
)


def _classify(row) -> tuple[str, str, str] | None:
    """Return (colour, colour code, 'spool'|'refill') for an imported variant row."""
    match = re.fullmatch(r"(.+?)\s*\((\d{3,10})\)", (row.colour or "").strip())
    kind = PACKAGING.get((row.variant_name or "").split(" / ")[0].strip())
    if not match or not kind or not row.product_name:
        return None
    return match.group(1), match.group(2), kind


def _remap_regions(regions, mapping: dict[str, str]) -> bool:
    changed = False
    for region in regions if isinstance(regions, list) else []:
        if not isinstance(region, dict):
            continue
        ids = region.get("filament_ids")
        if isinstance(ids, list):
            remapped = list(dict.fromkeys(mapping.get(str(i), str(i)) for i in ids))
            if remapped != ids:
                region["filament_ids"] = remapped
                changed = True
        default = region.get("default_filament_id")
        if default is not None and str(default) in mapping:
            region["default_filament_id"] = mapping[str(default)]
            changed = True
    return changed


def upgrade() -> None:
    op.add_column(
        "filament",
        sa.Column("refills", sa.Float(), nullable=False, server_default="0"),
    )
    op.add_column(
        "filament", sa.Column("supplier_colour_code", sa.String(20), nullable=True)
    )
    op.add_column("filament", sa.Column("supplier_variants", sa.JSON(), nullable=True))

    bind = op.get_bind()
    groups: dict[tuple[str, str], list] = {}
    for row in bind.execute(
        sa.select(filament).where(filament.c.supplier_sku.is_not(None))
    ).all():
        classified = _classify(row)
        if classified:
            colour, code, kind = classified
            groups.setdefault((row.product_name, code), []).append((row, colour, kind))

    mapping: dict[str, str] = {}
    removed: list[uuid.UUID] = []
    for (_, code), members in groups.items():
        members.sort(key=lambda m: (m[2] != "spool", str(m[0].id)))
        keeper, colour, _ = members[0]
        variants: dict[str, dict] = {}
        raw: dict[str, object] = {}
        counts = {"spool": 0.0, "refill": 0.0}
        product = None
        for row, _, kind in members:
            counts[kind] += row.spools or 0
            data = row.supplier_data if isinstance(row.supplier_data, dict) else {}
            product = product or data.get("product")
            if kind not in variants:
                variants[kind] = {
                    "sku": row.supplier_sku,
                    "name": row.variant_name,
                    "price": row.price if row.price is not None else 0,
                    "availability": row.supplier_availability or "NotListed",
                    "purchase_url": row.purchase_url or "",
                }
                raw[kind] = data.get("variant")
            if row.id != keeper.id:
                mapping[str(row.id)] = str(keeper.id)
                removed.append(row.id)
        primary = variants.get("spool") or variants["refill"]
        checked = [m[0].supplier_checked_at for m in members if m[0].supplier_checked_at]
        bind.execute(
            filament.update()
            .where(filament.c.id == keeper.id)
            .values(
                colour=colour,
                colour_hex=next(
                    (m[0].colour_hex for m in members if m[0].colour_hex), None
                ),
                available_for_stools=any(m[0].available_for_stools for m in members),
                spools=counts["spool"],
                refills=counts["refill"],
                price=primary["price"],
                purchase_url=primary["purchase_url"] or None,
                supplier_colour_code=code,
                supplier_variants=variants,
                supplier_data={"product": product, "variants": raw},
                supplier_checked_at=max(checked) if checked else None,
            )
        )

    if mapping:
        for row in bind.execute(sa.select(picker)).all():
            values = {}
            draft = row.draft if isinstance(row.draft, dict) else None
            recipe = draft.get("recipe") if draft else None
            if isinstance(recipe, dict) and _remap_regions(recipe.get("regions"), mapping):
                values["draft"] = draft
            published = row.published if isinstance(row.published, dict) else None
            if published and _remap_regions(published.get("regions"), mapping):
                values["published"] = published
            if values:
                bind.execute(
                    picker.update().where(picker.c.item_id == row.item_id).values(**values)
                )
        bind.execute(filament.delete().where(filament.c.id.in_(removed)))

    op.execute("ALTER TABLE filament DROP CONSTRAINT IF EXISTS uq_filament_supplier_sku")
    for name in ("supplier_sku", "variant_name", "supplier_availability"):
        op.drop_column("filament", name)
    op.create_unique_constraint(
        "uq_filament_supplier_colour",
        "filament",
        ["product_name", "supplier_colour_code"],
    )


def downgrade() -> None:
    raise NotImplementedError(
        "Merged filament colours cannot be split back into refill/spool rows."
    )

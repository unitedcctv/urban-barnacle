"""Read Bambu's public EU catalogue without following regional redirects."""

import json
import re
from html.parser import HTMLParser
from typing import Any
from urllib.parse import urlparse

import httpx
from pydantic import BaseModel, Field

from app.models import (
    Filament,
    FilamentMaterial,
    FilamentSupplierVariant,
    FilamentSupplierVariants,
)

PRODUCT_URL = "https://eu.store.bambulab.com/de/products/petg-basic"
PRODUCT_NAME = "PETG Basic"
EU_HOST = "eu.store.bambulab.com"
HEX_TABLE_HOST = "store.bblcdn.com"
MAX_HEX_TABLE_BYTES = 5 * 1024 * 1024

PACKAGING = {
    "Nachfüllpackung": "refill",
    "Refill": "refill",
    "Filament mit Spule": "spool",
    "Filament with spool": "spool",
}
# The hex table PDF names colours in English only; the store uses German names.
# Bambu's colour number is the stable key between the two.
HEX_TABLE_COLOUR_CODES = {
    "Black": "30105",
    "White": "30106",
    "Gray": "30107",
    "Misty Blue": "30108",
    "Red": "30201",
    "Orange": "30301",
    "Yellow": "30402",
    "Dark Beige": "30403",
    "Sunflower Yellow": "30404",
    "Green": "30502",
    "Pine Green": "30503",
    "Bright Green": "30504",
    "Reflex Blue": "30603",
    "Navy Blue": "30604",
    "Purple": "30701",
    "Hot Pink": "30702",
    "Dark Brown": "30800",
}


class CatalogueError(ValueError):
    pass


class HexTableError(ValueError):
    pass


class _ProductScripts(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.scripts: list[str] = []
        self._parts: list[str] = []
        self._capture = False

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag == "script":
            self._capture = dict(attrs).get("type") == "application/ld+json"
            self._parts = []

    def handle_data(self, data: str) -> None:
        if self._capture:
            self._parts.append(data)

    def handle_endtag(self, tag: str) -> None:
        if tag == "script" and self._capture:
            self.scripts.append("".join(self._parts))
            self._capture = False


class _Offer(BaseModel):
    url: str
    priceCurrency: str
    price: float = Field(ge=0, allow_inf_nan=False)
    availability: str


class _Variant(BaseModel):
    sku: str = Field(min_length=1, max_length=100)
    name: str
    offers: _Offer


def _is_eu_product(url: str) -> bool:
    parsed = urlparse(url)
    return (
        parsed.scheme == "https"
        and parsed.netloc == EU_HOST
        and parsed.path in ("/products/petg-basic", "/de/products/petg-basic")
    )


def split_colour(name: str) -> tuple[str, str]:
    """'Dunkelbeige (30403)' -> ('Dunkelbeige', '30403')."""
    match = re.fullmatch(r"(.+?)\s*\((\d{3,10})\)", name.strip())
    if not match:
        raise CatalogueError("Unexpected filament colour name.")
    return match.group(1), match.group(2)


def parse_catalogue(html: str) -> list[Filament]:
    """One Filament per colour, with its refill and spool options as variants."""
    parser = _ProductScripts()
    parser.feed(html)
    try:
        groups: list[dict[str, Any]] = []
        for script in parser.scripts:
            document = json.loads(script)
            documents = document if isinstance(document, list) else [document]
            groups.extend(
                item
                for item in documents
                if isinstance(item, dict)
                and item.get("@type") == "ProductGroup"
                and item.get("name") == PRODUCT_NAME
            )
        if len(groups) != 1:
            raise CatalogueError("The PETG Basic catalogue was not found.")
        group = groups[0]
        if not _is_eu_product(group.get("url", "")):
            raise CatalogueError("The supplier returned a non-EU catalogue.")
        variants = group.get("hasVariant")
        if not isinstance(variants, list) or not variants:
            raise CatalogueError("The supplier returned no filament variants.")
        product = {key: value for key, value in group.items() if key != "hasVariant"}
        colours: dict[str, dict[str, Any]] = {}
        seen = set()
        for raw in variants:
            variant = _Variant.model_validate(raw)
            offer = variant.offers
            if offer.priceCurrency != "EUR" or not _is_eu_product(offer.url):
                raise CatalogueError("The supplier returned non-EU variant data.")
            prefix = f"{PRODUCT_NAME} - "
            if not variant.name.startswith(prefix):
                raise CatalogueError("Unexpected filament variant name.")
            colour_name, packaging, weight = variant.name.removeprefix(prefix).split(" / ")
            colour, code = split_colour(colour_name)
            kind = PACKAGING.get(packaging.strip())
            if kind is None:
                raise CatalogueError("Unexpected filament packaging.")
            status_url = urlparse(offer.availability)
            status = status_url.path.removeprefix("/")
            if status_url.netloc != "schema.org" or status not in {
                "InStock",
                "OutOfStock",
                "SoldOut",
                "LimitedAvailability",
                "PreOrder",
                "PreSale",
                "BackOrder",
                "Discontinued",
            }:
                raise CatalogueError("Unrecognised supplier availability.")
            entry = colours.setdefault(code, {"colour": colour, "variants": {}, "raw": {}})
            if variant.sku in seen or kind in entry["variants"]:
                raise CatalogueError("Duplicate supplier variant.")
            seen.add(variant.sku)
            entry["variants"][kind] = FilamentSupplierVariant(
                sku=variant.sku,
                name=f"{packaging.strip()} / {weight.strip()}",
                price=offer.price,
                availability=status,
                purchase_url=f"{PRODUCT_URL}?id={variant.sku}",
            )
            entry["raw"][kind] = raw
        filaments = []
        for code, entry in colours.items():
            options = FilamentSupplierVariants(**entry["variants"])
            primary = options.spool or options.refill
            filaments.append(
                Filament.model_validate(
                    {
                        "colour": entry["colour"],
                        "material": FilamentMaterial.PETG,
                        "manufacturer": "Bambu Lab",
                        "price": primary.price,
                        "purchase_url": primary.purchase_url,
                        "product_name": PRODUCT_NAME,
                        "supplier_colour_code": code,
                        "supplier_variants": options.model_dump(mode="json"),
                        "supplier_data": {"product": product, "variants": entry["raw"]},
                    }
                )
            )
        return filaments
    except (ValueError, TypeError, KeyError) as exc:
        raise CatalogueError(
            "The EU supplier data could not be validated. No stock was changed."
        ) from exc


def fetch_product_page() -> str:
    # This is the store's region-selection cookie. Never accept a UK redirect,
    # even when the server or the administrator uses a VPN.
    response = httpx.get(
        PRODUCT_URL,
        cookies={"skr": "yes", "NEXT_LOCALE": "de"},
        follow_redirects=False,
        timeout=30,
    )
    response.raise_for_status()
    return response.text


def hex_table_url(html: str) -> str:
    match = re.search(
        r"https://store\.bblcdn\.com/[A-Za-z0-9/_.-]+?_Hex_Code_Table\.pdf", html
    )
    if not match or urlparse(match.group(0)).netloc != HEX_TABLE_HOST:
        raise HexTableError("The product page has no hex code table.")
    return match.group(0)


def _pdf_text(literal: bytes) -> str:
    """Decode a PDF literal string, including octal escapes like \\043 ('#')."""
    def unescape(match: re.Match[bytes]) -> bytes:
        value = match.group(1)
        if value[:1].isdigit():
            return bytes([int(value, 8) & 0xFF])
        return {b"n": b"\n", b"r": b"\r", b"t": b"\t"}.get(value, value)

    return re.sub(rb"\\([0-7]{1,3}|.)", unescape, literal).decode("latin-1").strip()


def parse_hex_table(pdf: bytes) -> dict[str, str]:
    """Map Bambu colour numbers to '#RRGGBB' from the tagged hex table PDF.

    The table pairs each colour name with a following 'Hex:#RRGGBB' label.
    """
    if not pdf.startswith(b"%PDF"):
        raise HexTableError("The hex code table is not a PDF.")
    labels = [
        _pdf_text(raw)
        for raw in re.findall(rb"/ActualText\s*\(((?:\\.|[^\\)])*)\)", pdf)
    ]
    codes: dict[str, str] = {}
    for name, label in zip(labels, labels[1:]):
        match = re.fullmatch(r"Hex\s*:\s*(#[0-9A-Fa-f]{6})", label)
        code = HEX_TABLE_COLOUR_CODES.get(name)
        if match and code:
            codes[code] = match.group(1).upper()
    if not codes:
        raise HexTableError("No known colours were found in the hex code table.")
    return codes


def fetch_hex_codes(html: str) -> dict[str, str]:
    response = httpx.get(hex_table_url(html), follow_redirects=False, timeout=30)
    response.raise_for_status()
    if len(response.content) > MAX_HEX_TABLE_BYTES:
        raise HexTableError("The hex code table is too large.")
    return parse_hex_table(response.content)

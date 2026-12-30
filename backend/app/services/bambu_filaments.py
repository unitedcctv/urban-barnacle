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

EU_HOST = "eu.store.bambulab.com"
HEX_TABLE_HOST = "store.bblcdn.com"
MAX_HEX_TABLE_BYTES = 5 * 1024 * 1024

PACKAGING = {
    "Nachfüllpackung": "refill",
    "Nachfüllung": "refill",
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


class BambuProduct(BaseModel):
    """One Bambu EU store product page that can be imported."""

    key: str
    name: str  # JSON-LD ProductGroup name on the product page
    slug: str  # URL slug on the EU store
    material: FilamentMaterial
    # English hex-table colour name -> Bambu colour code. Empty when the
    # product page links no hex table (hex codes are then left untouched).
    colour_codes: dict[str, str] = {}

    @property
    def url(self) -> str:
        return f"https://{EU_HOST}/de/products/{self.slug}"


BAMBU_PRODUCTS: dict[str, BambuProduct] = {
    "petg-basic": BambuProduct(
        key="petg-basic",
        name="PETG Basic",
        slug="petg-basic",
        material=FilamentMaterial.PETG,
        colour_codes=HEX_TABLE_COLOUR_CODES,
    ),
    "pla-basic": BambuProduct(
        key="pla-basic",
        name="PLA Basic",
        slug="pla-basic-filament",
        material=FilamentMaterial.PLA,
    ),
    "pla-matte": BambuProduct(
        key="pla-matte",
        name="PLA Matte",
        slug="pla-matte",
        material=FilamentMaterial.PLA,
    ),
    "pla-translucent": BambuProduct(
        key="pla-translucent",
        name="PLA Translucent",
        slug="pla-translucent",
        material=FilamentMaterial.PLA,
        colour_codes={
            "Teal": "13612",
            "Light Jade": "13510",
            "Blue": "13611",
            "Mellow Yellow": "13410",
            "Purple": "13710",
            "Cherry Pink": "13211",
            "Orange": "13301",
            "Ice Blue": "13610",
            "Red": "13210",
            "Lavender": "13711",
        },
    ),
    "tpu-95a-hf": BambuProduct(
        key="tpu-95a-hf",
        name="TPU 95A HF",
        slug="tpu-95a-hf",
        material=FilamentMaterial.TPU,
        colour_codes={
            "White": "51102",
            "Gray": "51101",
            "Yellow": "51400",
            "Blue": "51600",
            "Red": "51200",
            "Black": "51100",
        },
    ),
}

# Backwards-compatible aliases for the original single product.
DEFAULT_PRODUCT = BAMBU_PRODUCTS["petg-basic"]
PRODUCT_URL = DEFAULT_PRODUCT.url
PRODUCT_NAME = DEFAULT_PRODUCT.name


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


def _is_eu_product(url: str, product: BambuProduct) -> bool:
    parsed = urlparse(url)
    return (
        parsed.scheme == "https"
        and parsed.netloc == EU_HOST
        and parsed.path in (f"/products/{product.slug}", f"/de/products/{product.slug}")
    )


def split_colour(name: str) -> tuple[str, str]:
    """'Dunkelbeige (30403)' -> ('Dunkelbeige', '30403')."""
    match = re.fullmatch(r"(.+?)\s*\((\d{3,10})\)", name.strip())
    if not match:
        raise CatalogueError("Unexpected filament colour name.")
    return match.group(1), match.group(2)


def parse_catalogue(
    html: str, product: BambuProduct = DEFAULT_PRODUCT
) -> list[Filament]:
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
                and item.get("name") == product.name
            )
        if len(groups) != 1:
            raise CatalogueError(f"The {product.name} catalogue was not found.")
        group = groups[0]
        if not _is_eu_product(group.get("url", ""), product):
            raise CatalogueError("The supplier returned a non-EU catalogue.")
        variants = group.get("hasVariant")
        if not isinstance(variants, list) or not variants:
            raise CatalogueError("The supplier returned no filament variants.")
        product_data = {
            key: value for key, value in group.items() if key != "hasVariant"
        }
        colours: dict[str, dict[str, Any]] = {}
        seen = set()
        for raw in variants:
            variant = _Variant.model_validate(raw)
            offer = variant.offers
            if offer.priceCurrency != "EUR" or not _is_eu_product(offer.url, product):
                raise CatalogueError("The supplier returned non-EU variant data.")
            prefix = f"{product.name} - "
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
                purchase_url=f"{product.url}?id={variant.sku}",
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
                        "material": product.material,
                        "manufacturer": "Bambu Lab",
                        "price": primary.price,
                        "purchase_url": primary.purchase_url,
                        "product_name": product.name,
                        "supplier_colour_code": code,
                        "supplier_variants": options.model_dump(mode="json"),
                        "supplier_data": {
                            "product": product_data,
                            "variants": entry["raw"],
                        },
                    }
                )
            )
        return filaments
    except (ValueError, TypeError, KeyError) as exc:
        raise CatalogueError(
            "The EU supplier data could not be validated. No stock was changed."
        ) from exc


def fetch_product_page(product: BambuProduct = DEFAULT_PRODUCT) -> str:
    # This is the store's region-selection cookie. Never accept a UK redirect,
    # even when the server or the administrator uses a VPN.
    response = httpx.get(
        product.url,
        cookies={"skr": "yes", "NEXT_LOCALE": "de"},
        follow_redirects=False,
        timeout=30,
    )
    response.raise_for_status()
    return response.text


def hex_table_url(html: str) -> str:
    # PETG links 'Bambu_PETG_Basic_Hex_Code_Table.pdf'; the PLA table omits '_Table'.
    match = re.search(
        r"https://store\.bblcdn\.com/[A-Za-z0-9/_.-]+?_Hex_Code(?:_Table)?\.pdf", html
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


def parse_hex_table(
    pdf: bytes, colour_codes: dict[str, str] = HEX_TABLE_COLOUR_CODES
) -> dict[str, str]:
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
        code = colour_codes.get(name)
        if match and code:
            codes[code] = match.group(1).upper()
    if not codes:
        raise HexTableError("No known colours were found in the hex code table.")
    return codes


def english_colour_codes(
    html: str, product: BambuProduct = DEFAULT_PRODUCT
) -> dict[str, str]:
    """English colour name -> Bambu colour code from the English store page.

    Lenient by design: returns whatever parses, empty on foreign data. The
    hex table names colours in English, so this page — unlike the German
    catalogue used for pricing — can key them without a hand-maintained map.
    """
    parser = _ProductScripts()
    parser.feed(html)
    codes: dict[str, str] = {}
    prefix = f"{product.name} - "
    for script in parser.scripts:
        try:
            document = json.loads(script)
        except ValueError:
            continue
        documents = document if isinstance(document, list) else [document]
        for item in documents:
            if not (
                isinstance(item, dict)
                and item.get("@type") == "ProductGroup"
                and item.get("name") == product.name
            ):
                continue
            for raw in item.get("hasVariant") or []:
                name = raw.get("name", "") if isinstance(raw, dict) else ""
                if not isinstance(name, str) or not name.startswith(prefix):
                    continue
                colour_name = name.removeprefix(prefix).split(" / ")[0]
                match = re.fullmatch(r"(.+?)\s*\((\d{3,10})\)", colour_name.strip())
                if match:
                    codes[match.group(1)] = match.group(2)
    return codes


def fetch_english_colour_codes(product: BambuProduct = DEFAULT_PRODUCT) -> dict[str, str]:
    response = httpx.get(
        f"https://{EU_HOST}/products/{product.slug}",
        cookies={"skr": "yes", "NEXT_LOCALE": "en"},
        follow_redirects=False,
        timeout=30,
    )
    response.raise_for_status()
    return english_colour_codes(response.text, product)


def fetch_hex_codes(
    html: str, product: BambuProduct = DEFAULT_PRODUCT
) -> dict[str, str]:
    response = httpx.get(hex_table_url(html), follow_redirects=False, timeout=30)
    response.raise_for_status()
    if len(response.content) > MAX_HEX_TABLE_BYTES:
        raise HexTableError("The hex code table is too large.")
    # The live English store page knows every colour's code, including lines
    # with no static mapping (PLA Basic). The static map stays underneath for
    # colours the store no longer lists and as a fallback if the fetch fails.
    colour_codes = dict(product.colour_codes)
    try:
        colour_codes.update(fetch_english_colour_codes(product))
    except httpx.HTTPError:
        pass
    return parse_hex_table(response.content, colour_codes)

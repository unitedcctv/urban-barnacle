import json
import uuid
from copy import deepcopy

import httpx
import pytest
from fastapi.testclient import TestClient
from sqlmodel import Session

from app.core.config import settings
from app.models import Filament, FilamentMaterial
from app.services.bambu_filaments import (
    BAMBU_PRODUCTS,
    PRODUCT_URL,
    CatalogueError,
    HexTableError,
    english_colour_codes,
    hex_table_url,
    parse_catalogue,
    parse_hex_table,
)

HEX_URL = "https://store.bblcdn.com/s7/default/abc/PETG_Basic_Hex_Code_Table.pdf"


def _filament_payload(**overrides) -> dict:
    payload = {
        "colour": "Galaxy Blue",
        "colour_hex": "#1E3A8A",
        "material": "PETG",
        "spools": 2.5,
        "manufacturer": "Prusament",
        "price": 29.99,
        "purchase_url": "https://www.prusa3d.com/product/prusament-petg-galaxy-blue-1kg/",
    }
    payload.update(overrides)
    return payload


def _create_filament(
    client: TestClient, superuser_token_headers: dict[str, str], **overrides
) -> dict:
    response = client.post(
        f"{settings.API_V1_STR}/filaments/",
        headers=superuser_token_headers,
        json=_filament_payload(**overrides),
    )
    assert response.status_code == 200
    return response.json()


def test_filament_crud(
    client: TestClient, superuser_token_headers: dict[str, str]
) -> None:
    filament = _create_filament(client, superuser_token_headers)
    assert filament["colour"] == "Galaxy Blue"
    assert filament["material"] == "PETG"
    assert filament["spools"] == 2.5
    assert "id" in filament

    # List returns the created entry
    response = client.get(
        f"{settings.API_V1_STR}/filaments/", headers=superuser_token_headers
    )
    assert response.status_code == 200
    content = response.json()
    assert filament["id"] in [f["id"] for f in content["data"]]

    # Update spool count and colour
    response = client.patch(
        f"{settings.API_V1_STR}/filaments/{filament['id']}",
        headers=superuser_token_headers,
        json={"spools": 1.0, "colour": "Jet Black", "colour_hex": "#000000"},
    )
    assert response.status_code == 200
    updated = response.json()
    assert updated["spools"] == 1.0
    assert updated["colour"] == "Jet Black"
    assert updated["material"] == "PETG"

    # Delete removes it
    response = client.delete(
        f"{settings.API_V1_STR}/filaments/{filament['id']}",
        headers=superuser_token_headers,
    )
    assert response.status_code == 200
    response = client.get(
        f"{settings.API_V1_STR}/filaments/", headers=superuser_token_headers
    )
    assert filament["id"] not in [f["id"] for f in response.json()["data"]]


def test_filament_invalid_colour_hex(
    client: TestClient, superuser_token_headers: dict[str, str]
) -> None:
    response = client.post(
        f"{settings.API_V1_STR}/filaments/",
        headers=superuser_token_headers,
        json=_filament_payload(colour_hex="blue"),
    )
    assert response.status_code == 422


def test_filament_not_found(
    client: TestClient, superuser_token_headers: dict[str, str]
) -> None:
    response = client.patch(
        f"{settings.API_V1_STR}/filaments/{uuid.uuid4()}",
        headers=superuser_token_headers,
        json={"spools": 5},
    )
    assert response.status_code == 404
    response = client.delete(
        f"{settings.API_V1_STR}/filaments/{uuid.uuid4()}",
        headers=superuser_token_headers,
    )
    assert response.status_code == 404


def test_filament_requires_superuser(
    client: TestClient, normal_user_token_headers: dict[str, str]
) -> None:
    response = client.get(
        f"{settings.API_V1_STR}/filaments/", headers=normal_user_token_headers
    )
    assert response.status_code == 403
    response = client.post(
        f"{settings.API_V1_STR}/filaments/",
        headers=normal_user_token_headers,
        json=_filament_payload(),
    )
    assert response.status_code == 403


def test_filament_requires_authentication(client: TestClient) -> None:
    response = client.get(f"{settings.API_V1_STR}/filaments/")
    assert response.status_code == 401


def test_public_stool_palette(
    client: TestClient, superuser_token_headers: dict[str, str], db: Session
) -> None:
    approved = _create_filament(
        client, superuser_token_headers, available_for_stools=True, spools=0
    )
    hidden = _create_filament(client, superuser_token_headers)
    no_swatch = _create_filament(
        client, superuser_token_headers, available_for_stools=True, colour_hex=None
    )
    # Also exclude malformed legacy values that bypassed API validation.
    malformed = Filament.model_validate(_filament_payload(available_for_stools=True))
    malformed.colour_hex = "invalid"
    db.add(malformed)
    db.commit()
    response = client.get(f"{settings.API_V1_STR}/filaments/palette")
    assert response.status_code == 200
    entries = {entry["id"]: entry for entry in response.json()}
    assert entries[approved["id"]] == {
        key: approved[key]
        for key in ("id", "colour", "colour_hex", "material", "manufacturer")
    }
    assert hidden["id"] not in entries
    assert no_swatch["id"] not in entries
    assert str(malformed.id) not in entries
    response = client.patch(
        f"{settings.API_V1_STR}/filaments/{approved['id']}",
        headers=superuser_token_headers,
        json={"available_for_stools": False},
    )
    assert response.status_code == 200
    assert response.json()["available_for_stools"] is False
    assert approved["id"] not in {
        entry["id"]
        for entry in client.get(f"{settings.API_V1_STR}/filaments/palette").json()
    }


def _variant(sku: str, colour: str, packaging: str, price: float, status: str) -> dict:
    return _variant_for(BAMBU_PRODUCTS["petg-basic"], sku, colour, packaging, price, status)


def _variant_for(
    product, sku: str, colour: str, packaging: str, price: float, status: str = "InStock"
) -> dict:
    return {
        "@type": "Product",
        "sku": sku,
        "name": f"{product.name} - {colour} / {packaging} / 1 kg",
        "image": "https://store.bblcdn.eu/swatch.png",
        "offers": {
            "url": f"{product.url}?id={sku}",
            "priceCurrency": "EUR",
            "price": price,
            "availability": f"https://schema.org/{status}",
        },
    }


def _catalogue() -> dict:
    return {
        "@type": "ProductGroup",
        "name": "PETG Basic",
        "url": PRODUCT_URL,
        "description": "Supplier product details",
        "hasVariant": [
            _variant("white-refill", "Weiß(30106)", "Nachfüllpackung", 15.99, "InStock"),
            _variant("white-spool", "Weiß(30106)", "Filament mit Spule", 18.99, "OutOfStock"),
            _variant("beige-spool", "Dunkelbeige (30403)", "Filament mit Spule", 18.99, "InStock"),
        ],
    }


def _hex_pdf(*pairs: tuple[str, str]) -> bytes:
    """A minimal tagged PDF like Bambu's table: name, then 'Hex:#RRGGBB'.

    Labels use the same octal escapes as the real file (\\072 ':' and \\043 '#').
    """
    labels = ["PETG Basic"]
    for name, hex_code in pairs:
        labels += [name, "Hex\\072\\043" + hex_code.removeprefix("#")]
    objects = "".join(
        f"{i} 0 obj << /ActualText ({label}) /S /Span >> endobj\n"
        for i, label in enumerate(labels, 1)
    )
    return f"%PDF-1.7\n{objects}%%EOF".encode("latin-1")


def _html(catalogue: dict, hex_link: bool = True) -> str:
    link = f'<a href="{HEX_URL}" download>Hex Code</a>' if hex_link else ""
    return (
        f'<html><script type="application/ld+json">{json.dumps(catalogue)}</script>'
        f"{link}</html>"
    )


EN_URL = "https://eu.store.bambulab.com/products/petg-basic"


def _en_html(product, pairs: list[tuple[str, str]]) -> str:
    """English store page: variant names carry the colour code in English."""
    variants = [
        {"name": f"{product.name} - {name} ({code}) / Refill / 1 kg"}
        for name, code in pairs
    ]
    catalogue = {"@type": "ProductGroup", "name": product.name, "hasVariant": variants}
    return f'<html><script type="application/ld+json">{json.dumps(catalogue)}</script></html>'


class _Supplier:
    """Serve the product page, English page and hex table PDF to the importer."""

    def __init__(self) -> None:
        self.catalogue = _catalogue()
        self.en_html = _en_html(
            BAMBU_PRODUCTS["petg-basic"], [("White", "30106"), ("Dark Beige", "30403")]
        )
        self.hex_pdf = _hex_pdf(("White", "#FFFFFF"), ("Dark Beige", "#DBC8B6"))
        self.hex_link = True
        self.hex_status = 200

    def get(self, url: str, **kwargs) -> httpx.Response:
        assert kwargs["follow_redirects"] is False
        request = httpx.Request("GET", url)
        if url == PRODUCT_URL:
            assert kwargs["cookies"]["skr"] == "yes"
            return httpx.Response(
                200, text=_html(self.catalogue, self.hex_link), request=request
            )
        if url == EN_URL:
            assert kwargs["cookies"]["NEXT_LOCALE"] == "en"
            return httpx.Response(200, text=self.en_html, request=request)
        assert url == HEX_URL
        return httpx.Response(self.hex_status, content=self.hex_pdf, request=request)


def _entries(client: TestClient, headers: dict[str, str]) -> list[dict]:
    return client.get(f"{settings.API_V1_STR}/filaments/", headers=headers).json()["data"]


def test_import_creates_one_row_per_colour_with_hex_codes(
    client: TestClient, superuser_token_headers: dict[str, str], monkeypatch
) -> None:
    supplier = _Supplier()
    monkeypatch.setattr("app.services.bambu_filaments.httpx.get", supplier.get)
    headers = superuser_token_headers
    base = f"{settings.API_V1_STR}/filaments"
    manual = _create_filament(client, headers)
    response = client.post(f"{base}/import-bambu-eu", headers=headers)
    assert response.status_code == 200
    result = response.json()
    assert result["imported"] == 2
    assert result["hex_updated"] == 2
    assert result["hex_error"] is None
    imported = {e["supplier_colour_code"]: e for e in _entries(client, headers) if e["supplier_colour_code"]}
    assert set(imported) == {"30106", "30403"}
    white = imported["30106"]
    assert white["colour"] == "Weiß"
    assert white["colour_hex"] == "#FFFFFF"
    assert white["spools"] == white["refills"] == 0
    assert white["price"] == 18.99
    variants = white["supplier_variants"]
    assert variants["refill"] == {
        "sku": "white-refill",
        "name": "Nachfüllpackung / 1 kg",
        "price": 15.99,
        "availability": "InStock",
        "purchase_url": f"{PRODUCT_URL}?id=white-refill",
    }
    assert variants["spool"]["availability"] == "OutOfStock"
    assert white["supplier_data"]["variants"]["refill"] == supplier.catalogue["hasVariant"][0]
    assert white["supplier_data"]["product"]["description"] == "Supplier product details"
    beige = imported["30403"]
    assert beige["colour_hex"] == "#DBC8B6"
    assert beige["supplier_variants"]["refill"] is None

    # Local stock is tracked separately for spools and refills.
    for variant, delta in [("spool", 1), ("refill", 2), ("refill", -0.5)]:
        stock = client.post(
            f"{base}/{white['id']}/stock",
            headers=headers,
            json={"delta": delta, "variant": variant},
        )
        assert stock.status_code == 200
    assert (stock.json()["spools"], stock.json()["refills"]) == (1, 1.5)

    # Refresh keeps stock and approval, overwrites a manual hex with Bambu's.
    client.patch(
        f"{base}/{white['id']}",
        headers=headers,
        json={"colour_hex": "#EEEEEE", "available_for_stools": True},
    )
    supplier.catalogue["hasVariant"][1]["offers"].update(
        availability="https://schema.org/InStock", price=17.99
    )
    response = client.post(f"{base}/import-bambu-eu", headers=headers)
    assert response.json()["hex_updated"] == 1
    entries = _entries(client, headers)
    assert len(entries) == 3
    updated = next(e for e in entries if e["id"] == white["id"])
    assert (updated["spools"], updated["refills"]) == (1, 1.5)
    assert updated["colour_hex"] == "#FFFFFF"
    assert updated["available_for_stools"] is True
    assert updated["price"] == 17.99
    assert updated["supplier_variants"]["spool"]["availability"] == "InStock"
    assert next(e for e in entries if e["id"] == manual["id"]) == manual

    # A malformed/foreign response must not partially update the inventory.
    before_failure = deepcopy(entries)
    supplier.catalogue["hasVariant"][1]["offers"]["priceCurrency"] = "GBP"
    assert client.post(f"{base}/import-bambu-eu", headers=headers).status_code == 502
    assert _entries(client, headers) == before_failure
    supplier.catalogue["hasVariant"][1]["offers"]["priceCurrency"] = "EUR"

    # Removed options and colours keep local stock, but are marked not listed.
    supplier.catalogue["hasVariant"] = supplier.catalogue["hasVariant"][1:2]
    assert client.post(f"{base}/import-bambu-eu", headers=headers).status_code == 200
    entries = {e["id"]: e for e in _entries(client, headers)}
    white_now = entries[white["id"]]
    assert white_now["supplier_variants"]["refill"]["availability"] == "NotListed"
    assert white_now["supplier_variants"]["spool"]["availability"] == "InStock"
    assert white_now["refills"] == 1.5
    assert entries[beige["id"]]["supplier_variants"]["spool"]["availability"] == "NotListed"


@pytest.mark.parametrize("failure", ["missing_link", "server_error", "not_pdf"])
def test_import_keeps_hex_codes_when_hex_table_fails(
    client: TestClient,
    superuser_token_headers: dict[str, str],
    monkeypatch,
    failure: str,
) -> None:
    supplier = _Supplier()
    monkeypatch.setattr("app.services.bambu_filaments.httpx.get", supplier.get)
    headers = superuser_token_headers
    base = f"{settings.API_V1_STR}/filaments"
    assert client.post(f"{base}/import-bambu-eu", headers=headers).status_code == 200
    if failure == "missing_link":
        supplier.hex_link = False
    elif failure == "server_error":
        supplier.hex_status = 503
    else:
        supplier.hex_pdf = b"<html>not a pdf</html>"
    supplier.catalogue["hasVariant"][0]["offers"]["price"] = 14.99
    response = client.post(f"{base}/import-bambu-eu", headers=headers)
    assert response.status_code == 200
    assert response.json()["hex_error"]
    assert response.json()["hex_updated"] == 0
    white = next(e for e in _entries(client, headers) if e["supplier_colour_code"] == "30106")
    assert white["colour_hex"] == "#FFFFFF"
    assert white["supplier_variants"]["refill"]["price"] == 14.99


def test_parse_catalogue_other_product() -> None:
    product = BAMBU_PRODUCTS["pla-basic"]
    catalogue = {
        "@type": "ProductGroup",
        "name": product.name,
        "url": product.url,
        "hasVariant": [
            _variant_for(
                product, "jade-refill", "Jade-Weiß(10100)", "Nachfüllung", 16.99
            ),
        ],
    }
    filaments = parse_catalogue(_html(catalogue, hex_link=False), product)
    assert len(filaments) == 1
    filament = filaments[0]
    assert filament.material == FilamentMaterial.PLA
    assert filament.product_name == "PLA Basic"
    assert filament.supplier_colour_code == "10100"
    assert filament.supplier_variants["refill"]["sku"] == "jade-refill"
    assert filament.supplier_variants["refill"]["purchase_url"] == (
        f"{product.url}?id=jade-refill"
    )
    assert filament.supplier_variants["spool"] is None


def test_import_other_product(
    client: TestClient, superuser_token_headers: dict[str, str], monkeypatch
) -> None:
    product = BAMBU_PRODUCTS["pla-translucent"]
    catalogue = {
        "@type": "ProductGroup",
        "name": product.name,
        "url": product.url,
        "hasVariant": [
            _variant_for(
                product, sku, colour, "Filament mit Spule", price, status
            )
            for sku, colour, price, status in [
                ("teal-spool", "Türkis (13612)", 19.99, "InStock"),
                ("blue-spool", "Blau (13611)", 19.99, "OutOfStock"),
            ]
        ],
    }
    hex_pdf = _hex_pdf(("Teal", "#009FA1"), ("Blue", "#0047BB"))

    def fake_get(url: str, **kwargs) -> httpx.Response:
        request = httpx.Request("GET", url)
        if url == product.url:
            return httpx.Response(
                200, text=_html(catalogue), request=request
            )
        return httpx.Response(200, content=hex_pdf, request=request)

    monkeypatch.setattr("app.services.bambu_filaments.httpx.get", fake_get)
    headers = superuser_token_headers
    response = client.post(
        f"{settings.API_V1_STR}/filaments/import-bambu-eu",
        headers=headers,
        json={"product": "pla-translucent"},
    )
    assert response.status_code == 200
    result = response.json()
    assert result["product_name"] == "PLA Translucent"
    assert result["imported"] == 2
    assert result["hex_updated"] == 2
    imported = {
        e["supplier_colour_code"]: e
        for e in _entries(client, headers)
        if e["product_name"] == "PLA Translucent"
    }
    assert set(imported) == {"13612", "13611"}
    teal = imported["13612"]
    assert teal["material"] == "PLA"
    assert teal["colour"] == "Türkis"
    assert teal["colour_hex"] == "#009FA1"
    assert teal["supplier_variants"]["spool"]["sku"] == "teal-spool"
    assert teal["supplier_variants"]["refill"] is None
    assert imported["13611"]["supplier_variants"]["spool"]["availability"] == "OutOfStock"


def test_hex_table_url_accepts_both_filename_styles() -> None:
    table = "https://store.bblcdn.com/s7/x/Bambu_PETG_Basic_Hex_Code_Table.pdf"
    plain = "https://store.bblcdn.com/s7/x/Bambu_PLA_Basic_Hex_Code.pdf"
    assert hex_table_url(f'<a href="{table}">') == table
    assert hex_table_url(f'<a href="{plain}">') == plain
    with pytest.raises(HexTableError):
        hex_table_url("<html>no link</html>")


def test_english_colour_codes() -> None:
    product = BAMBU_PRODUCTS["pla-basic"]
    html = _en_html(product, [("Jade White", "10100"), ("Beige", "10201")])
    assert english_colour_codes(html, product) == {
        "Jade White": "10100",
        "Beige": "10201",
    }
    # Foreign or malformed data yields an empty map rather than raising.
    assert english_colour_codes("<html></html>", product) == {}
    assert english_colour_codes("not html at all", product) == {}


def test_import_pla_hex_codes_without_static_mapping(
    client: TestClient, superuser_token_headers: dict[str, str], monkeypatch
) -> None:
    """PLA Basic has no hand-maintained colour map; codes come from the English page."""
    product = BAMBU_PRODUCTS["pla-basic"]
    assert product.colour_codes == {}
    catalogue = {
        "@type": "ProductGroup",
        "name": product.name,
        "url": product.url,
        "hasVariant": [
            _variant_for(product, "jade-refill", "Jade-Weiß(10100)", "Nachfüllung", 16.99),
            _variant_for(product, "beige-refill", "Beige (10201)", "Nachfüllung", 16.99),
        ],
    }
    # The PLA table uses the shorter 'Hex_Code.pdf' filename, not 'Hex_Code_Table.pdf'.
    pla_hex_url = "https://store.bblcdn.com/s7/x/Bambu_PLA_Basic_Hex_Code.pdf"
    de_html = (
        f'<html><script type="application/ld+json">{json.dumps(catalogue)}</script>'
        f'<a href="{pla_hex_url}" download>Hex Code</a></html>'
    )
    hex_pdf = _hex_pdf(("Jade White", "#FFFFFF"), ("Beige", "#F7E6DE"))

    def fake_get(url: str, **kwargs) -> httpx.Response:
        request = httpx.Request("GET", url)
        if url == product.url:
            return httpx.Response(200, text=de_html, request=request)
        if url == f"https://eu.store.bambulab.com/products/{product.slug}":
            html = _en_html(product, [("Jade White", "10100"), ("Beige", "10201")])
            return httpx.Response(200, text=html, request=request)
        assert url == pla_hex_url
        return httpx.Response(200, content=hex_pdf, request=request)

    monkeypatch.setattr("app.services.bambu_filaments.httpx.get", fake_get)
    headers = superuser_token_headers
    response = client.post(
        f"{settings.API_V1_STR}/filaments/import-bambu-eu",
        headers=headers,
        json={"product": "pla-basic"},
    )
    assert response.status_code == 200
    result = response.json()
    assert result["hex_error"] is None
    assert result["hex_updated"] == 2
    imported = {
        e["supplier_colour_code"]: e
        for e in _entries(client, headers)
        if e["product_name"] == "PLA Basic"
    }
    assert imported["10100"]["colour_hex"] == "#FFFFFF"
    assert imported["10201"]["colour_hex"] == "#F7E6DE"


def test_import_hex_codes_survive_english_page_failure(
    client: TestClient, superuser_token_headers: dict[str, str], monkeypatch
) -> None:
    """A failed English-page fetch falls back to the static colour mapping."""
    supplier = _Supplier()

    def flaky_get(url: str, **kwargs) -> httpx.Response:
        if url == EN_URL:
            return httpx.Response(503, request=httpx.Request("GET", url))
        return supplier.get(url, **kwargs)

    monkeypatch.setattr("app.services.bambu_filaments.httpx.get", flaky_get)
    response = client.post(
        f"{settings.API_V1_STR}/filaments/import-bambu-eu",
        headers=superuser_token_headers,
    )
    assert response.status_code == 200
    assert response.json()["hex_error"] is None
    assert response.json()["hex_updated"] == 2


def test_import_rejects_unknown_product(
    client: TestClient, superuser_token_headers: dict[str, str]
) -> None:
    response = client.post(
        f"{settings.API_V1_STR}/filaments/import-bambu-eu",
        headers=superuser_token_headers,
        json={"product": "abs-gf"},
    )
    assert response.status_code == 422


def _supplier_variants(availability: str) -> dict:
    return {
        "spool": {
            "sku": "s",
            "name": "spool",
            "price": 1.0,
            "availability": availability,
            "purchase_url": "https://eu.store.bambulab.com/products/x",
        }
    }


def test_material_colours(client: TestClient, db: Session) -> None:
    db.add(Filament(**_filament_payload(
        colour="Local Blue", colour_hex="#0000FF", spools=1, product_name="PLA Matte")))
    db.add(Filament(**_filament_payload(
        colour="Gone", colour_hex="#00FF00", spools=0, product_name="PLA Matte")))
    # Non-hex, manually added (no product_name) and other-product rows are excluded.
    db.add(Filament(**_filament_payload(colour_hex=None, spools=5, product_name="PLA Matte")))
    db.add(Filament(**_filament_payload(colour="Manual", colour_hex="#ABCDEF", spools=3)))
    db.add(Filament(**_filament_payload(
        colour="PETG Only", colour_hex="#123456", spools=1, product_name="PETG Basic")))
    db.add(
        Filament(
            **_filament_payload(
                colour="EU Red", colour_hex="#FF0000", spools=0, product_name="TPU 95A HF"
            ),
            supplier_variants=_supplier_variants("InStock"),
        )
    )
    db.add(
        Filament(
            **_filament_payload(
                colour="EU Gone", colour_hex="#654321", spools=0, product_name="TPU 95A HF"
            ),
            supplier_variants=_supplier_variants("OutOfStock"),
        )
    )
    db.commit()

    url = f"{settings.API_V1_STR}/filaments/material-colours"
    response = client.get(url, params={"products": ["pla-matte", "tpu-95a-hf"]})
    assert response.status_code == 200
    entries = {(e["product"], e["colour_hex"].upper()): e for e in response.json()}

    assert entries[("pla-matte", "#0000FF")]["availability"] == "ubdm"
    assert entries[("pla-matte", "#00FF00")]["availability"] == "unavailable"
    assert entries[("tpu-95a-hf", "#FF0000")]["availability"] == "eu"
    assert entries[("tpu-95a-hf", "#654321")]["availability"] == "unavailable"
    assert all(e["product"] in {"pla-matte", "tpu-95a-hf"} for e in entries.values())
    assert not any(e["colour"] in {"Manual", "PETG Only", "Galaxy Blue"} for e in entries.values())
    assert client.get(url, params={"products": ["abs-gf"]}).status_code == 422


def test_material_colours_merges_best_availability(
    client: TestClient, db: Session
) -> None:
    same_hex = "#102030"
    db.add(
        Filament(
            **_filament_payload(
                colour="Stocked", colour_hex=same_hex, spools=1, product_name="PLA Basic"
            )
        )
    )
    db.add(
        Filament(
            **_filament_payload(
                colour="Supplier Only",
                colour_hex=same_hex.lower(),
                spools=0,
                product_name="PLA Basic",
            ),
            supplier_variants=_supplier_variants("InStock"),
        )
    )
    db.commit()
    response = client.get(
        f"{settings.API_V1_STR}/filaments/material-colours",
        params={"products": ["pla-basic"]},
    )
    assert response.status_code == 200
    entries = [
        e
        for e in response.json()
        if e["product"] == "pla-basic" and e["colour_hex"].upper() == same_hex
    ]
    assert len(entries) == 1
    assert entries[0]["availability"] == "ubdm"


def test_parse_hex_table() -> None:
    codes = parse_hex_table(
        _hex_pdf(("Navy Blue", "#0086d6"), ("Unknown Colour", "#123456"), ("Black", "#000000"))
    )
    assert codes == {"30604": "#0086D6", "30105": "#000000"}
    with pytest.raises(HexTableError):
        parse_hex_table(b"not a pdf")
    with pytest.raises(HexTableError):
        parse_hex_table(_hex_pdf(("Unknown Colour", "#123456")))


@pytest.mark.parametrize(
    "failure",
    ["uk", "currency", "empty", "duplicate", "status", "packaging", "colour_code"],
)
def test_catalogue_rejects_invalid_data(failure: str) -> None:
    catalogue = _catalogue()
    variant = catalogue["hasVariant"][0]
    if failure == "uk":
        catalogue["url"] = "https://uk.store.bambulab.com/products/petg-basic"
    elif failure == "currency":
        variant["offers"]["priceCurrency"] = "GBP"
    elif failure == "empty":
        catalogue["hasVariant"] = []
    elif failure == "duplicate":
        catalogue["hasVariant"].append({**variant, "sku": "another-sku"})
    elif failure == "status":
        variant["offers"]["availability"] = "Unknown"
    elif failure == "packaging":
        variant["name"] = "PETG Basic - Weiß(30106) / Mystery box / 1 kg"
    else:
        variant["name"] = "PETG Basic - Weiß / Nachfüllpackung / 1 kg"
    with pytest.raises(CatalogueError):
        parse_catalogue(_html(catalogue))


@pytest.mark.parametrize("status", [302, 503])
def test_import_supplier_failure(
    client: TestClient,
    superuser_token_headers: dict[str, str],
    monkeypatch,
    status: int,
) -> None:
    monkeypatch.setattr(
        "app.services.bambu_filaments.httpx.get",
        lambda url, **kwargs: httpx.Response(
            status,
            request=httpx.Request("GET", url),
            headers={"Location": "https://uk.store.bambulab.com/products/petg-basic"},
        ),
    )
    response = client.post(
        f"{settings.API_V1_STR}/filaments/import-bambu-eu",
        headers=superuser_token_headers,
    )
    assert response.status_code == 502


def test_adjust_local_stock(
    client: TestClient, superuser_token_headers: dict[str, str]
) -> None:
    headers = superuser_token_headers
    filament = _create_filament(client, headers, spools=0)
    url = f"{settings.API_V1_STR}/filaments/{filament['id']}/stock"
    for delta, expected in [(1, 1), (1, 2), (-0.5, 1.5), (-2, 0)]:
        response = client.post(url, headers=headers, json={"delta": delta})
        assert response.status_code == 200
        assert response.json()["spools"] == expected
    assert client.post(url, headers=headers, json={"delta": 1001}).status_code == 422
    assert (
        client.post(
            f"{settings.API_V1_STR}/filaments/{uuid.uuid4()}/stock",
            headers=headers,
            json={"delta": 1},
        ).status_code
        == 404
    )


def test_import_and_stock_require_superuser(
    client: TestClient, normal_user_token_headers: dict[str, str]
) -> None:
    for path, body in [
        ("import-bambu-eu", None),
        (f"{uuid.uuid4()}/stock", {"delta": 1}),
    ]:
        url = f"{settings.API_V1_STR}/filaments/{path}"
        assert client.post(url, json=body).status_code == 401
        assert (
            client.post(url, headers=normal_user_token_headers, json=body).status_code
            == 403
        )


def test_stock_adjustments_keep_same_colour_rows_in_place(
    client: TestClient, superuser_token_headers: dict[str, str], db: Session
) -> None:
    # Rows share the manufacturer/material/colour sort key, so the final
    # ordering must still be unique and stable after stock updates.
    for index in range(1, 4):
        db.add(
            Filament(
                **_filament_payload(manufacturer="Bambu Lab", spools=1),
                id=uuid.UUID(int=index),
                product_name="PETG Basic",
                refills=1,
            )
        )
    db.commit()
    base = f"{settings.API_V1_STR}/filaments"
    headers = superuser_token_headers
    original = client.get(f"{base}/", headers=headers).json()["data"]
    original_ids = [entry["id"] for entry in original]
    target_id = original_ids[0]
    for variant, delta, expected in [
        ("spool", 0.5, (1.5, 1)),
        ("refill", -0.5, (1.5, 0.5)),
        ("refill", 0.5, (1.5, 1)),
    ]:
        response = client.post(
            f"{base}/{target_id}/stock",
            headers=headers,
            json={"delta": delta, "variant": variant},
        )
        assert response.status_code == 200
        assert response.json()["id"] == target_id
        refreshed = client.get(f"{base}/", headers=headers).json()["data"]
        assert {e["id"]: (e["spools"], e["refills"]) for e in refreshed} == {
            entry_id: expected if entry_id == target_id else (1, 1)
            for entry_id in original_ids
        }
        assert [entry["id"] for entry in refreshed] == original_ids

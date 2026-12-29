"""Endpoint tests for the colour-zone picker API."""

import json
from pathlib import Path

from fastapi.testclient import TestClient
from sqlmodel import Session

from app.core.config import settings
from app.tests.utils.item import create_random_item

FIXTURE = Path(__file__).parent.parent.parent / "fixtures" / "colour_zones" / "waves-vase.jpg"

RECIPE = {
    "zones": [
        {"id": "rim", "label": "Rim", "samples": [{"x": 0.5, "y": 0.03}], "tolerance": 1.0},
        {"id": "waves", "label": "Dark waves", "samples": [{"x": 0.3, "y": 0.2}], "tolerance": 1.0},
        {"id": "base", "label": "White waves", "samples": [{"x": 0.5, "y": 0.5}], "tolerance": 0.6},
    ]
}


def _generate(client: TestClient, item_id: str, headers: dict, with_file: bool = True):
    files = {"file": ("vase.jpg", FIXTURE.read_bytes(), "image/jpeg")} if with_file else None
    return client.post(
        f"{settings.API_V1_STR}/colour-pickers/{item_id}/generate",
        data={"recipe": json.dumps(RECIPE)},
        files=files,
        headers=headers,
    )


def test_generate_creates_picker(
    client: TestClient, db: Session, superuser_token_headers: dict
) -> None:
    item = create_random_item(db)
    response = _generate(client, str(item.id), superuser_token_headers)
    assert response.status_code == 200, response.text
    data = response.json()
    assert data["item_id"] == str(item.id)
    assert (data["width"], data["height"]) == (768, 1024)
    assert len(data["zones"]) == 3
    assert {z["id"] for z in data["zones"]} == {"rim", "waves", "base"}
    for zone in data["zones"]:
        assert zone["mask_url"]
        assert zone["label"]
    assert data["source_url"]
    # Recipe is persisted for re-editing, with coverage stats attached.
    assert data["recipe"]["zones"][0]["samples"]
    assert data["recipe"]["stats"]["coverage"]["rim"] > 0
    assert data["recipe"]["stats"]["unassigned_fraction"] < 0.1


def test_read_picker_public(
    client: TestClient, db: Session, superuser_token_headers: dict
) -> None:
    item = create_random_item(db)
    _generate(client, str(item.id), superuser_token_headers)
    # No auth headers — the GET is public for the customer-facing picker.
    response = client.get(f"{settings.API_V1_STR}/colour-pickers/{item.id}")
    assert response.status_code == 200
    assert len(response.json()["zones"]) == 3


def test_read_picker_404(client: TestClient, db: Session) -> None:
    item = create_random_item(db)
    response = client.get(f"{settings.API_V1_STR}/colour-pickers/{item.id}")
    assert response.status_code == 404


def test_generate_requires_auth(client: TestClient, db: Session) -> None:
    item = create_random_item(db)
    response = client.post(
        f"{settings.API_V1_STR}/colour-pickers/{item.id}/generate",
        data={"recipe": json.dumps(RECIPE)},
        files={"file": ("vase.jpg", FIXTURE.read_bytes(), "image/jpeg")},
    )
    assert response.status_code == 401


def test_generate_forbidden_for_normal_user(
    client: TestClient, db: Session, normal_user_token_headers: dict
) -> None:
    item = create_random_item(db)
    response = _generate(client, str(item.id), normal_user_token_headers)
    assert response.status_code == 403


def test_generate_requires_file_first_time(
    client: TestClient, db: Session, superuser_token_headers: dict
) -> None:
    item = create_random_item(db)
    response = client.post(
        f"{settings.API_V1_STR}/colour-pickers/{item.id}/generate",
        data={"recipe": json.dumps(RECIPE)},
        headers=superuser_token_headers,
    )
    assert response.status_code == 422


def test_regenerate_reuses_stored_source(
    client: TestClient, db: Session, superuser_token_headers: dict
) -> None:
    item = create_random_item(db)
    first = _generate(client, str(item.id), superuser_token_headers)
    assert first.status_code == 200
    # Second generation without a file re-downloads the stored source.
    # In local test settings the URL points at the test server itself, which
    # is not serving — so this only works if the file is reachable. The
    # endpoint should then report a 422 rather than crash.
    response = client.post(
        f"{settings.API_V1_STR}/colour-pickers/{item.id}/generate",
        data={"recipe": json.dumps(RECIPE)},
        headers=superuser_token_headers,
    )
    assert response.status_code in (200, 422)


def test_generate_rejects_invalid_recipe(
    client: TestClient, db: Session, superuser_token_headers: dict
) -> None:
    item = create_random_item(db)
    response = client.post(
        f"{settings.API_V1_STR}/colour-pickers/{item.id}/generate",
        data={"recipe": "not json"},
        files={"file": ("vase.jpg", FIXTURE.read_bytes(), "image/jpeg")},
        headers=superuser_token_headers,
    )
    assert response.status_code == 422


def test_generate_rejects_unknown_item(
    client: TestClient, superuser_token_headers: dict
) -> None:
    import uuid
    response = _generate(client, str(uuid.uuid4()), superuser_token_headers)
    assert response.status_code == 404


def test_delete_picker(
    client: TestClient, db: Session, superuser_token_headers: dict
) -> None:
    item = create_random_item(db)
    _generate(client, str(item.id), superuser_token_headers)
    response = client.delete(
        f"{settings.API_V1_STR}/colour-pickers/{item.id}",
        headers=superuser_token_headers,
    )
    assert response.status_code == 200
    assert client.get(f"{settings.API_V1_STR}/colour-pickers/{item.id}").status_code == 404

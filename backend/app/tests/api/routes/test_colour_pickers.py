import app.api.routes.colour_pickers as routes
from PIL import Image
from sqlmodel import select

from app.core.config import settings
from app.models import ColourPickerGarbage, Filament, ItemImage
from app.services.colour_picker import png_bytes
from app.tests.utils.item import create_random_item


def setup_picker(client, db, headers, monkeypatch, tmp_path):
    monkeypatch.setattr(type(settings), "UPLOAD_DIR", property(lambda _: tmp_path))
    monkeypatch.setattr(settings, "ENVIRONMENT", "local")
    item = create_random_item(db)
    base = f"{settings.API_V1_STR}/items/{item.id}/colour-picker"
    response = client.post(
        f"{base}/source", headers=headers, data={"revision": "0"},
        files={"file": ("source.png", png_bytes(Image.new("RGBA", (32, 32), "red")), "image/png")},
    )
    assert response.status_code == 200, response.text
    state = response.json()
    filament = Filament(
        colour="Cream", colour_hex="#EEEECC", manufacturer="Example", available_for_stools=True,
    )
    db.add(filament)
    db.commit()
    recipe = state["draft"]["recipe"]
    recipe.update(
        foreground=[{"x": 0, "y": 0}, {"x": 1, "y": 0}, {"x": 1, "y": 1}, {"x": 0, "y": 1}],
        regions=[{
            "id": "body", "label": "Body", "zone": "all", "fill_zone": True,
            "default_filament_id": str(filament.id),
        }],
        logo_reviewed=True,
    )
    response = client.put(f"{base}/draft", headers=headers, json={"revision": state["revision"], "recipe": recipe})
    assert response.status_code == 200, response.text
    return item, base, response.json(), filament


def test_editor_publication_and_palette_lifecycle(client, db, superuser_token_headers, monkeypatch, tmp_path):
    headers = superuser_token_headers
    item, base, state, filament = setup_picker(client, db, headers, monkeypatch, tmp_path)
    assert client.post(f"{base}/publish", headers=headers, json={"revision": state["revision"]}).status_code == 422
    response = client.post(f"{base}/generate", headers=headers, json={"revision": state["revision"]})
    assert response.status_code == 200, response.text
    state = response.json()
    assert state["generated_is_current"]
    response = client.post(f"{base}/publish", headers=headers, json={"revision": state["revision"]})
    assert response.status_code == 200, response.text
    state = response.json()
    public_url = f"{settings.API_V1_STR}/items/{item.id}"
    public = client.get(public_url).json()["colour_picker"]
    assert public["regions"][0]["default_filament_id"] == str(filament.id)
    assert "recipe" not in public and "source" not in public
    recipe = state["draft"]["recipe"]
    recipe["shading"] = .3
    saved = client.put(f"{base}/draft", headers=headers, json={"revision": state["revision"], "recipe": recipe})
    assert saved.status_code == 200
    assert not saved.json()["generated_is_current"]
    assert client.get(public_url).json()["colour_picker"] == public
    def fail_write(*args):
        raise OSError("Simulated storage outage")

    with monkeypatch.context() as patch:
        patch.setattr(routes, "write_picker_asset", fail_write)
        assert client.post(f"{base}/generate", headers=headers, json={"revision": saved.json()["revision"]}).status_code == 503
    assert client.get(public_url).json()["colour_picker"] == public
    assert client.put(f"{base}/draft", headers=headers, json={"revision": state["revision"], "recipe": recipe}).status_code == 409
    filament.available_for_stools = False
    db.add(filament)
    db.commit()
    assert not any(c["id"] == str(filament.id) for c in client.get(public_url).json()["colour_picker"]["regions"][0]["palette"])
    response = client.post(f"{base}/unpublish", headers=headers, json={"revision": saved.json()["revision"]})
    assert response.status_code == 200
    assert client.get(public_url).json()["colour_picker"] is None
    assert client.delete(f"{base}/", headers=headers, params={"revision": response.json()["revision"]}).status_code == 200
    assert not list(tmp_path.rglob("*.png"))


def test_permission_and_stale_generation_cleanup(client, db, superuser_token_headers, normal_user_token_headers, monkeypatch, tmp_path):
    headers = superuser_token_headers
    item, base, state, _ = setup_picker(client, db, headers, monkeypatch, tmp_path)
    assert client.get(f"{base}/draft").status_code == 401
    assert client.get(f"{base}/draft", headers=normal_user_token_headers).status_code == 403
    asset_id = state["draft"]["source"]["asset"]["id"]
    assert client.get(f"{base}/assets/{asset_id}", headers=normal_user_token_headers).status_code == 403
    real_write = routes.write_picker_asset
    writes = 0

    def fail_second(asset, content):
        nonlocal writes
        writes += 1
        if writes == 2:
            raise OSError("Simulated storage failure")
        real_write(asset, content)

    monkeypatch.setattr(routes, "write_picker_asset", fail_second)
    response = client.post(f"{base}/generate", headers=headers, json={"revision": state["revision"]})
    assert response.status_code == 503
    assert db.exec(select(ColourPickerGarbage)).all()
    reloaded = client.get(f"{base}/draft", headers=headers).json()
    assert reloaded["revision"] == state["revision"]
    assert reloaded["draft"]["generated"] is None
    assert len(list(tmp_path.rglob("*.png"))) == 1
    assert client.delete(f"{settings.API_V1_STR}/items/{item.id}", headers=headers).status_code == 200
    assert not list(tmp_path.rglob("*.png"))


def test_gallery_snapshot_and_invalid_upload(client, db, superuser_token_headers, monkeypatch, tmp_path):
    monkeypatch.setattr(type(settings), "UPLOAD_DIR", property(lambda _: tmp_path))
    monkeypatch.setattr(settings, "ENVIRONMENT", "local")
    headers = superuser_token_headers
    item = create_random_item(db)
    other = create_random_item(db)
    base = f"{settings.API_V1_STR}/items/{item.id}/colour-picker"
    assert client.get(f"{base}/draft", headers=headers).json()["draft"] is None
    assert client.post(f"{base}/source", headers=headers, data={"revision":0},
                       files={"file":("bad.png", b"invalid", "image/png")}).status_code == 422
    image = ItemImage(path="/uploads/example.png", name="example", item_id=item.id)
    db.add(image)
    db.commit()
    source = tmp_path / "example.png"
    source.write_bytes(png_bytes(Image.new("RGB", (20, 20), "green")))
    body = {"image_id":str(image.id), "revision":0}
    wrong = f"{settings.API_V1_STR}/items/{other.id}/colour-picker"
    assert client.post(f"{wrong}/source/from-image", headers=headers, json=body).status_code == 404
    response = client.post(f"{base}/source/from-image", headers=headers, json=body)
    assert response.status_code == 200
    asset = response.json()["draft"]["source"]["asset"]["id"]
    source.unlink()
    assert client.get(f"{base}/assets/{asset}", headers=headers).status_code == 200
    assert client.get(f"{wrong}/assets/{asset}", headers=headers).status_code == 404

from fastapi.testclient import TestClient

from app import __version__
from app.main import app

client = TestClient(app)


def test_health() -> None:
    resp = client.get("/health")
    assert resp.status_code == 200
    assert resp.json() == {"status": "ok", "versao": __version__}


def test_meta_traz_ressalva() -> None:
    resp = client.get("/meta")
    assert resp.status_code == 200
    body = resp.json()
    assert body["versao"] == __version__
    assert "não constituem" in body["ressalva"]
    assert isinstance(body["banco_disponivel"], bool)

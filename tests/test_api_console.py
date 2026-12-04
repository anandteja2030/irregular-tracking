"""The API serves the built console when frontend/dist exists.

A deployment image builds the SPA into frontend/dist, so `/` and the
client-side route paths must return index.html while API paths keep their JSON
contract. These checks skip on a checkout where the console has not been built.
"""
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from src.api.main import app

DIST = Path(__file__).resolve().parents[1] / "frontend" / "dist"
BUILT = pytest.mark.skipif(
    not (DIST / "index.html").is_file(),
    reason="frontend/dist is not built in this checkout",
)


@pytest.fixture()
def client():
    """The app is served without its lifespan: no job sweep or upload cleanup."""
    return TestClient(app)


def test_root_keeps_the_json_contract_for_api_clients(client):
    response = client.get("/", headers={"accept": "application/json"})
    assert response.status_code == 200
    assert response.json()["name"] == "NEURAL COMMAND API"
    assert response.json()["health"] == "/health"


@BUILT
def test_root_serves_the_console_to_a_browser(client):
    response = client.get("/", headers={"accept": "text/html,application/xhtml+xml"})
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/html")
    assert response.headers.get("cache-control") == "no-store"
    assert "<div id=\"root\">" in response.text


@BUILT
def test_client_side_routes_return_the_console(client):
    for route in ("/evaluation", "/scene", "/anomalies", "/settings"):
        response = client.get(route, headers={"accept": "text/html"})
        assert response.status_code == 200, route
        assert response.headers["content-type"].startswith("text/html"), route


def test_unknown_paths_stay_json_404s(client):
    for path in ("/nope", "/api/v1/nope", "/media/nothing"):
        response = client.get(path, headers={"accept": "text/html"})
        assert response.status_code == 404, path
        assert response.headers["content-type"].startswith("application/json"), path
        assert response.json()["error"]["code"] == "http_404"


@BUILT
def test_hashed_assets_are_served(client):
    index = (DIST / "index.html").read_text(encoding="utf-8")
    marker = "/assets/"
    start = index.index(marker)
    asset = index[start:index.index('"', start)]
    response = client.get(asset)
    assert response.status_code == 200
    assert "javascript" in response.headers["content-type"]

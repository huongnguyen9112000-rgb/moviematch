from fastapi.testclient import TestClient

from app.main import app


def test_guest_can_browse_movie_pages_without_login():
    client = TestClient(app)
    assert client.get("/").status_code == 200
    assert client.get("/favorites").status_code == 200
    assert client.get("/watch-later").status_code == 200
    assert client.get("/watched").status_code == 200


def test_guest_lists_are_anonymous_and_account_api_stays_separate():
    client = TestClient(app)
    response = client.get("/api/lists")
    assert response.status_code == 200
    payload = response.json()
    assert payload == {"fav": [], "later": [], "watched": []}

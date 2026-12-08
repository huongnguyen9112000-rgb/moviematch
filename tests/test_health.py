# Can: pip install pytest httpx. Test thu hai can ket noi database da nap du lieu.
from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def test_docs_available():
    assert client.get("/docs").status_code == 200


def test_unknown_movie_returns_404():
    assert client.get("/api/movies/999999999/similar").status_code == 404

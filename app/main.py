from pathlib import Path

from fastapi import Depends, FastAPI, HTTPException, Query, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.database import get_db
from app.display import GENRES, backdrop_url, genre_names, poster_url, split_title
from app.queries import (
    GENRE_MOVIES,
    GET_MOVIE,
    GET_SIMILAR_MOVIES,
    POPULAR_MOVIES,
    RANDOM_MOVIE,
    SEARCH_MOVIES,
    TOP_RATED_MOVIES,
)

BASE_DIR = Path(__file__).resolve().parent

app = FastAPI(
    title="MovieMatch",
    description="Hệ thống gợi ý phim MovieLens theo item-item collaborative filtering.",
    version="1.0.0",
)
app.mount("/static", StaticFiles(directory=BASE_DIR / "static"), name="static")
templates = Jinja2Templates(directory=BASE_DIR / "templates")
templates.env.filters["split_title"] = split_title
templates.env.filters["genre_names"] = genre_names
templates.env.filters["poster"] = poster_url
templates.env.filters["backdrop"] = backdrop_url
templates.env.globals["GENRES"] = GENRES


@app.get("/", response_class=HTMLResponse, include_in_schema=False)
def home(
    request: Request,
    q: str = Query(default="", max_length=100),
    genre: str = Query(default="", max_length=30),
    db: Session = Depends(get_db),
):
    def fetch(query, **params):
        return db.execute(query, params).mappings().all()

    context = {"query": q.strip(), "genre": genre if genre in GENRES else ""}
    if context["query"]:
        context["heading"] = f"Kết quả cho “{context['query']}”"
        context["movies"] = fetch(
            SEARCH_MOVIES, pattern=f"%{context['query']}%", limit=40
        )
    elif context["genre"]:
        context["heading"] = f"Phim {GENRES[genre].lower()}"
        context["movies"] = fetch(GENRE_MOVIES, pattern=f"%{genre}%", limit=40)
    else:
        top_rated = fetch(TOP_RATED_MOVIES, limit=18)
        context["featured"] = top_rated[:6]
        context["rows"] = [
            ("popular", "Được đánh giá nhiều nhất", fetch(POPULAR_MOVIES, limit=18)),
            ("top", "Điểm cao nhất", top_rated),
        ] + [
            (g, GENRES[g], fetch(GENRE_MOVIES, pattern=f"%{g}%", limit=18))
            for g in ("Animation", "Comedy", "Action", "Romance")
        ]
    return templates.TemplateResponse(
        request=request, name="index.html", context=context
    )


@app.get("/random", include_in_schema=False)
def random_movie(db: Session = Depends(get_db)):
    movie_id = db.execute(RANDOM_MOVIE).scalar()
    url = f"/recommendations/{movie_id}" if movie_id is not None else "/"
    return RedirectResponse(url, status_code=303)


@app.get(
    "/recommendations/{movie_id}",
    response_class=HTMLResponse,
    include_in_schema=False,
)
def recommendation_page(request: Request, movie_id: int, db: Session = Depends(get_db)):
    movie = db.execute(GET_MOVIE, {"movie_id": movie_id}).mappings().first()
    if movie is None:
        raise HTTPException(status_code=404, detail="Không tìm thấy phim.")
    recommendations = db.execute(
        GET_SIMILAR_MOVIES, {"movie_id": movie_id, "limit": 20}
    ).mappings().all()
    return templates.TemplateResponse(
        request=request,
        name="recommendations.html",
        context={"movie": movie, "recommendations": recommendations},
    )


@app.get("/api/movies", tags=["Movies"])
def search_movies_api(
    q: str = Query(min_length=1, max_length=100),
    limit: int = Query(default=10, ge=1, le=50),
    db: Session = Depends(get_db),
):
    rows = db.execute(
        SEARCH_MOVIES, {"pattern": f"%{q.strip()}%", "limit": limit}
    ).mappings().all()
    return [dict(row) for row in rows]


@app.get("/api/movies/{movie_id}/similar", tags=["Recommendations"])
def similar_movies_api(
    movie_id: int,
    limit: int = Query(default=20, ge=1, le=20),
    db: Session = Depends(get_db),
):
    movie = db.execute(GET_MOVIE, {"movie_id": movie_id}).mappings().first()
    if movie is None:
        raise HTTPException(status_code=404, detail="Không tìm thấy phim.")
    rows = db.execute(
        GET_SIMILAR_MOVIES, {"movie_id": movie_id, "limit": limit}
    ).mappings().all()
    return {"movie": dict(movie), "recommendations": [dict(row) for row in rows]}


@app.get("/health", include_in_schema=False)
def health(db: Session = Depends(get_db)):
    db.execute(text("SELECT 1"))
    return {"status": "ok", "database": "connected"}

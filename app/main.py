from pathlib import Path
from urllib.parse import urlencode

from fastapi import Depends, FastAPI, HTTPException, Query, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.database import get_db
from app.display import (
    GENRES,
    backdrop_url,
    genre_names,
    movie_details,
    parse_ids,
    poster_url,
    split_title,
)
from app.queries import (
    GENRE_MOVIES,
    GET_MOVIE,
    GET_MOVIES_BY_IDS,
    GET_SIMILAR_MOVIES,
    POPULAR_MOVIES,
    RANDOM_MOVIE,
    RECOMMEND_FOR_PICKS,
    SEARCH_MOVIES,
    TOP_RATED_MOVIES,
    browse_queries,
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


PAGE_SIZE = 24
SORT_LABELS = {
    "popular": "Nhiều lượt đánh giá",
    "rating": "Điểm cao nhất",
    "newest": "Mới nhất",
    "oldest": "Cũ nhất",
    "title": "Tên A → Z",
}


def to_int(raw: str, low: int, high: int):
    raw = raw.strip()
    return int(raw) if raw.isdigit() and low <= int(raw) <= high else None


def to_rating(raw: str):
    try:
        value = float(raw)
    except ValueError:
        return None
    return value if 0 < value <= 5 else None


@app.get("/", response_class=HTMLResponse, include_in_schema=False)
def home(
    request: Request,
    q: str = Query(default="", max_length=100),
    genre: list[str] = Query(default=[]),
    sort: str = Query(default="", max_length=10),
    year_from: str = Query(default="", max_length=4),
    year_to: str = Query(default="", max_length=4),
    min_rating: str = Query(default="", max_length=4),
    page: int = Query(default=1, ge=1, le=500),
    browse: str = Query(default="", max_length=1),
    partial: str = Query(default="", max_length=1),
    db: Session = Depends(get_db),
):
    def fetch(query, **params):
        return db.execute(query, params).mappings().all()

    q = q.strip()
    genres = [g for g in dict.fromkeys(genre) if g in GENRES][:4]
    sort = sort if sort in SORT_LABELS else ""
    low, high = to_int(year_from, 1880, 2100), to_int(year_to, 1880, 2100)
    rating = to_rating(min_rating)
    filtering = bool(q or genres or sort or low or high or rating or browse)

    context = {
        "query": q, "genres": genres, "sort": sort, "sorts": SORT_LABELS,
        "year_from": low or "", "year_to": high or "", "min_rating": rating or "",
    }
    if filtering:
        page_query, count_query, params = browse_queries(q, genres, low, high, rating, sort)
        movies = db.execute(
            page_query, {**params, "limit": PAGE_SIZE, "offset": (page - 1) * PAGE_SIZE}
        ).mappings().all()
        if partial:
            return templates.TemplateResponse(
                request=request, name="_cards.html", context={"movies": movies}
            )
        total = db.execute(count_query, params).scalar() or 0
        args = [("q", q)] if q else []
        args += [("genre", g) for g in genres]
        args += [(k, v) for k, v in (
            ("sort", sort), ("year_from", low), ("year_to", high), ("min_rating", rating),
        ) if v]
        args.append(("browse", "1"))
        context.update(
            movies=movies,
            total=total,
            page=page,
            next_url=(
                "/?" + urlencode(args + [("page", page + 1)])
                if page * PAGE_SIZE < total else ""
            ),
            more_query=urlencode(args),
            heading=(
                f"Kết quả cho “{q}”" if q
                else "Phim " + ", ".join(GENRES[g].lower() for g in genres) if genres
                else "Tất cả phim"
            ),
        )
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


def movies_by_ids(db: Session, ids: list[int]):
    """Tra ve phim theo dung thu tu ids."""
    if not ids:
        return []
    rows = {
        row["movie_id"]: row
        for row in db.execute(GET_MOVIES_BY_IDS, {"ids": ids}).mappings().all()
    }
    return [rows[i] for i in ids if i in rows]


def movie_summary(row) -> dict:
    name, year = split_title(row["title"])
    return {
        "id": row["movie_id"], "name": name, "year": year,
        "poster": poster_url(row["movie_id"], "w92"),
    }


@app.get("/api/suggest", tags=["Movies"])
def suggest_api(
    q: str = Query(min_length=1, max_length=100),
    db: Session = Depends(get_db),
):
    rows = db.execute(
        SEARCH_MOVIES, {"pattern": f"%{q.strip()}%", "limit": 6}
    ).mappings().all()
    return [movie_summary(row) for row in rows]


@app.get("/api/movies/by-ids", tags=["Movies"])
def movies_by_ids_api(ids: str = Query(max_length=600), db: Session = Depends(get_db)):
    return [movie_summary(row) for row in movies_by_ids(db, parse_ids(ids))]


@app.get("/partial/cards", response_class=HTMLResponse, include_in_schema=False)
def cards_partial(request: Request, ids: str = Query(max_length=600), db: Session = Depends(get_db)):
    return templates.TemplateResponse(
        request=request,
        name="_cards.html",
        context={"movies": movies_by_ids(db, parse_ids(ids, 100))},
    )


@app.get("/favorites", response_class=HTMLResponse, include_in_schema=False)
def favorites_page(request: Request):
    return templates.TemplateResponse(request=request, name="favorites.html", context={})


@app.get("/for-you", response_class=HTMLResponse, include_in_schema=False)
def for_you_page(
    request: Request,
    ids: str = Query(default="", max_length=300),
    db: Session = Depends(get_db),
):
    picked = movies_by_ids(db, parse_ids(ids, 15))
    results = []
    if picked:
        rows = db.execute(
            RECOMMEND_FOR_PICKS, {"ids": [m["movie_id"] for m in picked], "limit": 30}
        ).mappings().all()
        for row in rows:
            sources = [split_title(t)[0] for t in (row["sources"] or "").split("|")][:3]
            note = "Vì bạn thích " + ", ".join(sources)
            results.append((row, note))
    return templates.TemplateResponse(
        request=request,
        name="for_you.html",
        context={
            "picked": [movie_summary(m) for m in picked],
            "results": results,
            "asked": bool(ids.strip()),
        },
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
        context={
            "movie": movie,
            "recommendations": recommendations,
            "details": movie_details(movie_id),
            "summary": movie_summary(movie),
        },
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

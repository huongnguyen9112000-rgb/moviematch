import base64
import hmac
import json
import os
import secrets
from pathlib import Path
from urllib.parse import urlencode

from fastapi import Depends, FastAPI, HTTPException, Query, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from sqlalchemy import text
from sqlalchemy.orm import Session

from app import auth
from app.database import engine, get_db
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
    ACCOUNT_DDL,
    ADD_FAVORITE,
    CREATE_OAUTH_USER,
    CREATE_USER,
    FIND_OAUTH_USER,
    FIND_USER,
    LIST_FAVORITES,
    REMOVE_FAVORITE,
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


@app.on_event("startup")
def create_account_tables():
    try:
        with engine.begin() as conn:
            for statement in ACCOUNT_DDL:
                conn.execute(text(statement))
    except Exception as error:  # web van chay duoc, chi thieu tinh nang tai khoan
        print(f"Khong tao duoc bang tai khoan: {error}")


@app.middleware("http")
async def session_and_csrf(request: Request, call_next):
    request.state.user = auth.read_session(request.cookies.get(auth.COOKIE))
    if request.method in ("POST", "PUT", "DELETE"):
        origin = request.headers.get("origin")
        if origin and origin.split("://", 1)[-1] != request.headers.get("host", ""):
            return JSONResponse({"detail": "Yêu cầu không hợp lệ."}, status_code=403)
    return await call_next(request)


def start_session(response, request: Request, user_id: int, username: str):
    response.set_cookie(
        auth.COOKIE,
        auth.make_session(user_id, username),
        max_age=auth.SESSION_SECONDS,
        httponly=True,
        samesite="lax",
        secure=request.headers.get("x-forwarded-proto", request.url.scheme) == "https",
    )
    return response


def auth_page(request: Request, name: str, **context):
    context.setdefault("error", "")
    context.setdefault("username", "")
    context.setdefault("next", auth.safe_next(request.query_params.get("next", "")))
    context["providers"] = auth.enabled_providers()
    return templates.TemplateResponse(request=request, name=name, context=context)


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


@app.get("/register", response_class=HTMLResponse, include_in_schema=False)
def register_form(request: Request):
    if request.state.user:
        return RedirectResponse("/", status_code=303)
    return auth_page(request, "register.html")


@app.post("/register", response_class=HTMLResponse, include_in_schema=False)
async def register_submit(request: Request, db: Session = Depends(get_db)):
    form = auth.parse_form(await request.body())
    username = form.get("username", "").strip()
    password, confirm = form.get("password", ""), form.get("confirm", "")
    target = auth.safe_next(form.get("next", ""))
    error = auth.validate_registration(username, password, confirm)
    if not error:
        def create():
            user_id = db.execute(
                CREATE_USER,
                {"username": username, "password_hash": auth.hash_password(password)},
            ).scalar()
            db.commit()
            return user_id
        user_id = await run_in_threadpool(create)
        if user_id is None:
            error = "Tên đăng nhập này đã có người dùng."
        else:
            return start_session(RedirectResponse(target, status_code=303), request, user_id, username)
    return auth_page(request, "register.html", error=error, username=username, next=target)


@app.get("/login", response_class=HTMLResponse, include_in_schema=False)
def login_form(request: Request):
    if request.state.user:
        return RedirectResponse("/", status_code=303)
    return auth_page(request, "login.html")


@app.post("/login", response_class=HTMLResponse, include_in_schema=False)
async def login_submit(request: Request, db: Session = Depends(get_db)):
    form = auth.parse_form(await request.body())
    username, password = form.get("username", "").strip(), form.get("password", "")
    target = auth.safe_next(form.get("next", ""))
    client = request.headers.get("x-forwarded-for", request.client.host if request.client else "?")
    key = f"{client.split(',')[0].strip()}|{username.lower()}"
    if auth.too_many_attempts(key):
        error = "Sai quá nhiều lần. Hãy thử lại sau vài phút."
    else:
        def check():
            row = db.execute(FIND_USER, {"username": username}).mappings().first()
            if row and auth.verify_password(password, row["password_hash"]):
                return row
            if not row:  # tranh lo viec ten co ton tai hay khong qua thoi gian phan hoi
                auth.verify_password(password, "scrypt$AAAAAAAAAAAAAAAAAAAAAA==$AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA=")
            return None
        row = await run_in_threadpool(check)
        if row:
            auth.clear_failures(key)
            return start_session(RedirectResponse(target, status_code=303), request, row["id"], row["username"])
        auth.record_failure(key)
        error = "Tên đăng nhập hoặc mật khẩu không đúng."
    return auth_page(request, "login.html", error=error, username=username, next=target)


OAUTH_COOKIE = "mm_oauth"


def public_base(request: Request) -> str:
    configured = os.getenv("PUBLIC_URL", "").rstrip("/")
    if configured:
        return configured
    proto = request.headers.get("x-forwarded-proto", request.url.scheme)
    return f"{proto}://{request.headers.get('host', request.url.netloc)}"


@app.get("/auth/{provider}", include_in_schema=False)
def oauth_start(provider: str, request: Request, next: str = ""):
    if provider not in dict(auth.enabled_providers()):
        raise HTTPException(status_code=404, detail="Chưa bật đăng nhập bằng dịch vụ này.")
    state = secrets.token_urlsafe(24)
    redirect_uri = f"{public_base(request)}/auth/{provider}/callback"
    response = RedirectResponse(auth.authorize_url(provider, redirect_uri, state), status_code=303)
    payload = base64.urlsafe_b64encode(
        json.dumps({"s": state, "n": auth.safe_next(next)}).encode()
    ).decode()
    response.set_cookie(
        OAUTH_COOKIE, payload, max_age=600, httponly=True, samesite="lax",
        secure=request.headers.get("x-forwarded-proto", request.url.scheme) == "https",
    )
    return response


@app.get("/auth/{provider}/callback", include_in_schema=False)
async def oauth_callback(
    provider: str,
    request: Request,
    code: str = "",
    state: str = "",
    error: str = "",
    db: Session = Depends(get_db),
):
    if provider not in dict(auth.enabled_providers()):
        raise HTTPException(status_code=404, detail="Chưa bật đăng nhập bằng dịch vụ này.")
    try:
        saved = json.loads(base64.urlsafe_b64decode(request.cookies.get(OAUTH_COOKIE, "")))
    except ValueError:
        saved = {}
    target = auth.safe_next(str(saved.get("n", "/")))

    def fail(message: str):
        response = auth_page(request, "login.html", error=message, next=target)
        response.delete_cookie(OAUTH_COOKIE)
        return response

    if error or not code:
        return fail("Bạn đã hủy đăng nhập, hoặc dịch vụ từ chối yêu cầu.")
    if not state or not hmac.compare_digest(state, str(saved.get("s", ""))):
        return fail("Phiên đăng nhập đã hết hạn. Hãy thử lại.")

    def finish():
        provider_id, name = auth.fetch_profile(
            provider, code, f"{public_base(request)}/auth/{provider}/callback"
        )
        params = {"provider": provider, "provider_id": provider_id}
        row = db.execute(FIND_OAUTH_USER, params).mappings().first()
        if row:
            return row["id"], row["display_name"] or row["username"]
        base = auth.username_base(name, provider)
        for attempt in range(5):
            username = base if attempt == 0 else f"{base[:20]}{secrets.randbelow(10**4):04d}"
            new_id = db.execute(
                CREATE_OAUTH_USER,
                {**params, "username": username, "display_name": name or username},
            ).scalar()
            db.commit()
            if new_id is not None:
                return new_id, name or username
            row = db.execute(FIND_OAUTH_USER, params).mappings().first()
            if row:  # hai yeu cau cung luc: tai khoan da duoc tao
                return row["id"], row["display_name"] or row["username"]
        raise auth.OAuthError("Khong tao duoc tai khoan")

    try:
        user_id, display = await run_in_threadpool(finish)
    except auth.OAuthError:
        return fail("Không đăng nhập được bằng " + dict(auth.enabled_providers())[provider] + ". Hãy thử lại.")
    response = start_session(RedirectResponse(target, status_code=303), request, user_id, display)
    response.delete_cookie(OAUTH_COOKIE)
    return response


@app.post("/logout", include_in_schema=False)
def logout():
    response = RedirectResponse("/", status_code=303)
    response.delete_cookie(auth.COOKIE)
    return response


def require_user(request: Request) -> dict:
    if not request.state.user:
        raise HTTPException(status_code=401, detail="Cần đăng nhập.")
    return request.state.user


@app.get("/api/favorites", tags=["Favorites"])
def list_favorites_api(request: Request, db: Session = Depends(get_db)):
    user = require_user(request)
    rows = db.execute(LIST_FAVORITES, {"user_id": user["id"]}).scalars().all()
    return {"ids": list(rows)}


@app.put("/api/favorites/{movie_id}", tags=["Favorites"])
def add_favorite_api(movie_id: int, request: Request, db: Session = Depends(get_db)):
    user = require_user(request)
    db.execute(ADD_FAVORITE, {"user_id": user["id"], "movie_id": movie_id})
    db.commit()
    return {"ok": True}


@app.delete("/api/favorites/{movie_id}", tags=["Favorites"])
def remove_favorite_api(movie_id: int, request: Request, db: Session = Depends(get_db)):
    user = require_user(request)
    db.execute(REMOVE_FAVORITE, {"user_id": user["id"], "movie_id": movie_id})
    db.commit()
    return {"ok": True}


@app.post("/api/favorites/merge", tags=["Favorites"])
async def merge_favorites_api(request: Request, db: Session = Depends(get_db)):
    user = require_user(request)
    try:
        ids = (await request.json()).get("ids", [])
    except ValueError:
        ids = []
    for movie_id in [i for i in ids if isinstance(i, int)][:200]:
        db.execute(ADD_FAVORITE, {"user_id": user["id"], "movie_id": movie_id})
    db.commit()
    return {"ok": True}


@app.get("/health", include_in_schema=False)
def health(db: Session = Depends(get_db)):
    db.execute(text("SELECT 1"))
    return {"status": "ok", "database": "connected"}

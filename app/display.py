"""Hàm trình bày dữ liệu MovieLens trên giao diện."""
import json
import re
from pathlib import Path

GENRES = {
    "Action": "Hành động", "Adventure": "Phiêu lưu", "Animation": "Hoạt hình",
    "Children": "Thiếu nhi", "Comedy": "Hài", "Crime": "Hình sự",
    "Documentary": "Tài liệu", "Drama": "Chính kịch", "Fantasy": "Kỳ ảo",
    "Film-Noir": "Phim đen", "Horror": "Kinh dị", "IMAX": "IMAX",
    "Musical": "Ca nhạc", "Mystery": "Bí ẩn", "Romance": "Lãng mạn",
    "Sci-Fi": "Viễn tưởng", "Thriller": "Giật gân", "War": "Chiến tranh",
    "Western": "Miền Tây",
}


def split_title(raw: str) -> tuple[str, str]:
    """'Matrix, The (1999)' -> ('The Matrix', '1999')."""
    name, year = raw.strip(), ""
    match = re.match(r"^(.*)\s\((\d{4})\)$", name)
    if match:
        name, year = match.group(1), match.group(2)
    name = re.sub(r"^(.*), (The|A|An)\b", r"\2 \1", name)
    return name, year


def genre_names(raw: str) -> list[str]:
    return [GENRES[g] for g in raw.split("|") if g in GENRES]


_POSTERS_FILE = Path(__file__).resolve().parent / "static" / "posters.json"
try:
    _POSTERS = json.loads(_POSTERS_FILE.read_text(encoding="utf-8"))
except (OSError, ValueError):
    _POSTERS = {}
_IMAGE_BASE = "https://image.tmdb.org/t/p/"


def poster_url(movie_id: int, size: str = "w342") -> str:
    """Link poster TMDB, hoac '' neu phim khong co anh."""
    path = _POSTERS.get(str(movie_id), {}).get("poster")
    return f"{_IMAGE_BASE}{size}{path}" if path else ""


def backdrop_url(movie_id: int, size: str = "w1280") -> str:
    """Link anh nen TMDB (neu khong co thi dung poster), hoac ''."""
    info = _POSTERS.get(str(movie_id), {})
    path = info.get("backdrop")
    if path:
        return f"{_IMAGE_BASE}{size}{path}"
    return poster_url(movie_id, "w780")


_DETAILS_FILE = Path(__file__).resolve().parent / "details.json"
try:
    _DETAILS = json.loads(_DETAILS_FILE.read_text(encoding="utf-8"))
except (OSError, ValueError):
    _DETAILS = {}


def movie_details(movie_id: int) -> dict:
    """Tom tat, dien vien, trailer (tu scripts/fetch_details.py); {} neu chua co."""
    return _DETAILS.get(str(movie_id), {})


def parse_ids(raw: str, limit: int = 60) -> list[int]:
    """'1,2,x,3' -> [1, 2, 3] (bo trung, gioi han so luong)."""
    ids: list[int] = []
    for part in raw.split(","):
        part = part.strip()
        if part.isdigit() and int(part) < 10**9 and int(part) not in ids:
            ids.append(int(part))
    return ids[:limit]


_PROFILE_BASE = "https://image.tmdb.org/t/p/w185"


def cast_list(details: dict) -> list[dict]:
    """Dien vien dang [{name, character, photo}] (doc duoc ca dinh dang cu chi co ten)."""
    people = []
    for item in details.get("c", []):
        if isinstance(item, str):
            people.append({"name": item, "character": "", "photo": ""})
        elif isinstance(item, dict) and item.get("n"):
            people.append({
                "name": item["n"],
                "character": item.get("ch", ""),
                "photo": f"{_PROFILE_BASE}{item['p']}" if item.get("p") else "",
            })
    return people

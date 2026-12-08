"""Hàm trình bày dữ liệu MovieLens trên giao diện."""
import re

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

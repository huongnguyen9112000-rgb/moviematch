"""Lay tom tat, dien vien, dao dien, trailer tu TMDB cho cac phim MovieLens.

Chay tu thu muc goc cua du an:  python scripts/fetch_details.py
Ket qua: app/details.json  (movieId -> {"o": tom tat, "tl": cau khau hieu, "vt": ten tieng Viet,
                                        "c": [{"n": ten, "ch": vai, "p": anh}], "d": dao dien,
                                        "t": ma YouTube trailer, "r": so phut, "v": 2})
Chay lai se lam tiep cac phim chua co, va cap nhat cac phim lay bang ban cu (chua co anh dien vien).
"""
import csv
import getpass
import json
import time
import urllib.error
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

LINKS = Path("data/ml-latest-small/links.csv")
OUTPUT = Path("app/details.json")
API = "https://api.themoviedb.org/3/movie/{}?"


class BadKey(Exception):
    pass


def call(tmdb_id, key, **extra):
    """JSON cua TMDB; {} neu khong co phim; None neu loi mang."""
    params = {"api_key": key, **extra}
    url = API.format(tmdb_id) + urllib.parse.urlencode(params)
    for attempt in range(4):
        try:
            with urllib.request.urlopen(url, timeout=20) as response:
                return json.load(response)
        except urllib.error.HTTPError as error:
            if error.code == 401:
                raise BadKey()
            if error.code == 404:
                return {}
        except (OSError, ValueError):
            pass
        time.sleep(2 ** attempt)
    return None


def fetch(tmdb_id, key):
    data = call(
        tmdb_id, key, language="vi-VN",
        append_to_response="credits,videos", include_video_language="vi,en,null",
    )
    if data is None:
        return None
    if not data:
        return {}
    overview = (data.get("overview") or "").strip()
    if not overview:  # chua co ban tieng Viet -> lay tieng Anh
        english = call(tmdb_id, key, language="en-US")
        overview = ((english or {}).get("overview") or "").strip()
    credits = data.get("credits") or {}
    director = next(
        (p["name"] for p in credits.get("crew", []) if p.get("job") == "Director"), ""
    )
    videos = [
        v for v in (data.get("videos") or {}).get("results", [])
        if v.get("site") == "YouTube"
    ]
    videos.sort(key=lambda v: (v.get("type") != "Trailer", not v.get("official")))
    vi_title = (data.get("title") or "").strip()
    return {
        "v": 2,
        "o": overview,
        "tl": (data.get("tagline") or "").strip(),
        "vt": vi_title if vi_title != (data.get("original_title") or "").strip() else "",
        "c": [
            {"n": p["name"], "ch": (p.get("character") or "")[:60], "p": p.get("profile_path") or ""}
            for p in credits.get("cast", [])[:12] if p.get("name")
        ],
        "d": director,
        "t": videos[0]["key"] if videos else "",
        "r": data.get("runtime") or 0,
    }


def save(result):
    OUTPUT.write_text(json.dumps(result, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")


def main():
    if not LINKS.exists():
        raise SystemExit(f"Khong thay {LINKS}. Hay chay tu thu muc moviematch.")
    key = getpass.getpass("Dan API Key (chuot phai de dan, chu se khong hien) roi Enter: ").strip()

    result = json.loads(OUTPUT.read_text(encoding="utf-8")) if OUTPUT.exists() else {}
    with LINKS.open(encoding="utf-8") as file:
        todo = [
            (row["movieId"], row["tmdbId"])
            for row in csv.DictReader(file)
            if row["tmdbId"]
            and (row["movieId"] not in result
                 or (result[row["movieId"]] and result[row["movieId"]].get("v") != 2))
        ]

    failed = 0
    try:
        if todo and fetch(todo[0][1], key) is None:
            raise SystemExit("Khong ket noi duoc TMDB. Kiem tra mang roi chay lai.")
        with ThreadPoolExecutor(max_workers=8) as pool:
            for start in range(0, len(todo), 100):
                batch = todo[start:start + 100]
                items = pool.map(lambda item: fetch(item[1], key), batch)
                for (movie_id, _), item in zip(batch, items):
                    if item is None:
                        failed += 1
                    else:
                        result[movie_id] = item
                save(result)
                print(f"Da xu ly {start + len(batch)}/{len(todo)} phim")
                if failed > 100:
                    raise SystemExit("Loi mang qua nhieu. Chay lai de lam tiep.")
    except BadKey:
        raise SystemExit("API Key sai. Dung 'API Key', khong phai 'Read Access Token'.")

    save(result)
    print(f"Xong: {len(result)} phim. Loi: {failed} (chay lai de thu tiep).")


if __name__ == "__main__":
    main()

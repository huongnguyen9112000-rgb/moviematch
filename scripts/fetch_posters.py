"""Lay duong dan poster va anh nen tu TMDB cho cac phim MovieLens.

Chay tu thu muc goc cua du an:  python scripts/fetch_posters.py
Ket qua: app/static/posters.json  (movieId -> {"poster": ..., "backdrop": ...})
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
OUTPUT = Path("app/static/posters.json")
API = "https://api.themoviedb.org/3/movie/{}?"


class BadKey(Exception):
    pass


def fetch(tmdb_id, key):
    """Tra ve dict anh; {} neu TMDB khong co phim; None neu loi mang."""
    url = API.format(tmdb_id) + urllib.parse.urlencode({"api_key": key})
    for attempt in range(4):
        try:
            with urllib.request.urlopen(url, timeout=20) as response:
                data = json.load(response)
            return {
                "poster": data.get("poster_path"),
                "backdrop": data.get("backdrop_path"),
            }
        except urllib.error.HTTPError as error:
            if error.code == 401:
                raise BadKey()
            if error.code == 404:
                return {}
        except (OSError, ValueError):
            pass
        time.sleep(2 ** attempt)
    return None


def save(result):
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT.write_text(json.dumps(result, separators=(",", ":")), encoding="utf-8")


def main():
    if not LINKS.exists():
        raise SystemExit(f"Khong thay {LINKS}. Hay chay tu thu muc moviematch.")
    key = getpass.getpass("Dan API Key (chuot phai de dan, chu se khong hien) roi Enter: ").strip()

    result = json.loads(OUTPUT.read_text(encoding="utf-8")) if OUTPUT.exists() else {}
    with LINKS.open(encoding="utf-8") as file:
        todo = [
            (row["movieId"], row["tmdbId"])
            for row in csv.DictReader(file)
            if row["tmdbId"] and row["movieId"] not in result
        ]

    try:
        # Kiem tra key va mang bang 1 phim truoc khi chay hang loat
        if todo and fetch(todo[0][1], key) is None:
            raise SystemExit("Khong ket noi duoc TMDB. Kiem tra mang roi chay lai.")

        failed = 0
        with ThreadPoolExecutor(max_workers=8) as pool:
            for start in range(0, len(todo), 200):
                batch = todo[start:start + 200]
                images = pool.map(lambda item: fetch(item[1], key), batch)
                for (movie_id, _), image in zip(batch, images):
                    if image is None:
                        failed += 1
                    else:
                        result[movie_id] = image
                save(result)
                print(f"Da xu ly {start + len(batch)}/{len(todo)} phim")
                if failed > 100:
                    raise SystemExit("Loi mang qua nhieu. Chay lai de lam tiep.")
    except BadKey:
        raise SystemExit("API Key sai. Dung 'API Key', khong phai 'Read Access Token'.")

    save(result)
    posters = sum(1 for image in result.values() if image.get("poster"))
    print(f"Xong: {posters} phim co poster. Loi: {failed} (chay lai de thu tiep).")


if __name__ == "__main__":
    main()

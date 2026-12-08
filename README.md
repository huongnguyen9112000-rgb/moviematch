# MovieMatch

Hệ thống gợi ý phim dùng MovieLens Latest Small, item-item adjusted cosine,
FastAPI và PostgreSQL.

## Chạy local (Windows PowerShell, Python 3.12)

    py -3.12 -m venv .venv
    .venv\Scripts\Activate.ps1
    pip install -r requirements-train.txt

Tải https://files.grouplens.org/datasets/movielens/ml-latest-small.zip và giải nén
để có `data\ml-latest-small\movies.csv` và `data\ml-latest-small\ratings.csv`.

    python scripts/build_recommendations.py
    createdb -U postgres moviematch
    $env:DATABASE_URL="postgresql+psycopg://postgres:MATKHAU@localhost:5432/moviematch"
    python scripts/load_to_postgres.py
    uvicorn app.main:app --reload

Chưa cài PostgreSQL trên máy: bỏ qua `createdb`, tạo database trên Render trước rồi
dùng External Database URL cho `DATABASE_URL`.

## Deploy lên Render

1. Đẩy mã lên GitHub:

       git init
       git add .
       git commit -m "Initial MovieMatch project"
       git branch -M main
       git remote add origin https://github.com/USERNAME/moviematch.git
       git push -u origin main

2. Render Dashboard > New > Blueprint > chọn repo, kiểm tra cả hai đều là plan Free.
3. Mở `moviematch-db` > Connections > sao chép External Database URL (không commit).
4. Trên máy cá nhân:

       $env:DATABASE_URL="EXTERNAL_DATABASE_URL"
       python scripts/load_to_postgres.py

5. Kiểm tra `/health`, `/`, `/docs`.

Trước khi nạp dữ liệu, `/health` vẫn báo ok nhưng tìm phim sẽ lỗi.

## Endpoint

- `/` giao diện tìm phim
- `/docs` Swagger UI
- `/api/movies?q=Toy` tìm phim
- `/api/movies/1/similar` phim tương tự
- `/health` health check

## Kiểm thử

    pip install pytest httpx
    python -m pytest

Dùng `python -m pytest` (không dùng `pytest`) để import được thư mục `app`.

## Lưu ý

- Tiêu đề MovieLens đặt mạo từ ở cuối ("Matrix, The (1999)"), nên tìm "Matrix".
- Render Free: web ngủ sau 15 phút không dùng, Postgres Free hết hạn sau 30 ngày.

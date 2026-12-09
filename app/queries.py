from sqlalchemy import bindparam, text

SEARCH_MOVIES = text("""
    SELECT movie_id, title, genres, average_rating, rating_count
    FROM movies
    WHERE LOWER(title) LIKE LOWER(:pattern)
    ORDER BY rating_count DESC, average_rating DESC
    LIMIT :limit
""")

GET_MOVIE = text("""
    SELECT movie_id, title, genres, average_rating, rating_count
    FROM movies
    WHERE movie_id = :movie_id
""")

GET_SIMILAR_MOVIES = text("""
    SELECT m.movie_id, m.title, m.genres, m.average_rating, m.rating_count,
           s.similarity, s.common_raters, s.rank
    FROM movie_similarities AS s
    JOIN movies AS m ON m.movie_id = s.similar_movie_id
    WHERE s.movie_id = :movie_id
    ORDER BY s.rank
    LIMIT :limit
""")

POPULAR_MOVIES = text("""
    SELECT movie_id, title, genres, average_rating, rating_count
    FROM movies
    ORDER BY rating_count DESC, movie_id
    LIMIT :limit
""")

TOP_RATED_MOVIES = text("""
    SELECT movie_id, title, genres, average_rating, rating_count
    FROM movies
    WHERE rating_count >= 50
    ORDER BY average_rating DESC, rating_count DESC
    LIMIT :limit
""")

GENRE_MOVIES = text("""
    SELECT movie_id, title, genres, average_rating, rating_count
    FROM movies
    WHERE genres LIKE :pattern
    ORDER BY rating_count DESC, movie_id
    LIMIT :limit
""")

RANDOM_MOVIE = text("""
    SELECT movie_id FROM movies
    WHERE rating_count >= 20
    ORDER BY RANDOM()
    LIMIT 1
""")


YEAR_SQL = "CAST(substring(title from '[(]([0-9]{4})[)] *$') AS INTEGER)"

SORTS = {
    "popular": "rating_count DESC, movie_id",
    "rating": "average_rating DESC, rating_count DESC, movie_id",
    "newest": f"{YEAR_SQL} DESC NULLS LAST, rating_count DESC, movie_id",
    "oldest": f"{YEAR_SQL} ASC NULLS LAST, rating_count DESC, movie_id",
    "title": "LOWER(title), movie_id",
}


def browse_queries(q, genres, year_from, year_to, min_rating, sort):
    """Tao cau lenh loc phim (chi ghep chuoi co dinh, moi gia tri di qua tham so)."""
    where, params = ["1=1"], {}
    if q:
        where.append("LOWER(title) LIKE LOWER(:pattern)")
        params["pattern"] = f"%{q}%"
    for i, genre in enumerate(genres):
        where.append(f"genres LIKE :genre{i}")
        params[f"genre{i}"] = f"%{genre}%"
    if year_from is not None:
        where.append(f"{YEAR_SQL} >= :year_from")
        params["year_from"] = year_from
    if year_to is not None:
        where.append(f"{YEAR_SQL} <= :year_to")
        params["year_to"] = year_to
    if min_rating is not None:
        where.append("average_rating >= :min_rating")
        params["min_rating"] = min_rating
    if sort == "rating":
        where.append("rating_count >= 20")
    condition = " AND ".join(where)
    order = SORTS.get(sort, SORTS["popular"])
    page_query = text(f"""
        SELECT movie_id, title, genres, average_rating, rating_count
        FROM movies
        WHERE {condition}
        ORDER BY {order}
        LIMIT :limit OFFSET :offset
    """)
    count_query = text(f"SELECT COUNT(*) FROM movies WHERE {condition}")
    return page_query, count_query, params


GET_MOVIES_BY_IDS = text("""
    SELECT movie_id, title, genres, average_rating, rating_count
    FROM movies
    WHERE movie_id IN :ids
""").bindparams(bindparam("ids", expanding=True))

# Goi y theo nhieu phim: cong diem tuong dong cua cac phim da chon
RECOMMEND_FOR_PICKS = text("""
    SELECT m.movie_id, m.title, m.genres, m.average_rating, m.rating_count,
           SUM(s.similarity) AS score,
           COUNT(*) AS matches,
           STRING_AGG(src.title, '|' ORDER BY s.similarity DESC) AS sources
    FROM movie_similarities AS s
    JOIN movies AS m ON m.movie_id = s.similar_movie_id
    JOIN movies AS src ON src.movie_id = s.movie_id
    WHERE s.movie_id IN :ids AND s.similar_movie_id NOT IN :ids
    GROUP BY m.movie_id, m.title, m.genres, m.average_rating, m.rating_count
    ORDER BY score DESC, matches DESC, m.rating_count DESC
    LIMIT :limit
""").bindparams(bindparam("ids", expanding=True))


# ---- Tai khoan va yeu thich ----
ACCOUNT_DDL = [
    """CREATE TABLE IF NOT EXISTS users (
        id SERIAL PRIMARY KEY,
        username TEXT NOT NULL,
        password_hash TEXT,
        display_name TEXT,
        provider TEXT,
        provider_id TEXT,
        created_at TIMESTAMPTZ NOT NULL DEFAULT now()
    )""",
    "ALTER TABLE users ADD COLUMN IF NOT EXISTS display_name TEXT",
    "ALTER TABLE users ADD COLUMN IF NOT EXISTS provider TEXT",
    "ALTER TABLE users ADD COLUMN IF NOT EXISTS provider_id TEXT",
    "ALTER TABLE users ALTER COLUMN password_hash DROP NOT NULL",
    "CREATE UNIQUE INDEX IF NOT EXISTS idx_users_username ON users (LOWER(username))",
    """CREATE UNIQUE INDEX IF NOT EXISTS idx_users_oauth
        ON users (provider, provider_id) WHERE provider IS NOT NULL""",
    """CREATE TABLE IF NOT EXISTS user_favorites (
        user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
        movie_id INTEGER NOT NULL,
        added_at TIMESTAMPTZ NOT NULL DEFAULT now(),
        PRIMARY KEY (user_id, movie_id)
    )""",
]

CREATE_USER = text("""
    INSERT INTO users (username, password_hash) VALUES (:username, :password_hash)
    ON CONFLICT DO NOTHING
    RETURNING id
""")
FIND_USER = text("""
    SELECT id, username, password_hash FROM users WHERE LOWER(username) = LOWER(:username)
""")
LIST_FAVORITES = text("""
    SELECT movie_id FROM user_favorites WHERE user_id = :user_id ORDER BY added_at DESC
""")
ADD_FAVORITE = text("""
    INSERT INTO user_favorites (user_id, movie_id)
    SELECT :user_id, movie_id FROM movies WHERE movie_id = :movie_id
    ON CONFLICT DO NOTHING
""")
REMOVE_FAVORITE = text("""
    DELETE FROM user_favorites WHERE user_id = :user_id AND movie_id = :movie_id
""")

FIND_OAUTH_USER = text("""
    SELECT id, username, display_name FROM users
    WHERE provider = :provider AND provider_id = :provider_id
""")
CREATE_OAUTH_USER = text("""
    INSERT INTO users (username, display_name, provider, provider_id)
    VALUES (:username, :display_name, :provider, :provider_id)
    ON CONFLICT DO NOTHING
    RETURNING id
""")

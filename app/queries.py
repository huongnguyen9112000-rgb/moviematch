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
      AND s.similar_movie_id NOT IN :seen
    GROUP BY m.movie_id, m.title, m.genres, m.average_rating, m.rating_count
    ORDER BY score DESC, matches DESC, m.rating_count DESC
    LIMIT :limit
""").bindparams(bindparam("ids", expanding=True), bindparam("seen", expanding=True))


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
    SELECT id, username, display_name, password_hash FROM users WHERE LOWER(username) = LOWER(:username)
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


# ---- Danh sach "Da xem", "Xem sau", chia se, phan hoi goi y ----
ACCOUNT_DDL += [
    """CREATE TABLE IF NOT EXISTS user_lists (
        user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
        list TEXT NOT NULL CHECK (list IN ('watched', 'later')),
        movie_id INTEGER NOT NULL,
        added_at TIMESTAMPTZ NOT NULL DEFAULT now(),
        PRIMARY KEY (user_id, list, movie_id)
    )""",
    """CREATE TABLE IF NOT EXISTS list_shares (
        user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
        list TEXT NOT NULL CHECK (list IN ('fav', 'watched', 'later')),
        token TEXT NOT NULL UNIQUE,
        created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
        PRIMARY KEY (user_id, list)
    )""",
    """CREATE TABLE IF NOT EXISTS recommendation_feedback (
        voter TEXT NOT NULL,
        source TEXT NOT NULL CHECK (source IN ('similar', 'picks')),
        context_id INTEGER NOT NULL DEFAULT 0,
        movie_id INTEGER NOT NULL,
        vote SMALLINT NOT NULL CHECK (vote IN (-1, 1)),
        updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
        PRIMARY KEY (voter, source, context_id, movie_id)
    )""",
    "CREATE INDEX IF NOT EXISTS idx_feedback_source ON recommendation_feedback (source, context_id)",
]

LIST_NAMES = {"fav": "Yêu thích", "watched": "Đã xem", "later": "Xem sau"}

# "fav" nam o bang user_favorites cu (giu nguyen du lieu), hai danh sach moi o user_lists
_LIST_SQL = {
    "fav": {
        "ids": "SELECT movie_id FROM user_favorites WHERE user_id = :user_id ORDER BY added_at DESC",
        "add": """INSERT INTO user_favorites (user_id, movie_id)
                  SELECT :user_id, movie_id FROM movies
                  WHERE movie_id = :movie_id AND EXISTS (SELECT 1 FROM users WHERE id = :user_id)
                  ON CONFLICT DO NOTHING""",
        "remove": "DELETE FROM user_favorites WHERE user_id = :user_id AND movie_id = :movie_id",
    },
}
for _name in ("watched", "later"):
    _LIST_SQL[_name] = {
        "ids": f"""SELECT movie_id FROM user_lists WHERE user_id = :user_id AND list = '{_name}'
                   ORDER BY added_at DESC""",
        "add": f"""INSERT INTO user_lists (user_id, list, movie_id)
                   SELECT :user_id, '{_name}', movie_id FROM movies
                   WHERE movie_id = :movie_id AND EXISTS (SELECT 1 FROM users WHERE id = :user_id)
                   ON CONFLICT DO NOTHING""",
        "remove": f"DELETE FROM user_lists WHERE user_id = :user_id AND list = '{_name}' AND movie_id = :movie_id",
    }
LIST_SQL = {
    name: {kind: text(sql) for kind, sql in queries.items()}
    for name, queries in _LIST_SQL.items()
}

GET_USER = text("""
    SELECT id, username, display_name, provider, created_at,
           password_hash, password_hash IS NOT NULL AS has_password
    FROM users WHERE id = :user_id
""")
USER_COUNTS = text("""
    SELECT
      (SELECT COUNT(*) FROM user_favorites WHERE user_id = :user_id) AS fav,
      (SELECT COUNT(*) FROM user_lists WHERE user_id = :user_id AND list = 'watched') AS watched,
      (SELECT COUNT(*) FROM user_lists WHERE user_id = :user_id AND list = 'later') AS later,
      (SELECT COUNT(*) FROM recommendation_feedback WHERE voter = :voter AND vote = 1) AS up,
      (SELECT COUNT(*) FROM recommendation_feedback WHERE voter = :voter AND vote = -1) AS down
""")
SET_DISPLAY_NAME = text("UPDATE users SET display_name = :name WHERE id = :user_id")
SET_PASSWORD = text("UPDATE users SET password_hash = :password_hash WHERE id = :user_id")
DELETE_USER_FEEDBACK = text("DELETE FROM recommendation_feedback WHERE voter = :voter")
DELETE_USER = text("DELETE FROM users WHERE id = :user_id")

LIST_SHARES = text("SELECT list, token FROM list_shares WHERE user_id = :user_id")
CREATE_SHARE = text("""
    INSERT INTO list_shares (user_id, list, token)
    SELECT :user_id, :list, :token WHERE EXISTS (SELECT 1 FROM users WHERE id = :user_id)
    ON CONFLICT (user_id, list) DO NOTHING
""")
GET_SHARE_TOKEN = text("SELECT token FROM list_shares WHERE user_id = :user_id AND list = :list")
DELETE_SHARE = text("DELETE FROM list_shares WHERE user_id = :user_id AND list = :list")
FIND_SHARE = text("""
    SELECT s.user_id, s.list, COALESCE(NULLIF(u.display_name, ''), u.username) AS owner
    FROM list_shares AS s JOIN users AS u ON u.id = s.user_id
    WHERE s.token = :token
""")

SAVE_FEEDBACK = text("""
    INSERT INTO recommendation_feedback (voter, source, context_id, movie_id, vote)
    SELECT :voter, :source, :context_id, movie_id, :vote FROM movies WHERE movie_id = :movie_id
    ON CONFLICT (voter, source, context_id, movie_id)
    DO UPDATE SET vote = EXCLUDED.vote, updated_at = now()
""")
DELETE_FEEDBACK = text("""
    DELETE FROM recommendation_feedback
    WHERE voter = :voter AND source = :source AND context_id = :context_id AND movie_id = :movie_id
""")
MY_FEEDBACK = text("""
    SELECT movie_id, vote FROM recommendation_feedback
    WHERE voter = :voter AND source = :source AND context_id = :context_id
""")

# Thong ke phan hoi (dung cho bao cao)
FEEDBACK_TOTALS = text("""
    SELECT source,
           COUNT(*) AS total,
           COUNT(*) FILTER (WHERE vote = 1) AS up,
           COUNT(DISTINCT voter) AS voters
    FROM recommendation_feedback
    GROUP BY source
""")
FEEDBACK_BY_RANK = text("""
    SELECT CASE WHEN s.rank <= 5 THEN '1–5' WHEN s.rank <= 10 THEN '6–10' ELSE '11–20' END AS bucket,
           MIN(s.rank) AS sort_key,
           COUNT(*) AS total,
           COUNT(*) FILTER (WHERE f.vote = 1) AS up,
           AVG(s.similarity) AS avg_similarity
    FROM recommendation_feedback AS f
    JOIN movie_similarities AS s
      ON s.movie_id = f.context_id AND s.similar_movie_id = f.movie_id
    WHERE f.source = 'similar'
    GROUP BY bucket
    ORDER BY sort_key
""")
FEEDBACK_BY_SIMILARITY = text("""
    SELECT CASE WHEN s.similarity >= 0.5 THEN '≥ 0,5'
                WHEN s.similarity >= 0.3 THEN '0,3 – 0,5'
                ELSE '< 0,3' END AS bucket,
           MAX(s.similarity) AS sort_key,
           COUNT(*) AS total,
           COUNT(*) FILTER (WHERE f.vote = 1) AS up
    FROM recommendation_feedback AS f
    JOIN movie_similarities AS s
      ON s.movie_id = f.context_id AND s.similar_movie_id = f.movie_id
    WHERE f.source = 'similar'
    GROUP BY bucket
    ORDER BY sort_key DESC
""")
FEEDBACK_PAIRS = text("""
    SELECT f.context_id, src.title AS source_title, f.movie_id, m.title,
           COUNT(*) FILTER (WHERE f.vote = 1) AS up,
           COUNT(*) FILTER (WHERE f.vote = -1) AS down
    FROM recommendation_feedback AS f
    JOIN movies AS m ON m.movie_id = f.movie_id
    JOIN movies AS src ON src.movie_id = f.context_id
    WHERE f.source = 'similar'
    GROUP BY f.context_id, src.title, f.movie_id, m.title
    HAVING COUNT(*) FILTER (WHERE f.vote = :vote) > 0
    ORDER BY COUNT(*) FILTER (WHERE f.vote = :vote) DESC, COUNT(*) DESC
    LIMIT 8
""")

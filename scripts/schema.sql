BEGIN;

CREATE TABLE IF NOT EXISTS movies (
    movie_id INTEGER PRIMARY KEY,
    title TEXT NOT NULL,
    genres TEXT NOT NULL DEFAULT '',
    average_rating REAL NOT NULL DEFAULT 0,
    rating_count INTEGER NOT NULL DEFAULT 0,
    CHECK (average_rating >= 0 AND average_rating <= 5),
    CHECK (rating_count >= 0)
);

CREATE TABLE IF NOT EXISTS movie_similarities (
    movie_id INTEGER NOT NULL REFERENCES movies(movie_id) ON DELETE CASCADE,
    similar_movie_id INTEGER NOT NULL REFERENCES movies(movie_id) ON DELETE CASCADE,
    similarity REAL NOT NULL,
    common_raters SMALLINT NOT NULL,
    rank SMALLINT NOT NULL,
    PRIMARY KEY (movie_id, similar_movie_id),
    CHECK (movie_id <> similar_movie_id),
    CHECK (similarity >= -1 AND similarity <= 1),
    CHECK (common_raters >= 0),
    CHECK (rank >= 1)
);

CREATE INDEX IF NOT EXISTS idx_movies_lower_title ON movies (LOWER(title));
CREATE UNIQUE INDEX IF NOT EXISTS idx_similarity_movie_rank
    ON movie_similarities (movie_id, rank);

CREATE TABLE IF NOT EXISTS users (
    id SERIAL PRIMARY KEY,
    username TEXT NOT NULL,
    password_hash TEXT,
    display_name TEXT,
    provider TEXT,
    provider_id TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE UNIQUE INDEX IF NOT EXISTS idx_users_username ON users (LOWER(username));
CREATE UNIQUE INDEX IF NOT EXISTS idx_users_oauth ON users (provider, provider_id) WHERE provider IS NOT NULL;

CREATE TABLE IF NOT EXISTS user_favorites (
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    movie_id INTEGER NOT NULL,
    added_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY (user_id, movie_id)
);

CREATE TABLE IF NOT EXISTS user_lists (
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    list TEXT NOT NULL CHECK (list IN ('watched', 'later')),
    movie_id INTEGER NOT NULL,
    added_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY (user_id, list, movie_id)
);

CREATE TABLE IF NOT EXISTS list_shares (
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    list TEXT NOT NULL CHECK (list IN ('fav', 'watched', 'later')),
    token TEXT NOT NULL UNIQUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY (user_id, list)
);

CREATE TABLE IF NOT EXISTS recommendation_feedback (
    voter TEXT NOT NULL,
    source TEXT NOT NULL CHECK (source IN ('similar', 'picks')),
    context_id INTEGER NOT NULL DEFAULT 0,
    movie_id INTEGER NOT NULL,
    vote SMALLINT NOT NULL CHECK (vote IN (-1, 1)),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY (voter, source, context_id, movie_id)
);
CREATE INDEX IF NOT EXISTS idx_feedback_source ON recommendation_feedback (source, context_id);

COMMIT;

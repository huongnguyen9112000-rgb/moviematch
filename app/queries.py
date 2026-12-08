from sqlalchemy import text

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

# MovieLens domain context

The database contains MovieLens movies, user ratings, free-text tags, and links to IMDb and TMDB identifiers.

## Interpretation rules

- `movies.genres` is a pipe-separated string such as `Action|Adventure|Sci-Fi`. Match an individual genre with `genre = ANY(string_to_array(m.genres, '|'))` or an equivalent exact-token expression; avoid a broad substring match.
- A movie's average score is `AVG(ratings.rating)`. When ranking movies, include a minimum rating count so that a movie with one rating does not dominate the result.
- Ratings are on MovieLens' 0.5-to-5.0 scale.
- `ratings.rated_at` and `tags.tagged_at` are timestamps converted from the Unix timestamps in the source CSV files.
- Titles commonly end with a year in parentheses, but release year is not a separate column. Extract it only when the question explicitly needs a release year.
- User IDs are anonymous MovieLens identifiers and should not be treated as personal information.

## Recommended defaults

- For "top-rated movies", use at least 50 ratings unless the user specifies another threshold.
- For ranked lists without an explicit size, return 10 rows.
- Use deterministic tie-breakers such as rating count and title.

# Curated SQL examples

## Top-rated movies with enough ratings

```sql
SELECT m.movie_id,
       m.title,
       ROUND(AVG(r.rating), 2) AS average_rating,
       COUNT(*) AS rating_count
FROM movies AS m
JOIN ratings AS r ON r.movie_id = m.movie_id
GROUP BY m.movie_id, m.title
HAVING COUNT(*) >= 50
ORDER BY average_rating DESC, rating_count DESC, m.title
LIMIT 10
```

## Most-used tags

```sql
SELECT LOWER(t.tag) AS tag, COUNT(*) AS usage_count
FROM tags AS t
WHERE NULLIF(TRIM(t.tag), '') IS NOT NULL
GROUP BY LOWER(t.tag)
ORDER BY usage_count DESC, tag
LIMIT 20
```

## Ratings per year

```sql
SELECT EXTRACT(YEAR FROM r.rated_at)::integer AS year,
       COUNT(*) AS rating_count
FROM ratings AS r
GROUP BY year
ORDER BY year
```

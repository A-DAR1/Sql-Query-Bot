from __future__ import annotations

import re
from dataclasses import dataclass, field


GENRES = (
    "Action",
    "Adventure",
    "Animation",
    "Children",
    "Comedy",
    "Crime",
    "Documentary",
    "Drama",
    "Fantasy",
    "Film-Noir",
    "Horror",
    "IMAX",
    "Musical",
    "Mystery",
    "Romance",
    "Sci-Fi",
    "Thriller",
    "War",
    "Western",
)


@dataclass(frozen=True)
class QueryEntities:
    genres: tuple[str, ...] = ()
    years: tuple[int, ...] = ()
    metrics: tuple[str, ...] = ()
    tables: tuple[str, ...] = ()
    limit: int | None = None
    phrases: dict[str, str] = field(default_factory=dict)

    def as_prompt(self) -> str:
        parts: list[str] = []
        if self.genres:
            parts.append(f"genres={', '.join(self.genres)}")
        if self.years:
            parts.append(f"years={', '.join(map(str, self.years))}")
        if self.metrics:
            parts.append(f"metrics={', '.join(self.metrics)}")
        if self.tables:
            parts.append(f"likely_tables={', '.join(self.tables)}")
        if self.limit is not None:
            parts.append(f"requested_limit={self.limit}")
        return "; ".join(parts) or "none detected"


def extract_entities(question: str) -> QueryEntities:
    lower = question.lower()
    genres = tuple(genre for genre in GENRES if genre.lower() in lower)
    years = tuple(sorted({int(value) for value in re.findall(r"\b(?:19|20)\d{2}\b", question)}))

    metric_terms = {
        "average": ("average", "avg", "mean"),
        "count": ("count", "how many", "number of"),
        "maximum": ("maximum", "highest", "most"),
        "minimum": ("minimum", "lowest", "least"),
        "sum": ("sum", "total"),
    }
    metrics = tuple(
        metric for metric, terms in metric_terms.items() if any(term in lower for term in terms)
    )

    table_terms = {
        "movies": ("movie", "film", "genre", "title"),
        "ratings": ("rating", "rated", "score"),
        "tags": ("tag", "keyword"),
        "links": ("imdb", "tmdb", "link"),
    }
    tables = tuple(
        table for table, terms in table_terms.items() if any(term in lower for term in terms)
    )

    limit_match = re.search(r"\b(?:top|first|last|limit)\s+(\d{1,5})\b", lower)
    limit = int(limit_match.group(1)) if limit_match else None

    return QueryEntities(
        genres=genres,
        years=years,
        metrics=metrics,
        tables=tables,
        limit=limit,
    )

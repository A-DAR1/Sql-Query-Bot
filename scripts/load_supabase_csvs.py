from __future__ import annotations

import argparse
import csv
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Iterator

import psycopg
from dotenv import load_dotenv
from psycopg import sql


TABLE_COLUMNS = {
    "movies": ("movie_id", "title", "genres"),
    "ratings": ("user_id", "movie_id", "rating", "rated_at"),
    "tags": ("user_id", "movie_id", "tag", "tagged_at"),
    "links": ("movie_id", "imdb_id", "tmdb_id"),
}


def _integer(value: str) -> int:
    return int(value)


def _optional_integer(value: str) -> int | None:
    return int(value) if value.strip() else None


def _timestamp(value: str) -> datetime:
    return datetime.fromtimestamp(int(value), tz=timezone.utc)


TRANSFORMS: dict[str, tuple[tuple[str, Callable[[str], Any]], ...]] = {
    "movies": (("movieId", _integer), ("title", str), ("genres", str)),
    "ratings": (
        ("userId", _integer),
        ("movieId", _integer),
        ("rating", float),
        ("timestamp", _timestamp),
    ),
    "tags": (
        ("userId", _integer),
        ("movieId", _integer),
        ("tag", str),
        ("timestamp", _timestamp),
    ),
    "links": (
        ("movieId", _integer),
        ("imdbId", _optional_integer),
        ("tmdbId", _optional_integer),
    ),
}


def discover_files(data_dir: Path) -> list[tuple[str, Path]]:
    files: list[tuple[str, Path]] = []
    for table in ("movies", "links"):
        path = data_dir / f"{table}.csv"
        if not path.is_file():
            raise FileNotFoundError(f"Required file not found: {path}")
        files.append((table, path))

    for table in ("ratings", "tags"):
        single = data_dir / f"{table}.csv"
        chunks = sorted((data_dir / "chunks").glob(f"{table}_*.csv"))
        if single.is_file():
            files.append((table, single))
        elif chunks:
            files.extend((table, path) for path in chunks)
        else:
            raise FileNotFoundError(
                f"Expected {single} or chunks/{table}_*.csv under {data_dir}"
            )
    return files


def rows_for(table: str, path: Path) -> Iterator[tuple[Any, ...]]:
    with path.open("r", encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        required = {name for name, _ in TRANSFORMS[table]}
        missing = required - set(reader.fieldnames or [])
        if missing:
            raise ValueError(f"{path} is missing column(s): {', '.join(sorted(missing))}")
        for line_number, row in enumerate(reader, start=2):
            try:
                yield tuple(transform(row[name]) for name, transform in TRANSFORMS[table])
            except (TypeError, ValueError) as exc:
                raise ValueError(f"Invalid {table} row at {path}:{line_number}: {exc}") from exc


def copy_file(connection: psycopg.Connection[Any], table: str, path: Path) -> int:
    statement = sql.SQL("COPY {} ({}) FROM STDIN").format(
        sql.Identifier(table),
        sql.SQL(", ").join(map(sql.Identifier, TABLE_COLUMNS[table])),
    )
    count = 0
    with connection.cursor() as cursor, cursor.copy(statement) as copy:
        for count, row in enumerate(rows_for(table, path), start=1):
            copy.write_row(row)
            if count % 1_000_000 == 0:
                print(f"  {path.name}: {count:,} rows")
    return count


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Load MovieLens CSVs into PostgreSQL")
    parser.add_argument("--data-dir", required=True, type=Path)
    parser.add_argument("--database-url", help="Defaults to DATABASE_URL from .env")
    parser.add_argument(
        "--truncate",
        action="store_true",
        help="Delete existing MovieLens rows before loading",
    )
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    load_dotenv()
    database_url = args.database_url or os.getenv("DATABASE_URL", "")
    if not database_url:
        raise SystemExit("DATABASE_URL is not configured")

    files = discover_files(args.data_dir.resolve())
    with psycopg.connect(database_url) as connection:
        if args.truncate:
            with connection.cursor() as cursor:
                cursor.execute("TRUNCATE tags, ratings, links, movies")
        for table, path in files:
            print(f"Loading {path} into {table}...")
            count = copy_file(connection, table, path)
            print(f"  loaded {count:,} rows")
    print("MovieLens import complete.")


if __name__ == "__main__":
    main()

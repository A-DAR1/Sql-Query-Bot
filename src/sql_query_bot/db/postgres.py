from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any, Iterable

import psycopg
from psycopg import sql

from ..config import AppConfig


@dataclass(frozen=True)
class QueryResult:
    columns: list[str]
    rows: list[list[Any]]
    truncated: bool


class PostgresClient:
    def __init__(self, config: AppConfig):
        self.config = config

    def _connect(self) -> psycopg.Connection[Any]:
        self.config.require_database()
        return psycopg.connect(self.config.database_url, connect_timeout=10)

    def execute_readonly(self, query: str) -> QueryResult:
        with self._connect() as connection:
            with connection.cursor() as cursor:
                cursor.execute("SET TRANSACTION READ ONLY")
                cursor.execute(
                    "SELECT set_config('statement_timeout', %s, true)",
                    (f"{self.config.query_timeout_seconds * 1000}ms",),
                )
                cursor.execute(query)
                columns = [column.name for column in cursor.description or []]
                rows = cursor.fetchmany(self.config.max_result_rows + 1)
                truncated = len(rows) > self.config.max_result_rows
                rows = rows[: self.config.max_result_rows]
                return QueryResult(columns, [list(row) for row in rows], truncated)

    def get_table_counts(self, tables: Iterable[str]) -> list[dict[str, int | str]]:
        counts: list[dict[str, int | str]] = []
        with self._connect() as connection:
            with connection.cursor() as cursor:
                cursor.execute("SET TRANSACTION READ ONLY")
                for table in tables:
                    statement = sql.SQL("SELECT count(*) FROM {}.{}").format(
                        sql.Identifier(self.config.db_schema), sql.Identifier(table)
                    )
                    cursor.execute(statement)
                    counts.append({"table": table, "rows": int(cursor.fetchone()[0])})
        return counts

    def write_audit(self, record: dict[str, Any]) -> None:
        statement = sql.SQL(
            """
            INSERT INTO {}.query_runs
                (question, answer, generated_sql, status, error_message,
                 retrieved_context, token_usage, duration_ms, row_count)
            VALUES (%s, %s, %s, %s, %s, %s::jsonb, %s::jsonb, %s, %s)
            """
        ).format(sql.Identifier(self.config.db_schema))
        with self._connect() as connection:
            with connection.cursor() as cursor:
                cursor.execute(
                    statement,
                    (
                        record.get("question"),
                        record.get("answer"),
                        record.get("generated_sql"),
                        record.get("status"),
                        record.get("error_message"),
                        json.dumps(record.get("retrieved_context", []), default=str),
                        json.dumps(record.get("token_usage", {}), default=str),
                        record.get("duration_ms"),
                        record.get("row_count"),
                    ),
                )

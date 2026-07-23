from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path

import sqlparse


FORBIDDEN_KEYWORDS = {
    "alter",
    "analyze",
    "call",
    "comment",
    "copy",
    "create",
    "delete",
    "do",
    "drop",
    "execute",
    "grant",
    "insert",
    "lock",
    "merge",
    "refresh",
    "reindex",
    "reset",
    "revoke",
    "set",
    "truncate",
    "update",
    "vacuum",
}
ALIAS_STOP_WORDS = {
    "cross",
    "full",
    "group",
    "having",
    "inner",
    "join",
    "left",
    "limit",
    "offset",
    "on",
    "order",
    "right",
    "union",
    "where",
}


@dataclass(frozen=True)
class ValidationResult:
    sql: str
    errors: list[str]

    @property
    def valid(self) -> bool:
        return not self.errors


class SqlGuardrails:
    def __init__(
        self,
        tables: dict[str, set[str]],
        max_rows: int,
        schema: str = "public",
    ):
        self.tables = {name.lower(): {column.lower() for column in columns} for name, columns in tables.items()}
        self.max_rows = max_rows
        self.schema = schema.lower()

    @classmethod
    def from_schema_file(
        cls, path: Path, max_rows: int, schema: str = "public"
    ) -> "SqlGuardrails":
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except FileNotFoundError as exc:
            raise ValueError(f"Schema graph not found: {path}") from exc
        except json.JSONDecodeError as exc:
            raise ValueError(f"Schema graph is invalid JSON: {path}") from exc

        raw_tables = data.get("tables", {})
        tables: dict[str, set[str]] = {}
        if isinstance(raw_tables, list):
            for table in raw_tables:
                tables[str(table["name"])] = {
                    str(column["name"] if isinstance(column, dict) else column)
                    for column in table.get("columns", [])
                }
        else:
            for name, table in raw_tables.items():
                columns = table.get("columns", table) if isinstance(table, dict) else table
                tables[str(name)] = {
                    str(column["name"] if isinstance(column, dict) else column)
                    for column in columns
                }
        if not tables:
            raise ValueError("Schema graph does not define any tables")
        return cls(tables=tables, max_rows=max_rows, schema=schema)

    @staticmethod
    def _without_strings(sql: str) -> str:
        return re.sub(r"'(?:''|[^'])*'", "''", sql)

    def validate(self, sql: str) -> ValidationResult:
        candidate = sql.strip()
        errors: list[str] = []
        if not candidate:
            return ValidationResult(candidate, ["The model returned empty SQL."])
        if "--" in candidate or "/*" in candidate or "*/" in candidate:
            errors.append("SQL comments are not allowed.")
        if ";" in self._without_strings(candidate):
            errors.append("Semicolons and multiple statements are not allowed.")

        statements = [statement for statement in sqlparse.parse(candidate) if str(statement).strip()]
        if len(statements) != 1:
            errors.append("Exactly one SQL statement is required.")

        scrubbed = self._without_strings(candidate)
        tokens = {token.lower() for token in re.findall(r"\b[a-zA-Z_][\w$]*\b", scrubbed)}
        forbidden = sorted(tokens & FORBIDDEN_KEYWORDS)
        if forbidden:
            errors.append(f"Forbidden SQL keyword(s): {', '.join(forbidden)}.")

        first_word = re.match(r"\s*([a-zA-Z]+)", scrubbed)
        if not first_word or first_word.group(1).lower() not in {"select", "with"}:
            errors.append("Only SELECT or WITH queries are allowed.")

        cte_names = {
            match.lower()
            for match in re.findall(r"(?:\bwith\b|,)\s*([a-zA-Z_][\w$]*)\s+as\s*\(", scrubbed, re.I)
        }
        aliases: dict[str, str] = {}
        virtual_aliases: set[str] = set(cte_names)
        referenced_tables: set[str] = set()
        table_pattern = re.compile(
            r"\b(?:from|join)\s+([a-zA-Z_][\w$]*(?:\.[a-zA-Z_][\w$]*)?)"
            r"(?:\s+(?:as\s+)?([a-zA-Z_][\w$]*))?",
            re.I,
        )
        for match in table_pattern.finditer(scrubbed):
            raw_name = match.group(1).lower()
            alias = (match.group(2) or "").lower()
            if alias in ALIAS_STOP_WORDS:
                alias = ""
            parts = raw_name.split(".")
            table = parts[-1]
            if len(parts) == 2 and parts[0] != self.schema:
                errors.append(f"Schema '{parts[0]}' is not allowed.")
            if table in cte_names:
                if alias:
                    virtual_aliases.add(alias)
                continue
            referenced_tables.add(table)
            if table not in self.tables:
                errors.append(f"Table '{table}' is not in the allowlist.")
                continue
            aliases[table] = table
            if alias:
                aliases[alias] = table

        if not referenced_tables:
            errors.append("The query must read from an allowlisted table.")

        for qualifier, column in re.findall(
            r"\b([a-zA-Z_][\w$]*)\.([a-zA-Z_][\w$]*|\*)\b", scrubbed
        ):
            qualifier, column = qualifier.lower(), column.lower()
            if qualifier == self.schema or qualifier in virtual_aliases or column == "*":
                continue
            table = aliases.get(qualifier)
            if table is None:
                errors.append(f"Unknown table alias '{qualifier}'.")
            elif column not in self.tables[table]:
                errors.append(f"Column '{qualifier}.{column}' is not in the allowlist.")

        safe_sql = candidate
        limit_match = re.search(r"\blimit\s+(\d+)\s*$", scrubbed, re.I)
        if limit_match:
            requested = int(limit_match.group(1))
            if requested > self.max_rows:
                safe_sql = re.sub(
                    r"\blimit\s+\d+\s*$",
                    f"LIMIT {self.max_rows}",
                    candidate,
                    flags=re.I,
                )
        else:
            safe_sql = f"{candidate}\nLIMIT {self.max_rows}"

        return ValidationResult(safe_sql, list(dict.fromkeys(errors)))

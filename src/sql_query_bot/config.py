from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv


PROJECT_ROOT = Path(__file__).resolve().parents[2]


def _bool_env(name: str, default: bool) -> bool:
    value = os.getenv(name)
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


def _int_env(name: str, default: int, minimum: int, maximum: int) -> int:
    raw = os.getenv(name)
    if raw is None:
        return default
    try:
        value = int(raw)
    except ValueError as exc:
        raise ValueError(f"{name} must be an integer") from exc
    if not minimum <= value <= maximum:
        raise ValueError(f"{name} must be between {minimum} and {maximum}")
    return value


def _path_env(name: str, default: str) -> Path:
    path = Path(os.getenv(name, default)).expanduser()
    return path if path.is_absolute() else PROJECT_ROOT / path


@dataclass(frozen=True)
class AppConfig:
    db_provider: str
    database_url: str
    db_schema: str
    llm_provider: str
    llm_base_url: str
    llm_model: str
    llm_api_key: str
    query_timeout_seconds: int
    max_result_rows: int
    audit_log_path: Path
    audit_sql_enabled: bool
    rag_enabled: bool
    rag_context_paths: tuple[Path, ...]
    schema_graph_path: Path

    @classmethod
    def from_env(cls) -> "AppConfig":
        load_dotenv(PROJECT_ROOT / ".env", override=False)

        provider = os.getenv("LLM_PROVIDER", "groq").strip().lower()
        default_base_urls = {
            "groq": "https://api.groq.com/openai/v1",
            "openrouter": "https://openrouter.ai/api/v1",
        }
        api_key = os.getenv("LLM_API_KEY", "")
        if provider == "groq":
            api_key = os.getenv("GROQ_API_KEY", api_key)
        elif provider == "openrouter":
            api_key = os.getenv("OPENROUTER_API_KEY", api_key)

        raw_paths = os.getenv(
            "RAG_CONTEXT_PATHS",
            "docs/domain_context.md,docs/schema_graph.json,docs/query_examples.md",
        )
        context_paths = tuple(
            path if path.is_absolute() else PROJECT_ROOT / path
            for item in raw_paths.split(",")
            if item.strip()
            for path in (Path(item.strip()).expanduser(),)
        )

        schema = os.getenv("DB_SCHEMA", "public").strip()
        if not schema.replace("_", "").isalnum():
            raise ValueError("DB_SCHEMA must contain only letters, numbers, and underscores")

        return cls(
            db_provider=os.getenv("DB_PROVIDER", "postgres").strip().lower(),
            database_url=os.getenv("DATABASE_URL", "").strip(),
            db_schema=schema,
            llm_provider=provider,
            llm_base_url=os.getenv(
                "LLM_BASE_URL", default_base_urls.get(provider, "")
            ).rstrip("/"),
            llm_model=os.getenv("LLM_MODEL", "qwen/qwen3-32b").strip(),
            llm_api_key=api_key.strip(),
            query_timeout_seconds=_int_env("QUERY_TIMEOUT_SECONDS", 120, 1, 600),
            max_result_rows=_int_env("MAX_RESULT_ROWS", 200, 1, 10_000),
            audit_log_path=_path_env("AUDIT_LOG_PATH", "data/audit/query_runs.jsonl"),
            audit_sql_enabled=_bool_env("AUDIT_SQL_ENABLED", False),
            rag_enabled=_bool_env("RAG_ENABLED", True),
            rag_context_paths=context_paths,
            schema_graph_path=_path_env("SCHEMA_GRAPH_PATH", "docs/schema_graph.json"),
        )

    def require_database(self) -> None:
        if self.db_provider != "postgres":
            raise ValueError("Only DB_PROVIDER=postgres is currently supported")
        if not self.database_url:
            raise ValueError("DATABASE_URL is not configured")

    def require_llm(self) -> None:
        if not self.llm_base_url:
            raise ValueError("LLM_BASE_URL is not configured")
        if not self.llm_model:
            raise ValueError("LLM_MODEL is not configured")
        if not self.llm_api_key:
            key_name = "GROQ_API_KEY" if self.llm_provider == "groq" else "LLM_API_KEY"
            raise ValueError(f"{key_name} is not configured")

from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Any

from .audit import AuditLogger
from .config import AppConfig
from .db.postgres import PostgresClient
from .ner import extract_entities
from .rag import LocalRagRetriever
from .sql_guardrails import SqlGuardrails


class QueryEngineError(RuntimeError):
    pass


@dataclass(frozen=True)
class QueryResponse:
    question: str
    summary: str
    generated_sql: str
    columns: list[str]
    rows: list[list[Any]]
    row_count: int
    truncated: bool
    errors: list[str] = field(default_factory=list)


class QueryEngine:
    def __init__(
        self,
        config: AppConfig,
        db: PostgresClient,
        llm: Any,
        audit: AuditLogger,
        rag: LocalRagRetriever,
    ):
        self.config = config
        self.db = db
        self.llm = llm
        self.audit = audit
        self.rag = rag
        self.guardrails = SqlGuardrails.from_schema_file(
            config.schema_graph_path,
            max_rows=config.max_result_rows,
            schema=config.db_schema,
        )
        self.schema_context = config.schema_graph_path.read_text(encoding="utf-8")

    @staticmethod
    def _merge_usage(target: dict[str, int], usage: dict[str, Any]) -> None:
        for key, value in usage.items():
            if isinstance(value, int):
                target[key] = target.get(key, 0) + value

    def _record(
        self,
        *,
        question: str,
        answer: str,
        generated_sql: str,
        status: str,
        context: list[dict[str, str | float]],
        usage: dict[str, int],
        started: float,
        row_count: int = 0,
        error_message: str = "",
    ) -> None:
        self.audit.log(
            {
                "question": question,
                "answer": answer,
                "generated_sql": generated_sql,
                "status": status,
                "error_message": error_message or None,
                "retrieved_context": context,
                "token_usage": usage,
                "duration_ms": round((time.perf_counter() - started) * 1000),
                "row_count": row_count,
            }
        )

    def answer(self, question: str) -> QueryResponse:
        question = question.strip()
        if not question:
            raise QueryEngineError("Enter a question before running a query.")

        started = time.perf_counter()
        usage: dict[str, int] = {}
        context = self.rag.retrieve(question)
        context_text = "\n\n".join(
            f"Source: {item['source']}\n{item['text']}" for item in context
        )
        entities = extract_entities(question)

        try:
            generated = self.llm.generate_sql(
                question=question,
                schema_context=self.schema_context,
                retrieved_context=context_text,
                entities=entities.as_prompt(),
            )
            self._merge_usage(usage, generated.usage)
        except Exception as exc:
            message = f"SQL generation failed: {exc}"
            self._record(
                question=question,
                answer=message,
                generated_sql="",
                status="generation_error",
                context=context,
                usage=usage,
                started=started,
                error_message=str(exc),
            )
            raise QueryEngineError(message) from exc

        sql_text = generated.content
        validation = self.guardrails.validate(sql_text)
        if not validation.valid:
            try:
                repaired = self.llm.generate_sql(
                    question=question,
                    schema_context=self.schema_context,
                    retrieved_context=context_text,
                    entities=entities.as_prompt(),
                    validation_errors=validation.errors,
                    previous_sql=sql_text,
                )
                self._merge_usage(usage, repaired.usage)
                sql_text = repaired.content
                validation = self.guardrails.validate(sql_text)
            except Exception as exc:
                validation.errors.append(f"Automatic repair failed: {exc}")

        if not validation.valid:
            summary = "The generated query was rejected by the SQL safety checks."
            self._record(
                question=question,
                answer=summary,
                generated_sql=sql_text,
                status="rejected",
                context=context,
                usage=usage,
                started=started,
                error_message="; ".join(validation.errors),
            )
            return QueryResponse(
                question=question,
                summary=summary,
                generated_sql=sql_text,
                columns=[],
                rows=[],
                row_count=0,
                truncated=False,
                errors=validation.errors,
            )

        safe_sql = validation.sql
        try:
            result = self.db.execute_readonly(safe_sql)
        except Exception as exc:
            message = f"Database query failed: {exc}"
            self._record(
                question=question,
                answer=message,
                generated_sql=safe_sql,
                status="database_error",
                context=context,
                usage=usage,
                started=started,
                error_message=str(exc),
            )
            raise QueryEngineError(message) from exc

        if result.rows:
            summary = f"The query returned {len(result.rows)} row(s)."
        else:
            summary = "The query ran successfully and returned no rows."
        try:
            summarized = self.llm.summarize(
                question, safe_sql, result.columns, result.rows
            )
            self._merge_usage(usage, summarized.usage)
            if summarized.content:
                summary = summarized.content
        except Exception:
            pass

        self._record(
            question=question,
            answer=summary,
            generated_sql=safe_sql,
            status="success",
            context=context,
            usage=usage,
            started=started,
            row_count=len(result.rows),
        )
        return QueryResponse(
            question=question,
            summary=summary,
            generated_sql=safe_sql,
            columns=result.columns,
            rows=result.rows,
            row_count=len(result.rows),
            truncated=result.truncated,
        )

    def get_table_counts(self) -> list[dict[str, int | str]]:
        return self.db.get_table_counts(self.guardrails.tables)

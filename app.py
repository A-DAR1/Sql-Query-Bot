from __future__ import annotations

import html
import os
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent
SRC_ROOT = PROJECT_ROOT / "src"
if str(SRC_ROOT) not in sys.path:
    sys.path.insert(0, str(SRC_ROOT))

import pandas as pd
import streamlit as st

from sql_query_bot.audit import CompositeAuditLogger, JsonlAuditLogger, PostgresAuditLogger
from sql_query_bot.config import AppConfig
from sql_query_bot.db.postgres import PostgresClient
from sql_query_bot.llm import build_llm_client
from sql_query_bot.query_engine import QueryEngine, QueryEngineError, QueryResponse
from sql_query_bot.rag import LocalRagRetriever

try:
    import sqlparse
except ImportError:  # pragma: no cover - optional display enhancement.
    sqlparse = None


SQL_BLOCK_CSS = """
<style>
.wrapped-sql-block {
    background: #111827;
    border: 1px solid #263244;
    border-radius: 8px;
    color: #e5e7eb;
    font-family: "Cascadia Code", "Consolas", monospace;
    font-size: 0.92rem;
    line-height: 1.55;
    margin: 0.75rem 0 1rem;
    max-width: 100%;
    overflow-x: hidden;
    overflow-wrap: anywhere;
    padding: 1rem;
    white-space: pre-wrap;
    width: 100%;
    word-break: break-word;
    box-sizing: border-box;
}
.wrapped-error-list {
    margin: 0.75rem 0;
    max-width: 100%;
    overflow-wrap: anywhere;
    word-break: break-word;
}
.wrapped-error-list li {
    margin-bottom: 0.65rem;
    overflow-wrap: anywhere;
    word-break: break-word;
}
</style>
"""


def load_streamlit_secrets_into_env() -> None:
    try:
        secrets = dict(st.secrets)
    except Exception:
        return

    for key, value in secrets.items():
        if isinstance(value, (str, int, float, bool)):
            os.environ.setdefault(str(key), str(value))


@st.cache_resource
def build_engine() -> QueryEngine:
    load_streamlit_secrets_into_env()
    config = AppConfig.from_env()
    db = PostgresClient(config)
    llm = build_llm_client(config)
    audit_loggers = [JsonlAuditLogger(config.audit_log_path)]
    if config.audit_sql_enabled:
        audit_loggers.append(PostgresAuditLogger(db))
    audit = CompositeAuditLogger(audit_loggers)
    rag = LocalRagRetriever.from_config(config)
    return QueryEngine(config=config, db=db, llm=llm, audit=audit, rag=rag)


def format_sql(sql: str) -> str:
    if sqlparse is not None:
        return sqlparse.format(
            sql,
            keyword_case="upper",
            reindent=True,
            wrap_after=80,
            strip_comments=False,
        ).strip()

    keywords = [
        "WITH",
        "SELECT",
        "FROM",
        "JOIN",
        "LEFT JOIN",
        "RIGHT JOIN",
        "INNER JOIN",
        "WHERE",
        "GROUP BY",
        "HAVING",
        "ORDER BY",
    ]
    formatted = sql.strip()
    for keyword in sorted(keywords, key=len, reverse=True):
        formatted = formatted.replace(f" {keyword} ", f"\n{keyword} ")
    formatted = formatted.replace(", ", ",\n    ")
    return formatted.strip()


def render_sql(sql: str) -> None:
    formatted_sql = format_sql(sql)
    st.markdown(
        f'<div class="wrapped-sql-block">{html.escape(formatted_sql)}</div>',
        unsafe_allow_html=True,
    )


def render_errors(errors: list[str]) -> None:
    items = "\n".join(f"<li>{html.escape(error)}</li>" for error in errors)
    st.markdown(
        f'<ul class="wrapped-error-list">{items}</ul>',
        unsafe_allow_html=True,
    )


def render_answer(answer: QueryResponse) -> None:
    if answer.errors:
        st.error(answer.summary)
        with st.expander("Why this was rejected", expanded=True):
            render_errors(answer.errors)
        if answer.generated_sql:
            render_sql(answer.generated_sql)
        return

    st.success(answer.summary)
    render_sql(answer.generated_sql)

    if answer.rows:
        frame = pd.DataFrame(answer.rows, columns=answer.columns)
        st.dataframe(frame, use_container_width=True, hide_index=True)
        if answer.truncated:
            st.warning(f"Showing the first {len(answer.rows)} rows.")
    else:
        st.info("The query ran successfully and returned no rows.")


def main() -> None:
    st.set_page_config(page_title="Iqlytics Query Bot", page_icon="IQ", layout="wide")
    st.markdown(SQL_BLOCK_CSS, unsafe_allow_html=True)
    load_streamlit_secrets_into_env()
    config = AppConfig.from_env()

    st.title("Iqlytics Query Bot")

    with st.sidebar:
        st.subheader("Runtime")
        st.text(f"Database: {config.db_provider}")
        st.text(f"Schema: {config.db_schema}")
        st.text(f"LLM: {config.llm_provider}")
        st.text(f"Model: {config.llm_model}")
        st.text(f"RAG: {'on' if config.rag_enabled else 'off'}")

        if st.button("Test SQL Connection", use_container_width=True):
            try:
                engine = build_engine()
                table_counts = engine.get_table_counts()
                st.success("Connected")
                st.dataframe(pd.DataFrame(table_counts), hide_index=True, use_container_width=True)
            except Exception as exc:
                st.error(str(exc))

    if "messages" not in st.session_state:
        st.session_state.messages = []

    for message in st.session_state.messages:
        with st.chat_message(message["role"]):
            if message["role"] == "user":
                st.write(message["content"])
            else:
                render_answer(message["answer"])

    question = st.chat_input("Ask about the MovieLens database")
    if not question:
        return

    st.session_state.messages.append({"role": "user", "content": question})
    with st.chat_message("user"):
        st.write(question)

    with st.chat_message("assistant"):
        try:
            with st.spinner("Generating and validating SQL..."):
                answer = build_engine().answer(question)
            render_answer(answer)
        except QueryEngineError as exc:
            answer = QueryResponse(
                question=question,
                summary=str(exc),
                generated_sql="",
                columns=[],
                rows=[],
                row_count=0,
                truncated=False,
                errors=[str(exc)],
            )
            render_answer(answer)
        except Exception as exc:
            answer = QueryResponse(
                question=question,
                summary=f"Unexpected error: {exc}",
                generated_sql="",
                columns=[],
                rows=[],
                row_count=0,
                truncated=False,
                errors=[str(exc)],
            )
            render_answer(answer)

    st.session_state.messages.append({"role": "assistant", "answer": answer})


if __name__ == "__main__":
    main()

import os
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from sql_query_bot.config import AppConfig
from sql_query_bot.db.postgres import QueryResult
from sql_query_bot.query_engine import QueryEngine


PROJECT_ROOT = Path(__file__).resolve().parents[1]


class FakeDb:
    def execute_readonly(self, query):
        self.query = query
        return QueryResult(["title", "score"], [["Example (2020)", 4.5]], False)

    def get_table_counts(self, tables):
        return [{"table": table, "rows": 1} for table in tables]


class FakeLlm:
    def __init__(self, first_sql="SELECT m.title, AVG(r.rating) AS score FROM movies m JOIN ratings r ON r.movie_id = m.movie_id GROUP BY m.title"):
        self.first_sql = first_sql
        self.generation_calls = 0

    def generate_sql(self, **kwargs):
        self.generation_calls += 1
        if kwargs.get("validation_errors"):
            content = "SELECT m.title FROM movies m LIMIT 5"
        else:
            content = self.first_sql
        return SimpleNamespace(content=content, usage={"total_tokens": 10})

    def summarize(self, *args):
        return SimpleNamespace(content="Example (2020) has a 4.5 average rating.", usage={"total_tokens": 5})


class FakeAudit:
    def __init__(self):
        self.records = []

    def log(self, record):
        self.records.append(record)


class FakeRag:
    def retrieve(self, question):
        return []


def test_config() -> AppConfig:
    with patch.dict(
        os.environ,
        {
            "SCHEMA_GRAPH_PATH": str(PROJECT_ROOT / "docs" / "schema_graph.json"),
            "MAX_RESULT_ROWS": "20",
            "RAG_ENABLED": "no",
            "AUDIT_SQL_ENABLED": "no",
        },
        clear=True,
    ):
        return AppConfig.from_env()


class QueryEngineTests(unittest.TestCase):
    def test_successful_answer(self):
        db, llm, audit = FakeDb(), FakeLlm(), FakeAudit()
        engine = QueryEngine(test_config(), db, llm, audit, FakeRag())

        response = engine.answer("What is the top-rated movie?")

        self.assertFalse(response.errors)
        self.assertEqual(response.row_count, 1)
        self.assertIn("LIMIT 20", db.query)
        self.assertEqual(audit.records[-1]["status"], "success")

    def test_unsafe_generation_gets_one_repair_attempt(self):
        db, llm, audit = FakeDb(), FakeLlm("DELETE FROM movies"), FakeAudit()
        engine = QueryEngine(test_config(), db, llm, audit, FakeRag())

        response = engine.answer("Delete every movie")

        self.assertFalse(response.errors)
        self.assertEqual(llm.generation_calls, 2)
        self.assertTrue(db.query.startswith("SELECT"))


if __name__ == "__main__":
    unittest.main()

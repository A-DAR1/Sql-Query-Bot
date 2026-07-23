import json
import tempfile
import unittest
from pathlib import Path

from sql_query_bot.sql_guardrails import SqlGuardrails


TABLES = {
    "movies": {"movie_id", "title", "genres"},
    "ratings": {"user_id", "movie_id", "rating", "rated_at"},
}


class SqlGuardrailTests(unittest.TestCase):
    def setUp(self):
        self.guardrails = SqlGuardrails(TABLES, max_rows=25)

    def test_accepts_join_and_adds_limit(self):
        result = self.guardrails.validate(
            "SELECT m.title, AVG(r.rating) AS score "
            "FROM movies AS m JOIN ratings AS r ON r.movie_id = m.movie_id "
            "GROUP BY m.title ORDER BY score DESC"
        )

        self.assertTrue(result.valid, result.errors)
        self.assertTrue(result.sql.endswith("LIMIT 25"))

    def test_clamps_large_limit(self):
        result = self.guardrails.validate("SELECT m.title FROM movies m LIMIT 500")

        self.assertTrue(result.valid, result.errors)
        self.assertTrue(result.sql.endswith("LIMIT 25"))

    def test_rejects_mutation_and_unknown_table(self):
        mutation = self.guardrails.validate("DELETE FROM movies")
        unknown = self.guardrails.validate("SELECT x.value FROM secrets x")

        self.assertFalse(mutation.valid)
        self.assertFalse(unknown.valid)
        self.assertTrue(any("allowlist" in error for error in unknown.errors))

    def test_rejects_unknown_qualified_column(self):
        result = self.guardrails.validate("SELECT m.password FROM movies m")

        self.assertFalse(result.valid)
        self.assertTrue(any("m.password" in error for error in result.errors))

    def test_allows_cte_aliases(self):
        result = self.guardrails.validate(
            "WITH scores AS ("
            "SELECT r.movie_id, AVG(r.rating) AS score FROM ratings r GROUP BY r.movie_id"
            ") SELECT s.movie_id, s.score FROM scores s ORDER BY s.score DESC"
        )

        self.assertTrue(result.valid, result.errors)


if __name__ == "__main__":
    unittest.main()

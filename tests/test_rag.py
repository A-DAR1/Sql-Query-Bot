import tempfile
import unittest
from pathlib import Path

from sql_query_bot.rag import ContextChunk, LocalRagRetriever, _vectorize


class RagTests(unittest.TestCase):
    def test_retrieval_prefers_relevant_chunk(self):
        chunks = [
            ContextChunk("ratings.md", "Ratings use a five star scale", _vectorize("Ratings use a five star scale")),
            ContextChunk("links.md", "IMDb and TMDB external identifiers", _vectorize("IMDb and TMDB external identifiers")),
        ]
        retriever = LocalRagRetriever(chunks)

        result = retriever.retrieve("What is the rating scale?", top_k=1)

        self.assertEqual(result[0]["source"], "ratings.md")


if __name__ == "__main__":
    unittest.main()

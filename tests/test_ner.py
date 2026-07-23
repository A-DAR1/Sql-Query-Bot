import unittest

from sql_query_bot.ner import extract_entities


class EntityExtractionTests(unittest.TestCase):
    def test_extracts_common_movie_entities(self):
        entities = extract_entities("Show the top 15 Sci-Fi movies rated in 2020")

        self.assertEqual(entities.limit, 15)
        self.assertIn("Sci-Fi", entities.genres)
        self.assertIn(2020, entities.years)
        self.assertIn("movies", entities.tables)
        self.assertIn("ratings", entities.tables)


if __name__ == "__main__":
    unittest.main()

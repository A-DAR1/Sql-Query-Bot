import tempfile
import unittest
from pathlib import Path

from scripts.load_supabase_csvs import discover_files, rows_for


class LoaderTests(unittest.TestCase):
    def test_discovers_standard_files_and_converts_rows(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "movies.csv").write_text(
                "movieId,title,genres\n1,Toy Story (1995),Adventure|Animation\n",
                encoding="utf-8",
            )
            (root / "links.csv").write_text(
                "movieId,imdbId,tmdbId\n1,0114709,862\n", encoding="utf-8"
            )
            (root / "ratings.csv").write_text(
                "userId,movieId,rating,timestamp\n7,1,4.5,1000000000\n",
                encoding="utf-8",
            )
            (root / "tags.csv").write_text(
                "userId,movieId,tag,timestamp\n7,1,pixar,1000000000\n",
                encoding="utf-8",
            )

            files = discover_files(root)
            rating_row = next(rows_for("ratings", root / "ratings.csv"))

        self.assertEqual([table for table, _ in files], ["movies", "links", "ratings", "tags"])
        self.assertEqual(rating_row[:3], (7, 1, 4.5))
        self.assertIsNotNone(rating_row[3].tzinfo)


if __name__ == "__main__":
    unittest.main()

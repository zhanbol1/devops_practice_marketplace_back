import os
import unittest

from app.db.session import DATABASE_URL_FALLBACK, get_database_url


class TestAppDbSession(unittest.TestCase):
    def test_fallback_database_url(self):
        previous = os.environ.pop("DATABASE_URL", None)
        try:
            self.assertEqual(get_database_url(), DATABASE_URL_FALLBACK)
        finally:
            if previous is not None:
                os.environ["DATABASE_URL"] = previous

    def test_postgres_scheme_upgrade(self):
        previous = os.environ.get("DATABASE_URL")
        os.environ["DATABASE_URL"] = "postgres://localhost:5432/marketplace"
        try:
            self.assertEqual(get_database_url(), "postgresql://localhost:5432/marketplace")
        finally:
            if previous is None:
                os.environ.pop("DATABASE_URL", None)
            else:
                os.environ["DATABASE_URL"] = previous


if __name__ == "__main__":
    unittest.main()

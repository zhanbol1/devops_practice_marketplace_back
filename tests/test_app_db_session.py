import os
import unittest
from unittest.mock import patch

from sqlalchemy.engine import make_url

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

    def test_database_components_encode_special_password(self):
        password = "plus+slash/equals="
        with patch.dict(
            os.environ,
            {
                "DB_HOST": "db",
                "DB_PORT": "5432",
                "DB_USER": "marketplace",
                "DB_PASSWORD": password,
                "DB_NAME": "marketplace",
            },
            clear=True,
        ):
            url = get_database_url()

        self.assertEqual(make_url(url).password, password)
        self.assertIn("%2F", url)


if __name__ == "__main__":
    unittest.main()

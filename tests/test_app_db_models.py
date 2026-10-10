import os
import unittest

os.environ.setdefault("DATABASE_URL", "sqlite+pysqlite:///:memory:")

from app.db.base import Base
from app.db.models import ItemStatus


class TestAppDbModels(unittest.TestCase):
    def test_item_status_values(self):
        self.assertEqual(ItemStatus.active.value, "active")
        self.assertEqual(ItemStatus.sold.value, "sold")
        self.assertEqual(ItemStatus.archived.value, "archived")

    def test_metadata_contains_expected_tables(self):
        table_names = set(Base.metadata.tables.keys())
        self.assertEqual(
            table_names,
            {"profiles", "items", "chat_rooms", "messages", "user_favorites", "email_login_challenges"},
        )

        chat_room = Base.metadata.tables["chat_rooms"]
        unique_names = {constraint.name for constraint in chat_room.constraints if getattr(constraint, "name", None)}
        self.assertIn("uq_chat_rooms_item_buyer", unique_names)


if __name__ == "__main__":
    unittest.main()

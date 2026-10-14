import os
import unittest
from unittest.mock import patch

from app.core.storage import delete_images_from_storage


class TestStorageDeletion(unittest.IsolatedAsyncioTestCase):
    async def test_deletes_only_objects_from_the_configured_bucket(self):
        urls = [
            "https://market.example/storage/marketplace/items/first.jpg",
            "https://market.example/storage/marketplace/items/second.png",
            "https://external.example/items/leave-this.jpg",
        ]
        environment = {
            "S3_PUBLIC_URL": "https://market.example/storage",
            "S3_BUCKET": "marketplace",
        }

        with patch.dict(os.environ, environment), patch("app.core.storage._delete_objects") as delete_objects:
            await delete_images_from_storage(urls)

        delete_objects.assert_called_once_with(["items/first.jpg", "items/second.png"])

    async def test_skips_storage_call_when_no_urls_are_managed(self):
        with patch("app.core.storage._delete_objects") as delete_objects:
            await delete_images_from_storage(["https://external.example/image.jpg"])

        delete_objects.assert_not_called()

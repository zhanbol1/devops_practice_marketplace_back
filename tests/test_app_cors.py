import unittest

from app.main import LOCAL_CORS_ALLOWED_ORIGINS, get_cors_allowed_origins


class TestAppCorsConfig(unittest.TestCase):
    def test_local_default_origins_are_development_friendly(self):
        self.assertEqual(
            get_cors_allowed_origins(environment="local", configured_origins=None),
            LOCAL_CORS_ALLOWED_ORIGINS,
        )

    def test_configured_origins_are_parsed_from_comma_separated_value(self):
        origins = get_cors_allowed_origins(
            environment="production",
            configured_origins="https://app.example.com, https://admin.example.com",
        )

        self.assertEqual(origins, ["https://app.example.com", "https://admin.example.com"])

    def test_production_without_configured_origins_fails_closed(self):
        self.assertEqual(get_cors_allowed_origins(environment="production", configured_origins=None), [])

    def test_production_rejects_wildcard_origin_with_credentials(self):
        self.assertEqual(get_cors_allowed_origins(environment="production", configured_origins="*"), [])


if __name__ == "__main__":
    unittest.main()

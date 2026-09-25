import sys
import unittest
from pathlib import Path

sys.path.append(str(Path(__file__).resolve().parents[1]))

from auth_utils import (
    generate_otp,
    hash_otp,
    is_allowed_university_email,
    is_valid_otp_format,
    verify_otp,
)


class TestAuthUtils(unittest.TestCase):
    def test_generate_otp_is_six_digits(self):
        otp = generate_otp()
        self.assertTrue(otp.isdigit())
        self.assertEqual(len(otp), 6)

    def test_allowed_university_email(self):
        self.assertTrue(is_allowed_university_email("Student@University.edu", "university.edu"))
        self.assertFalse(is_allowed_university_email("student@gmail.com", "university.edu"))

    def test_otp_hash_and_verify(self):
        secret = "my-secret"
        otp = "123456"
        otp_hash = hash_otp(otp, secret)

        self.assertTrue(verify_otp("123456", otp_hash, secret))
        self.assertFalse(verify_otp("111111", otp_hash, secret))

    def test_invalid_otp_format(self):
        self.assertTrue(is_valid_otp_format("000001"))
        self.assertFalse(is_valid_otp_format("12345"))
        self.assertFalse(is_valid_otp_format("12345a"))


if __name__ == "__main__":
    unittest.main()

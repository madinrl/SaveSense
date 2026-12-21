import os
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import accounts


class AccountSecurity(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.users = accounts.Accounts(self.root)
        self.password = "testing login only"
        self.user = self.users.register("alex", self.password)

    def test_same_hash_and_comparison_for_missing_and_existing_names(self):
        with patch("accounts.hash_password", wraps=accounts.hash_password) as derive, \
                patch("accounts.hmac.compare_digest", wraps=accounts.hmac.compare_digest) as compare:
            for name in ("alex", "missing"):
                self.assertIsNone(self.users.login(name, "bad password"))
                derive.assert_called_once()
                compare.assert_called_once()
                derive.reset_mock()
                compare.reset_mock()

    def test_backoff_survives_restart_then_expires(self):
        with patch("accounts.time", return_value=1000) as clock:
            start, limit = accounts.LOGIN_LIMITS["name"]
            for i in range(1, limit + 1):
                self.assertIsNone(self.users.login(" ALEX ", "incorrect password"))
                if i >= start:
                    delay = accounts.LOCKOUT if i == limit else min(
                        accounts.MAX_DELAY, accounts.BACKOFF_BASE ** (i - start + 1))
                    clock.return_value += delay - 1
                    self.assertIsNone(accounts.Accounts(self.root).login("alex", self.password, "other"))
                    clock.return_value += 1
            self.assertEqual(self.users.login("alex", self.password), self.user)

    def test_shared_ip_across_names_and_expiry(self):
        with patch("accounts.time", return_value=1000) as clock:
            for i in range(accounts.LOGIN_LIMITS["ip"][0]):
                self.assertIsNone(self.users.login(f"missing{i}", "incorrect password", "one"))
            self.assertIsNone(self.users.login("alex", self.password, "one"))
            self.assertEqual(self.users.login("alex", self.password, "two"), self.user)
            clock.return_value += accounts.FAILURE_WINDOW
            self.assertEqual(self.users.login("alex", self.password, "one"), self.user)

    def test_busy_library_cannot_be_deleted_or_reopened_after_deletion(self):
        uid = self.user["id"]
        with self.users.using_library(uid) as valid:
            self.assertTrue(valid)
            with self.assertRaises(ValueError):
                self.users.delete_account(uid, "DELETE")
        self.users.delete_account(uid, "DELETE")
        with self.users.using_library(uid) as valid:
            self.assertFalse(valid)

    def test_secure_cookie(self):
        with patch.dict(os.environ, SAVESENSE_SECURE_COOKIES="0"):
            self.assertNotIn("; Secure", accounts.cookie_header("token", 60))
            self.assertIn("; Secure", accounts.cookie_header("token", 60, secure=True))
            os.environ["SAVESENSE_SECURE_COOKIES"] = "1"
            self.assertIn("; Secure", self.users.end_session(None))

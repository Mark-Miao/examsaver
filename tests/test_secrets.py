from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from examsaver.secrets import EncryptedFileStore


class EncryptedSecretStoreTests(unittest.TestCase):
    def test_round_trip(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            store = EncryptedFileStore(Path(directory))
            store.set("llm_api_key", "sk-test-123")
            self.assertEqual(store.get_all(), {"llm_api_key": "sk-test-123"})
            store.delete("llm_api_key")
            self.assertEqual(store.get_all(), {})

    def test_file_is_not_plaintext(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            store = EncryptedFileStore(root)
            store.set("pexels_api_key", "very-secret-value")
            raw = (root / "secrets.enc").read_bytes()
            self.assertNotIn(b"very-secret-value", raw)
            self.assertTrue((root / ".secrets.key").is_file())

    def test_second_store_same_key_file(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            first = EncryptedFileStore(root)
            first.set("unsplash_access_key", "unsplash-secret")
            second = EncryptedFileStore(root)
            self.assertEqual(
                second.get_all().get("unsplash_access_key"), "unsplash-secret"
            )


if __name__ == "__main__":
    unittest.main()

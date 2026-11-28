from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from examsaver import db, uploads
from examsaver.uploads import UploadError, extract_text, public_upload, save_upload


class UploadTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.old_db_path = db.DB_PATH
        self.old_db_ensure = db.ensure_dirs
        self.old_uploads_dir = uploads.UPLOADS_DIR
        self.old_uploads_ensure = uploads.ensure_dirs
        db.DB_PATH = self.root / "test.sqlite3"
        db.ensure_dirs = lambda: None
        uploads.UPLOADS_DIR = self.root / "uploads"
        uploads.UPLOADS_DIR.mkdir(parents=True, exist_ok=True)
        uploads.ensure_dirs = lambda: None
        db.init_db()

    def tearDown(self) -> None:
        db.DB_PATH = self.old_db_path
        db.ensure_dirs = self.old_db_ensure
        uploads.UPLOADS_DIR = self.old_uploads_dir
        uploads.ensure_dirs = self.old_uploads_ensure
        self.temp.cleanup()

    def test_text_upload_extracts_content(self) -> None:
        upload = save_upload("notes.txt", "text/plain", "牛顿第二定律 F=ma".encode("utf-8"))
        self.assertEqual(upload["name"], "notes.txt")
        self.assertEqual(upload["text_content"], "牛顿第二定律 F=ma")
        public = public_upload(upload)
        self.assertFalse(public["isImage"])
        self.assertIn("牛顿", public["textPreview"])
        self.assertTrue((self.root / "uploads" / upload["local_path"]).is_file())

    def test_unsupported_extension_is_rejected(self) -> None:
        with self.assertRaises(UploadError):
            save_upload("malware.exe", "application/octet-stream", b"MZ")

    def test_extract_text_from_temp_file(self) -> None:
        path = self.root / "sample.md"
        path.write_text("# 标题\n内容", encoding="utf-8")
        self.assertIn("标题", extract_text(path, ".md"))


if __name__ == "__main__":
    unittest.main()

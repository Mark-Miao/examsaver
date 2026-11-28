from __future__ import annotations

import sqlite3
import tempfile
from contextlib import closing
import unittest
from pathlib import Path

from examsaver import db


class QuizDatabaseTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.old_db_path = db.DB_PATH
        self.old_ensure_dirs = db.ensure_dirs
        db.DB_PATH = self.root / "test.sqlite3"
        db.ensure_dirs = lambda: None

    def tearDown(self) -> None:
        db.DB_PATH = self.old_db_path
        db.ensure_dirs = self.old_ensure_dirs
        self.temp.cleanup()

    def test_followup_is_consumed_once(self) -> None:
        db.init_db()
        conversation = db.create_conversation("测试会话")
        quiz = db.create_quiz(
            conversation["id"],
            "牛顿第二定律",
            [{"id": "q1", "type": "mcq", "stem": "题目"}],
            message_id="assistant-message",
        )
        db.add_quiz_followup(conversation["id"], quiz["id"], "选择题全对，得分 100")
        self.assertEqual(db.take_quiz_followups(conversation["id"]), ["选择题全对，得分 100"])
        self.assertEqual(db.take_quiz_followups(conversation["id"]), [])

    def test_old_quizzes_table_is_migrated(self) -> None:
        with closing(sqlite3.connect(db.DB_PATH)) as conn:
            conn.execute(
                """
                CREATE TABLE quizzes (
                  id TEXT PRIMARY KEY,
                  conversation_id TEXT,
                  topic TEXT NOT NULL,
                  questions_json TEXT NOT NULL,
                  status TEXT NOT NULL DEFAULT 'active',
                  score REAL,
                  created_at TEXT NOT NULL,
                  graded_at TEXT
                )
                """
            )
            conn.commit()
        db.init_db()
        with closing(sqlite3.connect(db.DB_PATH)) as conn:
            columns = {
                row[1] for row in conn.execute("PRAGMA table_info(quizzes)").fetchall()
            }
        self.assertIn("message_id", columns)
        self.assertIn("explanation_message_id", columns)


if __name__ == "__main__":
    unittest.main()

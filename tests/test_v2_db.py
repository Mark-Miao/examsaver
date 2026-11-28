from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from examsaver import db


class LongContextDatabaseTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        self.old_db_path = db.DB_PATH
        self.old_ensure_dirs = db.ensure_dirs
        db.DB_PATH = Path(self.temp.name) / "test.sqlite3"
        db.ensure_dirs = lambda: None
        db.init_db()

    def tearDown(self) -> None:
        db.DB_PATH = self.old_db_path
        db.ensure_dirs = self.old_ensure_dirs
        self.temp.cleanup()

    def test_summary_upsert(self) -> None:
        conversation = db.create_conversation("测试")
        db.upsert_conversation_summary(conversation["id"], "第一版摘要", "m1")
        db.upsert_conversation_summary(conversation["id"], "第二版摘要", "m2")
        summary = db.get_conversation_summary(conversation["id"])
        self.assertIsNotNone(summary)
        assert summary is not None
        self.assertEqual(summary["summary"], "第二版摘要")
        self.assertEqual(summary["summarized_message_id"], "m2")

    def test_message_search_excludes_given_ids(self) -> None:
        conversation = db.create_conversation("函数")
        old = db.add_message(conversation["id"], "user", "二次函数顶点式是什么？")
        recent = db.add_message(conversation["id"], "assistant", "二次函数顶点式是 y=a(x-h)^2+k。")
        matches = db.search_messages(
            conversation["id"], "二次函数顶点式", exclude_ids={recent["id"]}
        )
        self.assertEqual([message["id"] for message in matches], [old["id"]])

    def test_conversation_search_returns_snippet(self) -> None:
        conversation = db.create_conversation("化学")
        db.add_message(conversation["id"], "user", "乙醇为什么能和水互溶？")
        results = db.search_conversations("乙醇")
        self.assertEqual(len(results), 1)
        self.assertIn("乙醇", results[0]["snippet"])

    def test_delete_last_turn_can_keep_user_message(self) -> None:
        conversation = db.create_conversation("测试")
        user = db.add_message(conversation["id"], "user", "原问题")
        assistant = db.add_message(conversation["id"], "assistant", "原回答")
        turn = db.delete_last_turn(conversation["id"], include_user=False)
        self.assertIsNotNone(turn)
        assert turn is not None
        self.assertEqual(turn["message"]["id"], user["id"])
        self.assertEqual(turn["deleted_message_ids"], [assistant["id"]])
        remaining = db.get_messages(conversation["id"])
        self.assertEqual([message["id"] for message in remaining], [user["id"]])

    def test_delete_last_turn_removes_user_and_answer(self) -> None:
        conversation = db.create_conversation("测试")
        first = db.add_message(conversation["id"], "user", "第一问")
        db.add_message(conversation["id"], "assistant", "第一答")
        second = db.add_message(conversation["id"], "user", "第二问")
        db.add_message(conversation["id"], "assistant", "第二答")
        turn = db.delete_last_turn(conversation["id"], include_user=True)
        self.assertIsNotNone(turn)
        assert turn is not None
        self.assertEqual(turn["message"]["id"], second["id"])
        self.assertEqual(len(turn["deleted_message_ids"]), 2)
        remaining = db.get_messages(conversation["id"])
        self.assertEqual(len(remaining), 2)
        self.assertEqual(remaining[0]["id"], first["id"])

    def test_mistakes_only_uses_latest_attempt_and_wrong_items(self) -> None:
        conversation = db.create_conversation("错题")
        quiz = db.create_quiz(
            conversation["id"],
            "牛顿第二定律",
            [{"id": "q1", "type": "mcq", "stem": "题目"}],
        )
        wrong = [
            {
                "id": "q1",
                "type": "mcq",
                "stem": "题目",
                "correct": False,
                "student_answer": 1,
                "correct_answer": "A",
                "feedback": "再检查",
                "explanation": "解析",
            }
        ]
        db.save_quiz_attempt(quiz["id"], [{"question_id": "q1", "answer": 1}], wrong, 0)
        self.assertEqual(len(db.list_mistakes()), 1)
        db.save_quiz_attempt(
            quiz["id"],
            [{"question_id": "q1", "answer": 0}],
            [{**wrong[0], "correct": True, "student_answer": 0}],
            100,
        )
        self.assertEqual(db.list_mistakes(), [])


if __name__ == "__main__":
    unittest.main()

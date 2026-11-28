from __future__ import annotations

import unittest

from examsaver.app import answer_leaked, build_coach_context, sanitize_hints


class CoachGateTests(unittest.TestCase):
    def test_answer_leak_detection(self) -> None:
        self.assertTrue(answer_leaked("所以答案是 42。", "42"))
        self.assertTrue(answer_leaked("x = 3.5", "3.5"))
        self.assertFalse(answer_leaked("先说说你的第一步。", "42"))

    def test_hint_sanitization(self) -> None:
        hints = sanitize_hints(
            "42",
            ["答案是 42", "想一想等式的性质", "先移项", "再除系数", "看同类例题", "完整解答"],
        )
        self.assertEqual(len(hints), 6)
        self.assertNotIn("42", hints[0])

    def test_unrevealed_context_does_not_contain_answer(self) -> None:
        session = {
            "problem": "2x + 3 = 7",
            "final_answer": "x = 2",
            "solution": ["2x = 4", "x = 2"],
            "hint_ladder": ["先移项", "再除系数", "完成第一步", "检查", "同类题", "完整解答"],
            "hint_level": 1,
            "revealed": False,
        }
        context = build_coach_context(session)
        self.assertIn("再除系数", context)
        self.assertNotIn("x = 2", context)

    def test_revealed_context_contains_answer(self) -> None:
        session = {
            "problem": "2x + 3 = 7",
            "final_answer": "x = 2",
            "solution": ["2x = 4", "x = 2"],
            "hint_ladder": [],
            "hint_level": 0,
            "revealed": True,
        }
        self.assertIn("x = 2", build_coach_context(session))


if __name__ == "__main__":
    unittest.main()

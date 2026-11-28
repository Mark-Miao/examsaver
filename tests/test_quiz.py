from __future__ import annotations

import unittest

from examsaver.app import (
    _as_bool,
    _mcq_index,
    mock_quiz,
    mock_short_grade,
    normalize_quiz_questions,
    prefer_choice_questions,
    public_quiz,
)


class QuizTests(unittest.TestCase):
    def test_mock_quiz_is_valid_and_hides_answers(self) -> None:
        questions = normalize_quiz_questions(mock_quiz("牛顿第二定律"))
        self.assertEqual(len(questions), 4)
        self.assertTrue(all(question["type"] == "mcq" for question in questions))
        quiz = {
            "id": "quiz-1",
            "topic": "牛顿第二定律",
            "created_at": "2026-01-01T00:00:00+00:00",
            "status": "active",
            "score": None,
            "questions": questions,
        }
        public = public_quiz(quiz)
        for question in public["questions"]:
            self.assertNotIn("correct_index", question)
            self.assertNotIn("answer", question)
            self.assertNotIn("reference_answer", question)
            self.assertNotIn("rubric", question)

    def test_invalid_questions_are_filtered(self) -> None:
        questions = normalize_quiz_questions(
            [
                {"type": "mcq", "stem": "bad", "options": ["only one"]},
                {"type": "true_false", "stem": "ok", "answer": "对"},
                {"type": "short", "stem": "ok", "reference_answer": "参考"},
            ]
        )
        self.assertEqual([question["type"] for question in questions], ["true_false", "short"])

    def test_choice_mix_keeps_at_most_one_short(self) -> None:
        questions = prefer_choice_questions(
            [
                {"type": "short", "stem": "a"},
                {"type": "mcq", "stem": "b"},
                {"type": "short", "stem": "c"},
                {"type": "mcq", "stem": "d"},
            ]
        )
        self.assertEqual([question["stem"] for question in questions], ["a", "b", "d"])

    def test_mcq_and_bool_coercion(self) -> None:
        questions = normalize_quiz_questions(
            [
                {
                    "type": "mcq",
                    "stem": "ok",
                    "options": ["甲", "乙", "丙", "丁"],
                    "correct_index": "B",
                }
            ]
        )
        self.assertEqual(questions[0]["correct_index"], 1)
        self.assertEqual(_mcq_index(0, ["A", "B"]), 0)
        self.assertEqual(_mcq_index("B", ["A", "B"]), 1)
        self.assertTrue(_as_bool("对"))
        self.assertFalse(_as_bool("错误"))
        self.assertIsNone(_as_bool("不知道"))

    def test_short_answer_partial_credit(self) -> None:
        score, feedback = mock_short_grade(
            "要理解概念和适用条件，并举例", "要理解概念、适用条件，并给出例子"
        )
        self.assertGreater(score, 0.2)
        self.assertTrue(feedback)


if __name__ == "__main__":
    unittest.main()

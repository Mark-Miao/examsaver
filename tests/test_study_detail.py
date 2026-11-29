from __future__ import annotations

import unittest

from examsaver.prompts import QUIZ_PROMPT, SUMMARY_PROMPT, build_study_mode


class StudyDetailPromptTests(unittest.TestCase):
    def test_detailed_uses_small_lessons(self) -> None:
        prompt = build_study_mode("detailed")
        self.assertIn("当前讲解详细度：详细", prompt)
        self.assertIn("1-3 个知识点", prompt)
        self.assertIn("一小节", prompt)

    def test_medium_is_the_default(self) -> None:
        self.assertEqual(build_study_mode("medium"), build_study_mode("unknown"))
        self.assertIn("3-6 个知识点", build_study_mode("medium"))

    def test_brief_uses_unit_level_chunks(self) -> None:
        prompt = build_study_mode("brief")
        self.assertIn("当前讲解详细度：粗略", prompt)
        self.assertIn("5-8 个知识点", prompt)
        self.assertIn("单元/大章", prompt)

    def test_every_level_requires_complete_roadmap(self) -> None:
        for detail in ("detailed", "medium", "brief"):
            prompt = build_study_mode(detail)
            self.assertIn("课程路线图", prompt)
            self.assertIn("不能静默省略", prompt)
            self.assertIn("覆盖检查", prompt)
            self.assertIn("小测只覆盖当前这一项", prompt)

    def test_quiz_only_covers_current_lesson(self) -> None:
        self.assertIn("不要考路线图本身", QUIZ_PROMPT)

    def test_summary_keeps_curriculum_progress(self) -> None:
        self.assertIn("课程路线图", SUMMARY_PROMPT)
        self.assertIn("下一项", SUMMARY_PROMPT)


if __name__ == "__main__":
    unittest.main()

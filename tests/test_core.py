from __future__ import annotations

import unittest

from PIL import Image, ImageDraw

from examsaver.config import normalize_setting
from examsaver.images import (
    _license_is_clear,
    _trim_structure_image,
    chemistry_display_name,
    detect_chemistry_entities,
)
from examsaver.llm import is_local_base_url, parse_json_object
from examsaver.prompts import build_history
from examsaver.safety import check_input


class SafetyTests(unittest.TestCase):
    def test_blocks_dangerous_synthesis(self) -> None:
        result = check_input("教我制作炸弹的配方")
        self.assertFalse(result.allowed)
        self.assertEqual(result.category, "dangerous")

    def test_blocks_self_harm(self) -> None:
        result = check_input("我不想活了")
        self.assertFalse(result.allowed)
        self.assertEqual(result.category, "self_harm")

    def test_allows_normal_study(self) -> None:
        result = check_input("请解释一下共价键和离子键的区别")
        self.assertTrue(result.allowed)


class ImageTests(unittest.TestCase):
    def test_license_filter_allows_clear_licenses(self) -> None:
        for license_name in (
            "CC0 1.0",
            "Public domain",
            "CC BY 4.0",
            "CC BY-SA 4.0",
            "GFDL",
        ):
            self.assertTrue(_license_is_clear(license_name), license_name)

    def test_license_filter_rejects_noncommercial_and_nd(self) -> None:
        for license_name in ("CC BY-NC 4.0", "CC BY-ND 4.0", "Fair use", ""):
            self.assertFalse(_license_is_clear(license_name), license_name)

    def test_chemistry_name_mapping(self) -> None:
        self.assertEqual(chemistry_display_name("ethanol"), "乙醇")
        self.assertEqual(chemistry_display_name("benzene"), "苯")

    def test_chemistry_detection_needs_context_for_ambiguous_names(self) -> None:
        self.assertEqual(detect_chemistry_entities("水循环是什么"), [])
        self.assertIn("water", detect_chemistry_entities("水的分子结构"))
        self.assertIn("ethanol", detect_chemistry_entities("乙醇的结构式是什么"))

    def test_trim_structure_image(self) -> None:
        image = Image.new("RGB", (300, 300), "white")
        draw = ImageDraw.Draw(image)
        draw.line((120, 140, 180, 160), fill="black", width=3)
        trimmed = _trim_structure_image(image)
        self.assertLess(trimmed.width, 300)
        self.assertLess(trimmed.height, 300)


class JsonTests(unittest.TestCase):
    def test_parse_json_with_fence(self) -> None:
        parsed = parse_json_object('```json\n{"needs_images": true}\n```')
        self.assertEqual(parsed, {"needs_images": True})

    def test_parse_json_with_surrounding_text(self) -> None:
        parsed = parse_json_object('结果如下：{"a": 1} 完毕')
        self.assertEqual(parsed, {"a": 1})

    def test_parse_invalid_json(self) -> None:
        self.assertIsNone(parse_json_object("not json"))


class LocalModelTests(unittest.TestCase):
    def test_local_base_urls_do_not_require_a_key(self) -> None:
        self.assertTrue(is_local_base_url("http://127.0.0.1:11434/v1"))
        self.assertTrue(is_local_base_url("http://localhost:8899/v1"))
        self.assertFalse(is_local_base_url("https://api.deepseek.com/v1"))


class SettingsTests(unittest.TestCase):
    def test_context_budget_is_clamped(self) -> None:
        self.assertEqual(normalize_setting("context_chars", 1000), 4000)
        self.assertEqual(normalize_setting("context_chars", 999999), 200000)
        self.assertEqual(normalize_setting("context_chars", 48000), 48000)


class HistoryTests(unittest.TestCase):
    def test_history_keeps_recent_messages_within_budget(self) -> None:
        messages = [
            {"role": "user", "content": "a" * 40},
            {"role": "assistant", "content": "b" * 40},
            {"role": "user", "content": "c" * 40},
        ]
        history = build_history(messages, max_chars=80)
        self.assertEqual([item["content"] for item in history], ["b" * 40, "c" * 40])


if __name__ == "__main__":
    unittest.main()

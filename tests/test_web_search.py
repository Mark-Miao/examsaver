from __future__ import annotations

import unittest

from examsaver.web_search import format_sources, format_web_context


class WebSearchFormatTests(unittest.TestCase):
    def test_context_contains_sources(self) -> None:
        results = [
            {"title": "示例页面", "url": "https://example.com/a", "content": "摘要", "engine": "test"}
        ]
        context = format_web_context(results)
        self.assertIn("示例页面", context)
        self.assertIn("https://example.com/a", context)

    def test_source_links(self) -> None:
        results = [
            {"title": "示例页面", "url": "https://example.com/a", "content": "", "engine": "test"}
        ]
        sources = format_sources(results)
        self.assertIn("[示例页面](https://example.com/a)", sources)


if __name__ == "__main__":
    unittest.main()

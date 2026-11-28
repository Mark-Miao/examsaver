from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from examsaver.scholar_tools.service import (
    check_equivalence,
    render_chart_csv,
)


class SymbolicToolTests(unittest.TestCase):
    def test_equivalent_expressions(self) -> None:
        result = check_equivalence(
            "x**2 - 1", "(x-1)*(x+1)", {"x": {"real": True}}
        )
        self.assertTrue(result["equivalent"])
        self.assertIn("x", result["latex"])

    def test_non_equivalent_expressions(self) -> None:
        result = check_equivalence("x**2", "x", {"x": {"real": True}})
        self.assertFalse(result["equivalent"])


class ChartToolTests(unittest.TestCase):
    def test_chart_is_rendered(self) -> None:
        csv = (
            "Category,Control,Treatment\n"
            "Baseline,0.72,0.78\n"
            "Intervention,0.81,0.89\n"
        )
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "chart.png"
            result = render_chart_csv(
                csv,
                {
                    "chart_type": "bar",
                    "x_column": "Category",
                    "y_columns": "Control,Treatment",
                    "title": "Test",
                },
                output,
            )
            self.assertTrue(output.is_file())
            self.assertEqual(result.chart_type, "bar")
            self.assertGreater(output.stat().st_size, 1000)


if __name__ == "__main__":
    unittest.main()

from __future__ import annotations

import unittest

from examsaver.diagrams import (
    render_circuit_svg,
    render_free_body_svg,
    render_function_svg,
    render_geometry_svg,
    render_molecule_svg,
)
from examsaver.scholar_tools.symbolic_derive import SymbolicError


class FunctionPlotTests(unittest.TestCase):
    def test_renders_svg(self) -> None:
        svg = render_function_svg("sin(x)", -6.28, 6.28, "正弦函数")
        self.assertTrue(svg.startswith("<svg"))
        self.assertIn("<path", svg)
        self.assertIn("正弦函数", svg)

    def test_rejects_invalid_domain(self) -> None:
        with self.assertRaises(SymbolicError):
            render_function_svg("sin(x)", 5, 1)

    def test_rejects_unsafe_expression(self) -> None:
        with self.assertRaises(SymbolicError):
            render_function_svg("__import__('os').system('id')", -1, 1)

    def test_geometry_svg(self) -> None:
        svg = render_geometry_svg(
            {
                "points": {"A": [0, 0], "B": [4, 0], "C": [0, 3]},
                "segments": [["A", "B"], ["B", "C"], ["C", "A"]],
            }
        )
        self.assertIn("<svg", svg)
        self.assertIn("A", svg)

    def test_free_body_svg(self) -> None:
        svg = render_free_body_svg(
            {
                "body": {"width": 2, "height": 1, "label": "m"},
                "forces": [{"label": "G", "angle": -90, "magnitude": 8}],
            }
        )
        self.assertIn("<svg", svg)
        self.assertIn("G", svg)

    def test_circuit_svg(self) -> None:
        svg = render_circuit_svg(
            {
                "components": [
                    {"type": "battery", "value": "6 V"},
                    {"type": "resistor", "value": "2 Ω"},
                ]
            }
        )
        self.assertIn("<svg", svg)
        self.assertIn("2 Ω", svg)

    def test_molecule_svg(self) -> None:
        svg = render_molecule_svg({"smiles": "CCO"})
        self.assertIn("<svg", svg)


if __name__ == "__main__":
    unittest.main()

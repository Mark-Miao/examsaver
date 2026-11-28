# SPDX-License-Identifier: AGPL-3.0-only
"""Safe adapters around the relicensed Scholarime tools."""

from __future__ import annotations

import json
import tempfile
from pathlib import Path
from typing import Any, Mapping

from .scholarly_chart import ChartError, RenderResult, generate_chart
from .symbolic_derive import SymbolicError, run_compute

MAX_RECIPE_BYTES = 2 * 1024 * 1024
MAX_CSV_BYTES = 1 * 1024 * 1024


def compute_recipe(recipe: Mapping[str, Any], timeout: int = 30) -> dict[str, Any]:
    """Run a Scholarime symbolic recipe in its isolated worker."""
    if not isinstance(recipe, Mapping):
        raise SymbolicError("recipe must be a JSON object")
    encoded = json.dumps(dict(recipe), ensure_ascii=False).encode("utf-8")
    if len(encoded) > MAX_RECIPE_BYTES:
        raise SymbolicError("recipe is too large")
    with tempfile.TemporaryDirectory(prefix="examsaver-symbolic-") as temporary:
        path = Path(temporary) / "recipe.json"
        path.write_bytes(encoded)
        return run_compute(path, timeout)


def check_equivalence(
    expression: str,
    expected: str,
    variables: Mapping[str, Any] | None = None,
    timeout: int = 30,
) -> dict[str, Any]:
    """Check whether two symbolic expressions are equivalent."""
    recipe = {
        "version": 1,
        "variables": dict(variables or {}),
        "expression": expression,
        "operations": [{"op": "check_equals", "expression": expected}],
    }
    result = compute_recipe(recipe, timeout=timeout)
    steps = result.get("steps") or []
    equivalent = steps[-1].get("equivalent") if steps else None
    return {
        "equivalent": equivalent,
        "result": result.get("result"),
        "latex": result.get("latex"),
        "steps": steps,
        "warnings": steps[-1].get("warnings", []) if steps else [],
    }


def render_chart_csv(
    csv_text: str,
    options: Mapping[str, Any] | None = None,
    output_path: Path | str | None = None,
) -> RenderResult:
    """Render a Scholarime chart from CSV text and return its metadata."""
    if output_path is None:
        raise ChartError("output_path is required")
    encoded = (csv_text or "").encode("utf-8")
    if not encoded.strip():
        raise ChartError("CSV is empty")
    if len(encoded) > MAX_CSV_BYTES:
        raise ChartError("CSV is too large")
    with tempfile.TemporaryDirectory(prefix="examsaver-chart-") as temporary:
        root = Path(temporary)
        source = root / "data.csv"
        source.write_bytes(encoded)
        destination = Path(output_path).expanduser().resolve()
        command_options = dict(options or {})
        for key in ("y_columns", "legend_labels", "legend_colors"):
            value = command_options.get(key)
            if isinstance(value, str):
                command_options[key] = [
                    item.strip() for item in value.split(",") if item.strip()
                ]
        command_options["output"] = destination
        return generate_chart(source, command_options)

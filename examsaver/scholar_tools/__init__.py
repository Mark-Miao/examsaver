# SPDX-License-Identifier: AGPL-3.0-only
"""AGPL-licensed tools derived from Scholarime.

The original Scholarime modules are relicensed here by the copyright holder.
See PROVENANCE.md for the exact source and license boundary.
"""

from .service import check_equivalence, compute_recipe, render_chart_csv
from .scholarly_chart import (
    ChartConfig,
    ChartData,
    ChartError,
    ChartSeries,
    RenderResult,
    generate_chart,
    render_chart,
)
from .symbolic_derive import (
    SymbolicError,
    compute_markdown,
    run_compute,
    validate_compute_recipe,
    verification_markdown,
)

__all__ = [
    "ChartConfig",
    "ChartData",
    "ChartError",
    "ChartSeries",
    "RenderResult",
    "SymbolicError",
    "check_equivalence",
    "compute_markdown",
    "compute_recipe",
    "generate_chart",
    "render_chart",
    "render_chart_csv",
    "run_compute",
    "validate_compute_recipe",
    "verification_markdown",
]

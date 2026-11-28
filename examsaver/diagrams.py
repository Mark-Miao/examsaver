from __future__ import annotations

import html
import math
from typing import Any

import sympy
from sympy.parsing.sympy_parser import parse_expr, standard_transformations

from .scholar_tools.symbolic_derive import (
    ALLOWED_CONSTANTS,
    ALLOWED_FUNCTIONS,
    SymbolicError,
    _validate_expression_syntax,
)


def _parse_function(expression: str):
    expression = (expression or "").strip()
    if not expression:
        raise SymbolicError("函数表达式不能为空")
    _validate_expression_syntax(expression)
    x = sympy.Symbol("x", real=True)
    globals_: dict[str, Any] = {
        "__builtins__": {},
        "Integer": sympy.Integer,
        "Float": sympy.Float,
        "Rational": sympy.Rational,
    }
    for name in ALLOWED_FUNCTIONS:
        if hasattr(sympy, name):
            globals_[name] = getattr(sympy, name)
    constants = {
        "pi": sympy.pi,
        "E": sympy.E,
        "I": sympy.I,
        "oo": sympy.oo,
    }
    for name in ALLOWED_CONSTANTS:
        if name in constants:
            globals_[name] = constants[name]
    try:
        parsed = parse_expr(
            expression,
            local_dict={"x": x},
            global_dict=globals_,
            transformations=standard_transformations,
            evaluate=True,
        )
    except Exception as exc:
        raise SymbolicError(f"无法解析函数表达式：{exc}") from exc
    if parsed.free_symbols - {x}:
        raise SymbolicError("函数图只支持变量 x")
    return x, parsed


def render_function_svg(
    expression: str,
    x_min: float = -10.0,
    x_max: float = 10.0,
    title: str | None = None,
) -> str:
    x, parsed = _parse_function(expression)
    try:
        x_min = float(x_min)
        x_max = float(x_max)
    except (TypeError, ValueError) as exc:
        raise SymbolicError("定义域必须是数字") from exc
    if not math.isfinite(x_min) or not math.isfinite(x_max) or x_max <= x_min:
        raise SymbolicError("定义域要求 x_min < x_max")
    if abs(x_min) > 1e7 or abs(x_max) > 1e7:
        raise SymbolicError("定义域过大")

    function = sympy.lambdify(x, parsed, modules=["math"])
    samples: list[tuple[float, float]] = []
    steps = 640
    for index in range(steps + 1):
        xv = x_min + (x_max - x_min) * index / steps
        try:
            yv = function(xv)
        except Exception:
            continue
        if isinstance(yv, complex):
            continue
        try:
            yv = float(yv)
        except (TypeError, ValueError):
            continue
        if math.isfinite(yv) and abs(yv) < 1e9:
            samples.append((xv, yv))

    if not samples:
        raise SymbolicError("这个函数在给定定义域内没有可绘制的实数值")

    ys = sorted(value for _, value in samples)
    y_low = ys[max(0, int(len(ys) * 0.02))]
    y_high = ys[min(len(ys) - 1, int(len(ys) * 0.98))]
    if y_high - y_low < 1e-9:
        y_low -= 1
        y_high += 1
    padding = (y_high - y_low) * 0.12
    y_low -= padding
    y_high += padding

    width, height = 900, 520
    left, right, top, bottom = 74, 28, 44, 58
    plot_width = width - left - right
    plot_height = height - top - bottom

    def sx(value: float) -> float:
        return left + (value - x_min) / (x_max - x_min) * plot_width

    def sy(value: float) -> float:
        return top + (y_high - value) / (y_high - y_low) * plot_height

    path_parts: list[str] = []
    drawing = False
    for xv, yv in samples:
        if yv < y_low - (y_high - y_low) * 0.5 or yv > y_high + (y_high - y_low) * 0.5:
            drawing = False
            continue
        command = "L" if drawing else "M"
        path_parts.append(f"{command}{sx(xv):.2f},{sy(yv):.2f}")
        drawing = True

    grid_lines: list[str] = []
    for index in range(6):
        gx = left + plot_width * index / 5
        gy = top + plot_height * index / 5
        grid_lines.append(
            f'<line x1="{gx:.1f}" y1="{top}" x2="{gx:.1f}" y2="{top + plot_height}" '
            'stroke="#e4dfd2" stroke-width="1"/>'
        )
        grid_lines.append(
            f'<line x1="{left}" y1="{gy:.1f}" x2="{left + plot_width}" y2="{gy:.1f}" '
            'stroke="#e4dfd2" stroke-width="1"/>'
        )

    x_ticks: list[str] = []
    for index in range(6):
        value = x_min + (x_max - x_min) * index / 5
        px = left + plot_width * index / 5
        x_ticks.append(
            f'<text x="{px:.1f}" y="{top + plot_height + 22}" text-anchor="middle" '
            f'font-size="11" fill="#7b867e">{value:.3g}</text>'
        )
    y_ticks: list[str] = []
    for index in range(6):
        value = y_high - (y_high - y_low) * index / 5
        py = top + plot_height * index / 5
        y_ticks.append(
            f'<text x="{left - 10}" y="{py + 4:.1f}" text-anchor="end" '
            f'font-size="11" fill="#7b867e">{value:.3g}</text>'
        )

    zero_x = sx(0) if x_min <= 0 <= x_max else None
    zero_y = sy(0) if y_low <= 0 <= y_high else None
    axes: list[str] = []
    if zero_x is not None:
        axes.append(
            f'<line x1="{zero_x:.1f}" y1="{top}" x2="{zero_x:.1f}" y2="{top + plot_height}" '
            'stroke="#9aa39b" stroke-width="1.2"/>'
        )
    if zero_y is not None:
        axes.append(
            f'<line x1="{left}" y1="{zero_y:.1f}" x2="{left + plot_width}" y2="{zero_y:.1f}" '
            'stroke="#9aa39b" stroke-width="1.2"/>'
        )

    safe_title = html.escape(title or f"y = {expression}", quote=True)
    safe_expression = html.escape(expression, quote=True)
    path = " ".join(path_parts) if path_parts else ""

    return f'''<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">
  <rect width="100%" height="100%" fill="#fbf8f1"/>
  <text x="{left}" y="27" font-family="Noto Sans SC, PingFang SC, Microsoft YaHei, sans-serif" font-size="17" font-weight="700" fill="#1f2a24">{safe_title}</text>
  <g>{"".join(grid_lines)}</g>
  <g>{"".join(axes)}</g>
  <path d="{path}" fill="none" stroke="#256b58" stroke-width="2.6" stroke-linecap="round" stroke-linejoin="round"/>
  <g font-family="Noto Sans SC, PingFang SC, Microsoft YaHei, sans-serif">{"".join(x_ticks)}{"".join(y_ticks)}</g>
  <text x="{left + plot_width / 2:.1f}" y="{height - 16}" text-anchor="middle" font-family="Noto Sans SC, PingFang SC, Microsoft YaHei, sans-serif" font-size="11" fill="#7b867e">x</text>
  <text x="16" y="{top + plot_height / 2:.1f}" text-anchor="middle" transform="rotate(-90 16 {top + plot_height / 2:.1f})" font-family="Noto Sans SC, PingFang SC, Microsoft YaHei, sans-serif" font-size="11" fill="#7b867e">y</text>
  <text x="{width - right}" y="{height - 16}" text-anchor="end" font-family="Noto Sans SC, PingFang SC, Microsoft YaHei, sans-serif" font-size="10" fill="#9aa39b">y = {safe_expression}</text>
</svg>'''


def _svg_frame(width: int, height: int, title: str, body: str) -> str:
    safe_title = html.escape(title or "本地图示", quote=True)
    return f'''<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">
  <rect width="100%" height="100%" fill="#fbf8f1"/>
  <text x="42" y="36" font-family="Noto Sans SC, PingFang SC, Microsoft YaHei, sans-serif" font-size="17" font-weight="700" fill="#1f2a24">{safe_title}</text>
  {body}
</svg>'''


def _as_point(value: Any) -> tuple[float, float]:
    if not isinstance(value, (list, tuple)) or len(value) < 2:
        raise SymbolicError("点坐标必须是 [x, y]")
    return float(value[0]), float(value[1])


def render_geometry_svg(spec: dict[str, Any], title: str | None = None) -> str:
    points_raw = spec.get("points") or {}
    if not isinstance(points_raw, dict) or not points_raw:
        raise SymbolicError("几何图至少需要一个点")
    points = {str(name): _as_point(value) for name, value in points_raw.items()}
    segments = spec.get("segments") or []
    circles = spec.get("circles") or []
    angles = spec.get("angles") or []
    xs = [point[0] for point in points.values()]
    ys = [point[1] for point in points.values()]
    for circle in circles:
        center, radius = _circle(circle, points)
        xs.extend([center[0] - radius, center[0] + radius])
        ys.extend([center[1] - radius, center[1] + radius])
    min_x, max_x = min(xs), max(xs)
    min_y, max_y = min(ys), max(ys)
    if max_x - min_x < 1e-6:
        max_x += 1
    if max_y - min_y < 1e-6:
        max_y += 1
    pad = max(max_x - min_x, max_y - min_y) * 0.18 + 0.3
    min_x -= pad
    max_x += pad
    min_y -= pad
    max_y += pad

    width, height = 900, 560
    left, right, top, bottom = 60, 40, 60, 45
    plot_w = width - left - right
    plot_h = height - top - bottom

    def sx(value: float) -> float:
        return left + (value - min_x) / (max_x - min_x) * plot_w

    def sy(value: float) -> float:
        return top + (max_y - value) / (max_y - min_y) * plot_h

    grid: list[str] = []
    for index in range(6):
        gx = left + plot_w * index / 5
        gy = top + plot_h * index / 5
        grid.append(f'<line x1="{gx:.1f}" y1="{top}" x2="{gx:.1f}" y2="{top + plot_h}" stroke="#ece7db" stroke-width="1"/>')
        grid.append(f'<line x1="{left}" y1="{gy:.1f}" x2="{left + plot_w}" y2="{gy:.1f}" stroke="#ece7db" stroke-width="1"/>')

    shapes: list[str] = []
    for segment in segments:
        if not isinstance(segment, (list, tuple)) or len(segment) < 2:
            continue
        a = points.get(str(segment[0])) if isinstance(segment[0], str) else _as_point(segment[0])
        b = points.get(str(segment[1])) if isinstance(segment[1], str) else _as_point(segment[1])
        if not a or not b:
            continue
        shapes.append(
            f'<line x1="{sx(a[0]):.1f}" y1="{sy(a[1]):.1f}" x2="{sx(b[0]):.1f}" y2="{sy(b[1]):.1f}" stroke="#256b58" stroke-width="2.2"/>'
        )
    for circle in circles:
        center, radius = _circle(circle, points)
        shapes.append(
            f'<circle cx="{sx(center[0]):.1f}" cy="{sy(center[1]):.1f}" r="{radius / (max_x - min_x) * plot_w:.1f}" fill="none" stroke="#b96f3d" stroke-width="2"/>'
        )
    for angle in angles:
        if not isinstance(angle, dict):
            continue
        names = angle.get("points") or []
        if not isinstance(names, list) or len(names) != 3:
            continue
        vertex = points.get(str(names[1]))
        p1 = points.get(str(names[0]))
        p2 = points.get(str(names[2]))
        if not vertex or not p1 or not p2:
            continue
        a1 = math.degrees(math.atan2(p1[1] - vertex[1], p1[0] - vertex[0]))
        a2 = math.degrees(math.atan2(p2[1] - vertex[1], p2[0] - vertex[0]))
        start = min(a1, a2)
        end = max(a1, a2)
        if end - start > 180:
            start, end = end, start + 360
        radius = 30
        x1 = sx(vertex[0]) + radius * math.cos(math.radians(start))
        y1 = sy(vertex[1]) - radius * math.sin(math.radians(start))
        x2 = sx(vertex[0]) + radius * math.cos(math.radians(end))
        y2 = sy(vertex[1]) - radius * math.sin(math.radians(end))
        shapes.append(
            f'<path d="M{x1:.1f},{y1:.1f} A{radius},{radius} 0 0 0 {x2:.1f},{y2:.1f}" fill="none" stroke="#7b867e" stroke-width="1.5"/>'
        )
        label = angle.get("label")
        if label:
            mid = math.radians((start + end) / 2)
            shapes.append(
                f'<text x="{sx(vertex[0]) + (radius + 16) * math.cos(mid):.1f}" y="{sy(vertex[1]) - (radius + 16) * math.sin(mid) + 4:.1f}" text-anchor="middle" font-size="11" fill="#7b867e">{html.escape(str(label))}</text>'
            )

    labels: list[str] = []
    show_labels = spec.get("labels", True)
    if show_labels:
        for name, point in points.items():
            labels.append(
                f'<circle cx="{sx(point[0]):.1f}" cy="{sy(point[1]):.1f}" r="3" fill="#1f2a24"/>'
                f'<text x="{sx(point[0]) + 7:.1f}" y="{sy(point[1]) - 7:.1f}" font-size="13" font-weight="600" fill="#1f2a24">{html.escape(name)}</text>'
            )

    return _svg_frame(
        width,
        height,
        title or "几何图",
        f'<g>{"".join(grid)}</g><g>{"".join(shapes)}</g><g>{"".join(labels)}</g>',
    )


def _circle(circle: Any, points: dict[str, tuple[float, float]]) -> tuple[tuple[float, float], float]:
    if not isinstance(circle, dict):
        raise SymbolicError("circle 必须是对象")
    center_raw = circle.get("center")
    center = points.get(str(center_raw)) if isinstance(center_raw, str) else _as_point(center_raw)
    if not center:
        raise SymbolicError("circle.center 必须是已知点或坐标")
    return center, abs(float(circle.get("radius", 1)))


def render_free_body_svg(spec: dict[str, Any], title: str | None = None) -> str:
    body = spec.get("body") or {"width": 3, "height": 1.5, "label": "m"}
    width, height = 900, 560
    cx, cy = 450, 300
    body_w = max(60.0, float(body.get("width", 3)) * 40)
    body_h = max(40.0, float(body.get("height", 1.5)) * 40)
    forces = spec.get("forces") or []
    shapes: list[str] = [
        '<defs><marker id="arrow" markerWidth="10" markerHeight="10" refX="8" refY="3" orient="auto"><path d="M0,0 L0,6 L9,3 z" fill="#b96f3d"/></marker></defs>',
        '<line x1="60" y1="480" x2="840" y2="480" stroke="#b9b1a1" stroke-width="2"/>',
        f'<rect x="{cx - body_w / 2:.1f}" y="{cy - body_h / 2:.1f}" width="{body_w:.1f}" height="{body_h:.1f}" rx="8" fill="#dcebe4" stroke="#256b58" stroke-width="2.2"/>',
        f'<text x="{cx}" y="{cy + 5}" text-anchor="middle" font-size="15" font-weight="700" fill="#174d3f">{html.escape(str(body.get("label", "m")))}</text>',
    ]
    for index, force in enumerate(forces):
        if not isinstance(force, dict):
            continue
        angle = math.radians(float(force.get("angle", 0)))
        magnitude = abs(float(force.get("magnitude", 1)))
        length = 70 + min(120, magnitude * 12)
        ox = cx + float(force.get("x", 0)) * 40
        oy = cy - float(force.get("y", 0)) * 40
        ex = ox + length * math.cos(angle)
        ey = oy - length * math.sin(angle)
        shapes.append(
            f'<line x1="{ox:.1f}" y1="{oy:.1f}" x2="{ex:.1f}" y2="{ey:.1f}" stroke="#b96f3d" stroke-width="2.4" marker-end="url(#arrow)"/>'
        )
        lx = ex + 12 * math.cos(angle)
        ly = ey - 12 * math.sin(angle) + 4
        label = str(force.get("label") or f"F{index + 1}")
        shapes.append(
            f'<text x="{lx:.1f}" y="{ly:.1f}" text-anchor="middle" font-size="13" font-weight="650" fill="#8f4f28">{html.escape(label)}</text>'
        )
    return _svg_frame(width, height, title or "受力图", "".join(shapes))


def _wire(x1: float, y1: float, x2: float, y2: float) -> str:
    return f'<line x1="{x1:.1f}" y1="{y1:.1f}" x2="{x2:.1f}" y2="{y2:.1f}" stroke="#1f2a24" stroke-width="2.2"/>'


def _circuit_symbol(kind: str, value: str, x: float, y: float) -> str:
    kind = kind.lower()
    parts: list[str] = []
    if kind == "battery":
        parts.append(f'<line x1="{x - 10}" y1="{y - 22}" x2="{x - 10}" y2="{y + 22}" stroke="#1f2a24" stroke-width="3"/>')
        parts.append(f'<line x1="{x + 10}" y1="{y - 13}" x2="{x + 10}" y2="{y + 13}" stroke="#1f2a24" stroke-width="3"/>')
    elif kind == "resistor":
        points = [f"{x - 34:.1f},{y:.1f}"]
        for step in range(6):
            px = x - 28 + step * 11
            py = y - 11 if step % 2 == 0 else y + 11
            points.append(f"{px:.1f},{py:.1f}")
        points.append(f"{x + 34:.1f},{y:.1f}")
        parts.append(f'<polyline points="{" ".join(points)}" fill="none" stroke="#1f2a24" stroke-width="2.2"/>')
    elif kind == "lamp":
        parts.append(f'<circle cx="{x}" cy="{y}" r="22" fill="none" stroke="#1f2a24" stroke-width="2.2"/>')
        parts.append(f'<line x1="{x - 15}" y1="{y - 15}" x2="{x + 15}" y2="{y + 15}" stroke="#1f2a24" stroke-width="2"/>')
        parts.append(f'<line x1="{x - 15}" y1="{y + 15}" x2="{x + 15}" y2="{y - 15}" stroke="#1f2a24" stroke-width="2"/>')
    elif kind == "switch":
        parts.append(f'<circle cx="{x - 20}" cy="{y}" r="3" fill="#1f2a24"/>')
        parts.append(f'<circle cx="{x + 20}" cy="{y}" r="3" fill="#1f2a24"/>')
        parts.append(f'<line x1="{x - 20}" y1="{y}" x2="{x + 16}" y2="{y - 22}" stroke="#1f2a24" stroke-width="2.2"/>')
    elif kind in {"ammeter", "voltmeter"}:
        letter = "A" if kind == "ammeter" else "V"
        parts.append(f'<circle cx="{x}" cy="{y}" r="21" fill="#fbf8f1" stroke="#1f2a24" stroke-width="2.2"/>')
        parts.append(f'<text x="{x}" y="{y + 5}" text-anchor="middle" font-size="13" font-weight="700" fill="#1f2a24">{letter}</text>')
    else:
        parts.append(f'<rect x="{x - 26}" y="{y - 16}" width="52" height="32" rx="5" fill="#f4f0e6" stroke="#1f2a24" stroke-width="1.6"/>')
        parts.append(f'<text x="{x}" y="{y + 4}" text-anchor="middle" font-size="10" fill="#46544c">{html.escape(kind[:8])}</text>')
    if value:
        parts.append(f'<text x="{x}" y="{y + 42}" text-anchor="middle" font-size="11" fill="#7b867e">{html.escape(value)}</text>')
    return "".join(parts)


def render_circuit_svg(spec: dict[str, Any], title: str | None = None) -> str:
    components = spec.get("components") or []
    if not isinstance(components, list):
        raise SymbolicError("circuit.components 必须是数组")
    width, height = 900, 430
    top = 150
    bottom = 300
    left = 100
    right = 800
    shapes = [_wire(left, top, left, bottom), _wire(left, bottom, right, bottom), _wire(right, bottom, right, top)]
    count = max(1, len(components))
    segment = (right - left) / count
    if not components:
        shapes.append(_wire(left, top, right, top))
    else:
        widths = {"battery": 10, "resistor": 34, "lamp": 22, "switch": 20, "ammeter": 21, "voltmeter": 21}
        centers = [left + segment * index + segment / 2 for index in range(count)]
        halves = []
        for component in components:
            kind = str(component.get("type") or "box") if isinstance(component, dict) else "box"
            halves.append(widths.get(kind.lower(), 26))
        shapes.append(_wire(left, top, centers[0] - halves[0], top))
        for index, component in enumerate(components):
            if not isinstance(component, dict):
                continue
            kind = str(component.get("type") or "box")
            value = str(component.get("value") or "")
            shapes.append(_circuit_symbol(kind, value, centers[index], top))
            if index < count - 1:
                shapes.append(
                    _wire(centers[index] + halves[index], top, centers[index + 1] - halves[index + 1], top)
                )
        shapes.append(_wire(centers[-1] + halves[-1], top, right, top))
    return _svg_frame(width, height, title or "串联电路图", "".join(shapes))


def render_molecule_svg(spec: dict[str, Any], title: str | None = None) -> str:
    smiles = str(spec.get("smiles") or "").strip()
    if not smiles:
        raise SymbolicError("请提供 SMILES")
    try:
        from rdkit import Chem
        from rdkit.Chem.Draw import rdMolDraw2D

        molecule = Chem.MolFromSmiles(smiles)
        if molecule is None:
            raise SymbolicError("无法解析这个 SMILES")
        drawer = rdMolDraw2D.MolDraw2DSVG(720, 520)
        drawer.drawOptions().addStereoAnnotation = True
        drawer.DrawMolecule(molecule)
        drawer.FinishDrawing()
        svg = drawer.GetDrawingText()
        return svg
    except SymbolicError:
        raise
    except Exception as exc:
        raise SymbolicError(f"分子结构生成失败：{str(exc)[:200]}") from exc


def render_diagram(kind: str, spec: dict[str, Any], title: str | None = None) -> str:
    if not isinstance(spec, dict):
        raise SymbolicError("图示 spec 必须是 JSON 对象")
    if kind == "geometry":
        return render_geometry_svg(spec, title)
    if kind == "free_body":
        return render_free_body_svg(spec, title)
    if kind == "circuit":
        return render_circuit_svg(spec, title)
    if kind == "molecule":
        return render_molecule_svg(spec, title)
    raise SymbolicError("不支持的图示类型")

"""Two small chart functions that write SVG text, so the audit plots need no plotting library.

Colours are the Okabe-Ito set, which stays readable with the common kinds of colour blindness.
Every function returns a string; the caller writes the file.
"""

import math
from collections.abc import Callable
from html import escape

COLOURS = ("#0072B2", "#E69F00", "#009E73", "#CC79A7", "#56B4E9", "#D55E00")
WIDTH, HEIGHT = 720, 400
LEFT, RIGHT, TOP, BOTTOM = 70, 20, 40, 60


def _text(x: float, y: float, content: str, size: int = 11, anchor: str = "middle", extra: str = "") -> str:
    attrs = f'x="{x:.1f}" y="{y:.1f}" text-anchor="{anchor}" font-size="{size}" font-family="sans-serif"'
    return f"<text {attrs} {extra}>{escape(content)}</text>"


def nice_range(low: float, high: float) -> tuple[float, float]:
    """Widen a range slightly so lines do not touch the frame. A flat range gets a unit of width."""
    if high == low:
        high, low = high + 1, low - 1
    pad = (high - low) * 0.05
    return low - pad, high + pad


def _frame(title: str, x_label: str, y_label: str) -> list[str]:
    svg = f'xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {WIDTH} {HEIGHT}" role="img"'
    middle = (TOP + HEIGHT - BOTTOM) / 2
    return [
        f'<svg {svg} aria-label="{escape(title)}">',
        f'<rect width="{WIDTH}" height="{HEIGHT}" fill="white"/>',
        _text(WIDTH / 2, 24, title, 16),
        _text((LEFT + WIDTH - RIGHT) / 2, HEIGHT - 10, x_label, 12),
        _text(0, 0, y_label, 12, extra=f'transform="translate(16 {middle}) rotate(-90)"'),
        f'<rect x="{LEFT}" y="{TOP}" width="{WIDTH - LEFT - RIGHT}" height="{HEIGHT - TOP - BOTTOM}"'
        ' fill="none" stroke="#999"/>',
    ]


def round_ticks(low: float, high: float, target: int = 5) -> list[float]:
    """Tick values at 1, 2 or 5 times a power of ten that lie inside [low, high]."""
    raw = (high - low) / target
    power = 10 ** math.floor(math.log10(raw))
    step = next(m * power for m in (1, 2, 5, 10) if m * power >= raw)
    first = math.ceil(low / step - 1e-9)
    return [round(i * step, 12) for i in range(first, math.floor(high / step + 1e-9) + 1)]


def _y_axis(y_low: float, y_high: float) -> tuple[list[str], Callable[[float], float]]:
    def to_y(value: float) -> float:
        return HEIGHT - BOTTOM - (value - y_low) / (y_high - y_low) * (HEIGHT - TOP - BOTTOM)

    parts = []
    for value in round_ticks(y_low, y_high):
        y = to_y(value)
        parts.append(f'<line x1="{LEFT}" x2="{WIDTH - RIGHT}" y1="{y:.1f}" y2="{y:.1f}" stroke="#eee"/>')
        parts.append(_text(LEFT - 6, y + 4, f"{value:g}", anchor="end"))
    return parts, to_y


def _legend(names: list[str]) -> list[str]:
    parts = []
    for i, name in enumerate(names):
        x = LEFT + 10 + i * 150
        parts.append(
            f'<rect x="{x}" y="{TOP + 8}" width="12" height="12" fill="{COLOURS[i % len(COLOURS)]}"/>'
        )
        parts.append(
            f'<text x="{x + 18}" y="{TOP + 18}" font-size="12" font-family="sans-serif">{escape(name)}</text>'
        )
    return parts


def line_chart(
    x_labels: list[str],
    series: dict[str, list[float]],
    title: str,
    x_label: str,
    y_label: str,
    bands: dict[str, tuple[list[float], list[float]]] | None = None,
    y_range: tuple[float, float] | None = None,
) -> str:
    """Lines over categories on the x axis. `bands` maps a series name to (low, high) lists."""
    bands = bands or {}
    values = [v for s in series.values() for v in s] + [v for lo, hi in bands.values() for v in (*lo, *hi)]
    y_low, y_high = y_range or nice_range(min(values), max(values))
    parts = _frame(title, x_label, y_label)
    axis, to_y = _y_axis(y_low, y_high)
    parts += axis
    n = len(x_labels)

    def to_x(i: int) -> float:
        return LEFT + (i + 0.5) / n * (WIDTH - LEFT - RIGHT)

    every = max(1, n // 12)
    for i, label in enumerate(x_labels):
        if i % every == 0:
            parts.append(_text(to_x(i), HEIGHT - BOTTOM + 16, label))
    for index, (name, ys) in enumerate(series.items()):
        colour = COLOURS[index % len(COLOURS)]
        if name in bands:
            low, high = bands[name]
            top = [f"{to_x(i):.1f},{to_y(v):.1f}" for i, v in enumerate(high)]
            bottom = [f"{to_x(i):.1f},{to_y(v):.1f}" for i, v in reversed(list(enumerate(low)))]
            parts.append(f'<polygon points="{" ".join(top + bottom)}" fill="{colour}" fill-opacity="0.2"/>')
        points = " ".join(f"{to_x(i):.1f},{to_y(v):.1f}" for i, v in enumerate(ys))
        parts.append(f'<polyline points="{points}" fill="none" stroke="{colour}" stroke-width="2"/>')
    parts += _legend(list(series))
    return "\n".join(parts + ["</svg>"])


def bar_chart(
    x_labels: list[str],
    values: list[float],
    title: str,
    x_label: str,
    y_label: str,
    intervals: list[tuple[float, float]] | None = None,
) -> str:
    """One bar per category, up or down from zero. `intervals` draws a (low, high) line on each bar."""
    ends = [0.0, *values, *(v for pair in intervals or [] for v in pair)]
    top, bottom = max(ends), min(ends)
    y_low, y_high = bottom * 1.05, top * 1.05 if top > bottom else 1.0
    parts = _frame(title, x_label, y_label)
    axis, to_y = _y_axis(y_low, y_high)
    parts += axis
    n = len(x_labels)
    slot = (WIDTH - LEFT - RIGHT) / n
    every = max(1, n // 12)
    for i, (label, value) in enumerate(zip(x_labels, values, strict=True)):
        x = LEFT + i * slot
        box = f'x="{x + slot * 0.1:.1f}" y="{to_y(max(value, 0)):.1f}" width="{slot * 0.8:.1f}"'
        parts.append(f'<rect {box} height="{abs(to_y(0) - to_y(value)):.1f}" fill="{COLOURS[0]}"/>')
        if intervals:
            low, high = intervals[i]
            middle = f'x1="{x + slot / 2:.1f}" x2="{x + slot / 2:.1f}"'
            parts.append(f'<line {middle} y1="{to_y(low):.1f}" y2="{to_y(high):.1f}" stroke="#000"/>')
        if i % every == 0:
            parts.append(_text(x + slot / 2, HEIGHT - BOTTOM + 16, label))
    return "\n".join(parts + ["</svg>"])

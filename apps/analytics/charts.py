"""Server-rendered SVG geometry for the analytics pages.

Charts are plain SVG built from these coordinates, so the application needs no
chart library, no CDN and no network access. The module is pure geometry: it
knows nothing about Django, templates or HTTP.

Values stay ``Decimal`` (money never becomes a float); only pixel coordinates
are floats, and they are rounded for stable markup. Empty series produce
``has_data=False`` so templates can show an explained empty state instead of an
invented chart.
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from typing import Optional, Sequence, Tuple

ZERO = Decimal("0")


@dataclass(frozen=True)
class ChartPoint:
    x: float
    y: float
    value: Decimal


@dataclass(frozen=True)
class LineChart:
    width: float
    height: float
    zero_y: float
    line_path: str
    area_path: str
    points: Tuple[ChartPoint, ...]
    low: Decimal
    high: Decimal
    has_data: bool


@dataclass(frozen=True)
class Bar:
    label: str
    value: Decimal
    x: float
    y: float
    width: float
    height: float
    positive: bool


@dataclass(frozen=True)
class BarChart:
    width: float
    height: float
    zero_y: float
    bars: Tuple[Bar, ...]
    max_abs: Decimal
    has_data: bool


def _round(value: float) -> float:
    return round(value, 2)


def line_chart(
    values: Sequence[Decimal],
    *,
    width: float = 640,
    height: float = 180,
    padding: float = 16,
) -> LineChart:
    """A single-series line with the zero line always inside the plot.

    The zero baseline is included in the value range, so a profitable curve and
    a losing curve are visually comparable and neither is cropped.
    """
    series = [Decimal(value) for value in values]
    if not series:
        return LineChart(
            width=width,
            height=height,
            zero_y=height - padding,
            line_path="",
            area_path="",
            points=(),
            low=ZERO,
            high=ZERO,
            has_data=False,
        )

    inner_width = width - 2 * padding
    inner_height = height - 2 * padding
    low = min(series + [ZERO])
    high = max(series + [ZERO])
    span = high - low
    middle = padding + inner_height / 2

    def y_for(value: Decimal) -> float:
        if span == ZERO:
            return middle
        return padding + float((high - value) / span) * inner_height

    count = len(series)
    step = inner_width / (count - 1) if count > 1 else 0.0
    points = [
        ChartPoint(
            x=_round(padding + index * step),
            y=_round(y_for(value)),
            value=value,
        )
        for index, value in enumerate(series)
    ]

    if count == 1:
        # One point cannot form a line; draw it as a flat segment so the
        # template still shows a readable chart instead of an empty box.
        points = [points[0], ChartPoint(x=_round(width - padding), y=points[0].y, value=series[0])]

    zero_y = _round(y_for(ZERO))
    line_path = "M " + " L ".join(f"{point.x},{point.y}" for point in points)
    last_x = points[-1].x
    first_x = points[0].x
    area_path = f"{line_path} L {last_x},{zero_y} L {first_x},{zero_y} Z"

    return LineChart(
        width=width,
        height=height,
        zero_y=zero_y,
        line_path=line_path,
        area_path=area_path,
        points=tuple(points),
        low=low,
        high=high,
        has_data=True,
    )


def bar_chart(
    entries: Sequence[Tuple[str, Decimal]],
    *,
    width: float = 640,
    height: float = 170,
    padding: float = 16,
    gap_ratio: float = 0.34,
) -> BarChart:
    """Zero-centred bars, used for per-period realised P&L.

    Positive bars rise from the zero line, negative bars hang below it. When all
    values share a sign the zero line sits on the opposite edge, so the bars stay
    large enough to read.
    """
    rows = [(str(label), Decimal(value)) for label, value in entries]
    if not rows:
        return BarChart(
            width=width,
            height=height,
            zero_y=height - padding,
            bars=(),
            max_abs=ZERO,
            has_data=False,
        )

    inner_width = width - 2 * padding
    inner_height = height - 2 * padding
    highest = max([value for _, value in rows] + [ZERO])
    lowest = min([value for _, value in rows] + [ZERO])
    span = highest - lowest
    max_abs = max(abs(highest), abs(lowest))

    def y_for(value: Decimal) -> float:
        if span == ZERO:
            return padding + inner_height / 2
        return padding + float((highest - value) / span) * inner_height

    zero_y = y_for(ZERO)
    slot = inner_width / len(rows)
    bar_width = slot * (1 - gap_ratio)

    bars = []
    for index, (label, value) in enumerate(rows):
        value_y = y_for(value)
        top = min(zero_y, value_y)
        bars.append(
            Bar(
                label=label,
                value=value,
                x=_round(padding + index * slot + (slot - bar_width) / 2),
                y=_round(top),
                width=_round(bar_width),
                height=_round(abs(zero_y - value_y)),
                positive=value >= ZERO,
            )
        )

    return BarChart(
        width=width,
        height=height,
        zero_y=_round(zero_y),
        bars=tuple(bars),
        max_abs=max_abs,
        has_data=True,
    )


def period_entries(groups, limit: Optional[int] = None) -> Sequence[Tuple[str, Decimal]]:
    """``(label, net P&L)`` pairs from a period breakdown, oldest first."""
    entries = [(group.label, group.metrics.overall.net_pnl) for group in groups]
    if limit is not None and len(entries) > limit:
        entries = entries[-limit:]
    return entries

"""Small shared value objects for analytics results.

Every calculated metric carries its sample size and, when it is unavailable, a
human-readable reason. Analytics never returns a bare `None` without saying why.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import timedelta
from decimal import Decimal
from typing import Optional, Union

MetricValue = Union[Decimal, int, timedelta]


@dataclass(frozen=True)
class Metric:
    value: Optional[MetricValue]
    sample_size: int = 0
    reason: str = ""

    @property
    def available(self) -> bool:
        return self.value is not None


def rate(
    numerator: int,
    denominator: int,
    *,
    reason: str,
    sample_size: Optional[int] = None,
) -> Metric:
    """A 0–1 rate, or an explained absence when the denominator is zero."""
    if denominator <= 0:
        return Metric(None, sample_size if sample_size is not None else 0, reason)
    return Metric(
        Decimal(numerator) / Decimal(denominator),
        denominator if sample_size is None else sample_size,
    )

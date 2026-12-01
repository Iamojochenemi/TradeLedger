"""Presentation filters for the analytics pages.

Formatting lives here rather than in templates so currency amounts, rates and
durations are rendered identically everywhere and stay ``Decimal``-safe.
"""

from datetime import timedelta
from decimal import Decimal

from django import template

register = template.Library()

KINDS = ("money", "signed_money", "percent", "ratio", "r", "number", "duration")


def _decimal(value):
    if isinstance(value, Decimal):
        return value
    return Decimal(str(value))


@register.filter
def money(value, places=2):
    """``1234.5`` → ``1,234.50``. An absent value is an em dash, never zero."""
    if value is None:
        return "—"
    return f"{_decimal(value):,.{int(places)}f}"


@register.filter
def signed_money(value, places=2):
    if value is None:
        return "—"
    amount = _decimal(value)
    text = f"{amount:,.{int(places)}f}"
    return f"+{text}" if amount > 0 else text


@register.filter
def percent(value, places=1):
    """A stored 0–1 rate → ``63.5%``."""
    if value is None:
        return "—"
    return f"{_decimal(value) * 100:.{int(places)}f}%"


@register.filter
def ratio(value, places=2):
    if value is None:
        return "—"
    return f"{_decimal(value):,.{int(places)}f}"


@register.filter
def r_multiple(value):
    if value is None:
        return "—"
    return f"{_decimal(value):.2f}R"


@register.filter
def number(value):
    if value is None:
        return "—"
    amount = _decimal(value)
    if amount == amount.to_integral_value():
        return f"{int(amount):,}"
    return f"{amount:,.2f}"


@register.filter
def duration(value):
    """A ``timedelta`` as a compact human duration."""
    if value is None:
        return "—"
    if not isinstance(value, timedelta):
        return str(value)
    total_minutes = int(value.total_seconds() // 60)
    if total_minutes <= 0:
        return "< 1m"
    days, remainder = divmod(total_minutes, 60 * 24)
    hours, minutes = divmod(remainder, 60)
    parts = []
    if days:
        parts.append(f"{days}d")
    if hours:
        parts.append(f"{hours}h")
    if minutes and not days:
        parts.append(f"{minutes}m")
    return " ".join(parts) or "< 1m"


def format_value(value, kind="number"):
    if value is None:
        return "—"
    if kind == "money":
        return money(value)
    if kind == "signed_money":
        return signed_money(value)
    if kind == "percent":
        return percent(value)
    if kind == "ratio":
        return ratio(value)
    if kind == "r":
        return r_multiple(value)
    if kind == "duration":
        return duration(value)
    return number(value)


@register.filter
def metric_value(metric, kind="number"):
    """Format a ``Metric`` value, or an em dash when it is unavailable."""
    if metric is None:
        return "—"
    return format_value(getattr(metric, "value", metric), kind)


@register.filter
def is_negative(value):
    if value is None:
        return False
    if isinstance(value, timedelta):
        return value.total_seconds() < 0
    return _decimal(value) < 0


@register.filter
def value_class(value):
    """CSS class for a signed money/total cell."""
    if value is None:
        return ""
    if is_negative(value):
        return "is-negative"
    if _decimal(value) > 0:
        return "is-positive"
    return ""

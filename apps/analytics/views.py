"""Dashboard and analytics pages.

Views only parse filters, call the verified analytics services and shape a
little presentation data. No metric is recalculated here.
"""

from __future__ import annotations

from datetime import timedelta
from typing import Dict, Iterable
from urllib.parse import urlencode

from django.utils import timezone
from django.views.generic import TemplateView

from apps.accounts.models import TradingAccount
from apps.analytics.charts import bar_chart, line_chart, period_entries
from apps.analytics.forms import AnalyticsFilterForm
from apps.analytics.services.behaviour import analyse_behaviour
from apps.analytics.services.performance import (
    analyse_performance_by_currency,
    evaluate_trades,
    load_trades,
)
from apps.journal.models import Trade, TradeEvent

RECENT_TRADE_LIMIT = 8
PERIOD_BAR_LIMIT = 12


def _effective(form: AnalyticsFilterForm) -> Dict:
    if form.is_bound:
        return form.selected_values()
    return {"account": None, "start": None, "end": None, "granularity": "month"}


def _date_bounds(form: AnalyticsFilterForm):
    if form.is_bound and form.is_valid():
        return form.date_bounds()
    return None, None


def _presets(account, granularity):
    """Quick ranges as plain URLs, so a filtered view stays bookmarkable."""
    today = timezone.localdate()
    options = [
        ("All time", None, None),
        ("Last 30 days", today - timedelta(days=29), today),
        ("This month", today.replace(day=1), today),
        ("This year", today.replace(month=1, day=1), today),
    ]
    links = []
    for label, start, end in options:
        params = {}
        if account is not None:
            params["account"] = account.pk
        if start is not None:
            params["start"] = start.isoformat()
        if end is not None:
            params["end"] = end.isoformat()
        if granularity != "month":
            params["granularity"] = granularity
        links.append({"label": label, "query": urlencode(params)})
    return links


def _sections(rows, granularity):
    """One section per account currency; currencies are never blended."""
    reports = analyse_performance_by_currency(rows, period=granularity)
    sections = []
    for currency, report in reports.items():
        if report.sample.closed_trades == 0:
            # Nothing was closed in this currency, so there is no performance
            # to show. An all-zero table would look like a real result.
            continue
        sections.append(
            {
                "currency": currency,
                "report": report,
                "equity": line_chart(
                    [point.cumulative for point in report.equity_curve]
                ),
                "period_bars": bar_chart(
                    period_entries(report.by_period.groups, limit=PERIOD_BAR_LIMIT)
                ),
                "bar_count": min(len(report.by_period.groups), PERIOD_BAR_LIMIT),
                "period_total": len(report.by_period.groups),
            }
        )
    return sections


def _labelled(counts, choices, limit=None):
    rows = []
    for key, count in counts.items():
        try:
            label = choices(key).label
        except (ValueError, KeyError):
            label = str(key).replace("_", " ").title()
        rows.append({"label": label, "count": count})
    rows.sort(key=lambda row: (-row["count"], row["label"]))
    if limit is not None:
        rows = rows[:limit]
    return rows


def _with_bars(rows):
    """Add a bar width (percent of the largest count) for CSS bar lists."""
    if not rows:
        return rows
    largest = max(row["count"] for row in rows) or 1
    for row in rows:
        row["bar"] = round(row["count"] * 100 / largest)
    return rows


def _distribution(rows, total):
    for row in rows:
        row["bar"] = round(row["count"] * 100 / total) if total else 0
    return rows


def _recent_rows(rows: Iterable[Trade], limit: int = RECENT_TRADE_LIMIT):
    evaluated = evaluate_trades(rows)
    evaluated.sort(
        key=lambda row: (row.close_time or row.trade.created_at, row.trade.pk or 0),
        reverse=True,
    )
    recent = []
    for row in evaluated[:limit]:
        state = row.financials.state
        recent.append(
            {
                "trade": row.trade,
                "state": state,
                "close_time": row.close_time,
                "open_volume": row.financials.open_volume,
                "net_pnl": row.financials.net_pnl if row.financials.is_closed else None,
                "closed": row.financials.is_closed,
            }
        )
    return recent


class FilteredAnalyticsView(TemplateView):
    """Shared filter parsing and analytics context for the three pages."""

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        form = AnalyticsFilterForm(self.request.GET or None)
        context["filter_form"] = form
        context["filter_invalid"] = form.is_bound and not form.is_valid()
        if context["filter_invalid"]:
            context["sections"] = []
            context["rows"] = []
            return context

        values = _effective(form)
        start_at, end_at = _date_bounds(form)
        context["selected"] = values
        context["presets"] = _presets(values["account"], values["granularity"])
        context["granularity"] = values["granularity"]
        context["has_accounts"] = TradingAccount.objects.exists()

        rows = list(
            load_trades(
                account=values["account"],
                start=start_at,
                end=end_at,
                by="activity",
            )
        )
        context["rows"] = rows
        context["sections"] = _sections(rows, values["granularity"])
        return context


class DashboardView(FilteredAnalyticsView):
    """The landing page: current performance, trend and process discipline."""

    template_name = "analytics/dashboard.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        if context.get("filter_invalid"):
            return context

        rows = context["rows"]
        behaviour = analyse_behaviour(rows)
        mistake_rows = _with_bars(
            _labelled(behaviour.mistake_counts, TradeEvent.MistakeType, limit=5)
        )
        context.update(
            behaviour=behaviour,
            mistake_rows=mistake_rows,
            intervention_rows=_labelled(
                behaviour.intervention_counts, TradeEvent.EventType
            ),
            emotion_rows=_distribution(
                _labelled(behaviour.entry_emotion_counts, Trade.EntryEmotion),
                behaviour.total_trades,
            ),
            recent_rows=_recent_rows(rows),
        )
        return context


class AnalyticsOverviewView(FilteredAnalyticsView):
    """Full performance report: every KPI and every breakdown."""

    template_name = "analytics/analytics.html"


class BehaviourView(FilteredAnalyticsView):
    """Process-quality analytics, deliberately separated from profits."""

    template_name = "analytics/behaviour.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        if context.get("filter_invalid"):
            return context

        behaviour = analyse_behaviour(context["rows"])
        context.update(
            behaviour=behaviour,
            mistake_rows=_with_bars(
                _labelled(behaviour.mistake_counts, TradeEvent.MistakeType)
            ),
            intervention_rows=_with_bars(
                _labelled(behaviour.intervention_counts, TradeEvent.EventType)
            ),
            emotion_rows=_distribution(
                _labelled(behaviour.entry_emotion_counts, Trade.EntryEmotion),
                behaviour.total_trades,
            ),
            exit_reason_rows=_distribution(
                _labelled(behaviour.exit_reason_counts, Trade.ExitReason),
                behaviour.total_trades,
            ),
            confidence_rows=_distribution(
                [
                    {"label": f"Confidence {key}", "count": count}
                    for key, count in behaviour.confidence_counts.items()
                ],
                behaviour.total_trades,
            ),
        )
        return context

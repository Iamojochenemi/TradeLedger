"""Views for manual trade journaling: planning, executing, reviewing, correcting."""

from datetime import timedelta
from urllib.parse import urlencode

from django.contrib import messages
from django.core.exceptions import ValidationError
from django.core.paginator import Paginator
from django.db.models import Q
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.generic import DetailView, TemplateView

from apps.analytics.services.financial import calculate_trade_financials
from apps.journal.forms import (
    ExecutedTradeForm,
    ManualExecutionForm,
    TradeFilterForm,
    TradePlanForm,
    TradeReviewForm,
    add_form_errors,
    split_trade_fields,
)
from apps.journal.models import Trade, TradeExecution
from apps.journal.services import (
    add_manual_execution,
    attachment_groups,
    cancel_trade,
    create_trade,
    delete_manual_execution,
    derive_lifecycle,
    log_executed_trade,
    update_manual_execution,
    update_trade,
    update_trade_review,
)
from apps.journal.services.journaling import IMPORTED_EXECUTION_ERROR

def _trade_presets(params):
    """Quick journal date ranges that keep every other active filter.

    Each link is a plain URL, so a ranged list stays bookmarkable and the
    preset itself never becomes hidden view state.
    """
    today = timezone.localdate()
    options = (
        ("Today", today, today),
        ("7 days", today - timedelta(days=6), today),
        ("30 days", today - timedelta(days=29), today),
        ("90 days", today - timedelta(days=89), today),
        ("This month", today.replace(day=1), today),
        ("This year", today.replace(month=1, day=1), today),
        ("All time", None, None),
    )
    base = params.copy()
    base.pop("page", None)
    links = []
    for label, start, end in options:
        query = base.copy()
        query.pop("start", None)
        query.pop("end", None)
        if start is not None:
            query["start"] = start.isoformat()
            query["end"] = end.isoformat()
        links.append(
            {
                "label": label,
                "query": urlencode(query),
                "is_active": (
                    (query.get("start"), query.get("end"))
                    == (params.get("start"), params.get("end"))
                ),
            }
        )
    return links


def _trade_queryset():
    """A fresh queryset per request.

    A module-level queryset would be evaluated and cached on first use, so later
    requests would keep serving the first result set.
    """
    return Trade.objects.select_related("account", "setup").prefetch_related(
        "executions"
    )


def _execution_defaults(trade, lifecycle):
    """Pre-fill direction and classification from the current position.

    An open position defaults to an exit in the opposite direction; a flat trade
    defaults to a new entry in the planned direction. The user can override both
    for a netting reversal.
    """
    if lifecycle.position.open_volume > 0:
        classification = TradeExecution.EntryClassification.OUT
        # Close the position that is actually open, not the planned direction:
        # after a netting reversal the two are opposite.
        direction = (
            TradeExecution.DealDirection.SELL
            if lifecycle.position.net_volume > 0
            else TradeExecution.DealDirection.BUY
        )
    else:
        classification = TradeExecution.EntryClassification.IN
        direction = trade.direction
    return {
        "entry_classification": classification,
        "deal_direction": direction,
        "executed_at": timezone.now(),
    }


PAGE_SIZE = 25
SEARCH_FIELDS = (
    "symbol",
    "account__name",
    "setup__name",
    "entry_reason",
    "reflection",
    "lessons_learned",
    "executions__external_deal_ticket",
)


class TradeListView(TemplateView):
    """The journal listing: search, filters, sorting and pagination.

    Lifecycle state is derived per trade, so the state filter runs in Python
    after the SQL filters. The journal is personal-scale, and paginating the
    filtered rows keeps the page count honest instead of filtering one page.
    """

    template_name = "journal/trade_list.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        form = TradeFilterForm(self.request.GET or None)
        # An unbound form is not invalid; it simply applies no restrictions.
        filters_invalid = form.is_bound and not form.is_valid()
        rows = []

        if not filters_invalid:
            # An unbound form supplies no values, so nothing is filtered.
            cleaned = form.cleaned_data if form.is_bound else {}
            trades = _trade_queryset()

            if cleaned.get("q"):
                query = cleaned["q"]
                condition = Q()
                for field in SEARCH_FIELDS:
                    condition |= Q(**{f"{field}__icontains": query})
                trades = trades.filter(condition).distinct()
            if cleaned.get("account"):
                trades = trades.filter(account=cleaned["account"])
            if cleaned.get("setup"):
                trades = trades.filter(setup=cleaned["setup"])
            if cleaned.get("direction"):
                trades = trades.filter(direction=cleaned["direction"])
            if cleaned.get("start"):
                trades = trades.filter(created_at__date__gte=cleaned["start"])
            if cleaned.get("end"):
                trades = trades.filter(created_at__date__lte=cleaned["end"])

            trades = trades.order_by(cleaned.get("sort") or "-created_at", "-pk")

            wanted_state = cleaned.get("state")
            for trade in trades:
                lifecycle = derive_lifecycle(trade, trade.executions.all())
                if wanted_state and lifecycle.state.value != wanted_state:
                    continue
                rows.append(
                    {
                        "trade": trade,
                        "lifecycle": lifecycle,
                        "financials": calculate_trade_financials(
                            trade, trade.executions.all()
                        ),
                    }
                )

        paginator = Paginator(rows, PAGE_SIZE)
        page_obj = paginator.get_page(self.request.GET.get("page"))

        sort = form.sort_value
        context.update(
            filter_form=form,
            filters_invalid=filters_invalid,
            filters_active=form.is_filtered,
            selected=form.selected_values(),
            presets=_trade_presets(self.request.GET),
            sort=sort,
            # Clicking the active column reverses it instead of repeating itself.
            next_date_sort="created_at" if sort == "-created_at" else "-created_at",
            next_symbol_sort="-symbol" if sort == "symbol" else "symbol",
            next_account_sort=(
                "-account__name" if sort == "account__name" else "account__name"
            ),
            active_filter_count=sum(
                1
                for name in ("q", "account", "setup", "direction", "state", "start", "end")
                if self.request.GET.get(name)
            ),
            rows=page_obj.object_list,
            page_obj=page_obj,
            paginator=paginator,
            total_count=paginator.count,
        )
        return context


class TradeDetailView(DetailView):
    template_name = "journal/trade_detail.html"
    context_object_name = "trade"

    def get_queryset(self):
        return _trade_queryset()

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        trade = self.object
        executions = list(trade.executions.all())
        lifecycle = derive_lifecycle(trade, executions)
        context.update(
            executions=executions,
            events=list(trade.events.all()),
            attachment_groups=attachment_groups(trade),
            lifecycle=lifecycle,
            financials=calculate_trade_financials(trade, executions),
            can_cancel=not executions and trade.status != Trade.Status.CANCELLED,
        )
        return context


def create_planned_trade(request):
    if request.method == "POST":
        form = TradePlanForm(request.POST)
        if form.is_valid():
            trade_fields, _ = split_trade_fields(form.cleaned_data)
            try:
                trade = create_trade(**trade_fields)
            except ValidationError as exc:
                add_form_errors(form, exc)
            else:
                messages.success(
                    request, f'Planned trade "{trade.symbol} {trade.direction}" created.'
                )
                return redirect("trades:trade_detail", pk=trade.pk)
    else:
        form = TradePlanForm()

    return render(
        request,
        "journal/trade_form.html",
        {"form": form, "mode": "planned"},
    )


def create_executed_trade(request):
    if request.method == "POST":
        form = ExecutedTradeForm(request.POST)
        if form.is_valid():
            trade_fields, execution_fields = split_trade_fields(
                form.cleaned_data, ExecutedTradeForm.EXECUTION_FIELD_NAMES
            )
            execution_fields["deal_direction"] = trade_fields["direction"]
            execution_fields["entry_classification"] = (
                TradeExecution.EntryClassification.IN
            )
            try:
                trade = log_executed_trade(
                    trade_fields=trade_fields,
                    execution_fields=execution_fields,
                )
            except ValidationError as exc:
                add_form_errors(form, exc)
            else:
                messages.success(
                    request, f'Executed trade "{trade.symbol} {trade.direction}" recorded.'
                )
                return redirect("trades:trade_detail", pk=trade.pk)
    else:
        form = ExecutedTradeForm()

    return render(
        request,
        "journal/trade_form.html",
        {"form": form, "mode": "executed"},
    )


def edit_trade(request, pk):
    trade = get_object_or_404(_trade_queryset(), pk=pk)
    if request.method == "POST":
        form = TradePlanForm(request.POST, instance=trade)
        if form.is_valid():
            try:
                trade = update_trade(trade, **form.cleaned_data)
            except ValidationError as exc:
                add_form_errors(form, exc)
            else:
                messages.success(request, f'Trade "{trade.symbol} {trade.direction}" saved.')
                return redirect("trades:trade_detail", pk=trade.pk)
    else:
        form = TradePlanForm(instance=trade)

    return render(
        request,
        "journal/trade_form.html",
        {"form": form, "trade": trade, "mode": "edit"},
    )


def review_trade(request, pk):
    trade = get_object_or_404(_trade_queryset(), pk=pk)
    if request.method == "POST":
        form = TradeReviewForm(request.POST, instance=trade)
        if form.is_valid():
            try:
                update_trade_review(trade, **form.cleaned_data)
            except ValidationError as exc:
                add_form_errors(form, exc)
            else:
                messages.success(request, "Post-trade review saved.")
                return redirect("trades:trade_detail", pk=trade.pk)
    else:
        form = TradeReviewForm(instance=trade)

    return render(
        request,
        "journal/trade_review.html",
        {"form": form, "trade": trade, "lifecycle": derive_lifecycle(trade)},
    )


def cancel_trade_view(request, pk):
    trade = get_object_or_404(_trade_queryset(), pk=pk)
    lifecycle = derive_lifecycle(trade, trade.executions.all())

    # The service refuses both cases; refusing here as well keeps an impossible
    # confirmation page from being shown at all.
    if trade.status == Trade.Status.CANCELLED:
        messages.info(request, "This trade is already cancelled.")
        return redirect("trades:trade_detail", pk=trade.pk)
    if lifecycle.position.entry_count or lifecycle.position.exit_count:
        messages.error(
            request, "A trade with executions cannot be cancelled; close it instead."
        )
        return redirect("trades:trade_detail", pk=trade.pk)

    if request.method == "POST":
        try:
            cancel_trade(trade)
        except ValidationError as exc:
            messages.error(request, " ".join(exc.messages))
        else:
            messages.success(request, "Trade cancelled.")
        return redirect("trades:trade_detail", pk=trade.pk)

    return render(
        request,
        "journal/trade_cancel.html",
        {"trade": trade, "lifecycle": lifecycle},
    )


def add_execution(request, pk):
    trade = get_object_or_404(_trade_queryset(), pk=pk)
    lifecycle = derive_lifecycle(trade, trade.executions.all())

    if trade.status == Trade.Status.CANCELLED:
        messages.error(request, "A cancelled trade cannot receive executions.")
        return redirect("trades:trade_detail", pk=trade.pk)

    if request.method == "POST":
        form = ManualExecutionForm(request.POST)
        if form.is_valid():
            try:
                add_manual_execution(trade, **form.cleaned_data)
            except ValidationError as exc:
                add_form_errors(form, exc)
            else:
                messages.success(request, "Execution recorded.")
                return redirect("trades:trade_detail", pk=trade.pk)
    else:
        form = ManualExecutionForm(initial=_execution_defaults(trade, lifecycle))

    return render(
        request,
        "journal/execution_form.html",
        {"trade": trade, "form": form, "lifecycle": lifecycle},
    )


def edit_execution(request, pk, execution_pk):
    trade = get_object_or_404(_trade_queryset(), pk=pk)
    execution = get_object_or_404(trade.executions, pk=execution_pk)

    if execution.source != TradeExecution.Source.MANUAL:
        messages.error(request, IMPORTED_EXECUTION_ERROR)
        return redirect("trades:trade_detail", pk=trade.pk)

    if request.method == "POST":
        form = ManualExecutionForm(request.POST, instance=execution)
        if form.is_valid():
            try:
                update_manual_execution(execution, **form.cleaned_data)
            except ValidationError as exc:
                add_form_errors(form, exc)
            else:
                messages.success(request, "Execution saved.")
                return redirect("trades:trade_detail", pk=trade.pk)
    else:
        form = ManualExecutionForm(instance=execution)

    return render(
        request,
        "journal/execution_form.html",
        {
            "trade": trade,
            "form": form,
            "execution": execution,
            "lifecycle": derive_lifecycle(trade),
        },
    )


def delete_execution(request, pk, execution_pk):
    trade = get_object_or_404(_trade_queryset(), pk=pk)
    execution = get_object_or_404(trade.executions, pk=execution_pk)

    if execution.source != TradeExecution.Source.MANUAL:
        messages.error(request, IMPORTED_EXECUTION_ERROR)
        return redirect("trades:trade_detail", pk=trade.pk)

    if request.method == "POST":
        try:
            delete_manual_execution(execution)
        except ValidationError as exc:
            messages.error(
                request,
                "This execution cannot be deleted: " + " ".join(exc.messages),
            )
        else:
            messages.success(request, "Execution deleted.")
        return redirect("trades:trade_detail", pk=trade.pk)

    return render(
        request,
        "journal/execution_delete.html",
        {"trade": trade, "execution": execution},
    )

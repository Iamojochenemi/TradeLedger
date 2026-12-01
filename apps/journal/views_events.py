"""Views for trade events and image attachments."""

from django.contrib import messages
from django.core.exceptions import ValidationError
from django.shortcuts import get_object_or_404, redirect, render

from apps.journal.forms import TradeAttachmentForm, TradeEventForm, add_form_errors
from apps.journal.services import (
    create_trade_attachment,
    create_trade_event,
    delete_trade_attachment,
)
from apps.journal.views_trades import _trade_queryset


def add_event(request, pk):
    trade = get_object_or_404(_trade_queryset(), pk=pk)

    if request.method == "POST":
        form = TradeEventForm(request.POST)
        if form.is_valid():
            data = form.cleaned_data
            try:
                create_trade_event(
                    trade,
                    event_type=data["event_type"],
                    occurred_at=data["occurred_at"],
                    previous_value=data["previous_value"],
                    new_value=data["new_value"],
                    mistake_type=data["mistake_type"],
                    note=data["note"],
                )
            except ValidationError as exc:
                add_form_errors(form, exc)
            else:
                messages.success(request, "Event recorded.")
                return redirect("trades:trade_detail", pk=trade.pk)
    else:
        form = TradeEventForm()

    return render(
        request,
        "journal/event_form.html",
        {"trade": trade, "form": form},
    )


def add_attachment(request, pk):
    trade = get_object_or_404(_trade_queryset(), pk=pk)

    if request.method == "POST":
        form = TradeAttachmentForm(request.POST, request.FILES)
        if form.is_valid():
            try:
                create_trade_attachment(
                    trade,
                    form.cleaned_data["file"],
                    stage=form.cleaned_data["stage"],
                    caption=form.cleaned_data["caption"],
                )
            except ValidationError as exc:
                add_form_errors(form, exc)
            else:
                messages.success(request, "Image attached.")
                return redirect("trades:trade_detail", pk=trade.pk)
    else:
        form = TradeAttachmentForm()

    return render(
        request,
        "journal/attachment_form.html",
        {"trade": trade, "form": form},
    )


def delete_attachment(request, pk, attachment_pk):
    trade = get_object_or_404(_trade_queryset(), pk=pk)
    attachment = get_object_or_404(trade.attachments, pk=attachment_pk)

    if request.method == "POST":
        delete_trade_attachment(attachment)
        messages.success(request, "Attachment deleted.")
        return redirect("trades:trade_detail", pk=trade.pk)

    return render(
        request,
        "journal/attachment_delete.html",
        {"trade": trade, "attachment": attachment},
    )

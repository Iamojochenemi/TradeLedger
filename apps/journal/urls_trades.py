"""URL configuration for manual trade journaling."""

from django.urls import path

from apps.journal import views_events, views_trades

app_name = "trades"

urlpatterns = [
    path("", views_trades.TradeListView.as_view(), name="trade_list"),
    path("new/planned/", views_trades.create_planned_trade, name="trade_plan_create"),
    path("new/executed/", views_trades.create_executed_trade, name="trade_executed_create"),
    path("<int:pk>/", views_trades.TradeDetailView.as_view(), name="trade_detail"),
    path("<int:pk>/edit/", views_trades.edit_trade, name="trade_update"),
    path("<int:pk>/review/", views_trades.review_trade, name="trade_review"),
    path("<int:pk>/cancel/", views_trades.cancel_trade_view, name="trade_cancel"),
    path(
        "<int:pk>/executions/add/",
        views_trades.add_execution,
        name="execution_create",
    ),
    path(
        "<int:pk>/executions/<int:execution_pk>/edit/",
        views_trades.edit_execution,
        name="execution_update",
    ),
    path(
        "<int:pk>/executions/<int:execution_pk>/delete/",
        views_trades.delete_execution,
        name="execution_delete",
    ),
    path("<int:pk>/events/add/", views_events.add_event, name="event_create"),
    path(
        "<int:pk>/attachments/add/",
        views_events.add_attachment,
        name="attachment_create",
    ),
    path(
        "<int:pk>/attachments/<int:attachment_pk>/delete/",
        views_events.delete_attachment,
        name="attachment_delete",
    ),
]

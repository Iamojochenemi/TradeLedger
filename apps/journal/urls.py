"""URL configuration for setup management.

Trade, execution, event and attachment URLs live in ``apps.journal.urls_trades``.
"""

from django.urls import path

from apps.journal import views

app_name = "journal"

urlpatterns = [
    path("", views.SetupListView.as_view(), name="setup_list"),
    path("new/", views.SetupCreateView.as_view(), name="setup_create"),
    path("<int:pk>/edit/", views.SetupUpdateView.as_view(), name="setup_update"),
    path("<int:pk>/toggle/", views.toggle_setup, name="setup_toggle"),
]

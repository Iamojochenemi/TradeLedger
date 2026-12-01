"""URL configuration for trading account management."""

from django.urls import path

from apps.accounts import views

app_name = "accounts"

urlpatterns = [
    path("", views.AccountListView.as_view(), name="list"),
    path("new/", views.AccountCreateView.as_view(), name="create"),
    path("<int:pk>/edit/", views.AccountUpdateView.as_view(), name="update"),
    path("<int:pk>/toggle/", views.toggle_account, name="toggle"),
]

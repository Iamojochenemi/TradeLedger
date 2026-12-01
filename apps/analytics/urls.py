"""URL configuration for the dashboard and analytics pages."""

from django.urls import path

from apps.analytics import views

app_name = "analytics"

urlpatterns = [
    path("", views.DashboardView.as_view(), name="dashboard"),
    path("analytics/", views.AnalyticsOverviewView.as_view(), name="overview"),
    path("analytics/behaviour/", views.BehaviourView.as_view(), name="behaviour"),
]

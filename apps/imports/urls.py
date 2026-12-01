"""URL configuration for imports: upload, parse, preview and commit."""

from django.urls import path

from apps.imports import views

app_name = "imports"

urlpatterns = [
    path("", views.ImportListView.as_view(), name="list"),
    path("upload/", views.upload_import, name="upload"),
    path(
        "<int:batch_pk>/parse/",
        views.parse_import_batch,
        name="parse",
    ),
    path(
        "<int:batch_pk>/sample/",
        views.download_parse_sample,
        name="sample",
    ),
    path(
        "<int:batch_pk>/preview/",
        views.preview_import_batch,
        name="preview",
    ),
    path(
        "<int:batch_pk>/commit/",
        views.commit_import_batch,
        name="commit",
    ),
    path(
        "<int:batch_pk>/",
        views.ImportBatchDetailView.as_view(),
        name="detail",
    ),
]

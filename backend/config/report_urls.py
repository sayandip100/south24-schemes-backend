from django.urls import path
from reporting.report_views import ReportEntryListView, ReportExportView, ReportSummaryView

urlpatterns = [
    path("reports/summary/", ReportSummaryView.as_view()),
    path("reports/entries/", ReportEntryListView.as_view()),
    path("reports/schemes/", ReportEntryListView.as_view(module="SCHEMES")),
    path("reports/major-works/", ReportEntryListView.as_view(module="MAJOR_WORKS")),
    path("reports/export/", ReportExportView.as_view()),
    path("reports/schemes/export/", ReportExportView.as_view(module="SCHEMES")),
    path("reports/major-works/export/", ReportExportView.as_view(module="MAJOR_WORKS")),
]

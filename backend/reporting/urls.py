from django.urls import path, register_converter

from config.id_converters import (SchemeIDConverter, ProjectIDConverter, EntryIDConverter, VersionIDConverter, PeriodIDConverter)
from . import views

register_converter(SchemeIDConverter, 'encrypted_scheme')
register_converter(ProjectIDConverter, 'encrypted_project')
register_converter(EntryIDConverter, 'encrypted_entry')
register_converter(VersionIDConverter, 'encrypted_version')
register_converter(PeriodIDConverter, 'encrypted_period')

urlpatterns = [
    path("my/schemes/", views.AssignedSchemeListView.as_view()),
    path("my/schemes/<encrypted_scheme:scheme_id>/form/", views.AssignedSchemeFormView.as_view()),
    path("my/major-works/form/", views.MajorWorksFormView.as_view()),
    path("my/major-works/projects/", views.ProjectListCreateView.as_view()),
    path("my/major-works/projects/<encrypted_project:project_id>/", views.ProjectDetailView.as_view()),
    path("my/reporting-periods/", views.UserPeriodListView.as_view()),
    path("my/entries/", views.EntryListCreateView.as_view()),
    path("my/entries/<encrypted_entry:entry_id>/", views.EntryDetailView.as_view()),
    path("admin/form-versions/", views.AdminFormVersionListView.as_view()),
    path("admin/form-versions/<encrypted_version:version_id>/activate/", views.AdminActivateFormView.as_view()),
    path("admin/reporting-periods/", views.AdminPeriodListCreateView.as_view()),
    path("admin/reporting-periods/<encrypted_period:period_id>/", views.AdminPeriodDetailView.as_view()),
    path("admin/entries/", views.AdminEntryListView.as_view()),
]

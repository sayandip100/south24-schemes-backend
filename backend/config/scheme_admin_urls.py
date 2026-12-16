from django.urls import path, register_converter

from dynamic_forms import admin_views as forms
from schemes.admin_views import SchemeDetailView, SchemeListCreateView
from .id_converters import FieldIDConverter, SchemeIDConverter, TemplateIDConverter, VersionIDConverter

register_converter(SchemeIDConverter, "admin_scheme")
register_converter(TemplateIDConverter, "admin_template")
register_converter(VersionIDConverter, "admin_version")
register_converter(FieldIDConverter, "admin_field")

urlpatterns = [
    path("schemes/", SchemeListCreateView.as_view()),
    path("schemes/<admin_scheme:scheme_id>/", SchemeDetailView.as_view()),
    path("form-templates/", forms.TemplateListCreateView.as_view()),
    path("form-templates/<admin_template:template_id>/", forms.TemplateDetailView.as_view()),
    path("form-templates/<admin_template:template_id>/versions/", forms.VersionCreateView.as_view()),
    path("form-versions/", forms.VersionListView.as_view()),
    path("form-versions/<admin_version:version_id>/", forms.VersionDetailView.as_view()),
    path("form-versions/<admin_version:version_id>/clone/", forms.VersionCloneView.as_view()),
    path("form-versions/<admin_version:version_id>/activate/", forms.VersionActivateView.as_view()),
    path("form-versions/<admin_version:version_id>/fields/", forms.FieldListCreateView.as_view()),
    path("form-versions/<admin_version:version_id>/reorder-fields/", forms.ReorderFieldsView.as_view()),
    path("form-fields/<admin_field:field_id>/", forms.FieldDetailView.as_view()),
]

from django.urls import include, path, register_converter

from accounts.admin_views import (
    AccountDetailView, AccountListCreateView, AssignmentDetailView,
    AssignmentListCreateView, ResetAccountPasswordView,
)
from organizations.admin_views import (
    DepartmentDetailView, DepartmentListCreateView, UnitDetailView, UnitListCreateView,
)
from .id_converters import DepartmentIDConverter, UnitIDConverter, UserIDConverter, AssignmentIDConverter

register_converter(DepartmentIDConverter, "encrypted_department")
register_converter(UnitIDConverter, "encrypted_unit")
register_converter(UserIDConverter, "encrypted_user")
register_converter(AssignmentIDConverter, "encrypted_assignment")

urlpatterns = [
    path("", include("config.report_urls")),
    path("", include("config.scheme_admin_urls")),
    path("departments/", DepartmentListCreateView.as_view()),
    path("departments/<encrypted_department:department_id>/", DepartmentDetailView.as_view()),
    path("units/", UnitListCreateView.as_view()),
    path("units/<encrypted_unit:unit_id>/", UnitDetailView.as_view()),
    path("accounts/", AccountListCreateView.as_view()),
    path("accounts/<encrypted_user:user_id>/", AccountDetailView.as_view()),
    path("accounts/<encrypted_user:user_id>/reset-password/", ResetAccountPasswordView.as_view()),
    path("assignments/", AssignmentListCreateView.as_view()),
    path("assignments/<encrypted_assignment:assignment_id>/", AssignmentDetailView.as_view()),
]

from django.db.models import Count, Q
from django.shortcuts import get_object_or_404

from accounts.admin_services import save_department, save_unit
from config.api import api_response
from reporting.views import AdminAPIView, paginated
from .admin_serializers import (
    DepartmentFilterSerializer, DepartmentReadSerializer, DepartmentWriteSerializer,
    UnitFilterSerializer, UnitReadSerializer, UnitWriteSerializer,
)
from .models import Department, OrganizationalUnit


def validated(serializer_class, data, partial=False):
    serializer = serializer_class(data=data, partial=partial)
    serializer.is_valid(raise_exception=True)
    return serializer.validated_data


def departments():
    return Department.objects.annotate(unit_count=Count("units", distinct=True), scheme_count=Count("schemes", distinct=True)).order_by("name", "id")


def units():
    return OrganizationalUnit.objects.select_related("department").order_by("department__name", "name", "id")


def common_filters(queryset, filters, search_fields):
    filters = dict(filters)
    filters.pop("page", None)
    query = filters.pop("q", "")
    if query:
        condition = Q()
        for field in search_fields:
            condition |= Q(**{f"{field}__icontains": query})
        queryset = queryset.filter(condition)
    return queryset.filter(**filters)


class DepartmentListCreateView(AdminAPIView):
    def get(self, request):
        filters = validated(DepartmentFilterSerializer, request.query_params)
        queryset = common_filters(departments(), filters, ["name", "code"])
        return paginated(request, queryset, lambda obj: DepartmentReadSerializer(obj).data, "Departments retrieved successfully")

    def post(self, request):
        pk = save_department(validated(DepartmentWriteSerializer, request.data))
        return api_response("Department created successfully", DepartmentReadSerializer(departments().get(pk=pk)).data, status_code=201)


class DepartmentDetailView(AdminAPIView):
    def get(self, request, department_id):
        return api_response("Department retrieved successfully", DepartmentReadSerializer(get_object_or_404(departments(), pk=department_id)).data)

    def patch(self, request, department_id):
        pk = save_department(validated(DepartmentWriteSerializer, request.data, partial=True), department_id)
        return api_response("Department updated successfully", DepartmentReadSerializer(departments().get(pk=pk)).data)

    def delete(self, request, department_id):
        pk = save_department({"is_active": False}, department_id)
        return api_response("Department deactivated successfully", DepartmentReadSerializer(departments().get(pk=pk)).data)


class UnitListCreateView(AdminAPIView):
    def get(self, request):
        filters = validated(UnitFilterSerializer, request.query_params)
        queryset = common_filters(units(), filters, ["name", "code", "department__name"])
        return paginated(request, queryset, lambda obj: UnitReadSerializer(obj).data, "Units retrieved successfully")

    def post(self, request):
        pk = save_unit(validated(UnitWriteSerializer, request.data))
        return api_response("Unit created successfully", UnitReadSerializer(units().get(pk=pk)).data, status_code=201)


class UnitDetailView(AdminAPIView):
    def get(self, request, unit_id):
        return api_response("Unit retrieved successfully", UnitReadSerializer(get_object_or_404(units(), pk=unit_id)).data)

    def patch(self, request, unit_id):
        pk = save_unit(validated(UnitWriteSerializer, request.data, partial=True), unit_id)
        return api_response("Unit updated successfully", UnitReadSerializer(units().get(pk=pk)).data)

    def delete(self, request, unit_id):
        pk = save_unit({"is_active": False}, unit_id)
        return api_response("Unit deactivated successfully", UnitReadSerializer(units().get(pk=pk)).data)

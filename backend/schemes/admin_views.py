from django.shortcuts import get_object_or_404

from config.api import api_response
from organizations.admin_views import common_filters, validated
from reporting.views import AdminAPIView, paginated
from .admin_serializers import SchemeFilterSerializer, SchemeReadSerializer, SchemeUpdateSerializer, SchemeWriteSerializer
from .admin_services import save_scheme
from .models import Scheme


def schemes():
    return Scheme.objects.select_related("department", "form_template").prefetch_related("form_template__versions").order_by("department__name", "name", "id")


class SchemeListCreateView(AdminAPIView):
    def get(self, request):
        filters = validated(SchemeFilterSerializer, request.query_params)
        queryset = common_filters(schemes(), filters, ["code", "name", "department__name"])
        return paginated(request, queryset, lambda obj: SchemeReadSerializer(obj).data, "Schemes retrieved successfully")

    def post(self, request):
        pk = save_scheme(validated(SchemeWriteSerializer, request.data))
        return api_response("Scheme created successfully", SchemeReadSerializer(schemes().get(pk=pk)).data, status_code=201)


class SchemeDetailView(AdminAPIView):
    def get(self, request, scheme_id):
        return api_response("Scheme retrieved successfully", SchemeReadSerializer(get_object_or_404(schemes(), pk=scheme_id)).data)

    def patch(self, request, scheme_id):
        pk = save_scheme(validated(SchemeUpdateSerializer, request.data, partial=True), scheme_id)
        return api_response("Scheme updated successfully", SchemeReadSerializer(schemes().get(pk=pk)).data)

    def delete(self, request, scheme_id):
        pk = save_scheme({"is_active": False}, scheme_id)
        return api_response("Scheme deactivated successfully", SchemeReadSerializer(schemes().get(pk=pk)).data)

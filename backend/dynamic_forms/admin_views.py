from django.db.models import Count, Prefetch
from django.shortcuts import get_object_or_404

from config.api import api_response
from config.public_ids import encrypt_id
from organizations.admin_views import common_filters, validated
from reporting.services import form_definition
from reporting.views import AdminAPIView, paginated
from .admin_serializers import (
    EmptySerializer, FieldWriteSerializer, ReorderFieldsSerializer,
    TemplateCreateSerializer, TemplateFilterSerializer, TemplateUpdateSerializer,
    VersionCreateSerializer, VersionFilterSerializer,
)
from .admin_services import (
    activate_version, create_template, create_version, delete_field, delete_version,
    reorder_fields, save_field, update_template,
)
from .models import FormField, FormTemplate, FormVersion


def versions():
    return FormVersion.objects.select_related("template__scheme__department").order_by("template_id", "-version_number")


def templates():
    return FormTemplate.objects.select_related("scheme").prefetch_related(
        Prefetch("versions", queryset=FormVersion.objects.annotate(field_count=Count("fields")).order_by("-version_number"))
    ).order_by("name", "id")


def template_data(template):
    return {
        "id": encrypt_id(template.pk, "template"), "name": template.name,
        "kind": template.kind, "scheme_id": template.scheme_id, "is_active": template.is_active,
        "created_at": template.created_at, "updated_at": template.updated_at,
        "versions": [{"form_version_id": version.pk, "version_number": version.version_number, "status": version.status, "field_count": version.field_count} for version in template.versions.all()],
    }


from reporting.money import monetary_metadata


def field_data(field):
    return {
        "id": encrypt_id(field.pk, "field"), "form_version_id": field.version_id,
        **monetary_metadata(field),
        **{attribute: getattr(field, attribute) for attribute in [
            "key", "label", "data_type", "unit", "required", "display_order", "help_text",
            "options", "validation_rules", "measurement_basis",
        ]},
    }


class TemplateListCreateView(AdminAPIView):
    def get(self, request):
        filters = validated(TemplateFilterSerializer, request.query_params)
        queryset = common_filters(templates(), filters, ["name", "scheme__name"])
        return paginated(request, queryset, template_data, "Form templates retrieved successfully")

    def post(self, request):
        pk = create_template(validated(TemplateCreateSerializer, request.data))
        return api_response("Form template created successfully", template_data(templates().get(pk=pk)), status_code=201)


class TemplateDetailView(AdminAPIView):
    def get(self, request, template_id):
        return api_response("Form template retrieved successfully", template_data(get_object_or_404(templates(), pk=template_id)))

    def patch(self, request, template_id):
        pk = update_template(template_id, validated(TemplateUpdateSerializer, request.data))
        return api_response("Form template updated successfully", template_data(templates().get(pk=pk)))

    def delete(self, request, template_id):
        pk = update_template(template_id, {"is_active": False})
        return api_response("Form template deactivated successfully", template_data(templates().get(pk=pk)))


class VersionListView(AdminAPIView):
    def get(self, request):
        filters = dict(validated(VersionFilterSerializer, request.query_params))
        filters.pop("page", None)
        for key in ("scheme_id", "kind"):
            if key in filters:
                filters[f"template__{key}"] = filters.pop(key)
        return paginated(request, versions().filter(**filters), form_definition, "Form versions retrieved successfully")


class VersionDetailView(AdminAPIView):
    def get(self, request, version_id):
        return api_response("Form version retrieved successfully", form_definition(get_object_or_404(versions(), pk=version_id)))

    def delete(self, request, version_id):
        delete_version(version_id)
        return api_response("Draft form version deleted successfully")


class VersionCreateView(AdminAPIView):
    def post(self, request, template_id):
        payload = validated(VersionCreateSerializer, request.data)
        pk = create_version(template_id, payload.get("source_version_id"))
        return api_response("Draft form version created successfully", form_definition(versions().get(pk=pk)), status_code=201)


class VersionCloneView(AdminAPIView):
    def post(self, request, version_id):
        validated(EmptySerializer, request.data)
        source = get_object_or_404(FormVersion, pk=version_id)
        pk = create_version(source.template_id, source.pk)
        return api_response("Form version cloned as draft", form_definition(versions().get(pk=pk)), status_code=201)


class VersionActivateView(AdminAPIView):
    def post(self, request, version_id):
        validated(EmptySerializer, request.data)
        pk = activate_version(version_id)
        return api_response("Form configuration activated successfully", form_definition(versions().get(pk=pk)))


class FieldListCreateView(AdminAPIView):
    def get(self, request, version_id):
        version = get_object_or_404(FormVersion, pk=version_id)
        return api_response("Parameters retrieved successfully", [field_data(field) for field in version.fields.all()])

    def post(self, request, version_id):
        pk = save_field(version_id, validated(FieldWriteSerializer, request.data))
        return api_response("Parameter created successfully", field_data(FormField.objects.get(pk=pk)), status_code=201)


class FieldDetailView(AdminAPIView):
    def get(self, request, field_id):
        return api_response("Parameter retrieved successfully", field_data(get_object_or_404(FormField, pk=field_id)))

    def patch(self, request, field_id):
        field = get_object_or_404(FormField, pk=field_id)
        pk = save_field(field.version_id, validated(FieldWriteSerializer, request.data, partial=True), field_id)
        return api_response("Parameter updated successfully", field_data(FormField.objects.get(pk=pk)))

    def delete(self, request, field_id):
        delete_field(field_id)
        return api_response("Draft parameter deleted successfully")


class ReorderFieldsView(AdminAPIView):
    def post(self, request, version_id):
        payload = validated(ReorderFieldsSerializer, request.data)
        pk = reorder_fields(version_id, payload["field_ids"])
        return api_response("Parameter order updated successfully", form_definition(versions().get(pk=pk)))

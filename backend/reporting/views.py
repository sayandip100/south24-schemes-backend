from django.db import IntegrityError, transaction
from django.db.models import Prefetch
from django.shortcuts import get_object_or_404
from rest_framework.pagination import PageNumberPagination
from rest_framework.permissions import IsAuthenticated
from rest_framework.views import APIView

from config.api import api_response
from dynamic_forms.models import FormTemplate, FormVersion
from organizations.reporting_areas import AREA_GROUPS
from .models import DataEntry, MajorWorkProject, ReportingPeriod
from .permissions import IsApplicationAdmin, IsDataEntryUser
from .scheme_areas import AREA_SCHEME_CODES
from .serializers import (
    EntryCreateSerializer, EntryFilterSerializer, EntryUpdateSerializer,
    PeriodCreateSerializer, PeriodSerializer, PeriodUpdateSerializer,
    ProjectCreateSerializer, SchemeFilterSerializer,
)
from .services import (
    Conflict, assigned_schemes, assigned_units, entry_data, form_definition,
    form_version_for, project_data, require_module, resolve_unit, save_entry,
    user_entries, validate_configuration,
)


def validated(serializer_class, data):
    serializer = serializer_class(data=data)
    serializer.is_valid(raise_exception=True)
    return serializer.validated_data


def paginated(request, queryset, serialize, message):
    paginator = PageNumberPagination()
    paginator.page_size = 50
    page = paginator.paginate_queryset(queryset, request)
    return api_response(message, {
        "count": paginator.page.paginator.count,
        "next": paginator.get_next_link(), "previous": paginator.get_previous_link(),
        "results": [serialize(item) for item in page],
    })


class UserAPIView(APIView):
    permission_classes = [IsAuthenticated, IsDataEntryUser]

    def finalize_response(self, request, response, *args, **kwargs):
        response = super().finalize_response(request, response, *args, **kwargs)
        response["Cache-Control"] = "no-store"
        return response


class AdminAPIView(APIView):
    permission_classes = [IsAuthenticated, IsApplicationAdmin]

    def finalize_response(self, request, response, *args, **kwargs):
        response = super().finalize_response(request, response, *args, **kwargs)
        response["Cache-Control"] = "no-store"
        return response


class AssignedSchemeListView(UserAPIView):
    def get(self, request):
        require_module(request.user, "SCHEMES")
        filters = validated(SchemeFilterSerializer, request.query_params)
        schemes = assigned_schemes(request.user)
        if "category" in filters:
            schemes = schemes.filter(category=filters["category"])
        units = assigned_units(request.user, "SCHEMES")
        if "unit_id" in filters:
            unit = get_object_or_404(units, pk=filters["unit_id"])
            schemes = schemes.filter(department_id=unit.department_id)
            units = units.filter(pk=unit.pk)
        # Fetch templates/versions and assigned unit IDs once per request.
        # Do not issue a template, version and units query for every scheme.
        schemes = schemes.select_related("form_template").prefetch_related(
            Prefetch("form_template__versions", queryset=FormVersion.objects.filter(
                status__in=["ACTIVE", "DRAFT"],
            ).order_by("-version_number"), to_attr="available_versions"),
        )
        units_by_department = {}
        for department_id, pk in units.values_list("department_id", "pk"):
            units_by_department.setdefault(department_id, []).append(pk)
        result = []
        for scheme in schemes:
            template = getattr(scheme, "form_template", None)
            version = None
            if template and template.is_active:
                versions = template.available_versions
                version = next((item for item in versions if item.status == "ACTIVE"), None)
                if version is None:
                    version = next((item for item in versions if item.status == "DRAFT"), None)
            result.append({
                "id": scheme.pk, "code": scheme.code, "name": scheme.name,
                "category": scheme.category, "department_id": scheme.department_id,
                "department_name": scheme.department.name,
                "unit_ids": units_by_department.get(scheme.department_id, []),
                "form_version_id": version.pk if version else None,
                "form_status": version.status if version else None,
                "can_create_entries": bool(version and version.status == "ACTIVE"),
            })
        return api_response("Assigned schemes retrieved successfully", result)


class AssignedSchemeFormView(UserAPIView):
    def get(self, request, scheme_id):
        require_module(request.user, "SCHEMES")
        scheme = get_object_or_404(assigned_schemes(request.user), pk=scheme_id)
        template = get_object_or_404(FormTemplate, scheme=scheme, is_active=True)
        area_scoped = scheme.code in AREA_SCHEME_CODES
        data = form_definition(form_version_for(template), area_scoped=area_scoped)
        if area_scoped:
            data["area_groups"] = AREA_GROUPS
        return api_response("Scheme form retrieved successfully", data)


class MajorWorksFormView(UserAPIView):
    def get(self, request):
        require_module(request.user, "MAJOR_WORKS")
        template = get_object_or_404(FormTemplate, kind="MAJOR_WORKS", is_active=True)
        return api_response("Shared Major Works form retrieved successfully", form_definition(form_version_for(template)))


class UserPeriodListView(UserAPIView):
    def get(self, request):
        if not assigned_units(request.user, "SCHEMES").exists():
            require_module(request.user, "MAJOR_WORKS")
        return api_response("Reporting periods retrieved successfully", PeriodSerializer(ReportingPeriod.objects.all(), many=True).data)


class ProjectListCreateView(UserAPIView):
    def get(self, request):
        require_module(request.user, "MAJOR_WORKS")
        projects = MajorWorkProject.objects.filter(unit__in=assigned_units(request.user, "MAJOR_WORKS")).order_by("-id")
        return paginated(request, projects, project_data, "Projects retrieved successfully")

    def post(self, request):
        require_module(request.user, "MAJOR_WORKS")
        payload = validated(ProjectCreateSerializer, request.data)
        unit = resolve_unit(request.user, "MAJOR_WORKS", payload.get("unit_id"))
        project = MajorWorkProject.objects.create(unit=unit, name=payload["name"], created_by=request.user)
        return api_response("Project created successfully", project_data(project), status_code=201)


class ProjectDetailView(UserAPIView):
    def get(self, request, project_id):
        require_module(request.user, "MAJOR_WORKS")
        project = get_object_or_404(MajorWorkProject.objects.filter(unit__in=assigned_units(request.user, "MAJOR_WORKS")), pk=project_id)
        return api_response("Project retrieved successfully", project_data(project))


def filter_entries(queryset, params):
    filters = validated(EntryFilterSerializer, params)
    filters.pop("page", None)
    return queryset.filter(**filters)


class EntryListCreateView(UserAPIView):
    def get(self, request):
        queryset = filter_entries(user_entries(request.user), request.query_params)
        return paginated(request, queryset, entry_data, "Entries retrieved successfully")

    def post(self, request):
        payload = validated(EntryCreateSerializer, request.data)
        pk = save_entry(request.user, payload)
        entry = get_object_or_404(user_entries(request.user), pk=pk)
        return api_response("Data saved successfully", entry_data(entry), status_code=201)


class EntryDetailView(UserAPIView):
    def get(self, request, entry_id):
        entry = get_object_or_404(user_entries(request.user), pk=entry_id)
        data = entry_data(entry)
        data["form"] = form_definition(entry.form_version, area_scoped=bool(entry.area))
        return api_response("Entry retrieved successfully", data)

    def patch(self, request, entry_id):
        payload = validated(EntryUpdateSerializer, request.data)
        pk = save_entry(request.user, payload, entry_id=entry_id)
        return api_response("Data updated successfully", entry_data(get_object_or_404(user_entries(request.user), pk=pk)))


class AdminFormVersionListView(AdminAPIView):
    def get(self, request):
        versions = FormVersion.objects.select_related("template").order_by("template_id", "-version_number")
        return paginated(request, versions, form_definition, "Form versions retrieved successfully")


class AdminActivateFormView(AdminAPIView):
    def post(self, request, version_id):
        with transaction.atomic():
            version = get_object_or_404(FormVersion, pk=version_id)
            template = FormTemplate.objects.select_for_update().get(pk=version.template_id)
            version.refresh_from_db()
            if not template.is_active:
                raise Conflict("The template is inactive.")
            if version.status == "RETIRED":
                raise Conflict("Create a new draft instead of reactivating a retired version.")
            fields = list(version.fields.all())
            if not fields:
                raise Conflict("Add parameters before activating this form.")
            for field in fields:
                validate_configuration(field)
            template.versions.filter(status="ACTIVE").exclude(pk=version.pk).update(status="RETIRED")
            version.status = "ACTIVE"
            version.save(update_fields=["status"])
        return api_response("Form configuration activated successfully", form_definition(version))


class AdminPeriodListCreateView(AdminAPIView):
    def get(self, request):
        return api_response("Reporting periods retrieved successfully", PeriodSerializer(ReportingPeriod.objects.all(), many=True).data)

    def post(self, request):
        payload = validated(PeriodCreateSerializer, request.data)
        try:
            with transaction.atomic():
                period = ReportingPeriod.objects.create(**payload)
        except IntegrityError as exc:
            raise Conflict("A reporting period with this name already exists.") from exc
        return api_response("Reporting period created successfully", PeriodSerializer(period).data, status_code=201)


class AdminPeriodDetailView(AdminAPIView):
    def patch(self, request, period_id):
        payload = validated(PeriodUpdateSerializer, request.data)
        with transaction.atomic():
            period = get_object_or_404(ReportingPeriod.objects.select_for_update(), pk=period_id)
            period.is_open = payload["is_open"]
            period.save(update_fields=["is_open"])
        return api_response("Reporting period updated successfully", PeriodSerializer(period).data)


class AdminEntryListView(AdminAPIView):
    def get(self, request):
        entries = DataEntry.objects.select_related("period", "form_version__template").prefetch_related("values__field")
        from .report_serializers import ReportFilterSerializer
        from .report_services import filtered_entries
        filters = validated(ReportFilterSerializer, request.query_params)
        entries = entries.filter(pk__in=filtered_entries(filters).values("pk"))
        return paginated(request, entries, entry_data, "Saved entries retrieved successfully")

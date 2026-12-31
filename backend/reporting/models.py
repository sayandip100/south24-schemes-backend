import uuid

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models


class ReportingPeriod(models.Model):
    name = models.CharField(max_length=100, unique=True)
    start_date = models.DateField()
    end_date = models.DateField()
    is_open = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-start_date"]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(
                    end_date__gte=models.F("start_date")
                ),
                name="reporting_period_dates_valid",
            )
        ]

    def __str__(self):
        return self.name


class MajorWorkProject(models.Model):
    name = models.CharField(max_length=255, blank=True, default="")
    reference_code = models.UUIDField(
        default=uuid.uuid4,
        unique=True,
        editable=False,
    )

    unit = models.ForeignKey(
        "organizations.OrganizationalUnit",
        on_delete=models.PROTECT,
        related_name="major_work_projects",
    )

    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="created_projects",
    )

    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        indexes = [
            models.Index(fields=["unit", "-id"], name="project_unit_recent_idx"),
        ]

    def __str__(self):
        return self.name or str(self.reference_code)


class DataEntry(models.Model):
    unit = models.ForeignKey(
        "organizations.OrganizationalUnit",
        on_delete=models.PROTECT,
        related_name="data_entries",
    )

    scheme = models.ForeignKey(
        "schemes.Scheme",
        on_delete=models.PROTECT,
        related_name="data_entries",
        null=True,
        blank=True,
    )

    project = models.ForeignKey(
        MajorWorkProject,
        on_delete=models.PROTECT,
        related_name="data_entries",
        null=True,
        blank=True,
    )

    form_version = models.ForeignKey(
        "dynamic_forms.FormVersion",
        on_delete=models.PROTECT,
        related_name="data_entries",
    )

    period = models.ForeignKey(
        ReportingPeriod,
        on_delete=models.PROTECT,
        related_name="data_entries",
    )

    as_of_date = models.DateField()
    area = models.CharField(max_length=80, blank=True, default="")

    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="created_entries",
    )

    updated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="updated_entries",
    )

    revision = models.PositiveIntegerField(default=1)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-updated_at", "-id"]
        indexes = [
            models.Index(fields=["as_of_date", "id"], name="entry_asof_id_idx"),
            models.Index(fields=["unit", "as_of_date", "id"], name="entry_unit_asof_idx"),
            models.Index(fields=["period", "as_of_date", "id"], name="entry_period_asof_idx"),
            models.Index(fields=["scheme", "as_of_date", "id"], name="entry_scheme_asof_idx"),
            models.Index(fields=["-updated_at", "-id"], name="entry_recent_idx"),
            models.Index(fields=["unit", "-updated_at", "-id"], name="entry_unit_recent_idx"),
        ]
        constraints = [
            models.CheckConstraint(
                condition=(
                    models.Q(
                        scheme__isnull=False,
                        project__isnull=True,
                    )
                    | models.Q(
                        scheme__isnull=True,
                        project__isnull=False,
                    )
                ),
                name="entry_has_scheme_or_project",
            ),
            models.UniqueConstraint(
                fields=["unit", "scheme", "period", "area"],
                condition=models.Q(scheme__isnull=False),
                name="unique_scheme_entry_per_period",
            ),
            models.UniqueConstraint(
                fields=["project", "period"],
                condition=models.Q(project__isnull=False),
                name="unique_project_entry_per_period",
            ),
            models.CheckConstraint(
                condition=models.Q(project__isnull=True) | models.Q(area=""),
                name="entry_area_only_for_schemes",
            ),
        ]

    def clean(self):
        super().clean()

        if not self.form_version_id:
            return

        template = self.form_version.template

        if self.scheme_id:
            if (
                template.kind != "SCHEME"
                or template.scheme_id != self.scheme_id
            ):
                raise ValidationError({
                    "form_version": "The form must belong to this scheme."
                })

            if (
                self.unit_id
                and self.unit.department_id != self.scheme.department_id
            ):
                raise ValidationError({
                    "unit": "The unit must belong to the scheme's department."
                })

        if self.project_id:
            if template.kind != "MAJOR_WORKS":
                raise ValidationError({
                    "form_version": "Use the shared Major Works form."
                })

            if self.unit_id != self.project.unit_id:
                raise ValidationError({
                    "unit": "The entry unit must match the project unit."
                })

    def __str__(self):
        return f"Entry {self.pk} - {self.period}"


VALUE_COLUMNS = (
    "integer_value",
    "decimal_value",
    "text_value",
    "date_value",
    "boolean_value",
)


def exactly_one_value_condition():
    condition = models.Q()

    for populated_column in VALUE_COLUMNS:
        condition |= models.Q(**{
            f"{column}__isnull": column != populated_column
            for column in VALUE_COLUMNS
        })

    return condition


class EntryValue(models.Model):
    entry = models.ForeignKey(
        DataEntry,
        on_delete=models.CASCADE,
        related_name="values",
    )

    field = models.ForeignKey(
        "dynamic_forms.FormField",
        on_delete=models.PROTECT,
        related_name="entry_values",
    )

    integer_value = models.BigIntegerField(null=True, blank=True)

    decimal_value = models.DecimalField(
        max_digits=20,
        decimal_places=4,
        null=True,
        blank=True,
    )

    text_value = models.TextField(null=True, blank=True)
    date_value = models.DateField(null=True, blank=True)
    boolean_value = models.BooleanField(null=True, blank=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["entry", "field"],
                name="unique_answer_per_entry_field",
            ),
            models.CheckConstraint(
                condition=exactly_one_value_condition(),
                name="entry_value_has_one_typed_value",
            ),
        ]

    def clean(self):
        super().clean()

        if not self.entry_id or not self.field_id:
            return

        if self.field.version_id != self.entry.form_version_id:
            raise ValidationError({
                "field": "The field must belong to the entry's form version."
            })

        expected_columns = {
            "INTEGER": "integer_value",
            "DECIMAL": "decimal_value",
            "TEXT": "text_value",
            "DATE": "date_value",
            "SELECT": "text_value",
            "BOOLEAN": "boolean_value",
            "ROWS": "text_value",
        }

        populated = [
            column
            for column in VALUE_COLUMNS
            if getattr(self, column) is not None
        ]

        expected = expected_columns.get(self.field.data_type)

        if populated != [expected]:
            raise ValidationError(
                "Provide exactly one value matching the field's data type."
            )

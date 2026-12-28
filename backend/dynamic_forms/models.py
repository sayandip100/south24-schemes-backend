from django.db import models


class FormTemplate(models.Model):
    class Kind(models.TextChoices):
        SCHEME = "SCHEME", "Scheme"
        MAJOR_WORKS = "MAJOR_WORKS", "Major Works"

    name = models.CharField(max_length=255)

    kind = models.CharField(
        max_length=20,
        choices=Kind.choices,
    )

    scheme = models.OneToOneField(
        "schemes.Scheme",
        on_delete=models.PROTECT,
        related_name="form_template",
        null=True,
        blank=True,
    )

    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=(
                    models.Q(
                        kind="SCHEME",
                        scheme__isnull=False,
                    )
                    | models.Q(
                        kind="MAJOR_WORKS",
                        scheme__isnull=True,
                    )
                ),
                name="valid_form_template_link",
            ),
            models.UniqueConstraint(
                fields=["kind"],
                condition=models.Q(kind="MAJOR_WORKS"),
                name="one_shared_major_works_template",
            ),
        ]

    def __str__(self):
        return self.name


class FormVersion(models.Model):
    class Status(models.TextChoices):
        DRAFT = "DRAFT", "Draft configuration"
        ACTIVE = "ACTIVE", "Active"
        RETIRED = "RETIRED", "Retired"

    template = models.ForeignKey(
        FormTemplate,
        on_delete=models.PROTECT,
        related_name="versions",
    )

    version_number = models.PositiveIntegerField()

    status = models.CharField(
        max_length=10,
        choices=Status.choices,
        default=Status.DRAFT,
    )

    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["template_id", "-version_number"]
        constraints = [
            models.UniqueConstraint(
                fields=["template", "version_number"],
                name="unique_version_per_template",
            ),
            models.UniqueConstraint(
                fields=["template"],
                condition=models.Q(status="ACTIVE"),
                name="one_active_version_per_template",
            ),
            models.CheckConstraint(
                condition=models.Q(version_number__gte=1),
                name="form_version_number_positive",
            ),
            models.CheckConstraint(
                condition=models.Q(
                    status__in=["DRAFT", "ACTIVE", "RETIRED"]
                ),
                name="valid_form_version_status",
            ),
        ]

    def __str__(self):
        return f"{self.template.name} - v{self.version_number}"


class FormField(models.Model):
    class DataType(models.TextChoices):
        INTEGER = "INTEGER", "Whole number"
        DECIMAL = "DECIMAL", "Decimal number"
        TEXT = "TEXT", "Text"
        DATE = "DATE", "Date"
        SELECT = "SELECT", "Dropdown"
        BOOLEAN = "BOOLEAN", "Yes or no"
        ROWS = "ROWS", "Repeatable table"

    class MeasurementBasis(models.TextChoices):
        UNSPECIFIED = "UNSPECIFIED", "Not yet specified"
        PERIOD = "PERIOD", "During reporting period"
        CUMULATIVE = "CUMULATIVE", "Cumulative to date"
        SNAPSHOT = "SNAPSHOT", "Position as of date"

    version = models.ForeignKey(
        FormVersion,
        on_delete=models.PROTECT,
        related_name="fields",
    )

    key = models.SlugField(max_length=100)
    label = models.CharField(max_length=500)

    data_type = models.CharField(
        max_length=10,
        choices=DataType.choices,
    )

    unit = models.CharField(max_length=50, blank=True)
    required = models.BooleanField(default=True)
    display_order = models.PositiveIntegerField(default=1)
    help_text = models.TextField(blank=True)

    options = models.JSONField(default=list, blank=True)
    validation_rules = models.JSONField(default=dict, blank=True)

    measurement_basis = models.CharField(
        max_length=20,
        choices=MeasurementBasis.choices,
        default=MeasurementBasis.UNSPECIFIED,
    )

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["display_order", "id"]
        indexes = [
            models.Index(fields=["version", "display_order", "id"], name="field_version_order_idx"),
        ]
        constraints = [
            models.UniqueConstraint(
                fields=["version", "key"],
                name="unique_field_key_per_version",
            ),
            models.CheckConstraint(
                condition=models.Q(
                    data_type__in=[
                        "INTEGER",
                        "DECIMAL",
                        "TEXT",
                        "DATE",
                        "SELECT",
                        "BOOLEAN",
                        "ROWS",
                    ]
                ),
                name="valid_form_field_data_type",
            ),
            models.CheckConstraint(
                condition=models.Q(
                    measurement_basis__in=[
                        "UNSPECIFIED",
                        "PERIOD",
                        "CUMULATIVE",
                        "SNAPSHOT",
                    ]
                ),
                name="valid_field_measurement_basis",
            ),
        ]

    def __str__(self):
        return self.label
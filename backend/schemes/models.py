from django.db import models


class Scheme(models.Model):
    class Category(models.TextChoices):
        CENTRAL = "CENTRAL", "Central"
        STATE = "STATE", "State"

    department = models.ForeignKey(
        "organizations.Department",
        on_delete=models.PROTECT,
        related_name="schemes",
    )

    code = models.CharField(max_length=50)
    name = models.CharField(max_length=255)

    category = models.CharField(
        max_length=10,
        choices=Category.choices,
    )

    description = models.TextField(blank=True)
    is_active = models.BooleanField(default=True)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["name"]
        constraints = [
            models.UniqueConstraint(
                fields=["department", "code"],
                name="unique_scheme_code_per_department",
            ),
            models.CheckConstraint(
                condition=models.Q(
                    category__in=["CENTRAL", "STATE"]
                ),
                name="valid_scheme_category",
            ),
        ]

    def __str__(self):
        return self.name
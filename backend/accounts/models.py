from django.contrib.auth.models import AbstractUser
from django.db import models
from django.conf import settings


class User(AbstractUser):
    class Role(models.TextChoices):
        ADMIN = "ADMIN", "Application admin"
        USER = "USER", "Data-entry user"

    role = models.CharField(
        max_length=10,
        choices=Role.choices,
        default=Role.USER,
    )
    
    



    must_change_password = models.BooleanField(default=False)


class UserAssignment(models.Model):
    class Module(models.TextChoices):
        SCHEMES = "SCHEMES", "Schemes"
        MAJOR_WORKS = "MAJOR_WORKS", "Major Works"

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="assignments",
    )
    unit = models.ForeignKey(
        "organizations.OrganizationalUnit",
        on_delete=models.PROTECT,
        related_name="user_assignments",
    )
    module = models.CharField(
        max_length=20,
        choices=Module.choices,
    )

    class Meta:
        indexes = [
            models.Index(fields=["user", "module", "unit"], name="assignment_user_module_idx"),
        ]
        constraints = [
            models.UniqueConstraint(
                fields=["user", "unit", "module"],
                name="unique_user_unit_module",
            )
        ]    
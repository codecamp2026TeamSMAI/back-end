from django.contrib.auth.models import AbstractUser
from django.db import models


class User(AbstractUser):
    class Role(models.TextChoices):
        RESIDENT = "resident", "Resident"
        SCHOOL_ADMIN = "school_admin", "School admin"
        MOSIR_ADMIN = "mosir_admin", "MOSiR admin"

    role = models.CharField(
        max_length=20,
        choices=Role.choices,
        default=Role.RESIDENT,
    )
    school = models.ForeignKey(
        "facilities.School",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="users",
    )

from django.db import models


class School(models.Model):
    name = models.CharField(max_length=255)
    address = models.CharField(max_length=255)

    def __str__(self) -> str:
        return self.name


class Facility(models.Model):
    class FacilityType(models.TextChoices):
        POOL = "pool", "Pool"
        ORLIK = "orlik", "Orlik"
        GYM = "gym", "Gym"

    school = models.ForeignKey(
        School,
        on_delete=models.CASCADE,
        related_name="facilities",
    )
    name = models.CharField(max_length=255)
    type = models.CharField(max_length=10, choices=FacilityType.choices)
    address = models.CharField(max_length=255)
    lat = models.DecimalField(max_digits=9, decimal_places=6)
    lng = models.DecimalField(max_digits=9, decimal_places=6)
    price_per_hour = models.DecimalField(max_digits=10, decimal_places=2)
    is_active = models.BooleanField(default=True)

    def __str__(self) -> str:
        return self.name

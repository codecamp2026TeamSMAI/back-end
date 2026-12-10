from django.core.exceptions import ValidationError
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


class SchoolBlock(models.Model):
    class Weekday(models.IntegerChoices):
        MONDAY = 0, "Monday"
        TUESDAY = 1, "Tuesday"
        WEDNESDAY = 2, "Wednesday"
        THURSDAY = 3, "Thursday"
        FRIDAY = 4, "Friday"
        SATURDAY = 5, "Saturday"
        SUNDAY = 6, "Sunday"

    facility = models.ForeignKey(
        Facility,
        on_delete=models.CASCADE,
        related_name="school_blocks",
    )
    weekday = models.IntegerField(choices=Weekday.choices)
    start_time = models.TimeField()
    end_time = models.TimeField()

    def clean(self) -> None:
        super().clean()
        if (
            self.start_time is not None
            and self.end_time is not None
            and self.end_time <= self.start_time
        ):
            raise ValidationError(
                {"end_time": "End time must be later than start time."}
            )

    def __str__(self) -> str:
        return f"{self.facility}: {self.get_weekday_display()}"


class ClosedDate(models.Model):
    class Source(models.TextChoices):
        SCHOOL = "school", "School"
        MOSIR = "mosir", "MOSiR"

    facility = models.ForeignKey(
        Facility,
        on_delete=models.CASCADE,
        related_name="closed_dates",
    )
    date = models.DateField()
    reason = models.CharField(max_length=255)
    source = models.CharField(max_length=6, choices=Source.choices)

    def __str__(self) -> str:
        return f"{self.facility}: {self.date}"


class SchoolRestriction(models.Model):
    facility = models.ForeignKey(
        Facility,
        on_delete=models.CASCADE,
        related_name="school_restrictions",
    )
    key = models.CharField(max_length=255)
    value = models.CharField(max_length=255)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=("facility", "key"),
                name="school_restr_facility_key_uniq",
            )
        ]

    def __str__(self) -> str:
        return f"{self.facility}: {self.key}"

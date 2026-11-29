from django.contrib.auth.models import AbstractUser
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models


class User(AbstractUser):
    """Custom user model with warehouse RBAC role."""

    class Role(models.TextChoices):
        ADMIN = "ADMIN", "Admin"
        AUDITOR = "AUDITOR", "Auditor"
        TECHNICIAN = "TECHNICIAN", "Technician"

    role = models.CharField(
        max_length=20,
        choices=Role.choices,
        default=Role.TECHNICIAN,
    )

    def __str__(self) -> str:
        return f"{self.username} ({self.role})"


class Location(models.Model):
    """Warehouse grid position (A1..E5). A1 is the transient transfer point."""

    code = models.CharField(max_length=2, primary_key=True)
    column = models.CharField(max_length=1)
    row = models.PositiveSmallIntegerField(
        validators=[MinValueValidator(1), MaxValueValidator(5)]
    )
    is_transfer_point = models.BooleanField(default=False)

    class Meta:
        ordering = ["row", "column"]

    def __str__(self) -> str:
        kind = "Transfer" if self.is_transfer_point else "Storage"
        return f"{self.code} ({kind})"


class Pallet(models.Model):
    """Pallet tracked in the warehouse."""

    class Status(models.TextChoices):
        STORED = "STORED", "Stored"
        UNLOADED = "UNLOADED", "Unloaded"

    pallet_number = models.CharField(max_length=64, unique=True)
    barcode = models.CharField(max_length=128)
    item_name = models.CharField(max_length=255)
    quantity = models.PositiveIntegerField(validators=[MinValueValidator(1)])
    location = models.OneToOneField(
        Location,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="current_pallet",
    )
    status = models.CharField(
        max_length=16,
        choices=Status.choices,
        default=Status.STORED,
    )
    loaded_at = models.DateTimeField(auto_now_add=True)
    unloaded_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-loaded_at"]

    def __str__(self) -> str:
        return f"{self.pallet_number} ({self.status})"


class PalletOperationLog(models.Model):
    """Audit trail for pallet load and unload operations."""

    class OperationType(models.TextChoices):
        LOAD = "LOAD", "Load"
        UNLOAD = "UNLOAD", "Unload"

    operation_type = models.CharField(max_length=10, choices=OperationType.choices)
    pallet = models.ForeignKey(
        Pallet,
        on_delete=models.CASCADE,
        related_name="operations",
    )
    location_code = models.CharField(max_length=2)
    performed_by = models.ForeignKey(
        User,
        null=True,
        on_delete=models.SET_NULL,
        related_name="pallet_operations",
    )
    timestamp = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-timestamp"]

    def __str__(self) -> str:
        return f"{self.operation_type} {self.pallet.pallet_number} @ {self.location_code}"


class Shuttle(models.Model):
    """Warehouse shuttle status persisted in the database."""

    identifier = models.CharField(max_length=32, unique=True)
    status = models.CharField(max_length=32, default="IDLE")
    battery_percentage = models.PositiveSmallIntegerField(
        validators=[MinValueValidator(0), MaxValueValidator(100)]
    )
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self) -> str:
        return f"{self.identifier} ({self.status}, {self.battery_percentage}%)"


class DailyOccupancySnapshot(models.Model):
    """Daily historical occupancy record for the 7-day auditor chart."""

    date = models.DateField(unique=True)
    occupied_count = models.PositiveSmallIntegerField()
    free_count = models.PositiveSmallIntegerField()
    total_capacity = models.PositiveSmallIntegerField(default=24)

    class Meta:
        ordering = ["date"]

    def __str__(self) -> str:
        return f"{self.date}: {self.occupied_count}/{self.total_capacity}"

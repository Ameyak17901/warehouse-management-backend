from rest_framework import serializers

from .models import (
    DailyOccupancySnapshot,
    Location,
    Pallet,
    Shuttle,
    User,
)


class UserSerializer(serializers.ModelSerializer):
    """Public user representation."""

    class Meta:
        model = User
        fields = ("id", "username", "role", "is_active")
        read_only_fields = ("id",)


class LoginSerializer(serializers.Serializer):
    """Credentials payload for token authentication."""

    username = serializers.CharField()
    password = serializers.CharField(write_only=True)


class AdminUserCreateSerializer(serializers.ModelSerializer):
    """Admin payload for creating a new user."""

    password = serializers.CharField(write_only=True, min_length=6)

    class Meta:
        model = User
        fields = ("id", "username", "password", "role", "is_active")
        read_only_fields = ("id",)

    def create(self, validated_data):
        password = validated_data.pop("password")
        role = validated_data.get("role", User.Role.TECHNICIAN)
        user = User(**validated_data)
        user.is_staff = role == User.Role.ADMIN
        user.set_password(password)
        user.save()
        return user


class AdminUserUpdateSerializer(serializers.ModelSerializer):
    """Admin payload for updating role, active status, or resetting password."""

    password = serializers.CharField(write_only=True, min_length=6, required=False)

    class Meta:
        model = User
        fields = ("role", "is_active", "password")

    def update(self, instance, validated_data):
        password = validated_data.pop("password", None)
        for attr, value in validated_data.items():
            setattr(instance, attr, value)
        if "role" in validated_data:
            instance.is_staff = instance.role == User.Role.ADMIN
        if password:
            instance.set_password(password)
        instance.save()
        return instance


class PalletSerializer(serializers.ModelSerializer):
    """Pallet representation for map details and auditor inventory."""

    location_code = serializers.CharField(source="location.code", read_only=True, default=None)

    class Meta:
        model = Pallet
        fields = (
            "id",
            "pallet_number",
            "barcode",
            "item_name",
            "quantity",
            "location_code",
            "status",
            "loaded_at",
            "unloaded_at",
        )


class LocationSerializer(serializers.ModelSerializer):
    """Warehouse grid location including current pallet if occupied."""

    is_occupied = serializers.SerializerMethodField()
    pallet = serializers.SerializerMethodField()

    class Meta:
        model = Location
        fields = (
            "code",
            "column",
            "row",
            "is_transfer_point",
            "is_occupied",
            "pallet",
        )

    def get_is_occupied(self, obj: Location) -> bool:
        return hasattr(obj, "current_pallet") and obj.current_pallet is not None

    def get_pallet(self, obj: Location):
        pallet = getattr(obj, "current_pallet", None)
        if pallet is None:
            return None
        return PalletSerializer(pallet).data


class LoadPalletSerializer(serializers.Serializer):
    """Payload to load a pallet at A1 and transfer it to a storage location."""

    pallet_number = serializers.CharField(max_length=64)
    barcode = serializers.CharField(max_length=128)
    item_name = serializers.CharField(max_length=255)
    quantity = serializers.IntegerField(min_value=1)
    destination_location = serializers.CharField(max_length=2)

    def validate_pallet_number(self, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise serializers.ValidationError("Pallet number cannot be blank.")
        if Pallet.objects.filter(pallet_number=cleaned).exists():
            raise serializers.ValidationError("Pallet number already exists.")
        return cleaned

    def validate_destination_location(self, value: str) -> str:
        return value.strip().upper()


class UnloadPalletSerializer(serializers.Serializer):
    """Payload to unload a pallet from a storage location via A1."""

    location_code = serializers.CharField(max_length=2)

    def validate_location_code(self, value: str) -> str:
        return value.strip().upper()


class ShuttleSerializer(serializers.ModelSerializer):
    """Read-only shuttle status representation."""

    class Meta:
        model = Shuttle
        fields = ("identifier", "status", "battery_percentage", "updated_at")


class DailyOccupancySnapshotSerializer(serializers.ModelSerializer):
    """Historical daily occupancy point for the 7-day auditor chart."""

    class Meta:
        model = DailyOccupancySnapshot
        fields = ("date", "occupied_count", "free_count", "total_capacity")

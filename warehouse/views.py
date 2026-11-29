from django.contrib.auth import authenticate
from django.db import connections, transaction
from django.db.utils import OperationalError
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import generics, status
from rest_framework.authtoken.models import Token
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response

from .models import (
    DailyOccupancySnapshot,
    Location,
    Pallet,
    PalletOperationLog,
    Shuttle,
    User,
)
from .permissions import IsAdmin, IsAuditorOrAdmin, IsTechnicianOrAdmin
from .serializers import (
    AdminUserCreateSerializer,
    AdminUserUpdateSerializer,
    DailyOccupancySnapshotSerializer,
    LoadPalletSerializer,
    LocationSerializer,
    LoginSerializer,
    PalletSerializer,
    ShuttleSerializer,
    UnloadPalletSerializer,
    UserSerializer,
)

TOTAL_STORAGE_CAPACITY = 24


def _warehouse_summary() -> dict[str, int]:
    occupied_count = Pallet.objects.filter(
        status=Pallet.Status.STORED,
        location__isnull=False,
        location__is_transfer_point=False,
    ).count()
    return {
        "total_storage": TOTAL_STORAGE_CAPACITY,
        "occupied_count": occupied_count,
        "free_count": max(TOTAL_STORAGE_CAPACITY - occupied_count, 0),
    }


@api_view(["GET"])
@permission_classes([AllowAny])
def health_check(request):
    """Unauthenticated readiness endpoint verifying API and DB connectivity."""
    try:
        connections["default"].ensure_connection()
        return Response(
            {"status": "ok", "database": "connected"},
            status=status.HTTP_200_OK,
        )
    except OperationalError:
        return Response(
            {"status": "error", "database": "disconnected"},
            status=status.HTTP_503_SERVICE_UNAVAILABLE,
        )


@api_view(["POST"])
@permission_classes([AllowAny])
def login_view(request):
    """Authenticate user credentials and return a DRF token + user profile."""
    serializer = LoginSerializer(data=request.data)
    serializer.is_valid(raise_exception=True)

    username = serializer.validated_data["username"]
    password = serializer.validated_data["password"]
    user = authenticate(request, username=username, password=password)

    if user is None or not user.is_active:
        return Response(
            {"detail": "Invalid username or password."},
            status=status.HTTP_401_UNAUTHORIZED,
        )

    token, _ = Token.objects.get_or_create(user=user)
    return Response(
        {"token": token.key, "user": UserSerializer(user).data},
        status=status.HTTP_200_OK,
    )


@api_view(["POST"])
@permission_classes([IsAuthenticated])
def logout_view(request):
    """Invalidate the current user's auth token."""
    Token.objects.filter(user=request.user).delete()
    return Response({"detail": "Logged out."}, status=status.HTTP_200_OK)


@api_view(["GET"])
@permission_classes([IsAuthenticated])
def me_view(request):
    """Return the authenticated user's profile and role."""
    return Response(UserSerializer(request.user).data, status=status.HTTP_200_OK)


@api_view(["GET"])
@permission_classes([IsAuthenticated])
def warehouse_map_view(request):
    """Return all 25 grid locations, current pallets, and capacity summary."""
    locations = Location.objects.select_related("current_pallet").order_by("row", "column")
    return Response(
        {
            "locations": LocationSerializer(locations, many=True).data,
            "summary": _warehouse_summary(),
        },
        status=status.HTTP_200_OK,
    )


@api_view(["POST"])
@permission_classes([IsTechnicianOrAdmin])
def load_pallet_view(request):
    """Load a pallet at A1 and transfer it to a free storage location."""
    serializer = LoadPalletSerializer(data=request.data)
    serializer.is_valid(raise_exception=True)
    data = serializer.validated_data
    dest_code = data["destination_location"]

    with transaction.atomic():
        try:
            location = Location.objects.select_for_update().get(code=dest_code)
        except Location.DoesNotExist:
            return Response(
                {"detail": f"Location '{dest_code}' does not exist."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        if location.is_transfer_point:
            return Response(
                {"detail": "Cannot store pallets at transfer point A1."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        if hasattr(location, "current_pallet") and location.current_pallet is not None:
            return Response(
                {"detail": f"Location '{dest_code}' is already occupied."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        pallet = Pallet.objects.create(
            pallet_number=data["pallet_number"],
            barcode=data["barcode"],
            item_name=data["item_name"],
            quantity=data["quantity"],
            location=location,
            status=Pallet.Status.STORED,
        )
        PalletOperationLog.objects.create(
            operation_type=PalletOperationLog.OperationType.LOAD,
            pallet=pallet,
            location_code=location.code,
            performed_by=request.user,
        )

    return Response(
        {
            "detail": f"Pallet '{pallet.pallet_number}' loaded into {location.code}.",
            "pallet": PalletSerializer(pallet).data,
            "summary": _warehouse_summary(),
        },
        status=status.HTTP_201_CREATED,
    )


@api_view(["POST"])
@permission_classes([IsTechnicianOrAdmin])
def unload_pallet_view(request):
    """Unload a pallet from a storage location via transfer point A1."""
    serializer = UnloadPalletSerializer(data=request.data)
    serializer.is_valid(raise_exception=True)
    loc_code = serializer.validated_data["location_code"]

    with transaction.atomic():
        try:
            location = Location.objects.select_for_update().get(code=loc_code)
        except Location.DoesNotExist:
            return Response(
                {"detail": f"Location '{loc_code}' does not exist."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        if location.is_transfer_point:
            return Response(
                {"detail": "Transfer point A1 does not hold stored pallets."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        pallet = getattr(location, "current_pallet", None)
        if pallet is None:
            return Response(
                {"detail": f"Location '{loc_code}' is already free."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        pallet.status = Pallet.Status.UNLOADED
        pallet.location = None
        pallet.unloaded_at = timezone.now()
        pallet.save(update_fields=["status", "location", "unloaded_at"])

        PalletOperationLog.objects.create(
            operation_type=PalletOperationLog.OperationType.UNLOAD,
            pallet=pallet,
            location_code=location.code,
            performed_by=request.user,
        )

    return Response(
        {
            "detail": f"Pallet '{pallet.pallet_number}' unloaded from {loc_code}.",
            "pallet": PalletSerializer(pallet).data,
            "summary": _warehouse_summary(),
        },
        status=status.HTTP_200_OK,
    )


@api_view(["GET"])
@permission_classes([IsAuthenticated])
def shuttle_status_view(request):
    """Return read-only status of the warehouse shuttle."""
    shuttle = Shuttle.objects.first()
    if shuttle is None:
        return Response(
            {"detail": "Shuttle record not found."},
            status=status.HTTP_404_NOT_FOUND,
        )
    return Response(ShuttleSerializer(shuttle).data, status=status.HTTP_200_OK)


@api_view(["GET"])
@permission_classes([IsAuditorOrAdmin])
def auditor_dashboard_view(request):
    """Return current occupancy summary, 7-day history, and pallet inventory."""
    history_qs = DailyOccupancySnapshot.objects.order_by("-date")[:7]
    history = list(reversed(history_qs))

    status_filter = request.query_params.get("status", "").strip().upper()
    pallets_qs = Pallet.objects.select_related("location").order_by("-loaded_at")
    if status_filter in (Pallet.Status.STORED, Pallet.Status.UNLOADED):
        pallets_qs = pallets_qs.filter(status=status_filter)

    return Response(
        {
            "summary": _warehouse_summary(),
            "history": DailyOccupancySnapshotSerializer(history, many=True).data,
            "pallets": PalletSerializer(pallets_qs, many=True).data,
        },
        status=status.HTTP_200_OK,
    )


class AdminUserListCreateView(generics.ListCreateAPIView):
    """Admin endpoint to list all users or create a new user."""

    permission_classes = [IsAdmin]
    queryset = User.objects.order_by("id")

    def get_serializer_class(self):
        if self.request.method == "POST":
            return AdminUserCreateSerializer
        return UserSerializer


class AdminUserDetailView(generics.RetrieveUpdateDestroyAPIView):
    """Admin endpoint to update role/password/active status or delete a user."""

    permission_classes = [IsAdmin]
    queryset = User.objects.all()

    def get_serializer_class(self):
        if self.request.method in ("PUT", "PATCH"):
            return AdminUserUpdateSerializer
        return UserSerializer

    def update(self, request, *args, **kwargs):
        instance = self.get_object()
        if instance.pk == request.user.pk and request.data.get("is_active") is False:
            return Response(
                {"detail": "You cannot deactivate your own account."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        return super().update(request, *args, **kwargs)

    def destroy(self, request, *args, **kwargs):
        instance = get_object_or_404(User, pk=kwargs["pk"])
        if instance.pk == request.user.pk:
            return Response(
                {"detail": "You cannot delete your own account."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        Token.objects.filter(user=instance).delete()
        instance.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)

from django.db import connections
from django.db.utils import OperationalError
from rest_framework import status
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import AllowAny
from rest_framework.response import Response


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

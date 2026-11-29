from rest_framework.permissions import BasePermission

from .models import User


class HasRolePermission(BasePermission):
    """Base permission checking authenticated active users against allowed roles."""

    allowed_roles: tuple[str, ...] = ()

    def has_permission(self, request, view) -> bool:
        user = request.user
        return bool(
            user
            and user.is_authenticated
            and user.is_active
            and user.role in self.allowed_roles
        )


class IsAdmin(HasRolePermission):
    allowed_roles = (User.Role.ADMIN,)


class IsTechnicianOrAdmin(HasRolePermission):
    allowed_roles = (User.Role.TECHNICIAN, User.Role.ADMIN)


class IsAuditorOrAdmin(HasRolePermission):
    allowed_roles = (User.Role.AUDITOR, User.Role.ADMIN)

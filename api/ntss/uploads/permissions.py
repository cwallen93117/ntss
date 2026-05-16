from rest_framework.permissions import BasePermission

from ntss.core.models import Profile


class IsAuthenticatedOrganizer(BasePermission):
    """
    Allows access only to authenticated users with role=ORGANIZER and
    organizer_verified=True. Superusers also pass for ops convenience.
    """
    message = 'You must be a verified organizer to submit results.'

    def has_permission(self, request, view) -> bool:
        if not request.user or not request.user.is_authenticated:
            return False
        if request.user.is_superuser:
            return True
        try:
            profile = request.user.profile
        except Profile.DoesNotExist:
            return False
        return (profile.role == Profile.Role.ORGANIZER
                and profile.organizer_verified)

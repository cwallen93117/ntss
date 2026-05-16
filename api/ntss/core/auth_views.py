"""
Username/password auth API for the NTSS frontend.

Session-based — Django session cookie + CSRF. The React app reads `csrftoken`
from cookies and echoes it as `X-CSRFToken` on POST/PUT/DELETE.

Endpoints:
    POST /api/auth/login/    — {username, password} → 200 {user}
                                                    or 401 {error}
    POST /api/auth/logout/   — flushes session
    GET  /api/auth/me/       — 200 {user} if authenticated, 401 otherwise

Account creation is admin-only (Django admin → Users + Profile).
"""
from django.contrib.auth import authenticate, login, logout
from django.contrib.auth.models import User
from django.middleware.csrf import get_token
from rest_framework import status
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from .models import Profile


def _serialize_user(user: User) -> dict:
    profile, _ = Profile.objects.get_or_create(user=user)
    return {
        'id': user.id,
        'username': user.username,
        'email': user.email,
        'first_name': user.first_name,
        'last_name': user.last_name,
        'is_superuser': user.is_superuser,
        'is_staff': user.is_staff,
        'role': profile.role,
        'organizer_verified': profile.organizer_verified,
        'hgclass': profile.hgclass,
    }


class LoginView(APIView):
    permission_classes = (AllowAny,)

    def post(self, request):
        username = (request.data.get('username') or '').strip()
        password = request.data.get('password') or ''
        if not username or not password:
            return Response({'error': 'Username and password are required.'},
                            status=status.HTTP_400_BAD_REQUEST)
        user = authenticate(request, username=username, password=password)
        if user is None:
            return Response({'error': 'Invalid username or password.'},
                            status=status.HTTP_401_UNAUTHORIZED)
        login(request, user)
        # Force CSRF cookie to be set on the response so the next POST works
        get_token(request)
        return Response(_serialize_user(user))


class LogoutView(APIView):
    permission_classes = (AllowAny,)

    def post(self, request):
        logout(request)
        return Response({'status': 'ok'})


class MeView(APIView):
    permission_classes = (AllowAny,)

    def get(self, request):
        if not request.user.is_authenticated:
            return Response({'detail': 'Not authenticated.'},
                            status=status.HTTP_401_UNAUTHORIZED)
        # Refresh CSRF cookie on every me() so the SPA always has a fresh one
        get_token(request)
        return Response(_serialize_user(request.user))

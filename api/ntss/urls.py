from django.contrib import admin
from django.urls import path, include
from drf_spectacular.views import SpectacularAPIView, SpectacularSwaggerView

from ntss.core.auth_views import LoginView, LogoutView, MeView

urlpatterns = [
    path('admin/', admin.site.urls),
    path('api/health/', include('ntss.health.urls')),
    path('api/public/', include('ntss.public.urls')),
    path('api/uploads/', include('ntss.uploads.urls')),
    path('api/auth/login/',  LoginView.as_view()),
    path('api/auth/logout/', LogoutView.as_view()),
    path('api/auth/me/',     MeView.as_view()),
    path('api/schema/', SpectacularAPIView.as_view(), name='schema'),
    path('api/docs/', SpectacularSwaggerView.as_view(url_name='schema'), name='swagger-ui'),
    path('django-rq/', include('django_rq.urls')),
]

from django.http import JsonResponse
from django.urls import include, path

from apps.accounts.admin import site
from apps.accounts.verification_page import verification_page

urlpatterns = [
    path("auth/verify", verification_page),
    path("health/", lambda request: JsonResponse({"status": "ok"})),
    path("admin/", site.urls),
    path("api/v1/", include("apps.accounts.urls")),
    path("api/v1/", include("apps.community.urls")),
    path("api/v1/", include("apps.face_search.urls")),
    path("api/v1/", include("apps.notifications.urls")),
]

from django.http import HttpRequest, JsonResponse


def health_check(request: HttpRequest) -> JsonResponse:
    """Unversioned global health check endpoint."""
    return JsonResponse(
        {
            "status": "healthy",
            "service": "django-ninja-auth",
        }
    )

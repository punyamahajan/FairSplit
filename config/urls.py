from django.contrib import admin
from django.http import JsonResponse
from django.urls import path


def health_check(request):
    return JsonResponse({
        "status": "success",
        "message": "FairSplit API is running"
    })


urlpatterns = [
    path('admin/', admin.site.urls),

    # Health check API
    path('api/health/', health_check),
]
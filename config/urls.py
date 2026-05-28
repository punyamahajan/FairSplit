from django.contrib import admin
from django.urls import path, include
from django.http import JsonResponse


def health_check(request):
    return JsonResponse({
        "status": "success",
        "message": "FairSplit API is running"
    })


urlpatterns = [
    path('admin/', admin.site.urls),

    # Health
    path('api/health/', health_check),

    # Authentication
    path('api/auth/', include('authentication.urls')),

    # Groups
    path('api/groups/', include('groups.urls')),

    # Expenses
    path('api/expenses/', include('expenses.urls')),

    # Settlements
    path('api/settlements/', include('settlements.urls')),
]
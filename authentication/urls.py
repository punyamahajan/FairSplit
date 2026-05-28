from django.urls import path
from rest_framework_simplejwt.views import TokenRefreshView
from .views import (
    RegisterView,
    LoginView,
    LogoutView,
    ProfileView,
    ChangePasswordView,
    UserSearchView,
)

urlpatterns = [
    # Auth
    path('register/',        RegisterView.as_view(),       name='auth-register'),
    path('login/',           LoginView.as_view(),          name='auth-login'),
    path('logout/',          LogoutView.as_view(),         name='auth-logout'),
    path('token/refresh/',   TokenRefreshView.as_view(),   name='auth-token-refresh'),

    # Profile
    path('profile/',         ProfileView.as_view(),        name='auth-profile'),
    path('change-password/', ChangePasswordView.as_view(), name='auth-change-password'),

    # User search (for inviting to groups)
    path('users/search/',    UserSearchView.as_view(),     name='user-search'),
]
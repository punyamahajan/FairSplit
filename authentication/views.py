from rest_framework import generics, status, permissions
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework_simplejwt.views import TokenObtainPairView
from rest_framework_simplejwt.tokens import RefreshToken
from django.contrib.auth import get_user_model

from .serializers import (
    RegisterSerializer,
    UserSerializer,
    CustomTokenSerializer,
    ChangePasswordSerializer,
    UserMiniSerializer,
)

User = get_user_model()


class RegisterView(APIView):
    """
    POST /api/auth/register/
    Register a new user and return JWT tokens immediately.
    """
    permission_classes = [permissions.AllowAny]

    def post(self, request):
        serializer = RegisterSerializer(data=request.data)
        if not serializer.is_valid():
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

        user = serializer.save()
        refresh = RefreshToken.for_user(user)

        return Response({
            'message': 'Account created successfully.',
            'user':    UserSerializer(user).data,
            'tokens':  {
                'access':  str(refresh.access_token),
                'refresh': str(refresh),
            },
        }, status=status.HTTP_201_CREATED)


class LoginView(TokenObtainPairView):
    """
    POST /api/auth/login/
    Returns access + refresh tokens plus user profile.
    """
    permission_classes    = [permissions.AllowAny]
    serializer_class      = CustomTokenSerializer


class LogoutView(APIView):
    """
    POST /api/auth/logout/
    Blacklists the refresh token so it can't be reused.
    """
    def post(self, request):
        refresh_token = request.data.get('refresh')
        if not refresh_token:
            return Response(
                {'error': 'refresh token is required.'},
                status=status.HTTP_400_BAD_REQUEST,
            )
        try:
            token = RefreshToken(refresh_token)
            token.blacklist()
            return Response({'message': 'Logged out successfully.'})
        except Exception:
            return Response(
                {'error': 'Invalid or already blacklisted token.'},
                status=status.HTTP_400_BAD_REQUEST,
            )


class ProfileView(generics.RetrieveUpdateAPIView):
    """
    GET  /api/auth/profile/   → return current user profile
    PUT  /api/auth/profile/   → update current user profile
    PATCH /api/auth/profile/  → partial update
    """
    serializer_class = UserSerializer

    def get_object(self):
        return self.request.user


class ChangePasswordView(APIView):
    """
    POST /api/auth/change-password/
    """
    def post(self, request):
        serializer = ChangePasswordSerializer(
            data=request.data,
            context={'request': request},
        )
        if not serializer.is_valid():
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

        request.user.set_password(serializer.validated_data['new_password'])
        request.user.save()
        return Response({'message': 'Password changed successfully.'})


class UserSearchView(generics.ListAPIView):
    """
    GET /api/auth/users/search/?q=alice
    Search users by email or username to invite to groups.
    Requires at least 2 characters.
    """
    serializer_class = UserMiniSerializer

    def get_queryset(self):
        q = self.request.query_params.get('q', '').strip()
        if len(q) < 2:
            return User.objects.none()
        return (
            User.objects
            .filter(is_active=True)
            .filter(
                models_Q(email__icontains=q) | models_Q(username__icontains=q)
            )
            .exclude(id=self.request.user.id)[:10]
        )

    def list(self, request, *args, **kwargs):
        q = request.query_params.get('q', '').strip()
        if len(q) < 2:
            return Response(
                {'error': 'Search query must be at least 2 characters.'},
                status=status.HTTP_400_BAD_REQUEST,
            )
        return super().list(request, *args, **kwargs)


# Import Q here to avoid top-level circular issues
from django.db.models import Q as models_Q  # noqa: E402
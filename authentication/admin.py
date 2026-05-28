from django.contrib import admin
from django.contrib.auth.admin import UserAdmin as BaseUserAdmin
from .models import User


@admin.register(User)
class UserAdmin(BaseUserAdmin):
    list_display  = ['email', 'username', 'first_name', 'is_active', 'is_staff', 'created_at']
    list_filter   = ['is_active', 'is_staff', 'currency']
    search_fields = ['email', 'username', 'first_name', 'last_name']
    ordering      = ['-created_at']

    fieldsets = (
        ('Credentials',   {'fields': ('email', 'password')}),
        ('Personal Info', {'fields': ('username', 'first_name', 'last_name', 'phone', 'avatar', 'currency')}),
        ('Permissions',   {'fields': ('is_active', 'is_staff', 'is_superuser', 'groups', 'user_permissions')}),
        ('Timestamps',    {'fields': ('created_at', 'updated_at'), 'classes': ('collapse',)}),
    )
    add_fieldsets = (
        (None, {
            'classes': ('wide',),
            'fields':  ('email', 'username', 'first_name', 'password1', 'password2'),
        }),
    )
    readonly_fields = ['created_at', 'updated_at']
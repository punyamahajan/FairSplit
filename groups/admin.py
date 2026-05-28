from django.contrib import admin
from .models import Group, GroupMember


class GroupMemberInline(admin.TabularInline):
    model      = GroupMember
    extra      = 0
    fields     = ['user', 'role', 'joined_at']
    readonly_fields = ['joined_at']


@admin.register(Group)
class GroupAdmin(admin.ModelAdmin):
    list_display   = ['name', 'category', 'created_by', 'is_active', 'created_at']
    list_filter    = ['category', 'is_active']
    search_fields  = ['name', 'created_by__email']
    readonly_fields = ['id', 'created_at', 'updated_at']
    inlines        = [GroupMemberInline]


@admin.register(GroupMember)
class GroupMemberAdmin(admin.ModelAdmin):
    list_display  = ['user', 'group', 'role', 'joined_at']
    list_filter   = ['role']
    search_fields = ['user__email', 'group__name']
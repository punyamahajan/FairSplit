from rest_framework.permissions import BasePermission
from .models import GroupMember


def get_membership(user, group):
    """Helper: return GroupMember or None."""
    return GroupMember.objects.filter(group=group, user=user).first()


class IsGroupMember(BasePermission):
    """
    Allow access only to users who are members of the group.
    Used on expense/settlement endpoints.
    The group object must be passed as view.group or retrieved via group_id.
    """
    message = 'You are not a member of this group.'

    def has_object_permission(self, request, view, obj):
        return GroupMember.objects.filter(group=obj, user=request.user).exists()


class IsGroupAdmin(BasePermission):
    """
    Allow write access only to group admins.
    Read access allowed for any member.
    """
    message = 'You must be a group admin to perform this action.'

    def has_object_permission(self, request, view, obj):
        membership = get_membership(request.user, obj)
        if membership is None:
            return False
        return membership.role == 'admin'
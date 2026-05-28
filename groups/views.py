from rest_framework import generics, status
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework.permissions import IsAuthenticated
from django.shortcuts import get_object_or_404
from django.contrib.auth import get_user_model

from .models import Group, GroupMember
from .serializers import (
    GroupSerializer,
    GroupCreateSerializer,
    AddMemberSerializer,
    UpdateMemberRoleSerializer,
)

User = get_user_model()


# ─── Helpers ──────────────────────────────────────────────────────────────────

def require_membership(user, group):
    """Return the GroupMember or raise 403."""
    member = GroupMember.objects.filter(group=group, user=user).first()
    if not member:
        return None, Response(
            {'error': 'You are not a member of this group.'},
            status=status.HTTP_403_FORBIDDEN,
        )
    return member, None


def require_admin(user, group):
    """Return GroupMember if admin, else raise 403."""
    member, err = require_membership(user, group)
    if err:
        return None, err
    if member.role != 'admin':
        return None, Response(
            {'error': 'Only group admins can perform this action.'},
            status=status.HTTP_403_FORBIDDEN,
        )
    return member, None


# ─── Group CRUD ───────────────────────────────────────────────────────────────

class GroupListCreateView(generics.ListCreateAPIView):
    """
    GET  /api/groups/        → list all groups the user belongs to
    POST /api/groups/        → create a new group (user becomes admin)
    """
    permission_classes = [IsAuthenticated]

    def get_serializer_class(self):
        if self.request.method == 'POST':
            return GroupCreateSerializer
        return GroupSerializer

    def get_queryset(self):
        return Group.objects.filter(
            members__user=self.request.user,
            is_active=True,
        ).select_related('created_by').prefetch_related('members__user')

    def create(self, request, *args, **kwargs):
        serializer = GroupCreateSerializer(
            data=request.data,
            context={'request': request},
        )
        if not serializer.is_valid():
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
        group = serializer.save()
        return Response(
            GroupSerializer(group, context={'request': request}).data,
            status=status.HTTP_201_CREATED,
        )


class GroupDetailView(generics.RetrieveUpdateDestroyAPIView):
    """
    GET    /api/groups/<id>/  → group detail
    PUT    /api/groups/<id>/  → update (admin only)
    PATCH  /api/groups/<id>/  → partial update (admin only)
    DELETE /api/groups/<id>/  → soft-delete (admin only)
    """
    serializer_class   = GroupSerializer
    permission_classes = [IsAuthenticated]

    def get_queryset(self):
        return Group.objects.filter(
            members__user=self.request.user,
            is_active=True,
        ).select_related('created_by').prefetch_related('members__user')

    def update(self, request, *args, **kwargs):
        group = self.get_object()
        _, err = require_admin(request.user, group)
        if err:
            return err
        return super().update(request, *args, **kwargs)

    def destroy(self, request, *args, **kwargs):
        group = self.get_object()
        _, err = require_admin(request.user, group)
        if err:
            return err
        group.is_active = False
        group.save()
        return Response({'message': 'Group deleted.'}, status=status.HTTP_200_OK)


# ─── Group Members ────────────────────────────────────────────────────────────

class GroupMemberListView(APIView):
    """
    GET  /api/groups/<id>/members/           → list members
    POST /api/groups/<id>/members/           → add member (admin only)
    """
    permission_classes = [IsAuthenticated]

    def _get_group(self, pk):
        return get_object_or_404(Group, pk=pk, is_active=True)

    def get(self, request, pk):
        group = self._get_group(pk)
        _, err = require_membership(request.user, group)
        if err:
            return err
        from .serializers import GroupMemberSerializer
        members = group.members.select_related('user').all()
        return Response(GroupMemberSerializer(members, many=True).data)

    def post(self, request, pk):
        group = self._get_group(pk)
        _, err = require_admin(request.user, group)
        if err:
            return err

        serializer = AddMemberSerializer(data=request.data)
        if not serializer.is_valid():
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

        user_id = serializer.validated_data['user_id']
        role    = serializer.validated_data['role']
        user    = User.objects.get(id=user_id)

        if GroupMember.objects.filter(group=group, user=user).exists():
            return Response(
                {'error': 'User is already a member of this group.'},
                status=status.HTTP_400_BAD_REQUEST,
            )

        GroupMember.objects.create(group=group, user=user, role=role)
        return Response(
            {'message': f'{user.username} added to group as {role}.'},
            status=status.HTTP_201_CREATED,
        )


class GroupMemberDetailView(APIView):
    """
    PATCH  /api/groups/<id>/members/<member_id>/  → change role (admin only)
    DELETE /api/groups/<id>/members/<member_id>/  → remove member (admin only)
    """
    permission_classes = [IsAuthenticated]

    def _get_objects(self, pk, member_id):
        group  = get_object_or_404(Group, pk=pk, is_active=True)
        member = get_object_or_404(GroupMember, pk=member_id, group=group)
        return group, member

    def patch(self, request, pk, member_id):
        group, member = self._get_objects(pk, member_id)
        _, err = require_admin(request.user, group)
        if err:
            return err

        serializer = UpdateMemberRoleSerializer(data=request.data)
        if not serializer.is_valid():
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

        member.role = serializer.validated_data['role']
        member.save()
        return Response({'message': f'Role updated to {member.role}.'})

    def delete(self, request, pk, member_id):
        group, member = self._get_objects(pk, member_id)
        _, err = require_admin(request.user, group)
        if err:
            return err

        # Prevent removing last admin
        if member.role == 'admin':
            admin_count = group.members.filter(role='admin').count()
            if admin_count == 1:
                return Response(
                    {'error': 'Cannot remove the last admin. Assign another admin first.'},
                    status=status.HTTP_400_BAD_REQUEST,
                )

        member.delete()
        return Response({'message': 'Member removed from group.'})


class LeaveGroupView(APIView):
    """
    POST /api/groups/<id>/leave/
    Current user leaves the group.
    """
    permission_classes = [IsAuthenticated]

    def post(self, request, pk):
        group  = get_object_or_404(Group, pk=pk, is_active=True)
        member, err = require_membership(request.user, group)
        if err:
            return err

        if member.role == 'admin' and group.members.filter(role='admin').count() == 1:
            return Response(
                {'error': 'Transfer admin role before leaving.'},
                status=status.HTTP_400_BAD_REQUEST,
            )

        member.delete()
        return Response({'message': 'You have left the group.'})
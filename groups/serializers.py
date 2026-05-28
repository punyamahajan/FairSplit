from rest_framework import serializers
from django.contrib.auth import get_user_model
from .models import Group, GroupMember
from authentication.serializers import UserMiniSerializer

User = get_user_model()


class GroupMemberSerializer(serializers.ModelSerializer):
    user = UserMiniSerializer(read_only=True)

    class Meta:
        model  = GroupMember
        fields = ['id', 'user', 'role', 'joined_at']


class GroupSerializer(serializers.ModelSerializer):
    """Full group detail with members list."""
    created_by   = UserMiniSerializer(read_only=True)
    members      = GroupMemberSerializer(many=True, read_only=True)
    member_count = serializers.SerializerMethodField()
    my_role      = serializers.SerializerMethodField()

    class Meta:
        model  = Group
        fields = [
            'id', 'name', 'description', 'category',
            'created_by', 'is_active', 'created_at',
            'member_count', 'my_role', 'members',
        ]
        read_only_fields = ['id', 'created_by', 'created_at', 'is_active']

    def get_member_count(self, obj):
        return obj.members.count()

    def get_my_role(self, obj):
        request = self.context.get('request')
        if not request:
            return None
        member = obj.members.filter(user=request.user).first()
        return member.role if member else None


class GroupCreateSerializer(serializers.ModelSerializer):
    """Used only for POST — simpler, no nested data."""
    class Meta:
        model  = Group
        fields = ['name', 'description', 'category']

    def create(self, validated_data):
        user  = self.context['request'].user
        group = Group.objects.create(created_by=user, **validated_data)
        # Creator automatically becomes admin member
        GroupMember.objects.create(group=group, user=user, role='admin')
        return group


class AddMemberSerializer(serializers.Serializer):
    """Validate adding a member to a group."""
    user_id = serializers.UUIDField()
    role    = serializers.ChoiceField(choices=['admin', 'member'], default='member')

    def validate_user_id(self, value):
        if not User.objects.filter(id=value, is_active=True).exists():
            raise serializers.ValidationError('User not found.')
        return value


class UpdateMemberRoleSerializer(serializers.Serializer):
    role = serializers.ChoiceField(choices=['admin', 'member'])
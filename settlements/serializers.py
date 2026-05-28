from rest_framework import serializers
from django.contrib.auth import get_user_model
from authentication.serializers import UserMiniSerializer
from groups.models import GroupMember
from .models import Settlement

User = get_user_model()


class SettlementSerializer(serializers.ModelSerializer):
    """Full settlement detail — used for GET responses."""
    payer = UserMiniSerializer(read_only=True)
    payee = UserMiniSerializer(read_only=True)

    class Meta:
        model  = Settlement
        fields = [
            'id', 'group', 'payer', 'payee', 'amount', 'currency',
            'method', 'status', 'note', 'confirmed_at', 'created_at',
        ]


class SettlementCreateSerializer(serializers.Serializer):
    """Validate creating a new settlement record."""
    group_id  = serializers.UUIDField()
    payee_id  = serializers.UUIDField()
    amount    = serializers.DecimalField(max_digits=12, decimal_places=2, min_value=0.01)
    currency  = serializers.CharField(max_length=3, default='USD')
    method    = serializers.ChoiceField(choices=Settlement.METHOD_CHOICES, default='other')
    note      = serializers.CharField(required=False, allow_blank=True, default='')

    def validate(self, attrs):
        request  = self.context['request']
        payer    = request.user
        group_id = attrs['group_id']
        payee_id = attrs['payee_id']

        # Must be a member of the group
        if not GroupMember.objects.filter(group_id=group_id, user=payer).exists():
            raise serializers.ValidationError('You are not a member of this group.')

        # Payee must also be a member
        if not GroupMember.objects.filter(group_id=group_id, user_id=payee_id).exists():
            raise serializers.ValidationError('Payee is not a member of this group.')

        # Can't pay yourself
        if str(payer.id) == str(payee_id):
            raise serializers.ValidationError('You cannot settle a payment to yourself.')

        try:
            attrs['payee'] = User.objects.get(id=payee_id)
        except User.DoesNotExist:
            raise serializers.ValidationError('Payee user not found.')

        return attrs

    def create(self, validated_data):
        from groups.models import Group
        group = Group.objects.get(id=validated_data['group_id'])
        return Settlement.objects.create(
            group    = group,
            payer    = self.context['request'].user,
            payee    = validated_data['payee'],
            amount   = validated_data['amount'],
            currency = validated_data.get('currency', 'USD'),
            method   = validated_data.get('method', 'other'),
            note     = validated_data.get('note', ''),
        )


class SettlementConfirmSerializer(serializers.Serializer):
    action = serializers.ChoiceField(choices=['confirm', 'reject'])


class OptimizedTransactionSerializer(serializers.Serializer):
    """One row in the optimized settlement plan."""
    from_user_id   = serializers.UUIDField()
    to_user_id     = serializers.UUIDField()
    amount         = serializers.DecimalField(max_digits=12, decimal_places=2)
    from_username  = serializers.CharField()
    to_username    = serializers.CharField()
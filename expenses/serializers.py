from decimal import Decimal
from rest_framework import serializers
from django.contrib.auth import get_user_model

from authentication.serializers import UserMiniSerializer
from groups.models import GroupMember
from core.split_calculator import calculate_shares
from .models import Expense, ExpenseParticipant

User = get_user_model()


# ─── Participant input (used inside ExpenseCreateSerializer) ──────────────────

class ParticipantInputSerializer(serializers.Serializer):
    """
    Validates one participant entry during expense creation.
    Different split types need different fields.
    """
    user_id      = serializers.UUIDField()
    weight       = serializers.DecimalField(max_digits=8,  decimal_places=2, required=False)
    percentage   = serializers.DecimalField(max_digits=5,  decimal_places=2, required=False)
    share_amount = serializers.DecimalField(max_digits=12, decimal_places=2, required=False)
    note         = serializers.CharField(max_length=200, required=False, allow_blank=True, default='')


# ─── Read serializer ──────────────────────────────────────────────────────────

class ExpenseParticipantSerializer(serializers.ModelSerializer):
    user        = UserMiniSerializer(read_only=True)
    outstanding = serializers.ReadOnlyField()

    class Meta:
        model  = ExpenseParticipant
        fields = [
            'id', 'user', 'share_amount', 'paid_share',
            'outstanding', 'weight', 'percentage', 'note',
        ]


class ExpenseSerializer(serializers.ModelSerializer):
    """Full expense detail — used for GET responses."""
    paid_by      = UserMiniSerializer(read_only=True)
    created_by   = UserMiniSerializer(read_only=True)
    participants = ExpenseParticipantSerializer(many=True, read_only=True)

    class Meta:
        model  = Expense
        fields = [
            'id', 'group', 'title', 'description', 'amount', 'currency',
            'category', 'split_type', 'paid_by', 'date', 'receipt',
            'is_sponsor', 'status', 'created_by', 'created_at',
            'participants',
        ]


# ─── Write serializer ─────────────────────────────────────────────────────────

class ExpenseCreateSerializer(serializers.Serializer):
    """
    Validates expense creation.
    Handles all 5 split types and participant data.
    """
    title        = serializers.CharField(max_length=200)
    description  = serializers.CharField(required=False, allow_blank=True, default='')
    amount       = serializers.DecimalField(max_digits=12, decimal_places=2, min_value=Decimal('0.01'))
    currency     = serializers.CharField(max_length=3, default='USD')
    category     = serializers.ChoiceField(choices=Expense.CATEGORY_CHOICES, default='other')
    split_type   = serializers.ChoiceField(choices=Expense.SPLIT_CHOICES, default='equal')
    paid_by      = serializers.UUIDField()
    date         = serializers.DateField()
    receipt      = serializers.ImageField(required=False)
    is_sponsor   = serializers.BooleanField(default=False)
    participants = ParticipantInputSerializer(many=True)

    def validate_paid_by(self, value):
        group = self.context['group']
        if not GroupMember.objects.filter(group=group, user_id=value).exists():
            raise serializers.ValidationError('paid_by user is not a group member.')
        try:
            return User.objects.get(id=value)
        except User.DoesNotExist:
            raise serializers.ValidationError('User not found.')

    def validate_participants(self, participants):
        if not participants:
            raise serializers.ValidationError('At least one participant is required.')
        return participants

    def validate(self, attrs):
        group        = self.context['group']
        split_type   = attrs.get('split_type')
        participants = attrs.get('participants', [])

        # All participants must be group members
        group_user_ids = set(
            GroupMember.objects.filter(group=group).values_list('user_id', flat=True)
        )
        for p in participants:
            if p['user_id'] not in group_user_ids:
                raise serializers.ValidationError(
                    f"User {p['user_id']} is not a member of this group."
                )

        # Validate split-type specific fields
        if split_type == 'percentage':
            for p in participants:
                if not p.get('percentage'):
                    raise serializers.ValidationError(
                        'All participants need a percentage for percentage split.'
                    )

        if split_type == 'exact':
            for p in participants:
                if not p.get('share_amount'):
                    raise serializers.ValidationError(
                        'All participants need share_amount for exact split.'
                    )

        if split_type == 'weighted':
            for p in participants:
                if not p.get('weight'):
                    raise serializers.ValidationError(
                        'All participants need weight for weighted split.'
                    )

        return attrs

    def create(self, validated_data):
        participants_data = validated_data.pop('participants')
        paid_by_user      = validated_data.pop('paid_by')
        group             = self.context['group']
        request_user      = self.context['request'].user

        # Compute shares using split calculator
        amount     = validated_data['amount']
        split_type = validated_data['split_type']

        computed = calculate_shares(
            split_type=split_type,
            total_amount=amount,
            participants=[dict(p) for p in participants_data],
        )

        # Create expense
        expense = Expense.objects.create(
            group=group,
            paid_by=paid_by_user,
            created_by=request_user,
            **validated_data,
        )

        # Create participant records
        for p_data in computed:
            user_id      = p_data.pop('user_id')
            share_amount = p_data.pop('share_amount')
            participant_user = User.objects.get(id=user_id)

            # Payer's own share is already settled
            paid_share = share_amount if participant_user == paid_by_user else Decimal('0.00')

            ExpenseParticipant.objects.create(
                expense      = expense,
                user         = participant_user,
                share_amount = share_amount,
                paid_share   = paid_share,
                weight       = p_data.get('weight'),
                percentage   = p_data.get('percentage'),
                note         = p_data.get('note', ''),
            )

        return expense


class ExpenseUpdateSerializer(serializers.ModelSerializer):
    """Allow editing metadata only — never change splits after creation."""
    class Meta:
        model  = Expense
        fields = ['title', 'description', 'category', 'date', 'receipt']
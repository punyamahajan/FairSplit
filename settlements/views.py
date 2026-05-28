from rest_framework import status
from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework.permissions import IsAuthenticated
from django.shortcuts import get_object_or_404
from django.utils import timezone

from groups.models import Group, GroupMember
from .models import Settlement
from .serializers import (
    SettlementSerializer,
    SettlementCreateSerializer,
    SettlementConfirmSerializer,
    OptimizedTransactionSerializer,
)
from .services import get_group_balances, get_optimized_plan, get_balance_between, apply_settlement


# ─── Helper ───────────────────────────────────────────────────────────────────

def check_group_member(group_id, user):
    group = get_object_or_404(Group, pk=group_id, is_active=True)
    if not GroupMember.objects.filter(group=group, user=user).exists():
        return None, Response(
            {'error': 'You are not a member of this group.'},
            status=status.HTTP_403_FORBIDDEN,
        )
    return group, None


# ─── Settlement List + Create ─────────────────────────────────────────────────

class SettlementListCreateView(APIView):
    """
    GET  /api/settlements/?group_id=<uuid>   → list settlements in group
    POST /api/settlements/                   → record a new payment
    """
    permission_classes = [IsAuthenticated]

    def get(self, request):
        group_id = request.query_params.get('group_id')
        if not group_id:
            return Response({'error': 'group_id is required.'}, status=status.HTTP_400_BAD_REQUEST)

        group, err = check_group_member(group_id, request.user)
        if err:
            return err

        settlements = Settlement.objects.filter(
            group=group
        ).select_related('payer', 'payee')

        # Optional filter by status
        s_status = request.query_params.get('status')
        if s_status:
            settlements = settlements.filter(status=s_status)

        return Response(SettlementSerializer(settlements, many=True).data)

    def post(self, request):
        serializer = SettlementCreateSerializer(
            data=request.data,
            context={'request': request},
        )
        if not serializer.is_valid():
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

        settlement = serializer.save()
        return Response(
            SettlementSerializer(settlement).data,
            status=status.HTTP_201_CREATED,
        )


# ─── Settlement Detail + Confirm ─────────────────────────────────────────────

class SettlementDetailView(APIView):
    """
    GET  /api/settlements/<id>/   → detail
    """
    permission_classes = [IsAuthenticated]

    def get(self, request, pk):
        settlement = get_object_or_404(Settlement, pk=pk)
        _, err = check_group_member(settlement.group_id, request.user)
        if err:
            return err
        return Response(SettlementSerializer(settlement).data)


class SettlementConfirmView(APIView):
    """
    POST /api/settlements/<id>/confirm/

    Only the payee (the person who RECEIVED the money) can confirm or reject.
    Confirming applies the payment to ExpenseParticipant.paid_share fields.
    """
    permission_classes = [IsAuthenticated]

    def post(self, request, pk):
        settlement = get_object_or_404(Settlement, pk=pk)

        # Only payee can confirm/reject
        if settlement.payee != request.user:
            return Response(
                {'error': 'Only the payee can confirm or reject this settlement.'},
                status=status.HTTP_403_FORBIDDEN,
            )

        if settlement.status != 'pending':
            return Response(
                {'error': f'Settlement is already {settlement.status}.'},
                status=status.HTTP_400_BAD_REQUEST,
            )

        serializer = SettlementConfirmSerializer(data=request.data)
        if not serializer.is_valid():
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

        action = serializer.validated_data['action']

        if action == 'confirm':
            settlement.status       = 'confirmed'
            settlement.confirmed_at = timezone.now()
            settlement.save()

            # Apply payment to expense balances
            rows_updated = apply_settlement(settlement)
            return Response({
                'message':      'Settlement confirmed.',
                'rows_updated': rows_updated,
                'settlement':   SettlementSerializer(settlement).data,
            })

        else:  # reject
            settlement.status = 'rejected'
            settlement.save()
            return Response({
                'message':    'Settlement rejected.',
                'settlement': SettlementSerializer(settlement).data,
            })


# ─── Optimized Settlement Plan ────────────────────────────────────────────────

class OptimizedPlanView(APIView):
    """
    GET /api/settlements/optimized/?group_id=<uuid>

    Returns the minimum number of transactions that zeros all debts.

    Example response:
    [
      {
        "from_user_id":  "uuid-bob",
        "to_user_id":    "uuid-alice",
        "amount":        "75.00",
        "from_username": "bob",
        "to_username":   "alice"
      }
    ]
    """
    permission_classes = [IsAuthenticated]

    def get(self, request):
        group_id = request.query_params.get('group_id')
        if not group_id:
            return Response({'error': 'group_id is required.'}, status=status.HTTP_400_BAD_REQUEST)

        group, err = check_group_member(group_id, request.user)
        if err:
            return err

        plan = get_optimized_plan(group.id)
        return Response({
            'group_id':     str(group.id),
            'group_name':   group.name,
            'transactions': plan,
            'count':        len(plan),
        })


# ─── Group Balances ───────────────────────────────────────────────────────────

class GroupBalancesView(APIView):
    """
    GET /api/settlements/balances/?group_id=<uuid>

    Returns net balance per user.
    Positive → user is owed money.
    Negative → user owes money.
    """
    permission_classes = [IsAuthenticated]

    def get(self, request):
        group_id = request.query_params.get('group_id')
        if not group_id:
            return Response({'error': 'group_id is required.'}, status=status.HTTP_400_BAD_REQUEST)

        group, err = check_group_member(group_id, request.user)
        if err:
            return err

        from django.contrib.auth import get_user_model
        User = get_user_model()

        balances = get_group_balances(group.id)
        result   = []

        for user_id, amount in balances.items():
            try:
                user = User.objects.get(id=user_id)
                result.append({
                    'user_id':   user_id,
                    'username':  user.username,
                    'full_name': user.full_name,
                    'balance':   str(round(amount, 2)),
                    'direction': 'owed_to_you' if amount > 0 else 'you_owe',
                })
            except User.DoesNotExist:
                pass

        return Response({
            'group_id':   str(group.id),
            'group_name': group.name,
            'balances':   result,
        })


# ─── Balance Between Two Users ────────────────────────────────────────────────

class PairBalanceView(APIView):
    """
    GET /api/settlements/between/<other_user_id>/?group_id=<uuid>

    Net amount between the current user and another specific user.
    """
    permission_classes = [IsAuthenticated]

    def get(self, request, other_user_id):
        group_id = request.query_params.get('group_id')
        if not group_id:
            return Response({'error': 'group_id is required.'}, status=status.HTTP_400_BAD_REQUEST)

        group, err = check_group_member(group_id, request.user)
        if err:
            return err

        result = get_balance_between(group.id, request.user.id, other_user_id)

        direction_label = {
            'a_owes_b': 'you_owe',
            'b_owes_a': 'owed_to_you',
            'settled':  'settled',
        }

        return Response({
            'group_id':     str(group.id),
            'other_user_id': str(other_user_id),
            'amount':        str(result['amount']),
            'direction':     direction_label[result['direction']],
        })
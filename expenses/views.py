from decimal import Decimal
from rest_framework import status
from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework.permissions import IsAuthenticated
from django.shortcuts import get_object_or_404
from django.utils import timezone
from django.db.models import Q, Sum

from groups.models import Group, GroupMember
from .models import Expense, ExpenseParticipant
from .serializers import ExpenseSerializer, ExpenseCreateSerializer, ExpenseUpdateSerializer


# ─── Helper ───────────────────────────────────────────────────────────────────

def get_group_or_403(pk, user):
    """Return group if user is a member, else return 403 response."""
    group = get_object_or_404(Group, pk=pk, is_active=True)
    if not GroupMember.objects.filter(group=group, user=user).exists():
        return None, Response(
            {'error': 'You are not a member of this group.'},
            status=status.HTTP_403_FORBIDDEN,
        )
    return group, None


# ─── Expense List + Create ────────────────────────────────────────────────────

class ExpenseListCreateView(APIView):
    """
    GET  /api/expenses/?group_id=<uuid>   → list expenses in a group
    POST /api/expenses/                   → create expense (group_id in body)

    Query params for GET:
      group_id   (required)
      category   filter by category
      split_type filter by split type
      search     search in title/description
    """
    permission_classes = [IsAuthenticated]

    def get(self, request):
        group_id = request.query_params.get('group_id')
        if not group_id:
            return Response(
                {'error': 'group_id query parameter is required.'},
                status=status.HTTP_400_BAD_REQUEST,
            )

        group, err = get_group_or_403(group_id, request.user)
        if err:
            return err

        qs = Expense.objects.filter(
            group=group, status='active'
        ).select_related('paid_by', 'created_by').prefetch_related('participants__user')

        # Optional filters
        category   = request.query_params.get('category')
        split_type = request.query_params.get('split_type')
        search     = request.query_params.get('search')

        if category:
            qs = qs.filter(category=category)
        if split_type:
            qs = qs.filter(split_type=split_type)
        if search:
            qs = qs.filter(Q(title__icontains=search) | Q(description__icontains=search))

        serializer = ExpenseSerializer(qs, many=True)
        return Response(serializer.data)

    def post(self, request):
        group_id = request.data.get('group_id')
        if not group_id:
            return Response(
                {'error': 'group_id is required.'},
                status=status.HTTP_400_BAD_REQUEST,
            )

        group, err = get_group_or_403(group_id, request.user)
        if err:
            return err

        serializer = ExpenseCreateSerializer(
            data=request.data,
            context={'group': group, 'request': request},
        )
        if not serializer.is_valid():
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

        try:
            expense = serializer.save()
        except ValueError as e:
            return Response({'error': str(e)}, status=status.HTTP_400_BAD_REQUEST)

        return Response(
            ExpenseSerializer(expense).data,
            status=status.HTTP_201_CREATED,
        )


# ─── Expense Detail ───────────────────────────────────────────────────────────

class ExpenseDetailView(APIView):
    """
    GET    /api/expenses/<id>/   → expense detail
    PATCH  /api/expenses/<id>/   → update metadata (member only)
    DELETE /api/expenses/<id>/   → soft-delete (creator or admin)
    """
    permission_classes = [IsAuthenticated]

    def _get_expense_and_check_member(self, pk, user):
        expense = get_object_or_404(Expense, pk=pk, status='active')
        if not GroupMember.objects.filter(group=expense.group, user=user).exists():
            return None, Response(
                {'error': 'You are not a member of this group.'},
                status=status.HTTP_403_FORBIDDEN,
            )
        return expense, None

    def get(self, request, pk):
        expense, err = self._get_expense_and_check_member(pk, request.user)
        if err:
            return err
        return Response(ExpenseSerializer(expense).data)

    def patch(self, request, pk):
        expense, err = self._get_expense_and_check_member(pk, request.user)
        if err:
            return err

        serializer = ExpenseUpdateSerializer(expense, data=request.data, partial=True)
        if not serializer.is_valid():
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
        serializer.save()
        return Response(ExpenseSerializer(expense).data)

    def delete(self, request, pk):
        expense, err = self._get_expense_and_check_member(pk, request.user)
        if err:
            return err

        # Only creator or group admin can delete
        is_creator = expense.created_by == request.user
        is_admin   = GroupMember.objects.filter(
            group=expense.group, user=request.user, role='admin'
        ).exists()

        if not is_creator and not is_admin:
            return Response(
                {'error': 'Only the expense creator or a group admin can delete this.'},
                status=status.HTTP_403_FORBIDDEN,
            )

        expense.status = 'deleted'
        expense.save()
        return Response({'message': 'Expense deleted.'})


# ─── My Expenses in a Group ───────────────────────────────────────────────────

class MyExpensesView(APIView):
    """
    GET /api/expenses/mine/?group_id=<uuid>
    Expenses where the current user is a participant.
    """
    permission_classes = [IsAuthenticated]

    def get(self, request):
        group_id = request.query_params.get('group_id')
        if not group_id:
            return Response({'error': 'group_id is required.'}, status=status.HTTP_400_BAD_REQUEST)

        group, err = get_group_or_403(group_id, request.user)
        if err:
            return err

        expenses = Expense.objects.filter(
            group=group,
            status='active',
            participants__user=request.user,
        ).distinct().select_related('paid_by', 'created_by').prefetch_related('participants__user')

        return Response(ExpenseSerializer(expenses, many=True).data)


# ─── Group Financial Summary ──────────────────────────────────────────────────

class GroupSummaryView(APIView):
    """
    GET /api/expenses/summary/?group_id=<uuid>
    Returns financial summary for the current user in a group.

    you_owe      — total the current user still owes others
    owed_to_you  — total others still owe to the current user
    net          — net position (positive = overall owed to you)
    """
    permission_classes = [IsAuthenticated]

    def get(self, request):
        group_id = request.query_params.get('group_id')
        if not group_id:
            return Response({'error': 'group_id is required.'}, status=status.HTTP_400_BAD_REQUEST)

        group, err = get_group_or_403(group_id, request.user)
        if err:
            return err

        user = request.user

        # What user owes (user is participant, someone else paid)
        owed_qs = ExpenseParticipant.objects.filter(
            expense__group=group,
            expense__status='active',
            user=user,
        ).exclude(expense__paid_by=user).aggregate(
            total=Sum('share_amount'),
            paid=Sum('paid_share'),
        )
        you_owe = (owed_qs['total'] or Decimal('0')) - (owed_qs['paid'] or Decimal('0'))

        # What others owe to user (user paid, others are participants)
        owes_qs = ExpenseParticipant.objects.filter(
            expense__group=group,
            expense__status='active',
            expense__paid_by=user,
        ).exclude(user=user).aggregate(
            total=Sum('share_amount'),
            paid=Sum('paid_share'),
        )
        owed_to_you = (owes_qs['total'] or Decimal('0')) - (owes_qs['paid'] or Decimal('0'))

        return Response({
            'group_id':    str(group.id),
            'group_name':  group.name,
            'you_owe':     str(round(you_owe, 2)),
            'owed_to_you': str(round(owed_to_you, 2)),
            'net':         str(round(owed_to_you - you_owe, 2)),
        })
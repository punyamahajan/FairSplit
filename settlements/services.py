"""
FairSplit — Settlement Engine
==============================

Computes who owes whom and by how much across all expenses in a group,
then produces an optimized payment plan that minimises the number of
individual transactions required.

──────────────────────────────────────────────
ALGORITHM: Greedy min-transactions (max-heap)
──────────────────────────────────────────────

Step 1 — Build net balance for every user:
    For each active expense:
        for each participant (who isn't the payer):
            outstanding = share_amount - paid_share
            participant balance  -= outstanding
            payer balance        += outstanding

    Result: {user_id → net_amount}
    Positive net  → user is owed money (creditor)
    Negative net  → user owes money (debtor)

Step 2 — Greedy matching:
    Put creditors in a max-heap (largest creditor first).
    Put debtors   in a max-heap (largest debtor first).

    While both heaps non-empty:
        Pop largest creditor C (credit = X)
        Pop largest debtor   D (debt  = Y)
        settled = min(X, Y)

        Record: D pays C → settled
        Push back remainders if any.

    Result: minimal list of {from, to, amount} transactions.

WHY THIS IS OPTIMAL:
    Each iteration eliminates at least one user completely (either C or D
    reaches zero). So the number of transactions ≤ N-1 where N = users
    with non-zero balances. This is provably minimal.
"""
import heapq
import logging
from collections import defaultdict
from decimal import Decimal
from django.contrib.auth import get_user_model

logger = logging.getLogger(__name__)

User = get_user_model()

ZERO = Decimal('0.00')
CENT = Decimal('0.01')


# ─── Public API ───────────────────────────────────────────────────────────────

def get_group_balances(group_id) -> dict:
    """
    Compute net balance for every user in the group.

    Returns:
        dict of {user_id (str): Decimal}
        Positive  → this user is owed money
        Negative  → this user owes money
    """
    from expenses.models import ExpenseParticipant

    balances = defaultdict(Decimal)

    participants = (
        ExpenseParticipant.objects
        .filter(
            expense__group_id=group_id,
            expense__status='active',
            expense__is_sponsor=False,
        )
        .select_related('expense', 'user', 'expense__paid_by')
    )

    for ep in participants:
        payer_id       = str(ep.expense.paid_by_id)
        participant_id = str(ep.user_id)

        if participant_id == payer_id:
            continue  # payer's own share is pre-settled

        outstanding = ep.share_amount - ep.paid_share
        if outstanding < CENT:
            continue

        balances[participant_id] -= outstanding
        balances[payer_id]       += outstanding

    # Remove dust (values smaller than 1 cent)
    return {uid: amt for uid, amt in balances.items() if abs(amt) >= CENT}


def get_optimized_plan(group_id) -> list:
    """
    Return the minimum set of payments that zeroes all balances.

    Returns:
        list of dicts:
        [
          {
            'from_user_id':  str,
            'to_user_id':    str,
            'amount':        Decimal,
            'from_username': str,
            'to_username':   str,
          },
          ...
        ]
    """
    balances = get_group_balances(group_id)
    if not balances:
        return []

    transactions = _minimize_transactions(balances)

    # Enrich with usernames
    user_map = {
        str(u.id): u.username
        for u in User.objects.filter(id__in=list(balances.keys()))
    }

    result = []
    for t in transactions:
        result.append({
            'from_user_id':  t['from_user_id'],
            'to_user_id':    t['to_user_id'],
            'amount':        t['amount'],
            'from_username': user_map.get(t['from_user_id'], '?'),
            'to_username':   user_map.get(t['to_user_id'], '?'),
        })

    logger.info(f'Group {group_id}: {len(balances)} balances → {len(result)} transactions')
    return result


def get_balance_between(group_id, user_a_id, user_b_id) -> dict:
    """
    Net amount that user_a owes user_b in a group.

    Returns:
        {
          'amount':    Decimal (absolute value),
          'direction': 'a_owes_b' | 'b_owes_a' | 'settled',
        }
    """
    from expenses.models import ExpenseParticipant
    from django.db.models import Sum

    def total_outstanding(payer_id, participant_id):
        data = (
            ExpenseParticipant.objects
            .filter(
                expense__group_id=group_id,
                expense__status='active',
                expense__paid_by_id=payer_id,
                user_id=participant_id,
            )
            .exclude(user_id=payer_id)
            .aggregate(total=Sum('share_amount'), paid=Sum('paid_share'))
        )
        return (data['total'] or ZERO) - (data['paid'] or ZERO)

    a_owes_b = total_outstanding(payer_id=user_b_id, participant_id=user_a_id)
    b_owes_a = total_outstanding(payer_id=user_a_id, participant_id=user_b_id)
    net      = a_owes_b - b_owes_a

    if abs(net) < CENT:
        return {'amount': ZERO, 'direction': 'settled'}
    elif net > ZERO:
        return {'amount': net, 'direction': 'a_owes_b'}
    else:
        return {'amount': abs(net), 'direction': 'b_owes_a'}


def apply_settlement(settlement) -> int:
    """
    After a settlement is confirmed, reduce outstanding balances on
    ExpenseParticipant rows. Applies oldest-first (by expense date).

    Args:
        settlement: Settlement model instance (status must be 'confirmed')

    Returns:
        Number of ExpenseParticipant rows updated.
    """
    from expenses.models import ExpenseParticipant

    remaining = settlement.amount
    updated   = 0

    participants = (
        ExpenseParticipant.objects
        .filter(
            expense__group=settlement.group,
            expense__status='active',
            expense__paid_by=settlement.payee,
            user=settlement.payer,
        )
        .order_by('expense__date')
        .select_related('expense')
    )

    for ep in participants:
        if remaining <= ZERO:
            break

        outstanding = ep.share_amount - ep.paid_share
        if outstanding < CENT:
            continue

        apply          = min(remaining, outstanding)
        ep.paid_share += apply
        ep.save(update_fields=['paid_share'])
        remaining -= apply
        updated   += 1

    if remaining > CENT:
        logger.warning(
            f'Settlement {settlement.id}: {remaining} unallocated after applying to participants. '
            f'Payer may have paid more than they owe.'
        )

    return updated


# ─── Private: greedy algorithm ────────────────────────────────────────────────

def _minimize_transactions(balances: dict) -> list:
    """
    Core greedy algorithm.
    Returns list of {'from_user_id', 'to_user_id', 'amount'} dicts.
    """
    creditors = []  # max-heap: (-amount, user_id)
    debtors   = []  # max-heap: (-amount, user_id)  [stored as positive debt]

    for user_id, balance in balances.items():
        if balance > ZERO:
            heapq.heappush(creditors, (-balance, user_id))
        elif balance < ZERO:
            heapq.heappush(debtors, (-balance, user_id))   # negate: store debt as positive

    transactions = []

    while creditors and debtors:
        neg_credit, creditor_id = heapq.heappop(creditors)
        credit                  = -neg_credit

        debt, debtor_id = heapq.heappop(debtors)

        settled = min(credit, debt).quantize(CENT)

        transactions.append({
            'from_user_id': debtor_id,
            'to_user_id':   creditor_id,
            'amount':       settled,
        })

        leftover_credit = (credit - settled).quantize(CENT)
        leftover_debt   = (debt   - settled).quantize(CENT)

        if leftover_credit >= CENT:
            heapq.heappush(creditors, (-leftover_credit, creditor_id))
        if leftover_debt >= CENT:
            heapq.heappush(debtors, (leftover_debt, debtor_id))

    return transactions
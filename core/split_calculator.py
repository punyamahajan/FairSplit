"""
FairSplit — Split Calculator
============================

Computes each participant's share_amount for an expense.

HOW TO USE:
    from core.split_calculator import calculate_shares

    result = calculate_shares(
        split_type='equal',
        total_amount=Decimal('90.00'),
        participants=[
            {'user_id': 'uuid-alice'},
            {'user_id': 'uuid-bob'},
            {'user_id': 'uuid-charlie'},
        ]
    )
    # result → [
    #   {'user_id': 'uuid-alice',   'share_amount': Decimal('30.00')},
    #   {'user_id': 'uuid-bob',     'share_amount': Decimal('30.00')},
    #   {'user_id': 'uuid-charlie', 'share_amount': Decimal('30.00')},
    # ]

SUPPORTED SPLIT TYPES:
    equal       Divide total evenly
    percentage  Each user declares %, must sum to 100
    exact       Each user declares exact amount, must sum to total
    weighted    Proportional weights (e.g. 2:1 means 66%:33%)
    sponsor     Everyone's share = 0 (payer treats, no debt)

ROUNDING:
    All values rounded to 2 decimal places.
    The last participant absorbs any rounding remainder
    so that sum(shares) == total exactly.
"""
from decimal import Decimal, ROUND_HALF_UP

CENT = Decimal('0.01')
ZERO = Decimal('0.00')


def calculate_shares(split_type: str, total_amount: Decimal, participants: list) -> list:
    """
    Main entry point.

    Args:
        split_type:   str
        total_amount: Decimal
        participants: list of dicts with user_id and split-specific fields

    Returns:
        Same list with 'share_amount' (Decimal) set on each dict.

    Raises:
        ValueError: if inputs are invalid for the chosen split type.
    """
    total = Decimal(str(total_amount))

    if total <= ZERO:
        raise ValueError('Expense amount must be greater than zero.')
    if not participants:
        raise ValueError('At least one participant is required.')

    # Dispatch to the right function
    handlers = {
        'equal':      _split_equal,
        'percentage': _split_percentage,
        'exact':      _split_exact,
        'weighted':   _split_weighted,
        'sponsor':    _split_sponsor,
    }

    handler = handlers.get(split_type)
    if handler is None:
        raise ValueError(
            f"Unknown split_type '{split_type}'. "
            f"Choose from: {', '.join(handlers.keys())}"
        )

    # Work on copies so we don't mutate caller's data
    data = [dict(p) for p in participants]
    return handler(total, data)


# ─── Split implementations ────────────────────────────────────────────────────

def _split_equal(total: Decimal, participants: list) -> list:
    """Divide total equally. First participant absorbs rounding cents."""
    n    = len(participants)
    base = _round(total / n)
    diff = total - (base * n)          # rounding remainder (usually 0 or ±$0.01)

    for i, p in enumerate(participants):
        p['share_amount'] = base + (diff if i == 0 else ZERO)

    return participants


def _split_percentage(total: Decimal, participants: list) -> list:
    """Each participant has a 'percentage' field. Must sum to 100."""
    for p in participants:
        if p.get('percentage') is None:
            raise ValueError(
                f"Participant {p['user_id']} is missing 'percentage'."
            )

    pct_sum = sum(Decimal(str(p['percentage'])) for p in participants)
    if abs(pct_sum - Decimal('100')) > Decimal('0.01'):
        raise ValueError(
            f"Percentages must sum to 100. Got {pct_sum}."
        )

    allocated = ZERO
    last      = len(participants) - 1

    for i, p in enumerate(participants):
        pct = Decimal(str(p['percentage']))
        if i == last:
            p['share_amount'] = total - allocated        # absorbs rounding
        else:
            share = _round(total * pct / Decimal('100'))
            p['share_amount'] = share
            allocated += share

    return participants


def _split_exact(total: Decimal, participants: list) -> list:
    """Each participant declares their exact amount. Must sum to total."""
    for p in participants:
        if p.get('share_amount') is None:
            raise ValueError(
                f"Participant {p['user_id']} is missing 'share_amount'."
            )
        p['share_amount'] = Decimal(str(p['share_amount']))

    share_sum = sum(p['share_amount'] for p in participants)
    if abs(share_sum - total) > Decimal('0.02'):
        raise ValueError(
            f"Exact amounts must sum to {total}. Got {share_sum} "
            f"(difference: {abs(share_sum - total)})."
        )

    # Tiny rounding correction on last participant
    participants[-1]['share_amount'] += (total - share_sum)
    return participants


def _split_weighted(total: Decimal, participants: list) -> list:
    """Split proportionally by weight (e.g. weight=2 means twice the share)."""
    for p in participants:
        if p.get('weight') is None:
            raise ValueError(
                f"Participant {p['user_id']} is missing 'weight'."
            )

    total_weight = sum(Decimal(str(p['weight'])) for p in participants)
    if total_weight <= ZERO:
        raise ValueError('Total weight must be greater than zero.')

    allocated = ZERO
    last      = len(participants) - 1

    for i, p in enumerate(participants):
        w = Decimal(str(p['weight']))
        if w < ZERO:
            raise ValueError(f"Weight for {p['user_id']} cannot be negative.")
        if i == last:
            p['share_amount'] = total - allocated
        else:
            share = _round(total * w / total_weight)
            p['share_amount'] = share
            allocated += share

    return participants


def _split_sponsor(total: Decimal, participants: list) -> list:
    """
    Sponsor / Treat mode.
    The payer covers everyone — participants owe nothing.
    """
    for p in participants:
        p['share_amount'] = ZERO
    return participants


# ─── Utility ──────────────────────────────────────────────────────────────────

def _round(value: Decimal) -> Decimal:
    return value.quantize(CENT, rounding=ROUND_HALF_UP)
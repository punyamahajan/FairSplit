import uuid
from decimal import Decimal
from django.db import models
from django.conf import settings
from django.core.validators import MinValueValidator


class Expense(models.Model):
    SPLIT_CHOICES = [
        ('equal',      'Equal Split'),
        ('percentage', 'Percentage Split'),
        ('exact',      'Exact Amount'),
        ('weighted',   'Weighted Split'),
        ('sponsor',    'Sponsor / Treat'),
    ]

    CATEGORY_CHOICES = [
        ('food',          'Food & Drinks'),
        ('transport',     'Transport'),
        ('accommodation', 'Accommodation'),
        ('entertainment', 'Entertainment'),
        ('shopping',      'Shopping'),
        ('utilities',     'Utilities'),
        ('medical',       'Medical'),
        ('other',         'Other'),
    ]

    STATUS_CHOICES = [
        ('active',  'Active'),
        ('deleted', 'Deleted'),
    ]

    id          = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    group       = models.ForeignKey(
        'groups.Group',
        on_delete=models.CASCADE,
        related_name='expenses',
    )
    title       = models.CharField(max_length=200)
    description = models.TextField(blank=True)
    amount      = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        validators=[MinValueValidator(Decimal('0.01'))],
    )
    currency    = models.CharField(max_length=3, default='USD')
    category    = models.CharField(max_length=20, choices=CATEGORY_CHOICES, default='other')
    split_type  = models.CharField(max_length=15, choices=SPLIT_CHOICES, default='equal')
    paid_by     = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name='paid_expenses',
    )
    date        = models.DateField()
    receipt     = models.ImageField(upload_to='receipts/', null=True, blank=True)
    status      = models.CharField(max_length=10, choices=STATUS_CHOICES, default='active')
    is_sponsor  = models.BooleanField(
        default=False,
        help_text='If True, payer treats everyone — no debt created.',
    )
    created_by  = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        related_name='created_expenses',
    )
    created_at  = models.DateTimeField(auto_now_add=True)
    updated_at  = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = 'expenses'
        ordering = ['-date', '-created_at']

    def __str__(self):
        return f'{self.title} — {self.amount} {self.currency}'


class ExpenseParticipant(models.Model):
    """
    One row per participant per expense.
    Only users listed here owe money for this expense.
    Users NOT listed have zero obligation (selective participation).

    share_amount  — what this user owes in total
    paid_share    — how much they've already paid back (for partial tracking)
    """
    id           = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    expense      = models.ForeignKey(
        Expense,
        on_delete=models.CASCADE,
        related_name='participants',
    )
    user         = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='expense_shares',
    )
    share_amount = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        default=Decimal('0.00'),
    )
    paid_share   = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        default=Decimal('0.00'),
        help_text='How much of share_amount has been settled.',
    )
    # Raw inputs for split engine
    weight       = models.DecimalField(max_digits=8,  decimal_places=2, null=True, blank=True)
    percentage   = models.DecimalField(max_digits=5,  decimal_places=2, null=True, blank=True)
    note         = models.CharField(max_length=200, blank=True)

    class Meta:
        db_table        = 'expense_participants'
        unique_together = ('expense', 'user')

    def __str__(self):
        return f'{self.user.username} owes {self.share_amount} for "{self.expense.title}"'

    @property
    def outstanding(self):
        """How much is still unpaid."""
        return self.share_amount - self.paid_share
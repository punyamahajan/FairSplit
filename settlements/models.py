import uuid
from decimal import Decimal
from django.db import models
from django.conf import settings
from django.core.validators import MinValueValidator


class Settlement(models.Model):
    """
    Records a real payment from one user to another within a group.

    Lifecycle:
        1. Payer records a settlement → status='pending'
        2. Payee confirms receipt     → status='confirmed'
           (this triggers paid_share updates on ExpenseParticipants)
        3. Or payee rejects           → status='rejected'
    """
    STATUS_CHOICES = [
        ('pending',   'Pending'),
        ('confirmed', 'Confirmed'),
        ('rejected',  'Rejected'),
    ]

    METHOD_CHOICES = [
        ('cash',          'Cash'),
        ('bank_transfer', 'Bank Transfer'),
        ('upi',           'UPI'),
        ('paypal',        'PayPal'),
        ('other',         'Other'),
    ]

    id           = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    group        = models.ForeignKey(
        'groups.Group',
        on_delete=models.CASCADE,
        related_name='settlements',
    )
    payer        = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='settlements_paid',
    )
    payee        = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='settlements_received',
    )
    amount       = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        validators=[MinValueValidator(Decimal('0.01'))],
    )
    currency     = models.CharField(max_length=3, default='USD')
    method       = models.CharField(max_length=20, choices=METHOD_CHOICES, default='other')
    status       = models.CharField(max_length=10, choices=STATUS_CHOICES, default='pending')
    note         = models.TextField(blank=True)
    confirmed_at = models.DateTimeField(null=True, blank=True)
    created_at   = models.DateTimeField(auto_now_add=True)
    updated_at   = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = 'settlements'
        ordering = ['-created_at']

    def __str__(self):
        return f'{self.payer.username} → {self.payee.username}: {self.amount} ({self.status})'
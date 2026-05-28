import uuid
from django.db import models
from django.conf import settings


class Group(models.Model):
    CATEGORY_CHOICES = [
        ('trip',          'Trip'),
        ('home',          'Home'),
        ('food',          'Food & Dining'),
        ('work',          'Work'),
        ('event',         'Event'),
        ('other',         'Other'),
    ]

    id          = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    name        = models.CharField(max_length=100)
    description = models.TextField(blank=True)
    category    = models.CharField(max_length=20, choices=CATEGORY_CHOICES, default='other')
    created_by  = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        related_name='created_groups',
    )
    is_active   = models.BooleanField(default=True)
    created_at  = models.DateTimeField(auto_now_add=True)
    updated_at  = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = 'groups'
        ordering = ['-created_at']

    def __str__(self):
        return self.name


class GroupMember(models.Model):
    ROLE_CHOICES = [
        ('admin',  'Admin'),
        ('member', 'Member'),
    ]

    id         = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    group      = models.ForeignKey(Group, on_delete=models.CASCADE, related_name='members')
    user       = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='group_memberships',
    )
    role       = models.CharField(max_length=10, choices=ROLE_CHOICES, default='member')
    joined_at  = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table        = 'group_members'
        unique_together = ('group', 'user')

    def __str__(self):
        return f'{self.user.username} in {self.group.name} ({self.role})'
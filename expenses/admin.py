from django.contrib import admin
from .models import Expense, ExpenseParticipant


class ExpenseParticipantInline(admin.TabularInline):
    model          = ExpenseParticipant
    extra          = 0
    fields         = ['user', 'share_amount', 'paid_share', 'outstanding', 'weight', 'percentage', 'note']
    readonly_fields = ['outstanding']


@admin.register(Expense)
class ExpenseAdmin(admin.ModelAdmin):
    list_display   = ['title', 'group', 'amount', 'currency', 'split_type', 'paid_by', 'date', 'status']
    list_filter    = ['split_type', 'category', 'status', 'currency']
    search_fields  = ['title', 'paid_by__email', 'group__name']
    date_hierarchy = 'date'
    readonly_fields = ['id', 'created_at', 'updated_at']
    inlines        = [ExpenseParticipantInline]


@admin.register(ExpenseParticipant)
class ExpenseParticipantAdmin(admin.ModelAdmin):
    list_display  = ['user', 'expense', 'share_amount', 'paid_share', 'outstanding']
    search_fields = ['user__email', 'expense__title']
    readonly_fields = ['outstanding']
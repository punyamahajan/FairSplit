from django.contrib import admin
from .models import Settlement


@admin.register(Settlement)
class SettlementAdmin(admin.ModelAdmin):
    list_display   = ['payer', 'payee', 'amount', 'currency', 'method', 'status', 'group', 'created_at']
    list_filter    = ['status', 'method', 'currency']
    search_fields  = ['payer__email', 'payee__email', 'group__name']
    readonly_fields = ['id', 'created_at', 'updated_at', 'confirmed_at']
    ordering       = ['-created_at']
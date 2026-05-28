from django.urls import path
from .views import (
    SettlementListCreateView,
    SettlementDetailView,
    SettlementConfirmView,
    OptimizedPlanView,
    GroupBalancesView,
    PairBalanceView,
)

urlpatterns = [
    # Settlement CRUD
    path('',                                  SettlementListCreateView.as_view(), name='settlement-list-create'),
    path('<uuid:pk>/',                         SettlementDetailView.as_view(),     name='settlement-detail'),
    path('<uuid:pk>/confirm/',                 SettlementConfirmView.as_view(),    name='settlement-confirm'),

    # Settlement engine
    path('optimized/',                         OptimizedPlanView.as_view(),        name='settlement-optimized'),
    path('balances/',                          GroupBalancesView.as_view(),         name='settlement-balances'),
    path('between/<uuid:other_user_id>/',      PairBalanceView.as_view(),           name='settlement-pair-balance'),
]
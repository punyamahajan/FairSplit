from django.urls import path
from .views import (
    ExpenseListCreateView,
    ExpenseDetailView,
    MyExpensesView,
    GroupSummaryView,
)

urlpatterns = [
    path('',          ExpenseListCreateView.as_view(), name='expense-list-create'),
    path('<uuid:pk>/', ExpenseDetailView.as_view(),    name='expense-detail'),
    path('mine/',     MyExpensesView.as_view(),        name='my-expenses'),
    path('summary/',  GroupSummaryView.as_view(),      name='group-summary'),
]
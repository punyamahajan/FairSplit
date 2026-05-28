from django.urls import path
from .views import (
    GroupListCreateView,
    GroupDetailView,
    GroupMemberListView,
    GroupMemberDetailView,
    LeaveGroupView,
)

urlpatterns = [
    # Group CRUD
    path('',                                 GroupListCreateView.as_view(),  name='group-list-create'),
    path('<uuid:pk>/',                        GroupDetailView.as_view(),      name='group-detail'),

    # Members
    path('<uuid:pk>/members/',               GroupMemberListView.as_view(),  name='group-members'),
    path('<uuid:pk>/members/<uuid:member_id>/', GroupMemberDetailView.as_view(), name='group-member-detail'),
    path('<uuid:pk>/leave/',                 LeaveGroupView.as_view(),       name='group-leave'),
]
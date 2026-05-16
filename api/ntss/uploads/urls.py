from django.urls import path
from . import views

urlpatterns = [
    path('submit/', views.SubmitView.as_view()),
    path('civl-fetch/', views.CivlFetchPreviewView.as_view()),
    path('submissions/<int:pk>/', views.SubmissionStatusView.as_view()),
]

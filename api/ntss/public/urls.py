from django.urls import path

from . import views

urlpatterns = [
    path('rankings/', views.RankingsList.as_view()),
    path('pilots/', views.PilotsList.as_view()),
    path('pilots/<int:pilot_id>/', views.PilotDetail.as_view()),
    path('competitions/', views.CompetitionList.as_view()),
    path('competitions/<int:comp_id>/', views.CompetitionDetail.as_view()),
]

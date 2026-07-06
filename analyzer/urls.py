from django.urls import path
from .views import AnalyzeView, ResultsView, JobListView

urlpatterns = [
    path('analyze/', AnalyzeView.as_view(), name='analyze'),
    path('results/<uuid:job_id>/', ResultsView.as_view(), name='results'),
    path('jobs/', JobListView.as_view(), name='job-list'),
]

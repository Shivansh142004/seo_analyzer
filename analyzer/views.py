from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework import status

from .models import AnalysisJob
from .serializers import (
    AnalyzeRequestSerializer,
    AnalysisJobSerializer,
    AnalysisJobListSerializer,
)
from .tasks import start_analysis_job


class AnalyzeView(APIView):
    """
    POST /api/analyze/
    Body: {"url": "https://example.com"}
    Creates a new analysis job and kicks off async processing.
    Returns the job ID + status immediately (does NOT block on crawling).
    """

    def post(self, request):
        serializer = AnalyzeRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        url = serializer.validated_data['url']

        job = AnalysisJob.objects.create(url=url, status='pending')
        start_analysis_job(str(job.id))

        return Response(
            {'id': str(job.id), 'status': job.status, 'url': job.url},
            status=status.HTTP_202_ACCEPTED,
        )


class ResultsView(APIView):
    """
    GET /api/results/<id>/
    Returns the job's current status, and the full structured SEO
    report once status == "completed".
    """

    def get(self, request, job_id):
        try:
            job = AnalysisJob.objects.get(id=job_id)
        except (AnalysisJob.DoesNotExist, ValueError, Exception):
            return Response({'error': 'Job not found.'}, status=status.HTTP_404_NOT_FOUND)

        serializer = AnalysisJobSerializer(job)
        return Response(serializer.data, status=status.HTTP_200_OK)


class JobListView(APIView):
    """GET /api/jobs/ — lists recent analysis jobs (for the frontend history view)."""

    def get(self, request):
        jobs = AnalysisJob.objects.all()[:25]
        serializer = AnalysisJobListSerializer(jobs, many=True)
        return Response(serializer.data, status=status.HTTP_200_OK)

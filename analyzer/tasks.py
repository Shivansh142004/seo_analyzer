"""
tasks.py
--------
Runs SEO analysis jobs asynchronously in a background thread so the
POST /api/analyze/ endpoint returns immediately with a job ID, while
GET /api/results/<id>/ can be polled for status/results.

For higher-scale production use, swap this out for Celery + Redis
(the job model/API contract stays identical — see README).
"""
import threading
import logging

from django.db import close_old_connections

from .models import AnalysisJob
from .crawler import run_full_analysis, CrawlError
from .scoring import compute_scores

logger = logging.getLogger(__name__)


def _process_job(job_id):
    close_old_connections()
    try:
        job = AnalysisJob.objects.get(id=job_id)
        job.status = 'running'
        job.save(update_fields=['status', 'updated_at'])

        raw_report = run_full_analysis(job.url)
        scores = compute_scores(raw_report)

        full_report = {**raw_report, 'scores': scores}

        job.report = full_report
        job.technical_score = scores['technical_score']
        job.onpage_score = scores['onpage_score']
        job.performance_score = scores['performance_score']
        job.content_score = scores['content_score']
        job.overall_score = scores['overall_score']
        job.status = 'completed'
        job.save()

    except CrawlError as e:
        job = AnalysisJob.objects.get(id=job_id)
        job.status = 'failed'
        job.error_message = str(e)
        job.save()
    except Exception as e:  # noqa
        logger.exception("Unexpected error analyzing job %s", job_id)
        job = AnalysisJob.objects.get(id=job_id)
        job.status = 'failed'
        job.error_message = f"Unexpected error: {e}"
        job.save()
    finally:
        close_old_connections()


def start_analysis_job(job_id):
    thread = threading.Thread(target=_process_job, args=(job_id,), daemon=True)
    thread.start()

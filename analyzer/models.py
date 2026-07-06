import uuid
from django.db import models


class AnalysisJob(models.Model):
    """
    Represents a single SEO analysis request/job.
    Status flow: pending -> running -> completed / failed
    """
    STATUS_CHOICES = [
        ('pending', 'Pending'),
        ('running', 'Running'),
        ('completed', 'Completed'),
        ('failed', 'Failed'),
    ]

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    url = models.URLField(max_length=2048)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='pending')
    error_message = models.TextField(blank=True, null=True)

    # Scores
    technical_score = models.FloatField(null=True, blank=True)
    onpage_score = models.FloatField(null=True, blank=True)
    performance_score = models.FloatField(null=True, blank=True)
    content_score = models.FloatField(null=True, blank=True)
    overall_score = models.FloatField(null=True, blank=True)

    # Full structured report (JSON)
    report = models.JSONField(null=True, blank=True)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return f"{self.url} [{self.status}]"

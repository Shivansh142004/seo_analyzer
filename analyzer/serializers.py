from rest_framework import serializers
from .models import AnalysisJob


class AnalyzeRequestSerializer(serializers.Serializer):
    url = serializers.CharField(max_length=2048)

    def validate_url(self, value):
        value = value.strip()
        if not value:
            raise serializers.ValidationError("URL cannot be empty.")
        return value


class AnalysisJobSerializer(serializers.ModelSerializer):
    class Meta:
        model = AnalysisJob
        fields = [
            'id', 'url', 'status', 'error_message',
            'technical_score', 'onpage_score', 'performance_score',
            'content_score', 'overall_score', 'report',
            'created_at', 'updated_at',
        ]


class AnalysisJobListSerializer(serializers.ModelSerializer):
    """Lighter serializer for list views (excludes full report)."""
    class Meta:
        model = AnalysisJob
        fields = [
            'id', 'url', 'status', 'overall_score', 'created_at',
        ]

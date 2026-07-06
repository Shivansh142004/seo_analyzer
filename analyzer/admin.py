from django.contrib import admin
from .models import AnalysisJob


@admin.register(AnalysisJob)
class AnalysisJobAdmin(admin.ModelAdmin):
    list_display = ('id', 'url', 'status', 'overall_score', 'created_at')
    list_filter = ('status',)
    search_fields = ('url',)
    readonly_fields = [f.name for f in AnalysisJob._meta.fields]

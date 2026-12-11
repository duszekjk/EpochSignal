from django.contrib import admin
from .models import Experiment, EpochMetric

@admin.register(Experiment)
class ExperimentAdmin(admin.ModelAdmin):
    list_display = ('project', 'version', 'epoch', 'status', 'heartbeat_at', 'updated_at')
    list_filter = ('project', 'status')
    search_fields = ('project', 'version')

@admin.register(EpochMetric)
class EpochMetricAdmin(admin.ModelAdmin):
    list_display = ('experiment', 'epoch', 'recorded_at')
    search_fields = ('experiment__project', 'experiment__version')
    list_select_related = ('experiment',)

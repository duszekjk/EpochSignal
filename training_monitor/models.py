from django.db import models


class Experiment(models.Model):
    project = models.SlugField(max_length=100)
    version = models.SlugField(max_length=150)
    target_epochs = models.PositiveIntegerField(null=True, blank=True)
    epoch = models.PositiveIntegerField(default=0)
    latest_metrics = models.JSONField(default=dict)
    best_metrics = models.JSONField(default=dict)
    heartbeat_at = models.DateTimeField(null=True, blank=True)
    progress_at = models.DateTimeField(null=True, blank=True)
    updated_at = models.DateTimeField(auto_now=True)
    plots = models.ImageField(upload_to='epochsignal/plots/', blank=True)
    preview = models.ImageField(upload_to='epochsignal/previews/', blank=True)
    plots_at = models.DateTimeField(null=True, blank=True)
    preview_at = models.DateTimeField(null=True, blank=True)
    ram_gb = models.FloatField(null=True, blank=True)
    epoch_seconds = models.FloatField(null=True, blank=True)
    status = models.CharField(max_length=20, default='running')

    class Meta:
        constraints = [models.UniqueConstraint(fields=['project', 'version'], name='epochsignal_unique_version')]
        indexes = [models.Index(fields=['project', '-updated_at'])]

    def __str__(self):
        return f'{self.project}/{self.version}'


class EpochMetric(models.Model):
    experiment = models.ForeignKey(Experiment, related_name='history', on_delete=models.CASCADE)
    epoch = models.PositiveIntegerField()
    metrics = models.JSONField(default=dict)
    recorded_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=['experiment', 'epoch'], name='epochsignal_unique_epoch')]
        indexes = [models.Index(fields=['experiment', '-epoch'])]
        ordering = ['-epoch']

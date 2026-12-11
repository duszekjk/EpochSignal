import json
import os
import secrets
from datetime import timedelta
from pathlib import Path
from uuid import uuid4

from django.conf import settings
from django.contrib.admin.views.decorators import staff_member_required
from django.core.files.base import ContentFile
from django.core.paginator import Paginator
from django.db import transaction
from django.http import Http404, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_POST

from .models import EpochMetric, Experiment


def _authorized(request):
    configured = os.environ.get('EPOCHSIGNAL_TOKEN', '')
    provided = request.headers.get('Authorization', '')
    return bool(configured) and secrets.compare_digest(provided, 'Bearer ' + configured)


def _ident(data):
    from django.core.validators import validate_slug
    from django.core.exceptions import ValidationError
    values = [str(data.get(k, '')).strip() for k in ('project', 'version')]
    for value, maximum in zip(values, (100, 150)):
        if not value or len(value) > maximum:
            raise ValueError('Missing or oversized project/version')
        try:
            validate_slug(value)
        except ValidationError:
            raise ValueError('Identifiers must be URL-safe slugs')
    return values


def _payload(request):
    if request.content_type and (request.content_type.startswith('multipart/') or request.content_type.startswith('application/x-www-form-urlencoded')):
        data = request.POST.dict()
        if 'metrics' in data:
            data['metrics'] = json.loads(data['metrics'])
        return data
    return json.loads(request.body)


def _metric_values(values):
    if not isinstance(values, dict) or len(values) > 100:
        raise ValueError('metrics must be an object with at most 100 values')
    result = {}
    for key, value in values.items():
        if not isinstance(key, str) or len(key) > 100:
            raise ValueError('Invalid metric name')
        if value is not None:
            if isinstance(value, bool) or not isinstance(value, (int, float)):
                raise ValueError('Metrics must be numbers or null')
            import math
            if not math.isfinite(value):
                value = None
        result[key] = value
    return result


def _save_latest(instance, field, upload, now):
    if upload is None:
        return
    if upload.size > 30 * 1024 * 1024:
        raise ValueError('Image exceeds 30 MB; configure upload limit if needed')
    from PIL import Image
    try:
        upload.seek(0)
        image = Image.open(upload)
        image.verify()
        if image.format not in ('PNG', 'JPEG', 'WEBP'):
            raise ValueError('Only PNG/JPEG/WebP images accepted')
        ext = {'PNG': '.png', 'JPEG': '.jpg', 'WEBP': '.webp'}[image.format]
        upload.seek(0)
    except (OSError, ValueError) as exc:
        raise ValueError('Invalid image') from exc
    old = getattr(instance, field)
    old_name = old.name if old else None
    getattr(instance, field).save(f'{uuid4().hex}{ext}', upload, save=False)
    setattr(instance, field + '_at', now)
    # Delete previous file only after replacement is saved.
    if old_name and old_name != getattr(instance, field).name:
        transaction.on_commit(lambda name=old_name, storage=getattr(instance, field).storage: storage.delete(name))


@csrf_exempt
@require_POST
def update(request):
    if not _authorized(request):
        return JsonResponse({'error': 'Unauthorized'}, status=401)
    try:
        if len(request.body) > 2_000_000 and not request.FILES:
            return JsonResponse({'error': 'Payload too large'}, status=413)
        data = _payload(request)
        project, version = _ident(data)
        epoch = int(data['epoch'])
        if epoch < 0:
            raise ValueError('Invalid epoch')
        metrics = _metric_values(data.get('metrics', {}))
        now = timezone.now()
        with transaction.atomic():
            experiment, _ = Experiment.objects.select_for_update().get_or_create(project=project, version=version)
            # Explicitly reset once when the notebook starts training from zero.
            # Never infer a reset merely from an epoch number: old/retried updates exist.
            if str(data.get('reset', '')).lower() in ('true', '1', 'yes'):
                experiment.history.all().delete()
                for field in ('plots', 'preview'):
                    image = getattr(experiment, field)
                    if image:
                        old_name, storage = image.name, image.storage
                        transaction.on_commit(lambda name=old_name, storage=storage: storage.delete(name))
                    setattr(experiment, field, '')
                    setattr(experiment, field + '_at', None)
                experiment.epoch = 0
                experiment.latest_metrics = {}
                experiment.best_metrics = {}
                experiment.progress_at = None
                experiment.heartbeat_at = None
                experiment.ram_gb = None
                experiment.epoch_seconds = None
                experiment.status = 'running'
            if 'target_epochs' in data and data['target_epochs'] not in (None, ''):
                experiment.target_epochs = max(1, int(data['target_epochs']))
            if metrics and (epoch >= experiment.epoch or str(data.get('reset', '')).lower() in ('true', '1', 'yes')):
                EpochMetric.objects.update_or_create(experiment=experiment, epoch=epoch, defaults={'metrics': metrics})
            if epoch >= experiment.epoch:
                experiment.epoch = epoch
                if metrics:
                    experiment.latest_metrics = metrics
                    best = dict(experiment.best_metrics)
                    for key, value in metrics.items():
                        if value is not None and any(term in key.lower() for term in ('loss', 'mae', 'mse', 'error')):
                            old = best.get(key)
                            if old is None or value < old['value']:
                                best[key] = {'value': value, 'epoch': epoch}
                    experiment.best_metrics = best
                experiment.progress_at = now
            if 'epoch_seconds' in data and data['epoch_seconds'] not in ('', None):
                experiment.epoch_seconds = float(data['epoch_seconds'])
            if data.get('status') in ('running', 'finished', 'failed', 'stopped'):
                experiment.status = data['status']
            if epoch >= experiment.epoch:
                _save_latest(experiment, 'plots', request.FILES.get('plots'), now)
                _save_latest(experiment, 'preview', request.FILES.get('preview'), now)
            experiment.save()
        return JsonResponse({'ok': True, 'id': experiment.pk})
    except (ValueError, KeyError, TypeError, json.JSONDecodeError) as exc:
        return JsonResponse({'error': str(exc)}, status=400)


@csrf_exempt
@require_POST
def heartbeat(request):
    if not _authorized(request):
        return JsonResponse({'error': 'Unauthorized'}, status=401)
    try:
        data = _payload(request)
        project, version = _ident(data)
        experiment, _ = Experiment.objects.get_or_create(project=project, version=version)
        experiment.heartbeat_at = timezone.now()
        if data.get('ram_gb') is not None:
            experiment.ram_gb = float(data['ram_gb'])
        experiment.save(update_fields=['heartbeat_at', 'ram_gb', 'updated_at'])
        return JsonResponse({'ok': True})
    except (ValueError, TypeError, json.JSONDecodeError) as exc:
        return JsonResponse({'error': str(exc)}, status=400)


@staff_member_required
def home(request):
    latest = Experiment.objects.order_by('-updated_at').first()
    if latest:
        return redirect('training_monitor:detail', project=latest.project, version=latest.version)
    return render(request, 'training_monitor/empty.html')


@staff_member_required
def projects(request):
    from django.db.models import Count, Max
    items = Experiment.objects.values('project').annotate(count=Count('id'), updated=Max('updated_at')).order_by('-updated')
    return render(request, 'training_monitor/projects.html', {'items': items})


@staff_member_required
def versions(request, project):
    items = Experiment.objects.filter(project=project).order_by('-updated_at')
    return render(request, 'training_monitor/versions.html', {'items': items, 'project': project})


@staff_member_required
def detail(request, project, version):
    experiment = get_object_or_404(Experiment, project=project, version=version)
    rows = Paginator(experiment.history.all(), 50).get_page(request.GET.get('page'))
    now = timezone.now()
    age = (now - experiment.heartbeat_at).total_seconds() if experiment.heartbeat_at else None
    if experiment.status in ('finished', 'failed', 'stopped'):
        state = experiment.status
    elif age is None or age > 300:
        state = 'offline'
    elif age > 120:
        state = 'delayed'
    else:
        state = 'active'
    keys = sorted({key for row in rows for key in row.metrics})
    best = experiment.best_metrics
    return render(request, 'training_monitor/detail.html', {'experiment': experiment, 'rows': rows, 'keys': keys, 'state': state, 'age': age, 'best': best})

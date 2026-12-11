# EpochSignal

Django-based training monitor for machine-learning experiments, with a Python upload client.

## Features
- Project/version dashboard and epoch history
- Live training metrics, best values, progress and heartbeat
- Periodic plot and qualitative-preview uploads
- Staff-only dashboard and bearer-token ingestion endpoints
- Responsive HTML templates with CSS embedded in `base.html`
- Adaptive numerical formatting

## Integration
Copy `training_monitor/` into your Django project and add `training_monitor` to `INSTALLED_APPS`. Mount `path("training/", include("training_monitor.urls"))` in your project URL configuration. Configure `EPOCHSIGNAL_TOKEN` in the Gunicorn environment and in the client. Install Pillow and requests as appropriate. Retain existing migrations on a deployed site; the archive does not bundle migrations.

The Django template filters are in `training_monitor/templatetags/`. Load `monitor_tags` and `epochsignal_format` in child templates using the filters. `metric_value` retrieves a dictionary value and `metric` rounds the resulting number; they are not interchangeable.

## API
- `POST /training/api/update/`: epoch, metrics JSON, optional plot and preview uploads.
- `POST /training/api/heartbeat/`: liveness and optional RAM usage.
- `GET /training/`: staff dashboard.

Requests to API endpoints require `Authorization: Bearer <EPOCHSIGNAL_TOKEN>`.

## External HDD media
The intended deployment uses `/Volumes/data/media/duszekjk/epochsignal/` with `plots/` and `previews/`. Configure a dedicated Django FileSystemStorage with `location` pointing there and `base_url="/epochsignal/"`, and use relative field upload paths `plots/` and `previews/`. The original v3 model source predates this adjustment.

In the Apache HTTPS virtual host, before the catch-all reverse proxy:

```apache
ProxyPass "/epochsignal/" "!"
Alias "/epochsignal/" "/Volumes/data/media/duszekjk/epochsignal/"
<Directory "/Volumes/data/media/duszekjk/epochsignal/">
    Options -Indexes
    AllowOverride None
    Require all granted
</Directory>
```

A 404 with `Server: gunicorn` for an image indicates the reverse proxy is still forwarding the request. A 403 can indicate Apache filesystem or macOS Full Disk Access restrictions.

## Security
Keep API tokens out of source control. Apache-served images are accessible to anyone with their URLs, even when the dashboard requires staff login.

## Source snapshot
Based on the EpochSignal Django App v3 archive. Production-side changes after the archive may not be included. This repository is a work in progress.

from django import template
register = template.Library()

@register.filter
def metric_value(metrics, key):
    return metrics.get(key, '—')

@register.filter
def metric_heading(key):
    """Two-line labels for compact metric tables and cards."""
    name = str(key).strip().lower()
    if name.startswith('val_'):
        prefix, remainder = 'Val', name[4:]
    elif name.startswith('train_'):
        prefix, remainder = 'Train', name[6:]
    else:
        prefix, remainder = 'Train', name
    label = {'mae': 'MAE', 'mse': 'MSE', 'loss': 'Loss'}.get(remainder, remainder.replace('_', ' ').upper())
    return f'{prefix}\n{label}'

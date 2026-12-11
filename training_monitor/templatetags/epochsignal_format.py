from django import template
import math

register = template.Library()

@register.filter
def metric(value):
    if value is None or value == '—':
        return '—'
    try:
        number = float(value)
    except (TypeError, ValueError):
        return '—'
    if not math.isfinite(number):
        return str(number)
    magnitude = abs(number)
    decimals = 0 if magnitude >= 100 else 1 if magnitude >= 10 else 2 if magnitude >= 1 else 3 if magnitude >= 0.1 else 4
    if 0 < magnitude < 0.00005:
        return f'{number:.2e}'
    return f'{number:,.{decimals}f}'

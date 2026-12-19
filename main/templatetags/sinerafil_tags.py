from decimal import Decimal

from django import template
from django.templatetags.static import static
from django.utils.html import format_html

from custom.catalog import BY_NAME

register = template.Library()

BADGES = {
    'registered': ('secondary', 'Rejistu'), 'diagnosed': ('info', 'Diagnóstiku'),
    'assigned': ('primary', 'Mekániku Hili'), 'in_progress': ('warning', 'Prosesu'),
    'completed': ('success', 'Remata'),
    'in': ('success', 'Tama'), 'out': ('danger', 'Sai'),
}


@register.filter
def usd(value):
    try:
        return '$ {:,.2f}'.format(Decimal(value or 0))
    except Exception:
        return value


@register.filter
def status_badge(value):
    """Badge Bootstrap ba status reparasaun / tipu movimentu stock."""
    css, label = BADGES.get(str(value), ('secondary', str(value)))
    return format_html('<span class="badge badge-{}">{}</span>', css, label)


@register.filter
def category_badge(category):
    """Kategoria ho ikon husi PDF Honda (7 kategoria); kategoria seluk = naran de'it."""
    if not category:
        return '—'
    info = BY_NAME.get(category.name)
    if not info:
        return format_html('<span class="cat-badge">{}</span>', category.name)
    return format_html('<span class="cat-badge" style="border-color:{}"><img src="{}" alt="" width="18" height="18"> {}</span>',
                       info[3], static('Image/category/%s.png' % info[1]), category.name)

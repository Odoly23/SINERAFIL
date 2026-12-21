from django.contrib.auth.decorators import login_required
from django.db.models import Q
from django.http import JsonResponse
from django.views.decorators.http import require_GET

from config.decorators import allowed_users
from customers.models import Customer


def customer_json(c, q=''):
    equipments = list(c.equipments.all()[:12])
    ql = q.lower()
    match = None
    if ql:
        for e in equipments:
            if ql in (e.plate or '').lower() or ql in (e.serial_number or '').lower():
                match = e.pk
                break
    return {
        'id': c.pk, 'name': c.name, 'phone': c.phone,
        'equipments': [{'id': e.pk, 'name': e.name, 'plate': e.plate, 'label': str(e)} for e in equipments],
        'match_equipment': match,
    }


@login_required
@allowed_users(allowed_roles=['admin', 'cashier'])
@require_GET
def customer_search(request):
    """Buka kliente tuir naran / telefone / matrikula / nu. xasi (ba kliente rihun-rihun: de'it 10 rezultadu)."""
    q = request.GET.get('q', '').strip()
    qs = Customer.objects.all()
    if q:
        qs = qs.filter(Q(name__icontains=q) | Q(phone__icontains=q) | Q(equipments__plate__icontains=q)
                       | Q(equipments__serial_number__icontains=q) | Q(equipments__name__icontains=q)).distinct()
        qs = qs.order_by('name')
    else:
        qs = qs.order_by('-id')            # la hakerek: hatudu kliente foun liu
    results = [customer_json(c, q) for c in qs.prefetch_related('equipments')[:10]]
    results.sort(key=lambda r: r['match_equipment'] is None)     # rezultadu ho matrikula hanesan mai uluk
    return JsonResponse({'results': results})


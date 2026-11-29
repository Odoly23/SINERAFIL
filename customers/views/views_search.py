from django.contrib.auth.decorators import login_required
from django.db.models import Q
from django.http import JsonResponse
from django.views.decorators.http import require_GET

from config.decorators import allowed_users
from customers.models import Customer, Equipment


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
    """Buka kliente tuir naran / telefone / plaka / nu. rangka (ba kliente rihun-rihun: de'it 10 rezultadu)."""
    q = request.GET.get('q', '').strip()
    qs = Customer.objects.all()
    if q:
        qs = qs.filter(Q(name__icontains=q) | Q(phone__icontains=q) | Q(equipments__plate__icontains=q)
                       | Q(equipments__serial_number__icontains=q) | Q(equipments__name__icontains=q)).distinct()
        qs = qs.order_by('name')
    else:
        qs = qs.order_by('-id')            # la hakerek: hatudu kliente foun liu
    results = [customer_json(c, q) for c in qs.prefetch_related('equipments')[:10]]
    results.sort(key=lambda r: r['match_equipment'] is None)     # rezultadu ho plaka hanesan mai uluk
    return JsonResponse({'results': results})


def motor_json(e):
    return {'id': e.pk, 'name': e.name, 'plate': e.plate, 'serial': e.serial_number, 'label': str(e),
            'customer': {'id': e.customer_id, 'name': e.customer.name, 'phone': e.customer.phone}}


@login_required
@allowed_users(allowed_roles=['admin', 'cashier'])
@require_GET
def finder_search(request):
    """Buka MOTÓR (plaka / naran / nu. rangka) no KLIENTE (naran / telefone). Motór ho plaka hanesan mai uluk."""
    q = request.GET.get('q', '').strip()
    ql = q.lower()
    motors_qs = Equipment.objects.select_related('customer')
    if q:
        motors_qs = motors_qs.filter(Q(plate__icontains=q) | Q(name__icontains=q) | Q(serial_number__icontains=q))
        motors = sorted(motors_qs[:40], key=lambda e: (e.plate.lower() != ql, not e.plate.lower().startswith(ql), e.name))[:8]
        customers = (Customer.objects.filter(Q(name__icontains=q) | Q(phone__icontains=q))
                     .order_by('name').prefetch_related('equipments')[:5])
    else:
        motors = list(motors_qs.order_by('-id')[:6])      # la hakerek: motór foun liu
        customers = []
    return JsonResponse({'motors': [motor_json(e) for e in motors],
                         'customers': [customer_json(c, q) for c in customers]})

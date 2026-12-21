from django.conf import settings
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db.models import Count, F, ProtectedError, Q
from django.shortcuts import get_object_or_404, redirect, render

from config.activity import log_activity
from config.decorators import allowed_users
from config.utils import paginate
from inventory import replenishment
from inventory.forms import PartForm
from custom.models import Category
from inventory.models import Part

ROLES_READ = ['admin', 'technician', 'owner', 'cashier']
LINK = [{'link_name': "part-list", 'link_text': "Dadus Pesa-Rezerva"}]


STATUS_FILTERS = {
    'action': replenishment.ACTION, 'out': (replenishment.OUT,), 'critical': (replenishment.CRITICAL,),
    'reorder': (replenishment.REORDER,), 'ok': (replenishment.OK,), 'over': (replenishment.OVER,),
}


def _sold_units(ids=None):
    """Unidade 'faan ona' (Faan Pesa remata, la inklui anulada) ba pesa."""
    from django.db.models import Sum
    from kios.models import Sale, SaleItem
    qs = SaleItem.objects.filter(sale__status=Sale.COMPLETED)
    if ids is not None:
        qs = qs.filter(part_id__in=ids)
    return {r['part_id']: r['q'] for r in qs.values('part_id').annotate(q=Sum('quantity'))}


@login_required
@allowed_users(allowed_roles=ROLES_READ)
def part_list(request):
    infos = replenishment.analyse()
    objects = Part.objects.select_related('category', 'supplier')
    cat = request.GET.get('cat', '')
    if cat.isdigit():
        objects = objects.filter(category_id=int(cat))
    q = request.GET.get('q', '').strip()
    if q:
        objects = objects.filter(Q(sku__icontains=q) | Q(name__icontains=q) | Q(category__name__icontains=q)
                                 | Q(supplier__name__icontains=q))
    status = request.GET.get('s', '')
    if request.GET.get('low'):                       # link tuan: ?low=1
        status = 'action'
    parts = list(objects)
    for p in parts:
        p.rep = infos[p.pk]
    if status in STATUS_FILTERS:
        parts = [p for p in parts if p.rep.status in STATUS_FILTERS[status]]
        if status == 'action':
            parts.sort(key=lambda p: (replenishment.SEVERITY[p.rep.status], p.rep.abc, p.name))
    page = paginate(request, parts)
    sold = _sold_units([p.pk for p in page.object_list])
    for p in page.object_list:
        p.sold = sold.get(p.pk, 0)
    context = {
        'objects': page, 'page_obj': page, 'q': q, 's': status,
        'counts': replenishment.counts(infos),
        'categories': Category.objects.annotate(n=Count('parts')).order_by('id'), 'cat': cat,
        'title': 'Dadus Pesa-Rezerva',
        'legend': 'Dadus Pesa-Rezerva',
        'link_antes': LINK,
    }
    return render(request, 'inventory/part_list.html', context)


@login_required
@allowed_users(allowed_roles=ROLES_READ)
def part_detail(request, pk):
    obj = get_object_or_404(Part.objects.select_related('category', 'supplier'), pk=pk)
    context = {
        'obj': obj, 'sold': _sold_units([obj.pk]).get(obj.pk, 0),
        'rep': replenishment.analyse()[obj.pk],
        'lead': settings.REORDER_LEAD_TIME_DAYS, 'cover': settings.REORDER_COVER_DAYS,
        'window': settings.DEMAND_WINDOW_DAYS,
        'movements': obj.movements.all()[:50],
        'title': obj.name,
        'legend': 'Detallu Pesa',
        'link_antes': LINK,
    }
    return render(request, 'inventory/part_detail.html', context)


@login_required
@allowed_users(allowed_roles=['admin'])
def part_add(request):
    if request.method == 'POST':
        form = PartForm(request.POST)
        if form.is_valid():
            obj = form.save()
            log_activity(request.user, 'Aumenta pesa %s' % obj.sku)
            messages.success(request, f'Pesa {obj.name} aumenta ona ho susesu! Uza "Stock Tama" atu tau stock inísiu.')
            return redirect('part-list')
    else:
        form = PartForm()
    context = {'form': form, 'title': 'Aumenta Pesa', 'legend': 'Aumenta Pesa', 'link_antes': LINK}
    return render(request, 'inventory/form.html', context)


@login_required
@allowed_users(allowed_roles=['admin'])
def part_edit(request, pk):
    obj = get_object_or_404(Part, pk=pk)
    form = PartForm(request.POST or None, instance=obj)
    if form.is_valid():
        form.save()
        log_activity(request.user, 'Edita pesa %s' % obj.sku)
        messages.success(request, 'Dadus pesa atualiza ho susesu!')
        return redirect('part-list')
    context = {'form': form, 'title': 'Edita Pesa', 'legend': 'Edita Pesa', 'link_antes': LINK}
    return render(request, 'inventory/form.html', context)


@login_required
@allowed_users(allowed_roles=['admin'])
def part_delete(request, pk):
    obj = get_object_or_404(Part, pk=pk)
    if request.method == 'POST':
        sku = obj.sku
        try:
            obj.delete()
            log_activity(request.user, 'Hamoos pesa %s' % sku)
            messages.success(request, 'Pesa hamoos ho susesu!')
        except ProtectedError:
            messages.error(request, "Pesa ne'e iha istória movimentu/reparasaun, labele hamoos.")
        return redirect('part-list')
    context = {'obj': obj, 'title': 'Hamoos Pesa', 'legend': 'Hamoos Pesa', 'cancel_url': 'part-list'}
    return render(request, 'inventory/confirm_delete.html', context)

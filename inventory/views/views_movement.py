from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db.models import Q
from django.shortcuts import redirect, render

from config.activity import log_activity
from config.decorators import allowed_users
from config.utils import paginate
from inventory.forms import StockMovementForm
from inventory.models import Part, StockMovement
from inventory import replenishment
from inventory.utils import StockError, register_movement

LINK = [{'link_name': "movement-list", 'link_text': "Stock Tama / Sai"}]


@login_required
@allowed_users(allowed_roles=['admin', 'owner'])
def movement_list(request):
    objects = StockMovement.objects.select_related('part')
    kind = request.GET.get('type', '')
    if kind in (StockMovement.IN, StockMovement.OUT):
        objects = objects.filter(movement_type=kind)
    q = request.GET.get('q', '').strip()
    if q:
        objects = objects.filter(Q(part__name__icontains=q) | Q(part__sku__icontains=q) | Q(note__icontains=q))
    page = paginate(request, objects, per_page=30)
    context = {
        'objects': page, 'page_obj': page, 'q': q,
        'kind': kind,
        'title': 'Stock Tama / Sai',
        'legend': 'Stock Tama / Sai',
        'link_antes': LINK,
    }
    return render(request, 'inventory/movement_list.html', context)


@login_required
@allowed_users(allowed_roles=['admin'])
def movement_add(request):
    if request.method == 'POST':
        form = StockMovementForm(request.POST)
        if form.is_valid():
            d = form.cleaned_data
            try:
                register_movement(d['part'], d['movement_type'], d['quantity'], d['note'])
            except StockError as e:
                form.add_error('quantity', str(e))
            else:
                log_activity(request.user, 'Stock %s %s x%s' % (d['movement_type'], d['part'].sku, d['quantity']))
                messages.success(request, 'Stock atualiza ona ho susesu!')
                warn = replenishment.alert_for(d['part'])
                if warn and d['movement_type'] == 'out':
                    messages.warning(request, warn)
                return redirect('movement-list')
    else:
        initial = {}
        part = Part.objects.filter(pk=request.GET.get('part')).first() if request.GET.get('part', '').isdigit() else None
        if part:                                   # butaun Update Stock: pesa hili ona, tipu = Tama
            initial = {'part': part, 'movement_type': request.GET.get('type', 'in') if request.GET.get('type') in ('in', 'out') else 'in',
                       'note': 'Update stock'}
        form = StockMovementForm(initial=initial)
    context = {'form': form, 'title': 'Rejistu Stock Tama / Sai', 'legend': 'Update Stock — Rejistu Stock Tama / Sai', 'link_antes': LINK}
    return render(request, 'inventory/form.html', context)

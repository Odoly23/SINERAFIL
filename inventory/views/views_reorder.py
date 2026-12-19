from collections import OrderedDict

from django.conf import settings
from django.contrib.auth.decorators import login_required
from django.shortcuts import render

from config.decorators import allowed_users
from inventory import replenishment

LINK = [{'link_name': "reorder-list", 'link_text': "Reorder (Order Sugere)"}]


from report import pdf
from report.views.views_pdf import pdf_response


def build_groups(supplier=''):
    """Pesa ne'ebé presiza order, fahe tuir supplier; sort: supplier, severidade, ABC, naran."""
    infos = replenishment.analyse()
    rows = [i for i in infos.values() if i.needs_action]
    if supplier == 'none':
        rows = [i for i in rows if i.part.supplier_id is None]
    elif str(supplier).isdigit():
        rows = [i for i in rows if i.part.supplier_id == int(supplier)]
    rows.sort(key=lambda i: ((i.part.supplier.name if i.part.supplier else '~'),
                             replenishment.SEVERITY[i.status], i.abc, i.part.name))
    groups = OrderedDict()
    for i in rows:
        key = i.part.supplier_id
        g = groups.setdefault(key, {'supplier': i.part.supplier, 'rows': [], 'total': 0.0, 'units': 0})
        g['rows'].append(i)
        g['total'] += i.order_cost
        g['units'] += i.suggested_qty
    return list(groups.values()), replenishment.counts(infos)


@login_required
@allowed_users(allowed_roles=['admin', 'owner'])
def reorder_list(request):
    supplier = request.GET.get('supplier', '')
    groups, counts = build_groups(supplier)
    context = {
        'groups': groups, 'counts': counts, 'supplier': supplier,
        'grand_total': sum(g['total'] for g in groups), 'n_items': sum(len(g['rows']) for g in groups),
        'lead': settings.REORDER_LEAD_TIME_DAYS, 'cover': settings.REORDER_COVER_DAYS,
        'window': settings.DEMAND_WINDOW_DAYS,
        'title': 'Reorder — Order Sugere',
        'legend': 'Reorder — Sugestaun Order Pesa',
        'link_antes': LINK,
    }
    return render(request, 'inventory/reorder.html', context)


@login_required
@allowed_users(allowed_roles=['admin', 'owner'])
def reorder_pdf(request):
    groups, _ = build_groups(request.GET.get('supplier', ''))
    data = pdf.reorder_report(groups, sum(g['total'] for g in groups),
                              settings.REORDER_LEAD_TIME_DAYS, settings.REORDER_COVER_DAYS)
    return pdf_response(data, 'draf-order.pdf', bool(request.GET.get('download')))

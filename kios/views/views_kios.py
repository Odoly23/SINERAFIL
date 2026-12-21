from django.conf import settings
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db.models import Q
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.http import require_GET, require_POST

from config.activity import log_activity
from config.auth_utils import get_role
from config.decorators import allowed_users
from config.utils import paginate
from customers.models import Customer
from inventory import replenishment
from inventory.models import Part
from kios.models import Sale
from kios.utils import SaleError, create_sale, find_part, void_sale
from report import pdf

ROLES = ['admin', 'cashier']
LINK = [{'link_name': "kios", 'link_text': settings.SALES_NAME}]


def part_json(p):
    return {'id': p.pk, 'code': p.sku, 'name': p.name, 'price': str(p.selling_price), 'stock': p.stock}


def _sale_qs():
    return Sale.objects.select_related('customer', 'cashier').prefetch_related('items__part')


def _own(request, qs):
    """Kaixa haree de'it nia faan rasik; admin haree hotu."""
    return qs.filter(cashier=request.user) if get_role(request.user) == 'cashier' else qs


@login_required
@allowed_users(allowed_roles=ROLES)
def kios(request):
    context = {
        'title': settings.SALES_NAME,
        'legend': '%s — faan sasán ba kliente' % settings.SALES_NAME,
        'link_antes': LINK,
    }
    return render(request, 'kios/kios.html', context)


@login_required
@allowed_users(allowed_roles=ROLES)
@require_GET
def kios_scan(request):
    """Scanner SKU/QR -> JSON pesa."""
    p = find_part(request.GET.get('q'))
    if not p:
        return JsonResponse({'error': 'Kódigu "%s" la hetan.' % request.GET.get('q', '').strip()}, status=404)
    return JsonResponse(part_json(p))


@login_required
@allowed_users(allowed_roles=ROLES)
@require_GET
def kios_search(request):
    """Buka pesa tuir naran/SKU (ba sasán ne'ebé la iha etiketa)."""
    q = request.GET.get('q', '').strip()
    if len(q) < 2:
        return JsonResponse({'results': []})
    qs = Part.objects.filter(Q(name__icontains=q) | Q(sku__icontains=q)).order_by('-stock', 'name')[:12]
    return JsonResponse({'results': [part_json(p) for p in qs]})


@login_required
@allowed_users(allowed_roles=ROLES)
@require_POST
def kios_checkout(request):
    name = ' '.join((request.POST.get('customer_name') or '').split())
    customer = None
    if name:                       # kliente hakerek de'it: uza ida ne'ebé iha ona (naran hanesan) ka kria foun
        customer = Customer.objects.filter(name__iexact=name).order_by('-id').first() or Customer.objects.create(name=name)
    try:
        sale = create_sale(request.user, request.POST.get('cart'), request.POST.get('discount'),
                           request.POST.get('paid'), customer=customer, note=request.POST.get('note', ''))
    except SaleError as e:
        return JsonResponse({'ok': False, 'error': str(e)}, status=400)
    log_activity(request.user, '%s %s ($ %s)' % (settings.SALES_NAME, sale.invoice_number, sale.total))
    for item in sale.items.select_related('part'):
        warn = replenishment.alert_for(item.part)
        if warn:
            messages.warning(request, warn)
    return JsonResponse({
        'ok': True, 'invoice': sale.invoice_number, 'total': str(sale.total), 'change': str(sale.change),
        'detail_url': reverse('sale-detail', args=[sale.pk]),
        'struk_url': reverse('sale-receipt', args=[sale.pk]) + '?auto=1',
    })


@login_required
@allowed_users(allowed_roles=ROLES)
def sale_list(request):
    objects = _own(request, _sale_qs())
    status = request.GET.get('status', '')
    if status in dict(Sale.STATUS_CHOICES):
        objects = objects.filter(status=status)
    q = request.GET.get('q', '').strip()
    if q:
        objects = objects.filter(Q(invoice_number__icontains=q) | Q(customer__name__icontains=q)
                                 | Q(cashier__username__icontains=q) | Q(items__part__name__icontains=q)).distinct()
    page = paginate(request, objects)
    context = {
        'objects': page, 'page_obj': page, 'q': q,
        'status': status,
        'title': 'Istória %s' % settings.SALES_NAME,
        'legend': 'Istória %s' % settings.SALES_NAME,
        'link_antes': LINK + [{'link_name': "sale-list", 'link_text': "Istória Faan"}],
    }
    return render(request, 'kios/list.html', context)


@login_required
@allowed_users(allowed_roles=ROLES)
def sale_detail(request, pk):
    obj = get_object_or_404(_own(request, _sale_qs()), pk=pk)
    context = {
        'obj': obj,
        'title': 'Faan %s' % obj.invoice_number,
        'legend': 'Faan %s' % obj.invoice_number,
        'link_antes': LINK + [{'link_name': "sale-list", 'link_text': "Istória Faan"}],
    }
    return render(request, 'kios/detail.html', context)


@login_required
@allowed_users(allowed_roles=ROLES)
def sale_receipt(request, pk):
    """Resibu 80mm (printer thermal): pájina HTML ho @page 80mm."""
    obj = get_object_or_404(_own(request, _sale_qs()), pk=pk)
    return render(request, 'kios/receipt.html', {'obj': obj, 'auto': bool(request.GET.get('auto'))})


@login_required
@allowed_users(allowed_roles=ROLES)
def sale_pdf(request, pk):
    from report.views.views_pdf import pdf_response
    obj = get_object_or_404(_own(request, _sale_qs()), pk=pk)
    return pdf_response(pdf.sale_invoice(obj), 'invoice-%s.pdf' % obj.invoice_number, bool(request.GET.get('download')))


@login_required
@allowed_users(allowed_roles=['admin'])
@require_POST
def sale_void(request, pk):
    obj = get_object_or_404(Sale, pk=pk)
    try:
        void_sale(obj)
        log_activity(request.user, 'Anula faan %s' % obj.invoice_number)
        messages.success(request, 'Faan %s anula ona; stock fila fali.' % obj.invoice_number)
    except SaleError as e:
        messages.error(request, str(e))
    return redirect('sale-detail', pk=pk)

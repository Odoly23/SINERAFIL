from django.contrib.auth.decorators import login_required
from django.shortcuts import render

from config.decorators import allowed_users
from report import margin
from report.forms import PeriodForm


@login_required
@allowed_users(allowed_roles=['admin', 'owner'])
def margin_category(request):
    """Margin kategoria pesa (ba owner/admin): margin lista vs alvu PDF, nilai stock, no margin realizadu iha períodu."""
    form = PeriodForm(request.GET or None)
    d1, d2 = form.period()
    catalog_only = request.GET.get('src') == 'hnd'
    rows, total = margin.compute(d1, d2, catalog_only)
    chart = {
        'labels': [r['name'] for r in rows if r['list_margin'] is not None],
        'list': [round(float(r['list_margin']), 1) for r in rows if r['list_margin'] is not None],
        'target': [r['target'] for r in rows if r['list_margin'] is not None],
        'real': [round(float(r['real_margin']), 1) if r['real_margin'] is not None else None
                 for r in rows if r['list_margin'] is not None],
    }
    context = {
        'form': form, 'd1': d1, 'd2': d2, 'src': 'hnd' if catalog_only else '', 'rows': rows, 'total': total, 'chart': chart,
        'title': 'Margin Kategoria',
        'legend': 'Margin Kategoria (Category Margin)',
        'link_antes': [{'link_name': "margin-category", 'link_text': "Margin Kategoria"}],
    }
    return render(request, 'report/margin.html', context)

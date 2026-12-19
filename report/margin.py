"""Margin kategoria pesa-rezerva: margin lista (folin faan vs sosa), alvu husi PDF, no margin realizadu (faan iha períodu)."""
from decimal import Decimal

from custom.catalog import BY_NAME, CATALOG
from custom.models import Category
from inventory.models import Part
from kios.models import Sale, SaleItem
from repairs.models import Repair, RepairPart

ZERO = Decimal('0')


def pct(profit, cost):
    """Margin = lukru / folin sosa (hanesan PDF: folin faan = folin sosa x (1 + margin))."""
    return (profit / cost * 100) if cost else None


CATALOG_PREFIX = 'HND-'      # SKU katálogu PDF Honda


def compute(d1, d2, catalog_only=False):
    """Return (rows, total). Kada row = dict ba kategoria; total = dict hanesan.
    catalog_only=True: de'it pesa katálogu Honda (SKU HND-*) — sebanding ho margin iha PDF."""
    prefix = CATALOG_PREFIX if catalog_only else ''
    order = [n for n, *_ in CATALOG]
    cats = {c.pk: c for c in Category.objects.all()}
    keys = sorted(cats, key=lambda pk: (order.index(cats[pk].name) if cats[pk].name in order else 99, cats[pk].name))
    keys.append(None)                                        # pesa la iha kategoria
    rows = {k: dict(category=cats.get(k), parts=0, list_buy=ZERO, list_sell=ZERO, stock_units=0, stock_cost=ZERO,
                    stock_sell=ZERO, sold_units=0, revenue=ZERO, cost=ZERO,
                    target=(BY_NAME[cats[k].name][4] if k and cats[k].name in BY_NAME else None)) for k in keys}

    for p in Part.objects.filter(sku__startswith=prefix):
        r = rows[p.category_id if p.category_id in cats else None]
        r['parts'] += 1
        r['list_buy'] += p.purchase_price
        r['list_sell'] += p.selling_price
        r['stock_units'] += max(p.stock, 0)
        r['stock_cost'] += max(p.stock, 0) * p.purchase_price
        r['stock_sell'] += max(p.stock, 0) * p.selling_price

    def realized(part, qty, unit_price, cost_price):
        r = rows[part.category_id if part.category_id in cats else None]
        r['sold_units'] += qty
        r['revenue'] += qty * unit_price
        r['cost'] += qty * cost_price

    for it in (RepairPart.objects.filter(repair__status=Repair.COMPLETED, repair__created_at__date__range=(d1, d2),
                                         part__sku__startswith=prefix).select_related('part')):
        realized(it.part, it.quantity, it.unit_price, it.part.purchase_price)
    for it in (SaleItem.objects.filter(sale__status=Sale.COMPLETED, sale__created_at__date__range=(d1, d2),
                                       part__sku__startswith=prefix).select_related('part')):
        realized(it.part, it.quantity, it.unit_price, it.purchase_price)

    out, total = [], dict(parts=0, list_buy=ZERO, list_sell=ZERO, stock_units=0, stock_cost=ZERO, stock_sell=ZERO,
                          sold_units=0, revenue=ZERO, cost=ZERO)
    for k in keys:
        r = rows[k]
        if k is None and not r['parts']:
            continue
        r['list_margin'] = pct(r['list_sell'] - r['list_buy'], r['list_buy'])
        r['stock_profit'] = r['stock_sell'] - r['stock_cost']
        r['profit'] = r['revenue'] - r['cost']
        r['real_margin'] = pct(r['profit'], r['cost'])
        r['meets_target'] = (None if r['target'] is None or r['list_margin'] is None
                             else r['list_margin'] >= Decimal(r['target']) - Decimal('0.5'))
        r['name'] = r['category'].name if r['category'] else 'Tanpa kategoria'
        for f in total:
            total[f] += r[f]
        out.append(r)
    total['list_margin'] = pct(total['list_sell'] - total['list_buy'], total['list_buy'])
    total['stock_profit'] = total['stock_sell'] - total['stock_cost']
    total['profit'] = total['revenue'] - total['cost']
    total['real_margin'] = pct(total['profit'], total['cost'])
    return out, total

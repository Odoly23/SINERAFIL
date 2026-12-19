import json
from decimal import Decimal, InvalidOperation

from django.conf import settings
from django.db import transaction

from inventory.models import Part, StockMovement
from inventory.utils import StockError, register_movement
from kios.models import Sale, SaleItem

CENT = Decimal('0.01')


class SaleError(Exception):
    pass


def find_part(code):
    """Buka pesa husi SKU (scanner USB hatama SKU/QR + Enter)."""
    code = (code or '').strip()
    return Part.objects.filter(sku__iexact=code).first() if code else None


def money(value, label):
    try:
        d = Decimal(str(value if value not in (None, '') else '0')).quantize(CENT)
    except (InvalidOperation, ValueError):
        raise SaleError('%s la loos.' % label)
    if d < 0:
        raise SaleError('%s labele negativu.' % label)
    return d


@transaction.atomic
def create_sale(user, cart_json, discount, paid, customer=None, note=''):
    """Kria faan husi karrinhu: folin/stock valida iha server, stock sai automátiku, kalkula osan fila."""
    try:
        cart = json.loads(cart_json or '[]')
    except ValueError:
        raise SaleError('Karrinhu la loos.')
    wanted = {}
    for row in cart:
        try:
            pk, qty = int(row['part']), int(row['qty'])
        except (KeyError, TypeError, ValueError):
            raise SaleError('Karrinhu la loos.')
        if qty <= 0:
            raise SaleError('Kuantidade tenke boot liu 0.')
        wanted[pk] = wanted.get(pk, 0) + qty
    if not wanted:
        raise SaleError('Karrinhu mamuk.')
    parts = {p.pk: p for p in Part.objects.filter(pk__in=wanted)}
    if len(parts) != len(wanted):
        raise SaleError('Iha pesa ne\'ebé la hetan.')

    discount, paid = money(discount, 'Diskaun'), money(paid, 'Osan selu')
    subtotal = sum((parts[pk].selling_price * q for pk, q in wanted.items()), Decimal('0'))
    if discount > subtotal:
        raise SaleError('Diskaun labele boot liu total sasán.')
    total = subtotal - discount
    if paid < total:
        raise SaleError('Osan selu la to\'o (kuran $ %s).' % (total - paid))

    sale = Sale.objects.create(cashier=user, customer=customer, discount=discount, paid=paid, note=(note or '')[:200])
    try:
        for pk, qty in wanted.items():
            p = parts[pk]
            register_movement(p, StockMovement.OUT, qty, note='%s %s' % (settings.SALES_NAME, sale.invoice_number))
            SaleItem.objects.create(sale=sale, part=p, quantity=qty, unit_price=p.selling_price,
                                    purchase_price=p.purchase_price)
    except StockError as e:
        raise SaleError(str(e))
    return sale


@transaction.atomic
def void_sale(sale):
    """Anula faan: stock fila fali."""
    if sale.status == Sale.VOID:
        raise SaleError('Faan ne\'e anula ona.')
    for item in sale.items.select_related('part'):
        register_movement(item.part, StockMovement.IN, item.quantity, note='Anula faan %s' % sale.invoice_number)
    sale.status = Sale.VOID
    sale.save(update_fields=['status'])

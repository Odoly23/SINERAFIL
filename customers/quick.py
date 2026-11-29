"""Rejistu lalais: kliente/ekipamentu foun iha formuláriu reparasaun/ekipamentu (la presiza sai pájina)."""
from customers.models import Customer, Equipment

AUTO_NAME = 'Kliente Jerál'


def new_customer_requested(data):
    return data.get('new_customer') == '1'


def new_customer_from(data):
    """Kliente foun husi formuláriu. Naran mamuk -> otomátiku 'Kliente Jerál 0001' (la presiza hakerek)."""
    name = (data.get('new_customer_name') or '').strip()
    phone = (data.get('new_customer_phone') or '').strip()
    if not name:
        name = '%s %04d' % (AUTO_NAME, Customer.objects.filter(name__startswith=AUTO_NAME).count() + 1)
    return Customer(name=name, phone=phone)


def phone_owner(phone):
    return Customer.objects.filter(phone=phone).first() if phone else None


def plate_owner(plate):
    return Equipment.objects.select_related('customer').filter(plate__iexact=plate).first() if plate else None

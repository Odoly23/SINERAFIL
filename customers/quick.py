"""Rejistu lalais: kliente/ekipamentu foun iha formuláriu reparasaun/ekipamentu (la presiza sai pájina)."""
from customers.models import Customer, Equipment

AUTO_NAME = 'Kliente Jerál'
DEFAULT_MOTOR = 'Motór'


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


def resolve_customer_equipment(name, plate='', motor_name=''):
    """Rejistu reparasaun simples: naran kliente (hakerek de'it) + matrikula (opsionál).
    - Matrikula iha ona -> uza motór no kliente ne'ebé iha ona (na'in matrikula).
    - Naran kliente hanesan (la sensitivu maiúskula) -> uza kliente ne'ebé iha ona; la hanesan -> kria foun.
    - Motór: tuir matrikula; se la iha matrikula, uza motór hanesan (naran) husi kliente ne'e; se la iha -> kria foun.
    Return (customer, equipment, existing_by_plate)."""
    name = ' '.join((name or '').split())
    plate = (plate or '').strip().upper()
    motor_name = ' '.join((motor_name or '').split()) or DEFAULT_MOTOR
    if plate:
        equipment = Equipment.objects.select_related('customer').filter(plate__iexact=plate).first()
        if equipment:
            return equipment.customer, equipment, True
    customer = Customer.objects.filter(name__iexact=name).order_by('-id').first()
    if customer is None:
        customer = Customer.objects.create(name=name)
        equipment = None
    else:
        equipment = customer.equipments.filter(name__iexact=motor_name, plate__iexact=plate).first()
        if equipment is None and plate:       # motór hanesan seidauk iha matrikula -> kompleta matrikula (la kria duplikadu)
            equipment = customer.equipments.filter(name__iexact=motor_name, plate='').first()
            if equipment:
                equipment.plate = plate
                equipment.save(update_fields=['plate'])
    if equipment is None:
        equipment = Equipment.objects.create(customer=customer, name=motor_name, plate=plate)
    return customer, equipment, False

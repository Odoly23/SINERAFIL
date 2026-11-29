from django import forms
from django.urls import reverse

from customers.models import Customer


class CustomerPickerWidget(forms.Widget):
    """Pilih kliente ho buka (naran/telefone/plaka) — la uza dropdown ho kliente rihun-rihun.
    Mós iha opsaun 'kliente foun' (naran no telefone opsionál)."""
    template_name = 'customers/widgets/customer_picker.html'

    def __init__(self, attrs=None):
        super().__init__(attrs)
        self.new_open = False
        self.new_name = ''
        self.new_phone = ''

    def get_context(self, name, value, attrs):
        ctx = super().get_context(name, value, attrs)
        customer = Customer.objects.filter(pk=value).first() if str(value or '').isdigit() else None
        ctx['widget'].update({
            'customer': customer,
            'search_url': reverse('customer-search'),
            'new_open': self.new_open and not customer,
            'new_name': self.new_name,
            'new_phone': self.new_phone,
        })
        return ctx

    def value_from_datadict(self, data, files, name):
        return data.get(name)


class MotorFinderWidget(forms.Widget):
    """Rejistu reparasaun motór-nian: hakerek PLAKA ka naran motór -> hili motór (kliente tuir automátiku),
    ka hakerek motór foun de'it (kliente opsionál). Renderiza mós input kliente (hidden) no kliente foun."""
    template_name = 'customers/widgets/motor_finder.html'

    def __init__(self, attrs=None):
        super().__init__(attrs)
        self.equipment = None
        self.customer = None
        self.mode = 'search'
        self.new_name = ''
        self.new_phone = ''

    def get_context(self, name, value, attrs):
        ctx = super().get_context(name, value, attrs)
        ctx['widget'].update({
            'equipment': self.equipment, 'customer': self.customer, 'mode': self.mode,
            'new_name': self.new_name, 'new_phone': self.new_phone,
            'finder_url': reverse('finder-search'),
        })
        return ctx

    def value_from_datadict(self, data, files, name):
        return data.get(name)

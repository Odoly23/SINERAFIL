from django import forms
from crispy_forms.layout import Row, Column

from config.forms import bootstrap_widgets, make_helper
from django.db import transaction

from customers.models import Customer, Equipment
from customers.quick import new_customer_from, new_customer_requested, phone_owner, plate_owner
from customers.widgets import CustomerPickerWidget


class CustomerForm(forms.ModelForm):
    class Meta:
        model = Customer
        fields = ['name', 'phone']

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        bootstrap_widgets(self)
        self.helper = make_helper(Row(
            Column('name', css_class='form-group col-md-6 mb-2'),
            Column('phone', css_class='form-group col-md-6 mb-2'),
        ))


class EquipmentForm(forms.ModelForm):
    """Ekipamentu (motór) foun/edita. Kliente hili ho buka; bele kria kliente foun iha pájina ida de'it."""

    class Meta:
        model = Equipment
        fields = ['customer', 'name', 'plate', 'serial_number']
        widgets = {'customer': CustomerPickerWidget()}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        bootstrap_widgets(self)
        self.fields['customer'].required = False
        if self.is_bound:
            w = self.fields['customer'].widget
            w.new_open = new_customer_requested(self.data)
            w.new_name = self.data.get('new_customer_name', '')
            w.new_phone = self.data.get('new_customer_phone', '')
        self.helper = make_helper(
            Row(Column('customer', css_class='form-group col-md-12 mb-2')),
            Row(
                Column('name', css_class='form-group col-md-4 mb-2'),
                Column('plate', css_class='form-group col-md-3 mb-2'),
                Column('serial_number', css_class='form-group col-md-5 mb-2'),
            ),
        )

    def clean_plate(self):
        return self.cleaned_data['plate'].strip().upper()

    def clean(self):
        data = super().clean()
        is_new = new_customer_requested(self.data)
        customer = None if is_new else data.get('customer')
        if is_new:
            owner = phone_owner((self.data.get('new_customer_phone') or '').strip())
            if owner:
                self.add_error('customer', "Telefone ne'e uza ona husi %s — buka no hili kliente ne'e." % owner.name)
        elif not customer:
            self.add_error('customer', 'Hili kliente husi lista ka klik "Kliente foun".')
        plate = data.get('plate')
        other = plate_owner(plate)
        if plate and other and other.pk != self.instance.pk:
            self.add_error('plate', 'Matrikula %s iha ona: %s (%s).' % (plate, other.name, other.customer.name))
        self._is_new, self._customer = is_new, customer
        return data

    def save(self, commit=True):
        with transaction.atomic():
            customer = self._customer
            if self._is_new:
                customer = new_customer_from(self.data)
                customer.save()
            self.instance.customer = customer
            return super().save(commit)

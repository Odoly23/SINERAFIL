from django import forms
from django.db import transaction
from django.db.models import Count
from django.utils.html import escape
from crispy_forms.layout import Div, HTML, Row, Column

from config.forms import bootstrap_widgets, make_helper
from customers.models import Equipment
from customers.quick import new_customer_from, new_customer_requested, phone_owner, plate_owner
from customers.widgets import CustomerPickerWidget
from inventory.models import Part
from repairs.models import Repair
from users.models import User


class RepairForm(forms.ModelForm):
    """Etapa 1: Register New Repair (Customer and Equipment Data) — hotu iha formuláriu ida:
    buka kliente (naran/telefone/plaka) ka kria kliente foun; ekipamentu hili ka hakerek foun."""
    new_equipment_name = forms.CharField(label='Naran ekipamentu (motór) foun', required=False, max_length=120,
                                         widget=forms.TextInput(attrs={'list': 'equip-names', 'placeholder': 'ex: Honda Beat'}))
    new_equipment_plate = forms.CharField(label='Plaka (opsionál)', required=False, max_length=20)
    new_equipment_serial = forms.CharField(label='Nu. rangka / mesin (opsionál)', required=False, max_length=60)

    class Meta:
        model = Repair
        fields = ['customer', 'equipment']
        widgets = {'customer': CustomerPickerWidget()}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        bootstrap_widgets(self)
        self.fields['customer'].required = False
        self.fields['equipment'].required = False
        self.fields['equipment'].empty_label = '+ Ekipamentu foun (hakerek iha kraik)'
        # la hatudu ekipamentu rihun-rihun: de'it ne'ebé relevante (JS sei prienxe tuir kliente)
        if self.is_bound:
            w = self.fields['customer'].widget
            w.new_open = new_customer_requested(self.data)
            w.new_name = self.data.get('new_customer_name', '')
            w.new_phone = self.data.get('new_customer_phone', '')
            eq = self.data.get('equipment', '')
            eq_qs = Equipment.objects.filter(pk=eq) if str(eq).isdigit() else Equipment.objects.none()
        elif self.instance.pk:
            eq_qs = Equipment.objects.filter(customer_id=self.instance.customer_id)
        else:
            eq_qs = Equipment.objects.none()
        self.fields['equipment'].queryset = eq_qs
        names = (Equipment.objects.values('name').annotate(n=Count('id')).order_by('-n')[:60])
        datalist = '<datalist id="equip-names">%s</datalist>' % ''.join(
            '<option value="%s">' % escape(x['name']) for x in names)
        self.helper = make_helper(
            Row(Column('customer', css_class='form-group col-md-12 mb-2')),
            Row(Column('equipment', css_class='form-group col-md-6 mb-2')),
            Div(
                Row(
                    Column('new_equipment_name', css_class='form-group col-md-4 mb-2'),
                    Column('new_equipment_plate', css_class='form-group col-md-3 mb-2'),
                    Column('new_equipment_serial', css_class='form-group col-md-5 mb-2'),
                ),
                css_id='new-equipment',
            ),
            HTML(datalist),
        )

    def clean(self):
        data = super().clean()
        is_new = new_customer_requested(self.data)
        customer = None if is_new else data.get('customer')
        equipment = None if is_new else data.get('equipment')
        if is_new:
            owner = phone_owner((self.data.get('new_customer_phone') or '').strip())
            if owner:
                self.add_error('customer', "Telefone ne'e uza ona husi %s — buka no hili kliente ne'e." % owner.name)
        elif not customer:
            self.add_error('customer', 'Hili kliente husi lista ka klik "Kliente foun".')
        if customer and equipment and equipment.customer_id != customer.pk:
            self.add_error('equipment', "Ekipamentu ne'e la pertense ba kliente ne'ebé hili.")
        name = (data.get('new_equipment_name') or '').strip()
        plate = (data.get('new_equipment_plate') or '').strip().upper()
        if not equipment and not name and (customer or is_new):
            self.add_error('new_equipment_name', 'Hakerek naran ekipamentu (ex: Honda Beat) ka hili husi lista.')
        if not equipment and plate:
            other = plate_owner(plate)
            if other:
                self.add_error('new_equipment_plate', 'Plaka %s iha ona: %s (%s).' % (plate, other.name, other.customer.name))
        self._is_new, self._customer, self._equipment = is_new, customer, equipment
        return data

    def save(self, commit=True):
        d = self.cleaned_data
        with transaction.atomic():
            customer = self._customer
            if self._is_new:
                customer = new_customer_from(self.data)
                customer.save()
            equipment = self._equipment
            if not equipment:
                equipment = Equipment.objects.create(
                    customer=customer, name=d['new_equipment_name'].strip(),
                    plate=(d.get('new_equipment_plate') or '').strip().upper(),
                    serial_number=(d.get('new_equipment_serial') or '').strip())
            self.instance.customer = customer
            self.instance.equipment = equipment
            return super().save(commit)


class DiagnosisForm(forms.ModelForm):
    """Etapa 2: Damage Diagnosis."""
    class Meta:
        model = Repair
        fields = ['diagnosis']
        widgets = {'diagnosis': forms.Textarea(attrs={'rows': 5})}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        bootstrap_widgets(self)
        self.fields['diagnosis'].required = True
        self.helper = make_helper(Row(Column('diagnosis', css_class='form-group col-md-12 mb-2')))


class AssignForm(forms.ModelForm):
    """Etapa 3: Assign Technician."""
    class Meta:
        model = Repair
        fields = ['technician']

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        bootstrap_widgets(self)
        self.fields['technician'].required = True
        self.fields['technician'].queryset = User.objects.filter(role=User.TECHNICIAN, is_active=True)
        self.fields['technician'].label_from_instance = lambda u: u.display_name
        self.helper = make_helper(Row(Column('technician', css_class='form-group col-md-6 mb-2')))


class CompleteForm(forms.ModelForm):
    """Etapa 6: Confirm Completion (ongkos servisu)."""
    class Meta:
        model = Repair
        fields = ['service_cost']

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        bootstrap_widgets(self)
        self.helper = make_helper(Row(Column('service_cost', css_class='form-group col-md-4 mb-2')))

    def clean_service_cost(self):
        v = self.cleaned_data['service_cost']
        if v < 0:
            raise forms.ValidationError('Ongkos labele negativu.')
        return v


class AddPartForm(forms.Form):
    """Etapa 4: Spare Parts Usage."""
    part = forms.ModelChoiceField(label='Pesa', queryset=Part.objects.all(), widget=forms.HiddenInput)
    quantity = forms.IntegerField(label='Kuantidade', min_value=1, initial=1)
    unit_price = forms.DecimalField(label='Folin (USD) — husik mamuk = folin faan', required=False,
                                    min_value=0, max_digits=12, decimal_places=2)

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        bootstrap_widgets(self)
        self.fields['part'].widget = forms.HiddenInput()

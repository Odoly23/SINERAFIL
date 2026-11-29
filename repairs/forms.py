from django import forms
from django.db import transaction
from django.db.models import Count
from django.utils.html import escape
from crispy_forms.layout import Div, HTML, Row, Column

from config.forms import bootstrap_widgets, make_helper
from customers.models import Customer, Equipment
from customers.quick import new_customer_from, new_customer_requested, phone_owner, plate_owner
from customers.widgets import MotorFinderWidget
from inventory.models import Part
from repairs.models import Repair
from users.models import User


class RepairForm(forms.ModelForm):
    """Etapa 1: Register New Repair — motór-centric, hotu iha formuláriu ida:
    (a) hakerek plaka -> hili motór (kliente tuir automátiku); (b) hili kliente -> hili ninia motór;
    (c) motór foun de'it (naran motór mak obrigatóriu; plaka, nu. rangka no kliente opsionál)."""
    new_equipment_name = forms.CharField(label='Naran motór (ekipamentu)', required=False, max_length=120,
                                         widget=forms.TextInput(attrs={'list': 'equip-names', 'placeholder': 'ex: Honda Beat'}))
    new_equipment_plate = forms.CharField(label='Plaka (opsionál)', required=False, max_length=20)
    new_equipment_serial = forms.CharField(label='Nu. rangka / mesin (opsionál)', required=False, max_length=60)

    class Meta:
        model = Repair
        fields = ['customer', 'equipment']
        widgets = {'equipment': MotorFinderWidget()}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        bootstrap_widgets(self)
        self.fields['customer'].required = False
        self.fields['equipment'].required = False
        self.fields['equipment'].label = 'Motór / Kliente'
        w = self.fields['equipment'].widget
        w.new_name, w.new_phone = '', ''
        equipment = customer = None
        if self.is_bound:
            w.new_name = self.data.get('new_customer_name', '')
            w.new_phone = self.data.get('new_customer_phone', '')
            eq, cu = self.data.get('equipment', ''), self.data.get('customer', '')
            equipment = Equipment.objects.select_related('customer').filter(pk=eq).first() if str(eq).isdigit() else None
            customer = Customer.objects.filter(pk=cu).first() if str(cu).isdigit() else None
            if equipment:
                customer = equipment.customer
            has_new = any(self.data.get(k) for k in ('new_equipment_name', 'new_equipment_plate', 'new_equipment_serial'))
            if new_customer_requested(self.data):
                w.mode = 'newcustomer'
            elif equipment:
                w.mode = 'motor'
            elif has_new:
                w.mode = 'newmotor'
            elif customer:
                w.mode = 'customer'
            else:
                w.mode = 'search'
        elif self.instance.pk:
            equipment, customer, w.mode = self.instance.equipment, self.instance.customer, 'motor'
        else:
            w.mode = 'search'
        w.equipment, w.customer = equipment, customer
        names = (Equipment.objects.values('name').annotate(n=Count('id')).order_by('-n')[:60])
        datalist = '<datalist id="equip-names">%s</datalist>' % ''.join(
            '<option value="%s">' % escape(x['name']) for x in names)
        self.helper = make_helper(
            Row(Column('equipment', css_class='form-group col-md-12 mb-2')),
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
        new_customer = new_customer_requested(self.data)
        equipment = data.get('equipment')
        customer = None if new_customer else data.get('customer')
        name = (data.get('new_equipment_name') or '').strip()
        plate = (data.get('new_equipment_plate') or '').strip().upper()
        if equipment:
            # motór ne'ebé iha ona: kliente = na'in motór nian
            if customer and customer.pk != equipment.customer_id:
                self.add_error('equipment', "Motór ne'e la pertense ba kliente ne'ebé hili.")
            customer, new_customer = equipment.customer, False
        else:
            if not name:
                self.add_error('new_equipment_name', 'Hili motór husi lista ka hakerek naran motór foun (ex: Honda Beat).')
            if plate:
                other = plate_owner(plate)
                if other:
                    self.add_error('new_equipment_plate', 'Plaka %s iha ona: %s (%s) — buka plaka ne\'e no hili.' % (plate, other.name, other.customer.name))
            if new_customer:
                owner = phone_owner((self.data.get('new_customer_phone') or '').strip())
                if owner:
                    self.add_error('equipment', "Telefone ne'e uza ona husi %s — buka kliente ne'e no hili." % owner.name)
        self._new_customer, self._customer, self._equipment = new_customer, customer, equipment
        return data

    def save(self, commit=True):
        d = self.cleaned_data
        with transaction.atomic():
            customer = self._customer
            if customer is None:           # kliente foun ka otomátiku ('Kliente Jerál 0001')
                customer = new_customer_from(self.data if self._new_customer else {})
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

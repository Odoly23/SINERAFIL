from django import forms
from django.db import transaction
from django.db.models import Count
from django.utils.html import escape
from crispy_forms.layout import HTML, Row, Column

from config.forms import bootstrap_widgets, make_helper
from customers.models import Equipment
from customers.quick import resolve_customer_equipment
from inventory.models import Part
from repairs.models import Repair, Salary
from users.models import User


class RepairForm(forms.ModelForm):
    """Etapa 1: Register New Repair — simples: hakerek naran kliente (la iha pilihan) no matrikula (opsionál).
    Kliente/motór ne'ebé iha ona uza fali automátiku; ne'ebé la iha kria foun."""
    customer_name = forms.CharField(label='Naran kliente', max_length=120,
                                    widget=forms.TextInput(attrs={'placeholder': 'Hakerek naran kliente', 'autofocus': True,
                                                                  'autocomplete': 'off'}))
    plate = forms.CharField(label='Matrikula motór (opsionál)', required=False, max_length=20,
                            widget=forms.TextInput(attrs={'placeholder': 'ex: DIL-1234', 'autocomplete': 'off'}))
    motor_name = forms.CharField(label='Motór (opsionál)', required=False, max_length=120,
                                 widget=forms.TextInput(attrs={'list': 'equip-names', 'placeholder': 'ex: Honda Beat',
                                                               'autocomplete': 'off'}))

    class Meta:
        model = Repair
        fields = []

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        bootstrap_widgets(self)
        if self.instance.pk and not self.is_bound:
            self.initial.update({'customer_name': self.instance.customer.name, 'plate': self.instance.equipment.plate,
                                 'motor_name': self.instance.equipment.name})
        names = (Equipment.objects.values('name').annotate(n=Count('id')).order_by('-n')[:40])
        datalist = '<datalist id="equip-names">%s</datalist>' % ''.join(
            '<option value="%s">' % escape(x['name']) for x in names)
        self.helper = make_helper(
            Row(
                Column('customer_name', css_class='form-group col-md-5 mb-2'),
                Column('plate', css_class='form-group col-md-3 mb-2'),
                Column('motor_name', css_class='form-group col-md-4 mb-2'),
            ),
            HTML(datalist),
        )

    def clean_customer_name(self):
        name = ' '.join(self.cleaned_data['customer_name'].split())
        if not name:
            raise forms.ValidationError('Hakerek naran kliente.')
        return name

    def clean_plate(self):
        return (self.cleaned_data.get('plate') or '').strip().upper()

    def _fill_in_place(self, d):
        """Edita: kliente hanesan, matrikula seidauk iha (ka seidauk uza husi motór seluk) -> kompleta motór ne'e rasik."""
        eq, cust = self.instance.equipment, self.instance.customer
        if cust.name.lower() != d['customer_name'].lower():
            return False
        plate = d['plate']
        if plate and Equipment.objects.filter(plate__iexact=plate).exclude(pk=eq.pk).exists():
            return False                      # matrikula na'in seluk -> uza resolve (na'in matrikula)
        eq.plate = plate
        if d['motor_name']:
            eq.name = d['motor_name']
        eq.save(update_fields=['plate', 'name'])
        return True

    def save(self, commit=True):
        d = self.cleaned_data
        with transaction.atomic():
            if self.instance.pk and self._fill_in_place(d):
                customer, equipment, by_plate = self.instance.customer, self.instance.equipment, False
            else:
                customer, equipment, by_plate = resolve_customer_equipment(d['customer_name'], d['plate'], d['motor_name'])
            self.instance.customer, self.instance.equipment = customer, equipment
            self.existing_by_plate = by_plate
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
    """Etapa 6: Confirm Completion (folin servisu)."""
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
            raise forms.ValidationError('Folin labele negativu.')
        return v


class AddPartForm(forms.Form):
    """Etapa 4: Pesa-Rezerva Usage."""
    part = forms.ModelChoiceField(label='Pesa', queryset=Part.objects.all(), widget=forms.HiddenInput)
    quantity = forms.IntegerField(label='Kuantidade', min_value=1, initial=1)
    unit_price = forms.DecimalField(label='Folin (USD) — husik mamuk = folin faan', required=False,
                                    min_value=0, max_digits=12, decimal_places=2)

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        bootstrap_widgets(self)
        self.fields['part'].widget = forms.HiddenInput()


class SalaryForm(forms.ModelForm):
    """Na'in ofisina fó saláriu ba mekániku (kada fulan)."""
    period = forms.DateField(label='Fulan', input_formats=['%Y-%m', '%Y-%m-%d'],
                             widget=forms.TextInput(attrs={'type': 'month'}))

    class Meta:
        model = Salary
        fields = ['technician', 'period', 'amount', 'note']

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        bootstrap_widgets(self)
        self.fields['technician'].queryset = User.objects.filter(role=User.TECHNICIAN, is_active=True)
        self.fields['technician'].label_from_instance = lambda u: u.display_name
        self.fields['amount'].widget.attrs.update({'min': '0', 'step': '0.01'})
        self.helper = make_helper(
            Row(Column('technician', css_class='form-group col-md-4 mb-2'),
                Column('period', css_class='form-group col-md-3 mb-2'),
                Column('amount', css_class='form-group col-md-2 mb-2'),
                Column('note', css_class='form-group col-md-3 mb-2')))

    def clean_period(self):
        return self.cleaned_data['period'].replace(day=1)

    def clean_amount(self):
        a = self.cleaned_data['amount']
        if a <= 0:
            raise forms.ValidationError('Saláriu tenke boot liu 0.')
        return a

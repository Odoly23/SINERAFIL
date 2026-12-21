from decimal import Decimal

from django.conf import settings
from django.db import models
from django.utils import timezone

from config.utils import next_number


class Sale(models.Model):
    """MODULU TAMBAHAN (la iha iha ERD): faan sasán direta iha kios, selu cash USD."""
    COMPLETED = 'completed'
    VOID = 'void'
    STATUS_CHOICES = [(COMPLETED, 'Faan ona'), (VOID, 'Anula ona')]

    invoice_number = models.CharField(max_length=20, unique=True, editable=False, verbose_name='Nú. Fatura')
    created_at = models.DateTimeField(default=timezone.now, verbose_name='Data')
    cashier = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name='sales',
                                verbose_name='Kaixa')
    customer = models.ForeignKey('customers.Customer', null=True, blank=True, on_delete=models.SET_NULL,
                                 related_name='sales', verbose_name='Kliente')
    discount = models.DecimalField(max_digits=12, decimal_places=2, default=0, verbose_name='Diskaun (USD)')
    paid = models.DecimalField(max_digits=12, decimal_places=2, default=0, verbose_name='Osan Selu (USD)')
    status = models.CharField(max_length=10, choices=STATUS_CHOICES, default=COMPLETED, verbose_name='Status')
    note = models.CharField(max_length=200, blank=True, verbose_name='Observasaun')

    class Meta:
        db_table = 'sale'
        ordering = ['-created_at', '-id']

    def __str__(self):
        return self.invoice_number

    def save(self, *args, **kwargs):
        if not self.invoice_number:
            prefix = '%s-%s-' % (settings.SALES_PREFIX, timezone.localtime(self.created_at).strftime('%Y%m'))
            self.invoice_number = next_number(Sale, 'invoice_number', prefix)
        super().save(*args, **kwargs)

    @property
    def subtotal(self):
        return sum((i.subtotal for i in self.items.all()), Decimal('0'))

    @property
    def total(self):
        return max(self.subtotal - self.discount, Decimal('0'))

    @property
    def change(self):
        """Osan fila (kembalian) ba kliente."""
        return max(self.paid - self.total, Decimal('0'))

    @property
    def profit(self):
        gross = sum(((i.unit_price - i.purchase_price) * i.quantity for i in self.items.all()), Decimal('0'))
        return gross - self.discount

    @property
    def n_items(self):
        return sum(i.quantity for i in self.items.all())


class SaleItem(models.Model):
    """MODULU TAMBAHAN: sasán iha faan (folin sosa/faan rai hodi kalkula lukru)."""
    sale = models.ForeignKey(Sale, on_delete=models.CASCADE, related_name='items')
    part = models.ForeignKey('inventory.Part', on_delete=models.PROTECT, related_name='sale_items')
    quantity = models.PositiveIntegerField(verbose_name='Kuantidade')
    unit_price = models.DecimalField(max_digits=12, decimal_places=2, default=0, verbose_name='Folin')
    purchase_price = models.DecimalField(max_digits=12, decimal_places=2, default=0)

    class Meta:
        db_table = 'sale_item'

    def __str__(self):
        return '%s x%s' % (self.part.name, self.quantity)

    @property
    def subtotal(self):
        return self.quantity * self.unit_price

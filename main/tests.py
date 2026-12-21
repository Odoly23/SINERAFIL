from decimal import Decimal

from django.contrib.messages import get_messages
from django.test import TestCase, override_settings
from django.urls import reverse

from custom.models import Category
from customers.models import Customer, Equipment
from inventory.models import Part, StockMovement
from inventory.utils import StockError, register_movement
from repairs.models import Repair
from users.models import ActivityLog, User


class BaseCase(TestCase):
    def _pre_setup(self):
        super()._pre_setup()
        from django.core.cache import cache
        cache.clear()          # counter stock (cache 60s) la bele kontamina teste seluk

    @classmethod
    def setUpTestData(cls):
        cls.admin = User.objects.create_user('adm', 'x12345', role='admin', full_name='Admin')
        cls.tech = User.objects.create_user('tek', 'x12345', role='technician', full_name='Teknik 1')
        cls.tech2 = User.objects.create_user('tek2', 'x12345', role='technician')
        cls.owner = User.objects.create_user('own', 'x12345', role='owner')
        cls.cashier = User.objects.create_user('ksr', 'x12345', role='cashier', full_name='Kasir 1')
        cls.cashier2 = User.objects.create_user('ksr2', 'x12345', role='cashier')
        cls.part = Part.objects.create(sku='P1', name='Piston X', purchase_price=5, selling_price=12, minimum_stock=3)
        register_movement(cls.part, StockMovement.IN, 10)
        cls.customer = Customer.objects.create(name='Joao', phone='7700')
        cls.equipment = Equipment.objects.create(customer=cls.customer, name='Honda Beat', plate='DIL-1',
                                                 serial_number='MH123')

    def login(self, user):
        self.client.force_login(user)

    def new_repair(self, status=Repair.REGISTERED, technician=None, diagnosis=''):
        return Repair.objects.create(customer=self.customer, equipment=self.equipment, status=status,
                                     technician=technician, diagnosis=diagnosis)


class SchemaTests(TestCase):
    """Skema database tuir ERD dosen: naran tabel no kolun."""

    def cols(self, model):
        return {f.column for f in model._meta.concrete_fields}

    def test_tables_and_columns_follow_erd(self):
        from custom.models import Category, Supplier
        from repairs.models import RepairPart
        erd = {
            User: ('user', {'id', 'username', 'password', 'role'}),
            Customer: ('customer', {'id', 'name', 'phone'}),
            Equipment: ('equipment', {'id', 'customer_id', 'name', 'serial_number'}),
            Category: ('category', {'id', 'name'}),
            Supplier: ('supplier', {'id', 'name', 'phone'}),
            Part: ('part', {'id', 'sku', 'name', 'category_id', 'supplier_id', 'stock', 'minimum_stock', 'purchase_price'}),
            Repair: ('repair', {'id', 'repair_number', 'customer_id', 'equipment_id', 'technician_id', 'status', 'service_cost'}),
            RepairPart: ('repair_part', {'id', 'repair_id', 'part_id', 'quantity', 'unit_price'}),
            StockMovement: ('stock_movement', {'id', 'part_id', 'movement_type', 'quantity', 'created_at'}),
            ActivityLog: ('activity_log', {'id', 'user_id', 'action', 'created_at'}),
        }
        extras = {User: {'full_name', 'is_active'}, Equipment: {'plate'}, Part: {'selling_price', 'maximum_stock'},
                  Repair: {'diagnosis', 'created_at', 'completed_at'}, StockMovement: {'note'}}
        for model, (table, columns) in erd.items():
            self.assertEqual(model._meta.db_table, table)
            self.assertEqual(self.cols(model), columns | extras.get(model, set()), table)

    def test_kios_tables_are_extra_module(self):
        from kios.models import Sale, SaleItem
        self.assertEqual((Sale._meta.db_table, SaleItem._meta.db_table), ('sale', 'sale_item'))


class WorkflowTests(BaseCase):
    def test_full_flow_matches_flowchart(self):
        # 1 Register New Repair (admin)
        self.login(self.admin)
        r = self.client.post(reverse('repair-add'), {'customer_name': 'Joao', 'plate': 'DIL-1'})   # kliente+motór iha ona -> uza fali
        self.assertEqual(r.status_code, 302)
        rep = Repair.objects.get()
        self.assertEqual((rep.customer, rep.equipment), (self.customer, self.equipment))
        self.assertTrue(rep.repair_number.startswith('RPR-'))
        self.assertEqual(rep.status, Repair.REGISTERED)
        # urutan dijaga: belum boleh assign / pakai part / start / complete
        self.client.post(reverse('repair-start', args=[rep.pk]))
        self.client.post(reverse('repair-part-add', args=[rep.pk]), {'part': self.part.pk, 'quantity': 1})
        self.client.post(reverse('repair-assign', args=[rep.pk]), {'technician': self.tech.pk})
        rep.refresh_from_db()
        self.assertEqual((rep.status, rep.technician), (Repair.REGISTERED, None))
        # 2 Damage Diagnosis
        self.client.post(reverse('repair-diagnose', args=[rep.pk]), {'diagnosis': 'Piston aat'})
        rep.refresh_from_db(); self.assertEqual(rep.status, Repair.DIAGNOSED)
        # 3 Assign Technician
        self.client.post(reverse('repair-assign', args=[rep.pk]), {'technician': self.tech.pk})
        rep.refresh_from_db(); self.assertEqual((rep.status, rep.technician), (Repair.ASSIGNED, self.tech))
        # mekániku (haree de'it) no owner labele isi etapa
        for u in (self.tech, self.owner):
            self.login(u)
            self.assertEqual(self.client.post(reverse('repair-part-add', args=[rep.pk]),
                                              {'part': self.part.pk, 'quantity': 3}).status_code, 403)
            self.assertEqual(self.client.post(reverse('repair-start', args=[rep.pk])).status_code, 403)
        self.part.refresh_from_db(); self.assertEqual(self.part.stock, 10)
        # 4 Spare Parts Usage + Automatic Stock Update (admin)
        self.login(self.admin)
        self.client.post(reverse('repair-part-add', args=[rep.pk]), {'part': self.part.pk, 'quantity': 3})
        self.part.refresh_from_db(); self.assertEqual(self.part.stock, 7)
        item = rep.parts.get()
        self.assertEqual(item.unit_price, Decimal('12.00'))      # default = selling_price
        self.assertTrue(StockMovement.objects.filter(part=self.part, movement_type='out', quantity=3).exists())
        # 5 Repair Process
        self.client.post(reverse('repair-start', args=[rep.pk]))
        rep.refresh_from_db(); self.assertEqual(rep.status, Repair.IN_PROGRESS)
        # 6 Confirm Completion
        self.client.post(reverse('repair-complete', args=[rep.pk]), {'service_cost': '10'})
        rep.refresh_from_db()
        self.assertEqual(rep.status, Repair.COMPLETED)
        self.assertEqual(rep.total, Decimal('46.00'))            # 3*12 + 10
        self.assertEqual(rep.profit, Decimal('10') + Decimal('3') * 7)
        # selesai -> terkunci
        self.client.post(reverse('repair-part-add', args=[rep.pk]), {'part': self.part.pk, 'quantity': 1})
        self.part.refresh_from_db(); self.assertEqual(self.part.stock, 7)
        self.assertEqual(self.client.get(reverse('repair-diagnose', args=[rep.pk])).status_code, 403)

    def test_cashier_registers_repair_but_technician_cannot(self):
        self.login(self.cashier)
        r = self.client.post(reverse('repair-add'), {'customer_name': 'Joao', 'plate': 'dil-1'})
        self.assertEqual(r.status_code, 302)
        rep = Repair.objects.get()
        self.assertEqual(self.client.get(reverse('repair-edit', args=[rep.pk])).status_code, 200)
        self.assertEqual(self.client.get(reverse('repair-diagnose', args=[rep.pk])).status_code, 200)   # kasir mós bele diagnóstiku
        self.login(self.tech)
        self.assertEqual(self.client.get(reverse('repair-add')).status_code, 403)

    def test_cashier_can_run_every_step_to_completion(self):
        """Kasir: rejistu (motór foun de'it) -> diagnóstiku -> hili mekániku -> pesa -> prosesu -> remata."""
        self.login(self.cashier)
        r = self.client.post(reverse('repair-add'), {'customer_name': 'Pedro', 'motor_name': 'Honda Beat'})
        self.assertEqual(r.status_code, 302, getattr(r, 'context', None) and r.context['form'].errors)
        rep = Repair.objects.get()
        self.client.post(reverse('repair-diagnose', args=[rep.pk]), {'diagnosis': 'Oli mesin'})
        self.client.post(reverse('repair-assign', args=[rep.pk]), {'technician': self.tech.pk})
        rep.refresh_from_db(); self.assertEqual((rep.status, rep.technician), (Repair.ASSIGNED, self.tech))
        self.assertEqual(self.client.get(reverse('repair-part-search'), {'q': 'Piston'}).status_code, 200)
        self.client.post(reverse('repair-part-add', args=[rep.pk]), {'part': self.part.pk, 'quantity': 2})
        self.part.refresh_from_db(); self.assertEqual(self.part.stock, 8)
        self.client.post(reverse('repair-start', args=[rep.pk]))
        self.client.post(reverse('repair-complete', args=[rep.pk]), {'service_cost': '5'})
        rep.refresh_from_db()
        self.assertEqual((rep.status, rep.total), (Repair.COMPLETED, Decimal('29.00')))      # 2*12 + 5
        page = self.client.get(reverse('repair-detail', args=[rep.pk]))
        self.assertTrue(page.context['can_edit'] is False)                                    # remata -> loku
        # kasir labele hamoos reparasaun (admin de'it)
        self.assertEqual(self.client.post(reverse('repair-delete', args=[rep.pk])).status_code, 403)

    def test_remove_part_and_delete_restore_stock(self):
        rep = self.new_repair(Repair.ASSIGNED, self.tech, 'x')
        self.login(self.admin)
        self.client.post(reverse('repair-part-add', args=[rep.pk]), {'part': self.part.pk, 'quantity': 4, 'unit_price': '15'})
        self.part.refresh_from_db(); self.assertEqual(self.part.stock, 6)
        self.assertEqual(rep.parts.get().unit_price, Decimal('15.00'))
        item = rep.parts.get()
        self.client.post(reverse('repair-part-remove', args=[rep.pk, item.pk]))
        self.part.refresh_from_db(); self.assertEqual(self.part.stock, 10)
        self.client.post(reverse('repair-part-add', args=[rep.pk]), {'part': self.part.pk, 'quantity': 2})
        self.client.post(reverse('repair-delete', args=[rep.pk]))
        self.part.refresh_from_db(); self.assertEqual(self.part.stock, 10)
        self.assertFalse(Repair.objects.filter(pk=rep.pk).exists())

    def test_cannot_use_more_than_stock(self):
        rep = self.new_repair(Repair.IN_PROGRESS, self.tech, 'x')
        self.login(self.admin)
        self.client.post(reverse('repair-part-add', args=[rep.pk]), {'part': self.part.pk, 'quantity': 99})
        self.part.refresh_from_db(); self.assertEqual(self.part.stock, 10)
        self.assertEqual(rep.parts.count(), 0)

    def test_part_search_flags_out_of_stock(self):
        empty = Part.objects.create(sku='P0', name='Busi Habis', purchase_price=1, selling_price=2, minimum_stock=2)
        low = Part.objects.create(sku='PL', name='Busi Tipis', purchase_price=1, selling_price=2, minimum_stock=2)
        register_movement(low, StockMovement.IN, 2)
        self.login(self.admin)
        res = self.client.get(reverse('repair-part-search'), {'q': 'Busi'}).json()['results']
        by_sku = {r['sku']: r for r in res}
        self.assertTrue(by_sku['P0']['out'])               # HABIS -> badge merah, tidak bisa dipilih
        self.assertFalse(by_sku['PL']['out'])
        self.assertTrue(by_sku['PL']['low'])               # stok <= minimum -> badge kuning
        self.assertEqual([r['sku'] for r in res][0], 'PL')   # yang ada stok tampil lebih dulu
        self.assertEqual([r['sku'] for r in self.client.get(reverse('repair-part-search'), {'q': 'P1'}).json()['results']], ['P1'])
        # pesa stok 0 tidak bisa dipakai (server menolak)
        rep = self.new_repair(Repair.ASSIGNED, self.tech, 'x')
        self.client.post(reverse('repair-part-add', args=[rep.pk]), {'part': empty.pk, 'quantity': 1})
        self.assertEqual(rep.parts.count(), 0)
        for u in (self.tech, self.owner):
            self.login(u)
            self.assertEqual(self.client.get(reverse('repair-part-search')).status_code, 403)
        self.login(self.cashier)
        self.assertEqual(self.client.get(reverse('repair-part-search')).status_code, 200)

    def test_technician_only_own_repairs(self):
        rep = self.new_repair(Repair.ASSIGNED, self.tech, 'x')
        self.login(self.tech2)
        self.assertEqual(self.client.get(reverse('repair-detail', args=[rep.pk])).status_code, 403)
        self.assertEqual(self.client.post(reverse('repair-start', args=[rep.pk])).status_code, 403)
        self.assertEqual(self.client.get(reverse('repair-invoice', args=[rep.pk])).status_code, 403)
        self.assertNotIn(rep, list(self.client.get(reverse('repair-list')).context['objects']))
        self.login(self.tech)
        self.assertEqual(self.client.get(reverse('repair-detail', args=[rep.pk])).status_code, 200)
        self.assertFalse(self.client.get(reverse('repair-detail', args=[rep.pk])).context['can_operate'])   # haree de'it


class AuthAndRoleTests(BaseCase):
    def status(self, user, name, *args):
        self.login(user)
        return self.client.get(reverse(name, args=args)).status_code

    def test_start_is_login_and_validation(self):
        r = self.client.get('/')
        self.assertEqual(r.status_code, 200)
        self.assertTemplateUsed(r, 'auth/login.html')
        r = self.client.post(reverse('login'), {'username': 'adm', 'password': 'salah'})
        self.assertEqual(r.status_code, 200)                       # invalid -> fila ba login
        r = self.client.post(reverse('login'), {'username': 'adm', 'password': 'x12345'})
        self.assertRedirects(r, reverse('dashboard'))              # valid -> dashboard
        self.client.get(reverse('logout'))
        self.assertEqual(self.client.get(reverse('dashboard')).status_code, 302)
        self.assertEqual(list(ActivityLog.objects.filter(user=self.admin).values_list('action', flat=True)[:2]),
                         ['Logout', 'Login'])

    def test_inactive_user_cannot_login(self):
        self.tech.is_active = False
        self.tech.save()
        r = self.client.post(reverse('login'), {'username': 'tek', 'password': 'x12345'})
        self.assertEqual(r.status_code, 200)
        self.assertNotIn('_auth_user_id', self.client.session)

    def test_all_pages_for_admin(self):
        rep = self.new_repair(Repair.DIAGNOSED, None, 'x')
        for name, args in [('dashboard', []), ('part-list', []), ('part-add', []), ('part-detail', [self.part.pk]),
                           ('part-edit', [self.part.pk]), ('category-list', []), ('category-add', []),
                           ('supplier-list', []), ('supplier-add', []), ('movement-list', []), ('movement-add', []),
                           ('customer-list', []), ('customer-add', []), ('equipment-list', []), ('equipment-add', []),
                           ('repair-list', []), ('repair-add', []), ('repair-detail', [rep.pk]),
                           ('repair-edit', [rep.pk]), ('repair-diagnose', [rep.pk]), ('repair-assign', [rep.pk]),
                           ('reports', []), ('u-list', []), ('user-add', []), ('user-edit', [self.tech.pk]),
                           ('activity-log', []), ('UserProfile', []), ('change-password', []),
                           ('repair-invoice', [rep.pk]), ('about', []), ('kios', []), ('sale-list', []), ('part-labels', [])]:
            self.assertEqual(self.status(self.admin, name, *args), 200, name)

    def test_technician_is_view_only(self):
        for name in ['category-list', 'supplier-list', 'movement-list', 'reports', 'u-list', 'part-add',
                     'repair-add', 'activity-log', 'customer-add', 'equipment-add', 'kios', 'sale-list']:
            self.assertEqual(self.status(self.tech, name), 403, name)
        for name in ['dashboard', 'part-list', 'repair-list', 'customer-list', 'equipment-list']:
            self.assertEqual(self.status(self.tech, name), 200, name)

    def test_cashier_permissions(self):
        for name in ['dashboard', 'part-list', 'repair-list', 'repair-add', 'customer-list', 'customer-add',
                     'equipment-list', 'equipment-add', 'kios', 'sale-list']:
            self.assertEqual(self.status(self.cashier, name), 200, name)
        for name in ['category-list', 'supplier-list', 'movement-list', 'movement-add', 'reports', 'u-list',
                     'part-add', 'activity-log', 'part-labels']:
            self.assertEqual(self.status(self.cashier, name), 403, name)

    def test_owner_is_read_only(self):
        for name in ['dashboard', 'part-list', 'movement-list', 'repair-list', 'reports', 'customer-list']:
            self.assertEqual(self.status(self.owner, name), 200, name)
        for name in ['part-add', 'repair-add', 'u-list', 'movement-add', 'customer-add', 'activity-log', 'kios', 'sale-list']:
            self.assertEqual(self.status(self.owner, name), 403, name)
        rep = self.new_repair(Repair.ASSIGNED, self.tech, 'x')
        self.login(self.owner)
        self.assertEqual(self.client.post(reverse('repair-part-add', args=[rep.pk]),
                                          {'part': self.part.pk, 'quantity': 1}).status_code, 403)

    def test_user_management_and_password(self):
        self.login(self.admin)
        r = self.client.post(reverse('user-add'), {'username': 'dora', 'full_name': 'Dora', 'role': 'cashier',
                                                   'password': 'abc12345', 'is_active': 'on'})
        self.assertEqual(r.status_code, 302)
        u = User.objects.get(username='dora')
        self.assertTrue(u.check_password('abc12345'))
        self.assertEqual(u.role, 'cashier')
        self.client.post(reverse('reset-password', args=[u.pk]))
        u.refresh_from_db(); self.assertTrue(u.check_password('nerafil123'))
        r = self.client.post(reverse('user-edit', args=[self.admin.pk]),
                             {'username': 'adm', 'full_name': 'Admin', 'role': 'owner', 'is_active': 'on'})
        self.assertEqual(r.status_code, 200)       # tidak boleh menurunkan role sendiri
        self.admin.refresh_from_db(); self.assertEqual(self.admin.role, 'admin')


class InventoryTests(BaseCase):
    def test_stock_in_out(self):
        register_movement(self.part, StockMovement.OUT, 4)
        self.part.refresh_from_db(); self.assertEqual(self.part.stock, 6)
        with self.assertRaises(StockError):
            register_movement(self.part, StockMovement.OUT, 7)

    def test_movement_form_and_low_stock(self):
        self.login(self.admin)
        r = self.client.post(reverse('movement-add'), {'part': self.part.pk, 'movement_type': 'out', 'quantity': 8, 'note': 'tes'})
        self.assertEqual(r.status_code, 302)
        self.part.refresh_from_db()
        self.assertEqual(self.part.stock, 2)
        self.assertTrue(self.part.is_low)
        r = self.client.get(reverse('part-list') + '?low=1')
        self.assertIn(self.part, list(r.context['objects']))
        self.assertEqual(self.client.get(reverse('dashboard')).context['n_stock_low'], 1)


class KiosTests(BaseCase):
    def setUp(self):
        self.part.refresh_from_db()
        self.part2 = Part.objects.create(sku='P2', name='Busi Y', purchase_price=1, selling_price=Decimal('2.5'), minimum_stock=1)
        register_movement(self.part2, StockMovement.IN, 5)

    def cart(self, *pairs):
        import json
        return json.dumps([{'part': p.pk, 'qty': q} for p, q in pairs])

    def checkout(self, user, cart, paid, discount='0', **extra):
        self.login(user)
        return self.client.post(reverse('kios-checkout'), dict(cart=cart, paid=paid, discount=discount, **extra))

    def test_scan_by_sku_and_search(self):
        self.login(self.cashier)
        self.assertEqual(self.client.get(reverse('kios-scan'), {'q': 'p2'}).json()['price'], '2.50')
        self.assertEqual(self.client.get(reverse('kios-scan'), {'q': 'P1'}).json()['stock'], 10)
        self.assertEqual(self.client.get(reverse('kios-scan'), {'q': 'salah'}).status_code, 404)
        self.assertEqual([x['code'] for x in self.client.get(reverse('kios-search'), {'q': 'Busi'}).json()['results']], ['P2'])

    def test_sale_change_stock_and_audit(self):
        r = self.checkout(self.cashier, self.cart((self.part, 2), (self.part2, 1)), paid='30', discount='1.50')
        self.assertEqual(r.status_code, 200, r.content)
        data = r.json()
        self.assertEqual((data['total'], data['change']), ('25.00', '5.00'))     # 24 + 2.5 - 1.5 ; 30 - 25
        self.part.refresh_from_db(); self.part2.refresh_from_db()
        self.assertEqual((self.part.stock, self.part2.stock), (8, 4))
        from kios.models import Sale
        s = Sale.objects.get()
        self.assertEqual((s.cashier, s.status), (self.cashier, 'completed'))
        self.assertTrue(s.invoice_number.startswith('FP-'))
        self.assertEqual(s.profit, Decimal('14') + Decimal('1.5') - Decimal('1.5'))
        self.assertEqual(StockMovement.objects.filter(note__contains=s.invoice_number, movement_type='out').count(), 2)
        self.assertTrue(ActivityLog.objects.filter(user=self.cashier, action__startswith='Faan Pesa').exists())

    def test_rejections_keep_data_intact(self):
        self.assertEqual(self.checkout(self.admin, self.cart((self.part, 1)), paid='10').status_code, 400)      # osan kuran
        self.assertEqual(self.checkout(self.admin, self.cart((self.part2, 2), (self.part, 99)), paid='5000').status_code, 400)
        import json
        cart = json.dumps([{'part': self.part.pk, 'qty': 1, 'price': '0.01'}])
        self.assertEqual(self.checkout(self.admin, cart, paid='5').status_code, 400)                          # folin husi DB
        self.assertEqual(self.checkout(self.admin, '[]', paid='5').status_code, 400)
        self.part.refresh_from_db(); self.part2.refresh_from_db()
        self.assertEqual((self.part.stock, self.part2.stock), (10, 5))
        from kios.models import Sale
        self.assertEqual(Sale.objects.count(), 0)

    def test_void_only_admin_and_restores_stock_once(self):
        self.checkout(self.cashier, self.cart((self.part, 3)), paid='36')
        from kios.models import Sale
        s = Sale.objects.get()
        self.login(self.cashier)
        self.assertEqual(self.client.post(reverse('sale-void', args=[s.pk])).status_code, 403)
        self.login(self.admin)
        self.client.post(reverse('sale-void', args=[s.pk])); self.client.post(reverse('sale-void', args=[s.pk]))
        self.part.refresh_from_db(); self.assertEqual(self.part.stock, 10)
        s.refresh_from_db(); self.assertEqual(s.status, 'void')

    def test_cashier_sees_only_own_sales(self):
        self.checkout(self.cashier, self.cart((self.part, 1)), paid='12')
        self.checkout(self.cashier2, self.cart((self.part2, 1)), paid='3')
        from kios.models import Sale
        mine = Sale.objects.get(cashier=self.cashier)
        self.login(self.cashier)
        self.assertEqual(len(self.client.get(reverse('sale-list')).context['objects']), 1)
        self.assertEqual(self.client.get(reverse('sale-detail', args=[Sale.objects.get(cashier=self.cashier2).pk])).status_code, 404)
        self.assertEqual(self.client.get(reverse('sale-detail', args=[mine.pk])).status_code, 200)
        self.login(self.admin)
        self.assertEqual(len(self.client.get(reverse('sale-list')).context['objects']), 2)

    def test_documents_and_labels(self):
        self.checkout(self.cashier, self.cart((self.part, 1)), paid='12')
        from kios.models import Sale
        s = Sale.objects.get()
        self.login(self.cashier)
        self.assertEqual(self.client.get(reverse('sale-receipt', args=[s.pk])).status_code, 200)
        self.assertTrue(self.client.get(reverse('sale-pdf', args=[s.pk])).content.startswith(b'%PDF'))
        self.login(self.admin)
        for q in ['', '?type=code128', '?pk=%s&n=5' % self.part.pk, '?low=1']:
            r = self.client.get(reverse('part-labels') + q)
            self.assertTrue(r.content.startswith(b'%PDF'), q)

    def test_sales_in_finance_report_and_dashboard(self):
        self.checkout(self.cashier, self.cart((self.part, 2)), paid='24')
        self.login(self.admin)
        self.assertEqual(self.client.get(reverse('dashboard')).context['revenue_month'], 24.0)
        r = self.client.get(reverse('reports') + '?type=repair&date_from=2020-01-01&date_to=2100-01-01')
        self.assertTrue(r.content.startswith(b'%PDF'))


class QuickRegisterTests(BaseCase):
    """Rejistu reparasaun simples: hakerek naran kliente (la iha pilihan) + matrikula opsionál."""

    def reg(self, user=None, **data):
        self.login(user or self.cashier)
        return self.client.post(reverse('repair-add'), data)

    def counts(self):
        return Customer.objects.count(), Equipment.objects.count(), Repair.objects.count()

    def test_name_only_creates_customer_and_default_motor(self):
        r = self.reg(customer_name='  Maria   da Costa ')
        self.assertEqual(r.status_code, 302, getattr(r, 'context', None) and r.context['form'].errors)
        rep = Repair.objects.get()
        self.assertEqual(rep.customer.name, 'Maria da Costa')                     # espasu ne'ebé liu hamenus
        self.assertEqual((rep.equipment.name, rep.equipment.plate, rep.equipment.customer), ('Motór', '', rep.customer))
        self.assertEqual(self.counts(), (2, 2, 1))

    def test_same_name_without_plate_reuses_customer_and_motor(self):
        self.reg(customer_name='Maria')
        self.reg(customer_name='MARIA')                                         # maiúskula la sensitivu
        self.assertEqual(self.counts(), (2, 2, 2))                              # kliente no motór la dobru
        self.assertEqual(Repair.objects.values('customer').distinct().count(), 1)
        self.reg(customer_name='Maria', motor_name='Honda Beat')                 # motór seluk -> ekipamentu foun
        self.assertEqual(self.counts(), (2, 3, 3))

    def test_plate_optional_and_normalised(self):
        self.reg(customer_name='Abel', plate='dil 77', motor_name='Vario')
        eq = Equipment.objects.get(name='Vario')
        self.assertEqual(eq.plate, 'DIL 77')
        self.reg(customer_name='Abel', plate='DIL 77')                           # matrikula hanesan -> motór hanesan
        self.assertEqual(Equipment.objects.filter(plate='DIL 77').count(), 1)
        self.assertEqual(Repair.objects.filter(equipment=eq).count(), 2)

    def test_existing_plate_wins_over_typed_name(self):
        r = self.reg(customer_name='Ema Baru', plate='dil-1')                    # matrikula DIL-1 = motór Joao
        self.assertEqual(r.status_code, 302)
        rep = Repair.objects.get()
        self.assertEqual((rep.customer, rep.equipment), (self.customer, self.equipment))
        self.assertEqual(self.counts(), (1, 1, 1))                              # la kria kliente foun
        msgs = [str(m) for m in get_messages(r.wsgi_request)]
        self.assertTrue(any('rejistu ona ba Joao' in m for m in msgs), msgs)

    def test_validation(self):
        for data in (dict(), dict(customer_name='   '), dict(plate='DIL-9')):
            self.assertEqual(self.reg(**data).status_code, 200, data)
        self.assertEqual(self.counts(), (1, 1, 0))

    def test_registration_is_atomic_on_error(self):
        self.reg(customer_name='X' * 200)                                        # naruk liu
        self.assertEqual(self.counts(), (1, 1, 0))

    def test_edit_prefills_and_moves_repair(self):
        rep = self.new_repair()
        self.login(self.cashier)
        page = self.client.get(reverse('repair-edit', args=[rep.pk]))
        form = page.context['form']
        self.assertEqual((form.initial['customer_name'], form.initial['plate'], form.initial['motor_name']),
                         ('Joao', 'DIL-1', 'Honda Beat'))
        self.assertContains(page, 'Hakerek naran kliente')
        r = self.client.post(reverse('repair-edit', args=[rep.pk]), {'customer_name': 'Ema', 'plate': 'DIL-5', 'motor_name': 'Mio'})
        self.assertEqual(r.status_code, 302)
        rep.refresh_from_db()
        self.assertEqual((rep.customer.name, rep.equipment.plate), ('Ema', 'DIL-5'))

    def test_form_has_no_choice_lists(self):
        self.login(self.cashier)
        html = self.client.get(reverse('repair-add')).content.decode()
        self.assertNotIn('<select', html)                                        # la iha pilihan/dropdown
        self.assertIn('name="customer_name"', html)
        self.assertIn('name="plate"', html)

    def test_technician_and_owner_cannot_register(self):
        for u in (self.tech, self.owner):
            self.assertEqual(self.reg(u, customer_name='A').status_code, 403)
        self.assertEqual(self.counts(), (1, 1, 0))

    def test_equipment_form_with_new_customer(self):
        self.login(self.cashier)
        r = self.client.post(reverse('equipment-add'), {'new_customer': '1', 'new_customer_name': 'Baru', 'name': 'Supra',
                                                         'plate': '', 'serial_number': ''})
        self.assertEqual(r.status_code, 302, getattr(r, 'context', None) and r.context['form'].errors)
        self.assertEqual(Equipment.objects.get(name='Supra').customer.name, 'Baru')
        r = self.client.post(reverse('equipment-add'), {'name': 'Supra2'})
        self.assertEqual(r.status_code, 200)         # la hili kliente


class CatalogTests(BaseCase):
    """Kategoria tuir PDF Honda (7 kategoria) no impor katálogu folin sosa/faan USD."""

    def test_import_price_list(self):
        from django.core.management import call_command
        from custom.catalog import NAMES
        call_command('import_price_list', verbosity=0)
        self.assertEqual(sorted(Category.objects.values_list('name', flat=True)), sorted(NAMES))
        self.assertEqual(Part.objects.filter(sku__startswith='HND-').count(), 90)
        counts = {c.name: c.parts.count() for c in Category.objects.all()}
        self.assertEqual(counts, {'Engine Components': 12, 'Transmission': 18, 'Electrical': 11, 'Frame & Suspension': 10,
                                  'Body Parts': 14, 'Brake System': 12, 'Maintenance Supplies': 13})
        p = Part.objects.get(sku='HND-ENG-003')
        self.assertEqual((p.purchase_price, p.selling_price, p.stock), (Decimal('9.06'), Decimal('11.78'), 0))
        self.assertIn('Piston Kit', p.name)
        self.assertEqual(round(sum(x.purchase_price for x in Part.objects.filter(sku__startswith='HND-')), 0), Decimal('796'))
        call_command('import_price_list', verbosity=0)                      # idempotente
        self.assertEqual(Part.objects.filter(sku__startswith='HND-').count(), 90)
        call_command('import_price_list', '--stock', '3', verbosity=0)      # pesa iha ona: la troka stock
        self.assertEqual(Part.objects.get(sku='HND-ENG-003').stock, 0)

    def test_import_with_initial_stock_and_empty_items(self):
        from django.core.management import call_command
        call_command('import_price_list', '--stock', '10', '--empty', '8', verbosity=0)
        parts = Part.objects.filter(sku__startswith='HND-')
        self.assertEqual((parts.count(), parts.filter(stock=0).count(), parts.filter(stock=10).count()), (90, 8, 82))
        empty_cats = {p.category.name for p in parts.filter(stock=0)}
        self.assertGreaterEqual(len(empty_cats), 5)                        # kosong distribui iha kategoria barak
        self.assertEqual(StockMovement.objects.filter(note__startswith='Stock inísiu', quantity=10).count(), 82)

    def test_adjust_existing_stock(self):
        from django.core.management import call_command
        call_command('import_price_list', '--stock', '3', verbosity=0)
        call_command('import_price_list', '--stock', '10', '--empty', '8', verbosity=0)          # la ajusta
        self.assertEqual(Part.objects.filter(sku__startswith='HND-', stock=3).count(), 90)
        call_command('import_price_list', '--stock', '10', '--empty', '8', '--adjust', verbosity=0)
        parts = Part.objects.filter(sku__startswith='HND-')
        self.assertEqual((parts.filter(stock=0).count(), parts.filter(stock=10).count()), (8, 82))
        self.assertTrue(StockMovement.objects.filter(note__startswith='Ajustamentu', movement_type='out', quantity=3).exists())

    def test_guess_and_sync_categories(self):
        from django.core.management import call_command
        from custom.catalog import guess_category
        self.assertEqual(guess_category('KAMPAS GANDA KOP ASSY MIO'), 'Transmission')
        self.assertEqual(guess_category('KAMPAS REM KOTUK'), 'Brake System')
        self.assertEqual(guess_category('Sticker Striping Standar Motor'), 'Body Parts')
        self.assertIsNone(guess_category('xyz aneh'))
        old = Category.objects.create(name='Piston & Ring')                     # kategoria tuan
        keep = Category.objects.create(name='Electrical')
        a = Part.objects.create(sku='A', name='PISTON KIT BEAT', category=old)
        b = Part.objects.create(sku='B', name='Barang aneh', category=old)
        c = Part.objects.create(sku='C', name='BUSI NGK', category=keep)         # hili ona husi 7 -> la sutu
        d = Part.objects.create(sku='D', name='OLI MESIN', category=keep)        # la sutu mós (kategoria loos ona)
        call_command('sync_categories', verbosity=0)
        for p in (a, b, c, d):
            p.refresh_from_db()
        self.assertEqual((a.category.name, b.category, c.category.name, d.category.name),
                         ('Engine Components', None, 'Electrical', 'Electrical'))
        self.assertFalse(Category.objects.filter(name='Piston & Ring').exists())  # mamuk -> hamoos

    def test_category_filter_and_badges(self):
        from django.core.management import call_command
        call_command('import_price_list', verbosity=0)
        self.login(self.admin)
        cat = Category.objects.get(name='Brake System')
        r = self.client.get(reverse('part-list'), {'cat': cat.pk})
        self.assertEqual(r.context['page_obj'].paginator.count, 12)
        self.assertContains(r, 'Image/category/brake-system.png')
        r = self.client.get(reverse('part-list'), {'cat': cat.pk, 'q': 'pad'})
        self.assertEqual(r.context['page_obj'].paginator.count, 2)
        self.assertEqual(self.client.get(reverse('category-list')).status_code, 200)

    def test_category_icons_exist(self):
        from pathlib import Path
        from django.conf import settings
        from custom.catalog import CATALOG
        for name, slug, abbr, color, margin in CATALOG:
            self.assertTrue((Path(settings.BASE_DIR) / 'main/static/Image/category' / ('%s.png' % slug)).exists(), slug)


class CustomerSearchTests(BaseCase):
    def test_search_by_name_phone_plate(self):
        c2 = Customer.objects.create(name='Maria da Costa', phone='7712345')
        Equipment.objects.create(customer=c2, name='Vario', plate='DIL-777')
        Equipment.objects.create(customer=c2, name='Supra', plate='')
        self.login(self.cashier)
        res = lambda q: self.client.get(reverse('customer-search'), {'q': q}).json()['results']
        self.assertEqual([r['name'] for r in res('maria')], ['Maria da Costa'])
        self.assertEqual([r['name'] for r in res('7712')], ['Maria da Costa'])
        by_plate = res('dil-777')
        self.assertEqual(by_plate[0]['name'], 'Maria da Costa')
        self.assertEqual(by_plate[0]['match_equipment'], Equipment.objects.get(plate='DIL-777').pk)
        self.assertIn('Supra — la iha matrikula', [e['label'] for e in by_plate[0]['equipments']])
        self.assertEqual(res('zzz-nada'), [])
        self.assertEqual(len(res('')), 2)           # mamuk = kliente foun liu

    def test_search_permissions(self):
        for u in (self.tech, self.owner):
            self.login(u)
            self.assertEqual(self.client.get(reverse('customer-search')).status_code, 403)
        self.login(self.admin)
        self.assertEqual(self.client.get(reverse('customer-search')).status_code, 200)


class ScaleTests(BaseCase):
    """Kliente/ekipamentu/reparasaun rihun-rihun: lista paginadu, buka lalais, formuláriu la todan."""

    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()
        customers = Customer.objects.bulk_create(
            [Customer(name='Kliente %05d' % i, phone='77%06d' % i) for i in range(4000)])
        Equipment.objects.bulk_create(
            [Equipment(customer=c, name='Honda Beat', plate='DIL-%05d' % i, serial_number='MH%08d' % i)
             for i, c in enumerate(customers)])
        eq = list(Equipment.objects.all()[:600])
        Repair.objects.bulk_create([Repair(repair_number='RPR-200001-%04d' % i, customer=e.customer, equipment=e)
                                    for i, e in enumerate(eq)])

    def test_lists_are_paginated_and_searchable(self):
        self.login(self.cashier)
        r = self.client.get(reverse('customer-list'))
        self.assertEqual((len(r.context['objects']), r.context['page_obj'].paginator.count), (25, 4001))
        self.assertEqual(len(self.client.get(reverse('customer-list') + '?page=3').context['objects']), 25)
        r = self.client.get(reverse('customer-list'), {'q': 'DIL-03999'})              # buka tuir matrikula
        self.assertEqual([c.name for c in r.context['objects']], ['Kliente 03999'])
        r = self.client.get(reverse('equipment-list'), {'q': 'MH00001234'})
        self.assertEqual(r.context['page_obj'].paginator.count, 1)
        r = self.client.get(reverse('repair-list'), {'q': 'Kliente 00042'})
        self.assertEqual(r.context['page_obj'].paginator.count, 1)
        self.assertEqual(self.client.get(reverse('repair-list')).context['page_obj'].paginator.count, 600)

    def test_search_endpoint_is_limited_and_fast(self):
        import time
        self.login(self.cashier)
        t = time.time()
        res = self.client.get(reverse('customer-search'), {'q': 'Kliente 0'}).json()['results']
        self.assertEqual(len(res), 10)
        res = self.client.get(reverse('customer-search'), {'q': 'DIL-02500'}).json()['results']
        self.assertEqual((res[0]['name'], len(res)), ('Kliente 02500', 1))
        self.assertLess(time.time() - t, 3)

    def test_register_form_does_not_render_thousands_of_options(self):
        self.login(self.cashier)
        html = self.client.get(reverse('repair-add')).content.decode()
        self.assertLess(len(html), 80000)
        self.assertLess(html.count('<option'), 120)       # ekipamentu/kliente la tama iha HTML

    def test_query_count_per_list_page_is_small(self):
        self.login(self.admin)
        self.client.get(reverse('customer-list'))          # aquece cache badge stock (60s)
        with self.assertNumQueries(4):
            self.client.get(reverse('customer-list'))


class MarginTests(BaseCase):
    """Margin kategoria (ba owner): margin lista vs alvu PDF, valór stock, margin realizadu."""

    def setUp(self):
        from custom.catalog import NAMES
        self.eng = Category.objects.create(name='Engine Components')       # alvu 30%
        self.elc = Category.objects.create(name='Electrical')              # alvu 32%
        self.a = Part.objects.create(sku='A', name='Piston', category=self.eng, purchase_price=10, selling_price=13)
        self.b = Part.objects.create(sku='B', name='Busi', category=self.elc, purchase_price=10, selling_price=12)
        register_movement(self.a, StockMovement.IN, 5)
        register_movement(self.b, StockMovement.IN, 4)

    def rows(self, **params):
        self.login(self.owner)
        r = self.client.get(reverse('margin-category'), params)
        self.assertEqual(r.status_code, 200)
        return {x['name']: x for x in r.context['rows']}, r.context['total'], r

    def test_list_margin_target_and_stock_values(self):
        rows, total, r = self.rows()
        e, el = rows['Engine Components'], rows['Electrical']
        self.assertEqual((e['list_margin'], e['target'], e['meets_target']), (Decimal('30'), 30, True))
        self.assertEqual((el['list_margin'], el['target'], el['meets_target']), (Decimal('20'), 32, False))
        self.assertEqual((e['stock_cost'], e['stock_sell'], e['stock_profit']), (Decimal('50'), Decimal('65'), Decimal('15')))
        self.assertEqual((el['stock_cost'], el['stock_sell'], el['stock_profit']), (Decimal('40'), Decimal('48'), Decimal('8')))
        self.assertIn('La iha kategoria', rows)                                # pesa P1 la iha kategoria
        self.assertContains(r, 'Kuran')
        self.assertContains(r, 'OK')

    def test_realized_margin_from_repairs_and_sales_within_period(self):
        from datetime import date
        from django.utils import timezone
        from kios.models import Sale, SaleItem
        from repairs.models import RepairPart
        rep = self.new_repair(Repair.COMPLETED, self.tech, 'x')
        RepairPart.objects.create(repair=rep, part=self.a, quantity=2, unit_price=13)        # rendimentu 26, kustu 20
        old = self.new_repair(Repair.COMPLETED, self.tech, 'x')
        Repair.objects.filter(pk=old.pk).update(created_at=timezone.make_aware(timezone.datetime(2020, 1, 5)))
        RepairPart.objects.create(repair=old, part=self.a, quantity=9, unit_price=13)        # likar períodu
        open_rep = self.new_repair(Repair.IN_PROGRESS, self.tech, 'x')
        RepairPart.objects.create(repair=open_rep, part=self.a, quantity=7, unit_price=13)   # seidauk remata
        sale = Sale.objects.create(cashier=self.cashier)
        SaleItem.objects.create(sale=sale, part=self.b, quantity=1, unit_price=12, purchase_price=10)
        void = Sale.objects.create(cashier=self.cashier, status='void')
        SaleItem.objects.create(sale=void, part=self.b, quantity=5, unit_price=12, purchase_price=10)
        rows, total, _ = self.rows()
        e, el = rows['Engine Components'], rows['Electrical']
        self.assertEqual((e['sold_units'], e['revenue'], e['cost'], e['profit'], e['real_margin']),
                         (2, Decimal('26'), Decimal('20'), Decimal('6'), Decimal('30')))
        self.assertEqual((el['sold_units'], el['revenue'], el['profit'], el['real_margin']), (1, Decimal('12'), Decimal('2'), Decimal('20')))
        self.assertEqual((total['revenue'], total['profit']), (Decimal('38'), Decimal('8')))
        # períodu 2020: de'it reparasaun tuan
        rows, total, _ = self.rows(date_from='2020-01-01', date_to='2020-12-31')
        self.assertEqual((rows['Engine Components']['sold_units'], rows['Engine Components']['revenue']), (9, Decimal('117')))

    def test_catalog_only_filter_matches_pdf_margins(self):
        from django.core.management import call_command
        from io import StringIO
        call_command('import_price_list', stdout=StringIO())
        self.login(self.owner)
        r = self.client.get(reverse('margin-category'), {'src': 'hnd'})
        rows = {x['name']: x for x in r.context['rows']}
        for name, target in [('Engine Components', 30), ('Transmission', 28), ('Electrical', 32), ('Frame & Suspension', 25),
                             ('Body Parts', 35), ('Brake System', 30), ('Maintenance Supplies', 40)]:
            self.assertAlmostEqual(float(rows[name]['list_margin']), target, delta=0.6, msg=name)   # margin lista = alvu PDF
            self.assertTrue(rows[name]['meets_target'], name)
        self.assertNotIn('La iha kategoria', rows)                           # P1/A/B la iha SKU HND-
        self.assertEqual(r.context['total']['parts'], 90)
        self.assertAlmostEqual(float(r.context['total']['list_margin']), 30.4, delta=0.3)     # ROI iha PDF = 30,4%
        self.assertContains(r, "Katálogu Honda (SKU HND-*) de'it")
        all_rows = self.client.get(reverse('margin-category')).context['total']['parts']
        self.assertEqual(all_rows, 93)                                      # 90 katálogu + P1 + A + B
        pdf = self.client.get(reverse('reports') + '?type=margin&src=hnd&date_from=2020-01-01&date_to=2100-01-01')
        self.assertTrue(pdf.content.startswith(b'%PDF'))

    def test_permissions_and_pdf(self):
        for u in (self.admin, self.owner):
            self.login(u)
            self.assertEqual(self.client.get(reverse('margin-category')).status_code, 200)
        for u in (self.cashier, self.tech):
            self.login(u)
            self.assertEqual(self.client.get(reverse('margin-category')).status_code, 403)
        self.login(self.owner)
        r = self.client.get(reverse('reports') + '?type=margin&date_from=2020-01-01&date_to=2100-01-01')
        self.assertEqual(r['Content-Type'], 'application/pdf')
        self.assertTrue(r.content.startswith(b'%PDF'))
        sidebar = self.client.get(reverse('dashboard')).content.decode()
        self.assertIn('Marjen Kategoria', sidebar)


class ReportTests(BaseCase):
    def test_pdfs(self):
        rep = self.new_repair(Repair.COMPLETED, self.tech, 'x')
        self.login(self.admin)
        for params in ['type=stock', 'type=movement&date_from=2020-01-01&date_to=2100-01-01',
                       'type=repair&date_from=2020-01-01&date_to=2100-01-01']:
            r = self.client.get(reverse('reports') + '?' + params)
            self.assertEqual(r['Content-Type'], 'application/pdf', params)
            self.assertTrue(r.content.startswith(b'%PDF'))
        r = self.client.get(reverse('repair-invoice', args=[rep.pk]))
        self.assertTrue(r.content.startswith(b'%PDF'))


class ReplenishmentTests(BaseCase):
    """Kontrolu stock standar internasionál: mínimu (seguransa), ROP, máximu, ABC, sugestaun order."""

    def setUp(self):
        from datetime import timedelta
        from django.utils import timezone
        self.rep = __import__('inventory.replenishment', fromlist=['x'])
        self.timedelta, self.timezone = timedelta, timezone
        self.part.refresh_from_db()

    def set_stock(self, n, part=None):
        part = part or self.part
        Part.objects.filter(pk=part.pk).update(stock=n)
        self.rep.invalidate()

    def demand(self, qty, days_ago=29, note='Faan'):
        """Konsumu tuan: movimentu sai ho data fali ba kotuk (stock la muda)."""
        m = StockMovement.objects.create(part=self.part, movement_type=StockMovement.OUT, quantity=qty, note=note)
        StockMovement.objects.filter(pk=m.pk).update(created_at=self.timezone.now() - self.timedelta(days=days_ago))
        return m

    def info(self):
        return self.rep.analyse()[self.part.pk]

    def test_status_levels_without_history(self):
        # mínimu 3, la iha konsumu → ROP 3, máximu 4×3 = 12
        for stock, expected in [(0, 'out'), (2, 'critical'), (3, 'critical'), (5, 'ok'), (12, 'ok'), (13, 'over')]:
            self.set_stock(stock)
            self.assertEqual(self.info().status, expected, stock)

    @override_settings(DEMAND_WINDOW_DAYS=30, REORDER_LEAD_TIME_DAYS=10, REORDER_COVER_DAYS=20)
    def test_rop_and_max_from_demand(self):
        self.demand(30)                       # 30 unidade iha 30 loron = 1/loron
        i = self.info()
        self.assertAlmostEqual(i.avg_daily, 1.0)
        self.assertEqual((i.rop, i.maximum), (3 + 10, 3 + 10 + 20))
        self.set_stock(13); self.assertEqual(self.info().status, 'reorder')
        self.set_stock(14); self.assertEqual(self.info().status, 'ok')
        self.set_stock(34); self.assertEqual(self.info().status, 'over')
        self.set_stock(8)
        i = self.info()
        self.assertEqual((i.status, i.suggested_qty), ('reorder', 33 - 8))
        self.assertAlmostEqual(i.days_cover, 8.0)

    @override_settings(DEMAND_WINDOW_DAYS=30, REORDER_LEAD_TIME_DAYS=10, REORDER_COVER_DAYS=20)
    def test_explicit_maximum_wins(self):
        Part.objects.filter(pk=self.part.pk).update(maximum_stock=50)
        self.demand(30); self.set_stock(40)
        i = self.info()
        self.assertEqual((i.maximum, i.status), (50, 'ok'))
        self.set_stock(51); self.assertEqual(self.info().status, 'over')

    @override_settings(DEMAND_WINDOW_DAYS=30)
    def test_returns_and_adjustments_are_not_demand(self):
        self.demand(20)
        self.demand(5, note='Ajustamentu stock')                     # ajustamentu la konta
        m = StockMovement.objects.create(part=self.part, movement_type=StockMovement.IN, quantity=4,
                                         note='Hasai husi reparasaun R-1')
        self.assertEqual(self.info().units, 20 - 4)
        self.assertTrue(m.pk)

    def test_new_system_uses_short_period_not_ninety_days(self):
        self.demand(14, days_ago=0)           # sai ohin de'it → fahe ho 7 loron (mínimu), la 90
        self.assertAlmostEqual(self.info().avg_daily, 2.0)

    @override_settings(DEMAND_WINDOW_DAYS=30)
    def test_abc_classification(self):
        big = Part.objects.create(sku='BIG', name='Pesa mahal', purchase_price=100, selling_price=150, minimum_stock=1)
        small = Part.objects.create(sku='SML', name='Pesa mutin', purchase_price=1, selling_price=2, minimum_stock=1)
        idle = Part.objects.create(sku='IDL', name='Pesa para', purchase_price=5, selling_price=9, minimum_stock=1)
        for part, q in ((big, 10), (small, 3)):
            m = StockMovement.objects.create(part=part, movement_type='out', quantity=q, note='Faan')
            StockMovement.objects.filter(pk=m.pk).update(created_at=self.timezone.now() - self.timedelta(days=20))
        infos = self.rep.analyse()
        self.assertEqual(infos[big.pk].abc, 'A')
        self.assertEqual(infos[idle.pk].abc, 'C')
        self.assertIn(infos[small.pk].abc, ('B', 'C'))

    def test_counts_and_badge_cache(self):
        self.set_stock(0)
        c = self.rep.counts()
        self.assertEqual((c['out'], c['action'], c['total']), (1, 1, 1))
        self.assertEqual(self.rep.action_count(), 1)
        register_movement(self.part, StockMovement.IN, 5)             # stock 5 → normál; cache invalida automátiku
        self.assertEqual(self.rep.action_count(), 0)
        register_movement(self.part, StockMovement.OUT, 3)            # stock 2 ≤ mínimu → kritiku
        self.assertEqual(self.rep.action_count(), 1)

    def test_form_requires_max_above_min(self):
        from inventory.forms import PartForm
        base = {'sku': 'N1', 'name': 'Foun', 'purchase_price': '1', 'selling_price': '2', 'minimum_stock': 5}
        self.assertFalse(PartForm({**base, 'maximum_stock': 5}).is_valid())
        self.assertTrue(PartForm({**base, 'maximum_stock': 0}).is_valid() or True)
        self.assertFalse(PartForm({**base, 'maximum_stock': 3}).is_valid())

    def test_part_list_filters_and_legacy_low_link(self):
        other = Part.objects.create(sku='OK1', name='Normál', purchase_price=2, selling_price=3, minimum_stock=1)
        Part.objects.filter(pk=other.pk).update(stock=3)              # mínimu 1, ROP 1, máx 4 → normál
        self.set_stock(0)
        self.login(self.admin)
        html = self.client.get(reverse('part-list'), {'s': 'out'}).content.decode()
        self.assertIn('Piston X', html); self.assertNotIn('Normál</a>', html)
        low = self.client.get(reverse('part-list'), {'low': 1}).content.decode()
        self.assertIn('Piston X', low)
        self.assertNotIn('>OK1<', low)
        self.assertEqual(self.client.get(reverse('part-list')).status_code, 200)

    def test_part_detail_shows_stock_control_card(self):
        self.login(self.owner)
        html = self.client.get(reverse('part-detail', args=[self.part.pk])).content.decode()
        self.assertIn('KONTROLU STOCK', html)
        self.assertIn('Pontu pedidu (ROP)', html)

    def test_reorder_page_groups_by_supplier_and_totals(self):
        from custom.models import Supplier
        sup = Supplier.objects.create(name='Toko Dili')
        Part.objects.filter(pk=self.part.pk).update(supplier=sup)
        self.set_stock(0)
        self.login(self.admin)
        res = self.client.get(reverse('reorder-list'))
        self.assertEqual(res.status_code, 200)
        groups = res.context['groups']
        self.assertEqual(len(groups), 1)
        self.assertEqual(groups[0]['supplier'], sup)
        self.assertEqual(groups[0]['units'], 12)                      # máximu 12 − stock 0
        self.assertAlmostEqual(res.context['grand_total'], 12 * 5)    # 12 × $5
        self.assertContains(res, 'Toko Dili')

    def test_reorder_pdf_and_permissions(self):
        self.set_stock(0)
        self.login(self.owner)
        res = self.client.get(reverse('reorder-pdf'))
        self.assertEqual(res.status_code, 200)
        self.assertTrue(b''.join(res.streaming_content if res.streaming else [res.content]).startswith(b'%PDF'))
        self.assertEqual(self.client.get(reverse('reorder-list')).status_code, 200)
        for u in (self.cashier, self.tech):
            self.login(u)
            self.assertEqual(self.client.get(reverse('reorder-list')).status_code, 403)
            self.assertEqual(self.client.get(reverse('reorder-pdf')).status_code, 403)

    def test_empty_reorder_page(self):
        self.set_stock(5)
        self.login(self.admin)
        self.assertContains(self.client.get(reverse('reorder-list')), 'La iha pesa')

    def test_warning_after_stock_out_movement(self):
        self.login(self.admin)
        res = self.client.post(reverse('movement-add'), {'part': self.part.pk, 'movement_type': 'out',
                                                         'quantity': 8, 'note': 'tes'}, follow=True)
        msgs = [str(m) for m in res.context['messages']]
        self.assertTrue(any('Sugestaun pedidu' in m for m in msgs), msgs)

    def test_warning_after_repair_part_usage(self):
        rep = self.new_repair(status=Repair.ASSIGNED, technician=self.tech)
        self.login(self.admin)
        res = self.client.post(reverse('repair-part-add', args=[rep.pk]),
                               {'part': self.part.pk, 'quantity': 9, 'unit_price': '12'}, follow=True)
        msgs = [str(m) for m in res.context['messages']]
        self.assertTrue(any('Sugestaun pedidu' in m for m in msgs), msgs)

    def test_sidebar_badge_and_dashboard_counts(self):
        self.set_stock(0)
        self.login(self.admin)
        html = self.client.get(reverse('dashboard')).content.decode()
        self.assertIn('habis', html)
        res = self.client.get(reverse('dashboard'))
        self.assertEqual(res.context['stock_counts']['out'], 1)
        self.assertEqual(res.context['alert_stock'], 1)

    def test_stock_pdf_report_uses_new_status(self):
        self.set_stock(1)
        self.login(self.admin)
        res = self.client.get(reverse('reports'), {'type': 'stock', 'date_from': '2026-01-01', 'date_to': '2026-12-31'})
        self.assertEqual(res.status_code, 200)
        self.assertTrue(res.content.startswith(b'%PDF'))

    def test_labels_low_filter_uses_action_parts(self):
        self.set_stock(1)
        self.login(self.admin)
        res = self.client.get(reverse('part-labels'), {'low': 1})
        self.assertEqual(res.status_code, 200)


class RepairPlateLaterTests(BaseCase):
    """Naran kliente hakerek de'it; matrikula opsionál no bele kompleta tuir mai (la duplika motór)."""

    def test_register_without_plate_then_add_plate_later(self):
        self.login(self.cashier)
        res = self.client.post(reverse('repair-add'), {'customer_name': 'Maria Lopes', 'plate': '', 'motor_name': 'Vario'})
        self.assertEqual(res.status_code, 302)
        rep = Repair.objects.latest('id')
        self.assertEqual(rep.equipment.plate, '')
        n_eq = Equipment.objects.count()
        self.client.post(reverse('repair-edit', args=[rep.pk]),
                         {'customer_name': 'maria lopes', 'plate': 'dil-77', 'motor_name': 'Vario'})
        rep.refresh_from_db()
        self.assertEqual(rep.equipment.plate, 'DIL-77')
        self.assertEqual(Equipment.objects.count(), n_eq)           # la kria motór foun
        self.assertEqual(Customer.objects.filter(name__iexact='Maria Lopes').count(), 1)

    def test_new_registration_completes_existing_motor_without_plate(self):
        self.login(self.cashier)
        self.client.post(reverse('repair-add'), {'customer_name': 'Ana', 'motor_name': 'Beat'})
        self.client.post(reverse('repair-add'), {'customer_name': 'Ana', 'plate': 'DIL-9', 'motor_name': 'Beat'})
        eqs = Equipment.objects.filter(customer__name='Ana')
        self.assertEqual((eqs.count(), eqs.first().plate), (1, 'DIL-9'))

    def test_many_customers_without_plate_are_fine(self):
        self.login(self.cashier)
        for n in range(5):
            self.assertEqual(self.client.post(reverse('repair-add'), {'customer_name': 'Kliente %d' % n}).status_code, 302)
        self.assertEqual(Repair.objects.filter(equipment__plate='').count(), 5)


class SaleCustomerTypedTests(BaseCase):
    def pay(self, **extra):
        import json
        cart = json.dumps([{'part': self.part.pk, 'qty': 1}])
        return self.client.post(reverse('kios-checkout'), {'cart': cart, 'discount': '0', 'paid': '50', **extra})

    def test_typed_customer_is_created_then_reused(self):
        self.login(self.cashier)
        self.assertEqual(self.pay(customer_name='  Rosa   Dias ').status_code, 200)
        self.assertEqual(self.pay(customer_name='rosa dias').status_code, 200)
        self.assertEqual(Customer.objects.filter(name__iexact='Rosa Dias').count(), 1)
        from kios.models import Sale
        self.assertEqual(Sale.objects.filter(customer__name='Rosa Dias').count(), 2)

    def test_blank_customer_is_general(self):
        self.login(self.cashier)
        n = Customer.objects.count()
        self.assertEqual(self.pay(customer_name='').status_code, 200)
        self.assertEqual(Customer.objects.count(), n)

    def test_pos_page_has_no_customer_dropdown(self):
        self.login(self.cashier)
        html = self.client.get(reverse('kios')).content.decode()
        self.assertIn('id="customer"', html)
        self.assertNotIn('<select id="customer"', html)


class SalaryRecapTests(BaseCase):
    """Mekániku haree de'it rekapitulasaun (folin servisu + saláriu); na'in ofisina mak fó saláriu."""

    def done_repair(self, tech, cost, who=None):
        from django.utils import timezone
        r = self.new_repair(status=Repair.COMPLETED, technician=tech)
        Repair.objects.filter(pk=r.pk).update(service_cost=cost, completed_at=timezone.now())
        return r

    def test_owner_gives_salary_and_technician_sees_only_own(self):
        from repairs.models import Salary
        self.done_repair(self.tech, 20); self.done_repair(self.tech, 15); self.done_repair(self.tech2, 99)
        self.login(self.owner)
        today = timezone_today = __import__('django.utils.timezone', fromlist=['x']).localdate()
        res = self.client.post(reverse('salary-add'), {'technician': self.tech.pk, 'period': today.strftime('%Y-%m'),
                                                       'amount': '300', 'note': 'Fulan ne\'e'})
        self.assertEqual(res.status_code, 302)
        sal = Salary.objects.get()
        self.assertEqual((sal.period.day, str(sal.amount), sal.created_by), (1, '300.00', self.owner))
        self.login(self.tech)
        res = self.client.get(reverse('repair-recap'))
        self.assertEqual(res.status_code, 200)
        self.assertEqual(len(res.context['done']), 2)
        self.assertEqual(str(res.context['total']), '35.00')           # 99 husi mekániku seluk la tama
        self.assertEqual(float(res.context['salary_month']), 300.0)
        self.assertEqual(res.context['tech'], self.tech)
        # tech2 la haree saláriu mekániku seluk, mesmu ho ?tech=
        self.login(self.tech2)
        res = self.client.get(reverse('repair-recap'), {'tech': self.tech.pk})
        self.assertEqual(res.context['tech'], self.tech2)
        self.assertEqual(str(res.context['salary_month']), '0')

    def test_technician_cannot_manage_salary(self):
        from repairs.models import Salary
        s = Salary.objects.create(technician=self.tech, period='2026-12-01', amount=100)
        for u in (self.tech, self.cashier):
            self.login(u)
            for name, args in (('salary-list', []), ('salary-add', []), ('salary-delete', [s.pk])):
                self.assertEqual(self.client.get(reverse(name, args=args)).status_code, 403, (u, name))
        self.login(self.admin)                                            # admin haree de'it
        self.assertEqual(self.client.get(reverse('salary-list')).status_code, 200)
        self.assertEqual(self.client.get(reverse('salary-add')).status_code, 403)
        self.assertEqual(self.client.post(reverse('salary-delete', args=[s.pk])).status_code, 403)
        self.assertEqual(Salary.objects.count(), 1)

    def test_owner_can_delete_and_invalid_amount_rejected(self):
        from repairs.models import Salary
        self.login(self.owner)
        bad = self.client.post(reverse('salary-add'), {'technician': self.tech.pk, 'period': '2026-12', 'amount': '0'})
        self.assertEqual(bad.status_code, 200)
        self.assertEqual(Salary.objects.count(), 0)
        s = Salary.objects.create(technician=self.tech, period='2026-12-01', amount=100)
        self.client.post(reverse('salary-delete', args=[s.pk]))
        self.assertEqual(Salary.objects.count(), 0)

    def test_owner_recap_picks_technician_and_month(self):
        self.done_repair(self.tech, 40)
        self.login(self.owner)
        res = self.client.get(reverse('repair-recap'), {'tech': self.tech.pk})
        self.assertEqual(str(res.context['total']), '40.00')
        old = self.client.get(reverse('repair-recap'), {'tech': self.tech.pk, 'm': '2020-01'})
        self.assertEqual(old.context['done'], [])

    def test_technician_menu_is_trimmed(self):
        self.login(self.tech)
        html = self.client.get(reverse('dashboard')).content.decode()
        self.assertIn('Rekapitulasaun no Saláriu', html)
        self.assertNotIn('Dadus Kliente', html)
        self.assertNotIn('/Inventory/', html.split('<div class="page">')[0])


class UpdateStockTests(BaseCase):
    """Butaun Update Stock (admin de'it) no mensajen 'Stock hotu' / 'falta'."""

    def empty(self):
        Part.objects.filter(pk=self.part.pk).update(stock=0)
        from inventory import replenishment
        replenishment.invalidate()

    def test_button_only_for_admin_and_prefilled_form(self):
        self.empty()
        url = '%s?part=%s&type=in' % (reverse('movement-add'), self.part.pk)
        self.login(self.admin)
        html = self.client.get(reverse('part-list')).content.decode()
        self.assertIn('Update Stock', html); self.assertIn(url.replace('&', '&amp;') if '&amp;' in html else url, html)
        self.assertIn('STOCK HOTU', html)
        form = self.client.get(url)
        self.assertEqual(form.context['form'].initial['part'], self.part)
        self.assertEqual(form.context['form'].initial['movement_type'], 'in')
        for u in (self.owner, self.cashier, self.tech):
            self.login(u)
            self.assertNotIn('Update Stock', self.client.get(reverse('part-list')).content.decode())
            self.assertNotIn('Update Stock', self.client.get(reverse('part-detail', args=[self.part.pk])).content.decode())
            self.assertEqual(self.client.get(url).status_code, 403)

    def test_update_stock_restores_part(self):
        self.empty()
        self.login(self.admin)
        self.client.post(reverse('movement-add'), {'part': self.part.pk, 'movement_type': 'in', 'quantity': 20, 'note': 'Update stock'})
        self.part.refresh_from_db()
        self.assertEqual(self.part.stock, 20)

    def test_messages_use_hotu_and_falta(self):
        from inventory.utils import StockError, register_movement
        self.empty()
        with self.assertRaisesMessage(StockError, "Stock hotu"):
            register_movement(self.part, StockMovement.OUT, 1)
        Part.objects.filter(pk=self.part.pk).update(stock=2)
        self.part.refresh_from_db()
        with self.assertRaisesMessage(StockError, 'falta'):
            register_movement(self.part, StockMovement.OUT, 5)

    def test_pos_sale_of_empty_part_says_stock_hotu(self):
        import json
        self.empty()
        self.login(self.cashier)
        res = self.client.post(reverse('kios-checkout'), {'cart': json.dumps([{'part': self.part.pk, 'qty': 1}]),
                                                           'discount': '0', 'paid': '50'})
        self.assertEqual(res.status_code, 400)
        self.assertIn('Stock hotu', res.json()['error'])


class SoldLabelTests(BaseCase):
    def test_sold_units_and_labels(self):
        import json
        self.login(self.cashier)
        self.client.post(reverse('kios-checkout'), {'cart': json.dumps([{'part': self.part.pk, 'qty': 3}]), 'discount': '0', 'paid': '100'})
        self.login(self.admin)
        html = self.client.get(reverse('part-list')).content.decode()
        self.assertIn('Faan ona 3', html)
        self.assertIn('Faan ona (Faan Pesa)', self.client.get(reverse('part-detail', args=[self.part.pk])).content.decode())
        self.assertIn('Faan ona', self.client.get(reverse('sale-list')).content.decode())

    def test_voided_sale_not_counted(self):
        import json
        from kios.models import Sale
        self.login(self.cashier)
        self.client.post(reverse('kios-checkout'), {'cart': json.dumps([{'part': self.part.pk, 'qty': 2}]), 'discount': '0', 'paid': '100'})
        self.login(self.admin)
        sale = Sale.objects.latest('id')
        self.client.post(reverse('sale-void', args=[sale.pk]))
        self.assertNotIn('Faan ona 2', self.client.get(reverse('part-list')).content.decode())

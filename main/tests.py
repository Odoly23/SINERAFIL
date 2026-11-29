from decimal import Decimal

from django.test import TestCase
from django.urls import reverse

from customers.models import Customer, Equipment
from inventory.models import Part, StockMovement
from inventory.utils import StockError, register_movement
from repairs.models import Repair
from users.models import ActivityLog, User


class BaseCase(TestCase):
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
        extras = {User: {'full_name', 'is_active'}, Equipment: {'plate'}, Part: {'selling_price'},
                  Repair: {'diagnosis', 'created_at'}, StockMovement: {'note'}}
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
        r = self.client.post(reverse('repair-add'), {'customer': self.customer.pk, 'equipment': self.equipment.pk})
        self.assertEqual(r.status_code, 302)
        rep = Repair.objects.get()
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
        r = self.client.post(reverse('repair-add'), {'customer': self.customer.pk, 'equipment': self.equipment.pk})
        self.assertEqual(r.status_code, 302)
        rep = Repair.objects.get()
        self.assertEqual(self.client.get(reverse('repair-edit', args=[rep.pk])).status_code, 200)
        self.assertEqual(self.client.get(reverse('repair-diagnose', args=[rep.pk])).status_code, 200)   # kasir mós bele diagnóstiku
        self.login(self.tech)
        self.assertEqual(self.client.get(reverse('repair-add')).status_code, 403)

    def test_cashier_can_run_every_step_to_completion(self):
        """Kasir: rejistu (motór foun de'it) -> diagnóstiku -> hili mekániku -> pesa -> prosesu -> remata."""
        self.login(self.cashier)
        r = self.client.post(reverse('repair-add'), {'new_equipment_name': 'Honda Beat'})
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

    def test_equipment_must_belong_to_customer(self):
        other = Customer.objects.create(name='Lain')
        self.login(self.admin)
        r = self.client.post(reverse('repair-add'), {'customer': other.pk, 'equipment': self.equipment.pk})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(Repair.objects.count(), 0)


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
        self.assertTrue(s.invoice_number.startswith('KIO-'))
        self.assertEqual(s.profit, Decimal('14') + Decimal('1.5') - Decimal('1.5'))
        self.assertEqual(StockMovement.objects.filter(note__contains=s.invoice_number, movement_type='out').count(), 2)
        self.assertTrue(ActivityLog.objects.filter(user=self.cashier, action__startswith='Faan kios').exists())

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
    """Rejistu reparasaun lalais: kasir la presiza sai pájina, plaka opsionál, kliente rihun-rihun."""

    def reg(self, user=None, **data):
        self.login(user or self.cashier)
        return self.client.post(reverse('repair-add'), data)

    def test_existing_customer_new_equipment_without_plate(self):
        r = self.reg(customer=self.customer.pk, equipment='', new_equipment_name='Yamaha Mio')
        self.assertEqual(r.status_code, 302, getattr(r, 'context', None) and r.context['form'].errors)
        rep = Repair.objects.get()
        self.assertEqual((rep.customer, rep.equipment.name, rep.equipment.plate), (self.customer, 'Yamaha Mio', ''))
        self.assertEqual(rep.equipment.customer, self.customer)
        self.assertEqual(Customer.objects.count(), 1)

    def test_new_customer_without_name_phone_or_plate(self):
        r = self.reg(new_customer='1', new_customer_name='', new_customer_phone='', new_equipment_name='Honda Revo')
        self.assertEqual(r.status_code, 302, getattr(r, 'context', None) and r.context['form'].errors)
        rep = Repair.objects.get()
        self.assertTrue(rep.customer.name.startswith('Kliente Jerál 000'))
        self.assertEqual((rep.equipment.name, rep.equipment.plate, rep.equipment.customer), ('Honda Revo', '', rep.customer))
        # kliente anónimu kaduak -> naran seluk (la hanesan)
        self.reg(new_customer='1', new_equipment_name='Honda Beat')
        names = list(Customer.objects.filter(name__startswith='Kliente Jerál').values_list('name', flat=True))
        self.assertEqual(len(set(names)), 2)

    def test_new_customer_with_name_phone_and_plate(self):
        r = self.reg(new_customer='1', new_customer_name='Maria', new_customer_phone='7799', new_equipment_name='Vario',
                     new_equipment_plate='dil 55', new_equipment_serial='MH999')
        self.assertEqual(r.status_code, 302)
        rep = Repair.objects.get()
        self.assertEqual((rep.customer.name, rep.customer.phone, rep.equipment.plate, rep.equipment.serial_number),
                         ('Maria', '7799', 'DIL 55', 'MH999'))

    def test_existing_customer_and_equipment_still_works(self):
        r = self.reg(customer=self.customer.pk, equipment=self.equipment.pk)
        self.assertEqual(r.status_code, 302)
        self.assertEqual((Customer.objects.count(), Equipment.objects.count()), (1, 1))

    def test_validation_errors_create_nothing(self):
        cases = [
            dict(),                                                                    # la hili kliente
            dict(customer=self.customer.pk),                                           # la iha ekipamentu
            dict(new_customer='1', new_customer_name='X'),                             # kliente foun, la iha ekipamentu
            dict(new_customer='1', new_customer_phone='7700', new_equipment_name='A'),    # telefone uza ona (Joao)
            dict(customer=self.customer.pk, new_equipment_name='B', new_equipment_plate='dil-1'),   # plaka iha ona
        ]
        for data in cases:
            r = self.reg(**data)
            self.assertEqual(r.status_code, 200, data)
        self.assertEqual((Repair.objects.count(), Customer.objects.count(), Equipment.objects.count()), (0, 1, 1))
        other = Customer.objects.create(name='Lain')
        r = self.reg(customer=other.pk, equipment=self.equipment.pk)                   # ekipamentu la pertense
        self.assertEqual(r.status_code, 200)
        self.assertEqual(Repair.objects.count(), 0)

    def test_motor_only_creates_automatic_customer(self):
        """'Isi motór de'it': kliente la presiza, plaka la presiza."""
        r = self.reg(new_equipment_name='Honda Revo')
        self.assertEqual(r.status_code, 302, getattr(r, 'context', None) and r.context['form'].errors)
        rep = Repair.objects.get()
        self.assertTrue(rep.customer.name.startswith('Kliente Jerál'))
        self.assertEqual((rep.equipment.name, rep.equipment.plate, rep.equipment.customer), ('Honda Revo', '', rep.customer))

    def test_new_motor_for_chosen_customer_and_selected_motor_derives_customer(self):
        r = self.reg(customer=self.customer.pk, new_equipment_name='Yamaha Mio', new_equipment_plate='dil-9')
        self.assertEqual(r.status_code, 302)
        rep = Repair.objects.get()
        self.assertEqual((rep.customer, rep.equipment.plate), (self.customer, 'DIL-9'))
        # hili motór de'it (la hatudu kliente): kliente = na'in motór
        r = self.reg(equipment=self.equipment.pk)
        self.assertEqual(r.status_code, 302)
        self.assertEqual(Repair.objects.latest('id').customer, self.customer)

    def test_technician_and_owner_cannot_register(self):
        for u in (self.tech, self.owner):
            self.assertEqual(self.reg(u, new_customer='1', new_equipment_name='A').status_code, 403)
        self.assertEqual(Customer.objects.count(), 1)

    def test_edit_preselects_and_changes(self):
        rep = self.new_repair()
        self.login(self.cashier)
        page = self.client.get(reverse('repair-edit', args=[rep.pk]))
        self.assertContains(page, 'value="%s"' % self.equipment.pk)
        self.assertContains(page, 'Honda Beat')
        self.assertContains(page, 'DIL-1')
        self.assertEqual(page.context['form'].fields['equipment'].widget.mode, 'motor')

    def test_equipment_form_with_new_customer(self):
        self.login(self.cashier)
        r = self.client.post(reverse('equipment-add'), {'new_customer': '1', 'new_customer_name': 'Baru', 'name': 'Supra',
                                                         'plate': '', 'serial_number': ''})
        self.assertEqual(r.status_code, 302, getattr(r, 'context', None) and r.context['form'].errors)
        self.assertEqual(Equipment.objects.get(name='Supra').customer.name, 'Baru')
        r = self.client.post(reverse('equipment-add'), {'name': 'Supra2'})
        self.assertEqual(r.status_code, 200)         # la hili kliente


class FinderTests(BaseCase):
    def test_finder_by_plate_name_customer(self):
        c2 = Customer.objects.create(name='Maria da Costa', phone='7712345')
        Equipment.objects.create(customer=c2, name='Honda Vario', plate='DIL-777')
        Equipment.objects.create(customer=c2, name='Yamaha Mio', plate='')
        self.login(self.cashier)
        get = lambda q: self.client.get(reverse('finder-search'), {'q': q}).json()
        d = get('dil-777')
        self.assertEqual([m['plate'] for m in d['motors']], ['DIL-777'])
        self.assertEqual(d['motors'][0]['customer']['name'], 'Maria da Costa')
        self.assertEqual([m['name'] for m in get('mio')['motors']], ['Yamaha Mio'])
        d = get('maria')
        self.assertEqual([c['name'] for c in d['customers']], ['Maria da Costa'])
        self.assertEqual(len(d['customers'][0]['equipments']), 2)
        d = get('7712')
        self.assertEqual([c['name'] for c in d['customers']], ['Maria da Costa'])
        self.assertEqual(get('zzz')['motors'], [])
        self.assertEqual(len(get('')['motors']), 3)               # mamuk = motór foun liu
        # plaka hanesan mai uluk
        Equipment.objects.create(customer=c2, name='Beat', plate='DIL-7770')
        self.assertEqual([m['plate'] for m in get('DIL-777')['motors']][:2], ['DIL-777', 'DIL-7770'])

    def test_finder_permissions(self):
        for u in (self.tech, self.owner):
            self.login(u)
            self.assertEqual(self.client.get(reverse('finder-search')).status_code, 403)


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
        self.assertIn('Supra — la iha plaka', [e['label'] for e in by_plate[0]['equipments']])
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
        r = self.client.get(reverse('customer-list'), {'q': 'DIL-03999'})              # buka tuir plaka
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
        with self.assertNumQueries(5):
            self.client.get(reverse('customer-list'))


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

"""Impor katálogu pesa-rezerva Honda husi PDF (data/honda_parts_price_list.csv): 7 kategoria, folin sosa/faan USD."""
import csv
from decimal import Decimal
from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from custom.catalog import BY_NAME
from custom.models import Category
from inventory.models import Part, StockMovement
from inventory.utils import register_movement


class Command(BaseCommand):
    help = 'Impor pesa husi PDF Honda Parts Price List (CSV). Idempotente: SKU ne\'ebé iha ona la troka.'

    def add_arguments(self, parser):
        parser.add_argument('path', nargs='?', default=str(settings.BASE_DIR / 'data' / 'honda_parts_price_list.csv'))
        parser.add_argument('--stock', type=int, default=0,
                            help='Stock inísiu ba kada pesa (default 0 = folin de\'it; uza "Stock Tama" depois)')
        parser.add_argument('--empty', type=int, default=0,
                            help='Númeru pesa ne\'ebé husik MAMUK (stock 0, badge STOCK HOTU) — hili distribui iha lista tomak')
        parser.add_argument('--minimum', type=int, default=2, help='Stock mínimu (default 2)')
        parser.add_argument('--adjust', action='store_true',
                            help='Pesa HND-* ne\'ebé iha ona: ajusta stock ba alvu (--stock/mamuk) liu husi movimentu stock')

    @staticmethod
    def empty_positions(total, n):
        """Pozisaun (0-based) ba pesa mamuk, distribui hanesan iha lista tomak (determinístiku)."""
        n = min(max(n, 0), total)
        return {int((k + 0.5) * total / n) for k in range(n)} if n else set()

    @transaction.atomic
    def handle(self, path, stock, empty, minimum, adjust, **opts):
        if not Path(path).exists():
            raise CommandError('File la hetan: %s' % path)
        with open(path, newline='', encoding='utf-8') as f:
            rows = list(csv.DictReader(f))
        for row in rows:
            if row['category'] not in BY_NAME:
                raise CommandError('Kategoria la hatene: %s' % row['category'])
        cats = {name: Category.objects.get_or_create(name=name)[0] for name in BY_NAME}
        empties = self.empty_positions(len(rows), empty)
        created = skipped = adjusted = n_empty = 0
        for pos, row in enumerate(rows):
            name = row['category']
            sku = 'HND-%s-%03d' % (BY_NAME[name][2], int(row['no']))
            target = 0 if pos in empties else stock
            n_empty += pos in empties
            part = Part.objects.filter(sku=sku).first()
            if part is None:
                part = Part.objects.create(
                    sku=sku, category=cats[name],
                    name=('%s — %s' % (row['part_name'], row['compatible_models']))[:200],
                    purchase_price=Decimal(row['buy_usd']), selling_price=Decimal(row['sell_usd']),
                    minimum_stock=minimum)
                if target > 0:
                    register_movement(part, StockMovement.IN, target, note='Stock inísiu husi katálogu PDF Honda')
                created += 1
                continue
            skipped += 1
            if adjust and part.stock != target:
                diff = target - part.stock
                register_movement(part, StockMovement.IN if diff > 0 else StockMovement.OUT, abs(diff),
                                  note='Ajustamentu stock katálogu PDF Honda')
                adjusted += 1
        self.stdout.write(self.style.SUCCESS(
            'Pesa foun: %d · iha ona: %d (stock ajusta: %d) · mamuk (stock 0): %d · stock alvu: %d' % (
                created, skipped, adjusted, n_empty, stock)))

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
                            help='Stock inísiu ba kada pesa foun (default 0 = folin de\'it; uza "Stock Tama" depois)')
        parser.add_argument('--minimum', type=int, default=2, help='Stock mínimu (default 2)')

    @transaction.atomic
    def handle(self, path, stock, minimum, **opts):
        if not Path(path).exists():
            raise CommandError('File la hetan: %s' % path)
        cats = {name: Category.objects.get_or_create(name=name)[0] for name in BY_NAME}
        counters = {name: 0 for name in BY_NAME}
        created = skipped = 0
        with open(path, newline='', encoding='utf-8') as f:
            for row in csv.DictReader(f):
                name = row['category']
                if name not in BY_NAME:
                    raise CommandError('Kategoria la hatene: %s' % name)
                abbr = BY_NAME[name][2]
                counters[name] += 1
                sku = 'HND-%s-%03d' % (abbr, int(row['no']))
                if Part.objects.filter(sku=sku).exists():
                    skipped += 1
                    continue
                part = Part.objects.create(
                    sku=sku, category=cats[name],
                    name=('%s — %s' % (row['part_name'], row['compatible_models']))[:200],
                    purchase_price=Decimal(row['buy_usd']), selling_price=Decimal(row['sell_usd']),
                    minimum_stock=minimum)
                if stock > 0:
                    register_movement(part, StockMovement.IN, stock, note='Stock inísiu husi katálogu PDF Honda')
                created += 1
        self.stdout.write(self.style.SUCCESS(
            'Pesa foun: %d · la tama (iha ona): %d · kategoria: %s' % (created, skipped, ', '.join(BY_NAME))))

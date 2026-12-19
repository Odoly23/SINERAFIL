"""Kategoria pesa tuir PDF Honda (7 kategoria): kria, pasa pesa tuan ba kategoria loos, hamoos kategoria tuan ne'ebé mamuk."""
from django.core.management.base import BaseCommand
from django.db import transaction

from custom.catalog import BY_NAME, guess_category
from custom.models import Category
from inventory.models import Part


class Command(BaseCommand):
    help = 'Sinkroniza kategoria pesa ho 7 kategoria husi PDF (la troka kategoria ne\'ebé hili ona husi 7 ne\'e).'

    @transaction.atomic
    def handle(self, *args, **opts):
        cats = {name: Category.objects.get_or_create(name=name)[0] for name in BY_NAME}
        moved = unmatched = 0
        for part in Part.objects.select_related('category'):
            if part.category and part.category.name in BY_NAME:
                continue                       # kategoria loos ona — la sutu
            target = guess_category(part.name)
            new = cats.get(target)
            if new != part.category:
                part.category = new
                part.save(update_fields=['category'])
                moved += 1
            if new is None:
                unmatched += 1
        removed = 0
        for cat in Category.objects.exclude(name__in=BY_NAME):
            if not cat.parts.exists():
                cat.delete()
                removed += 1
        self.stdout.write(self.style.SUCCESS(
            'Pesa muda kategoria: %d · seidauk iha kategoria: %d · kategoria tuan hamoos: %d' % (moved, unmatched, removed)))

import math

from django.core.management.base import BaseCommand

from inventory import replenishment


class Command(BaseCommand):
    help = ("Rekomenda stock mínimu (seguransa) = konsumu mediu/loron × safety-days (default 7 loron), "
            "husi istória movimentu. Uza --apply atu rai.")

    def add_arguments(self, parser):
        parser.add_argument('--safety-days', type=int, default=7)
        parser.add_argument('--apply', action='store_true', help='Rai mudansa (se la iha, de\'it hatudu)')

    def handle(self, *a, **o):
        changed = 0
        for info in replenishment.analyse().values():
            if info.units <= 0:
                continue
            rec = max(1, math.ceil(info.avg_daily * o['safety_days']))
            if rec != info.minimum:
                changed += 1
                self.stdout.write('%-14s %-34s mínimu %3s → %3s  (konsumu %.2f/loron)' % (
                    info.part.sku, info.part.name[:34], info.minimum, rec, info.avg_daily))
                if o['apply']:
                    info.part.minimum_stock = rec
                    info.part.save(update_fields=['minimum_stock'])
        if o['apply']:
            replenishment.invalidate()
        self.stdout.write(self.style.SUCCESS('%s pesa %s.' % (changed, 'atualiza' if o['apply'] else 'sugere muda (uza --apply)')))

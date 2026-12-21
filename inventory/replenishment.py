"""Kontrolu stock tuir padraun inventáriu (min/max + pontu pedidu).

 - Stock mínimu (minimum_stock)  = stock seguransa (safety stock).
 - Konsumu méd.ia loron-loron     = pesa sai (reparasaun + faan) iha DEMAND_WINDOW_DAYS, hamenus pesa fila fali.
 - Pontu pedidu (ROP)            = stock seguransa + konsumu loron-loron × tempu hein (REORDER_LEAD_TIME_DAYS).
 - Stock máximu (alvu)            = maximum_stock; se 0 -> ROP + konsumu loron-loron × REORDER_COVER_DAYS.
 - Kuantidade order sugere        = stock máximu − stock atuál (bainhira stock <= ROP).
 - Status: STOCK HOTU (0) · KRITIKU (<= mínimu) · PRESIZA PEDIDU (<= ROP) · NORMÁL · SOBRA (> máximu).
 - Klasifikasaun ABC              = valór konsumu (unidade × folin sosa): A = 80% leten, B = 15% tuir mai, C = resin.
"""
import math
from dataclasses import dataclass
from datetime import timedelta

from django.conf import settings
from django.core.cache import cache
from django.db.models import Min, Q, Sum
from django.utils import timezone

from inventory.models import Part, StockMovement

OUT, CRITICAL, REORDER, OK, OVER = 'out', 'critical', 'reorder', 'ok', 'over'
ACTION = (OUT, CRITICAL, REORDER)
SEVERITY = {OUT: 0, CRITICAL: 1, REORDER: 2, OK: 3, OVER: 4}
LABEL = {OUT: 'STOCK HOTU', CRITICAL: 'KRITIKU', REORDER: 'PRESIZA PEDIDU', OK: 'NORMÁL', OVER: 'SOBRA'}
CSS = {OUT: 'badge-danger', CRITICAL: 'badge-orange', REORDER: 'badge-warning', OK: 'badge-success', OVER: 'badge-info'}
HELP = {
    OUT: 'Stock 0 — la bele uza/faan. Order lalais.',
    CRITICAL: 'Stock to\'o ka kleur liu mínimu (seguransa). Order lalais.',
    REORDER: 'Stock to\'o pontu pedidu — tempu atu halo pedidu (tempu hein).',
    OK: 'Stock iha nível seguru.',
    OVER: 'Stock liu alvu máximu — labele halo pedidu tan.',
}
# movimentu IN ne'ebé duni fila fali sasán (la konta nu'udar stock tama foun) no ajustamentu (la konta konsumu)
RETURN_NOTES = ('Hasai husi', 'Retorna husi', 'Anula faan')
ADJUST_NOTE = 'Ajustamentu'
CACHE_KEY = 'stock_action_counts'


@dataclass
class StockInfo:
    part: Part
    stock: int
    minimum: int
    rop: int
    maximum: int
    avg_daily: float
    units: int            # konsumu neto iha períodu
    usage_value: float
    days_cover: float     # None = la iha konsumu
    status: str
    suggested_qty: int
    abc: str
    unit_cost: float

    @property
    def label(self):
        return LABEL[self.status]

    @property
    def css(self):
        return CSS[self.status]

    @property
    def help(self):
        return HELP[self.status]

    @property
    def needs_action(self):
        return self.status in ACTION

    @property
    def order_cost(self):
        return self.suggested_qty * self.unit_cost


def _net_demand(since):
    sold = {r['part_id']: r['q'] for r in StockMovement.objects
            .filter(movement_type=StockMovement.OUT, created_at__date__gte=since)
            .exclude(note__startswith=ADJUST_NOTE).values('part_id').annotate(q=Sum('quantity'))}
    back_q = Q()
    for n in RETURN_NOTES:
        back_q |= Q(note__startswith=n)
    back = {r['part_id']: r['q'] for r in StockMovement.objects
            .filter(movement_type=StockMovement.IN, created_at__date__gte=since).filter(back_q)
            .values('part_id').annotate(q=Sum('quantity'))}
    return {pid: max(0, q - back.get(pid, 0)) for pid, q in sold.items()}


def effective_days(today, window):
    """Sistema foun iha dadus uitoan: la fahe ho 90 loron, uza loron husi movimentu sai primeiru (mínimu 7)."""
    first = (StockMovement.objects.filter(movement_type=StockMovement.OUT).exclude(note__startswith=ADJUST_NOTE)
             .aggregate(m=Min('created_at'))['m'])
    if not first:
        return window
    days = (today - timezone.localtime(first).date()).days + 1
    return min(window, max(7, days))


def analyse(today=None):
    """Return dict part_id -> StockInfo ba pesa hotu."""
    today = today or timezone.localdate()
    lead, cover, window = settings.REORDER_LEAD_TIME_DAYS, settings.REORDER_COVER_DAYS, settings.DEMAND_WINDOW_DAYS
    days = effective_days(today, window)
    demand = _net_demand(today - timedelta(days=window))
    infos = {}
    for p in Part.objects.all():
        units = demand.get(p.pk, 0)
        avg = units / days if days else 0.0
        stock = max(p.stock, 0)
        rop = p.minimum_stock + math.ceil(avg * lead)
        maximum = p.maximum_stock
        if not maximum:
            maximum = rop + math.ceil(avg * cover)
            if maximum <= rop:                      # la iha konsumu: máximu = 4 × mínimu (rasio 1:4)
                maximum = max(p.minimum_stock * 4, rop + 1)
        maximum = max(maximum, rop + 1)
        if stock <= 0:
            status = OUT
        elif stock <= p.minimum_stock:
            status = CRITICAL
        elif stock <= rop:
            status = REORDER
        elif stock > maximum:
            status = OVER
        else:
            status = OK
        suggested = max(maximum - stock, 1) if status in ACTION else 0
        cost = float(p.purchase_price)
        infos[p.pk] = StockInfo(part=p, stock=stock, minimum=p.minimum_stock, rop=rop, maximum=maximum, avg_daily=avg,
                                units=units, usage_value=units * cost, days_cover=(stock / avg if avg else None),
                                status=status, suggested_qty=suggested, abc='C', unit_cost=cost)
    # ABC: 80% / 15% / 5% husi valór konsumu total
    total = sum(i.usage_value for i in infos.values())
    cum = 0.0
    for i in sorted(infos.values(), key=lambda x: x.usage_value, reverse=True):
        if i.usage_value <= 0 or total <= 0:
            i.abc = 'C'
            continue
        i.abc = 'A' if cum < 0.8 * total else ('B' if cum < 0.95 * total else 'C')
        cum += i.usage_value
    return infos


def counts(infos=None):
    infos = infos or analyse()
    c = {s: 0 for s in (OUT, CRITICAL, REORDER, OK, OVER)}
    for i in infos.values():
        c[i.status] += 1
    c['total'] = len(infos)
    c['action'] = c[OUT] + c[CRITICAL] + c[REORDER]
    c['order_cost'] = sum(i.order_cost for i in infos.values() if i.needs_action)
    return c


def action_count():
    """Total pesa ne'ebé presiza aksaun (cache 60 segundu; reset bainhira stock muda)."""
    n = cache.get(CACHE_KEY)
    if n is None:
        n = counts()['action']
        cache.set(CACHE_KEY, n, 60)
    return n


def invalidate():
    cache.delete(CACHE_KEY)


def alert_for(part):
    """Mensajen avizu depois stock sai: se pesa to'o ROP/mínimu/stock hotu, ka None."""
    info = analyse().get(part.pk)
    if info is None or not info.needs_action:
        return None
    return 'Stock "%s": %s — iha %s (mínimu %s, pontu pedidu %s). Sugestaun pedidu: %s.' % (
        info.part.name, info.label, info.stock, info.minimum, info.rop, info.suggested_qty)

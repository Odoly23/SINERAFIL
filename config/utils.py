import datetime
from decimal import Decimal

from django.utils import timezone


def f_monthname(month):
	m = ['Janeiru', 'Fevereiru', 'Marsu', 'Abril', 'Maiu', 'Junhu', 'Julhu', 'Agostu', 'Setembru',
		'Outubru', 'Novembru', 'Dezembru']
	return m[month - 1]


def first_day_of_month(day=None):
	day = day or timezone.localdate()
	return day.replace(day=1)


def month_start(day, back=0):
	"""Loron dahuluk fulan ne'ebé `back` fulan molok `day` (back negativu = fulan tuir mai)."""
	index = day.year * 12 + (day.month - 1) - back
	return datetime.date(index // 12, index % 12 + 1, 1)


def to_decimal(value):
	return Decimal(str(value or 0))


def next_number(model, field, prefix):
	"""Nú. otomátiku 'PREFIX-AAAAMM-0001' tuir fulan ne'e."""
	last = (model.objects.filter(**{field + '__startswith': prefix})
			.order_by('-' + field).values_list(field, flat=True).first())
	n = int(last.split('-')[-1]) + 1 if last else 1
	return '%s%04d' % (prefix, n)


def paginate(request, queryset, per_page=25):
	"""Paginasaun iha server (ba lista ho dadus rihun-rihun). Hatudu `page_obj.elided` ba númeru pájina."""
	from django.core.paginator import Paginator
	paginator = Paginator(queryset, per_page)
	page_obj = paginator.get_page(request.GET.get('page'))
	page_obj.elided = list(paginator.get_elided_page_range(page_obj.number, on_each_side=1, on_ends=1))
	return page_obj

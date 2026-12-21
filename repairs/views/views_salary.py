import datetime
from decimal import Decimal

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db.models import Sum
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone

from config.activity import log_activity
from config.auth_utils import get_role
from config.decorators import allowed_users
from repairs.forms import SalaryForm
from repairs.models import Repair, Salary
from users.models import User

LINK_RECAP = [{'link_name': "repair-recap", 'link_text': "Rekapitulasaun"}]
LINK_SALARY = [{'link_name': "salary-list", 'link_text': "Saláriu Mekániku"}]


def _month(request):
    try:
        y, m = request.GET.get('m', '').split('-')
        return datetime.date(int(y), int(m), 1)
    except (ValueError, TypeError):
        return timezone.localdate().replace(day=1)


def _next(d):
    return (d.replace(day=28) + datetime.timedelta(days=4)).replace(day=1)


@login_required
@allowed_users(allowed_roles=['technician', 'owner', 'admin'])
def repair_recap(request):
    """Rekapitulasaun mekániku: reparasaun remata, folin servisu no saláriu husi na'in ofisina (haree de'it)."""
    role = get_role(request.user)
    techs = User.objects.filter(role=User.TECHNICIAN, is_active=True).order_by('full_name', 'username')
    if role == 'technician':
        tech = request.user
    else:
        tech = techs.filter(pk=request.GET.get('tech')).first() or techs.first()
    month = _month(request)
    done = []
    total = Decimal('0')
    salary_month = Decimal('0')
    salaries = []
    if tech:
        done = [r for r in Repair.objects.filter(technician=tech, status=Repair.COMPLETED)
                .select_related('customer', 'equipment').order_by('-completed_at', '-created_at')
                if month <= timezone.localtime(r.done_at).date() < _next(month)]
        total = sum((r.service_cost for r in done), Decimal('0'))
        salaries = list(Salary.objects.filter(technician=tech)[:12])
        salary_month = Salary.objects.filter(technician=tech, period=month).aggregate(s=Sum('amount'))['s'] or Decimal('0')
    year_total = (Salary.objects.filter(technician=tech, period__year=month.year).aggregate(s=Sum('amount'))['s']
                  if tech else None) or Decimal('0')
    context = {
        'tech': tech, 'techs': techs, 'month': month, 'prev': (month - datetime.timedelta(days=1)).replace(day=1),
        'next': _next(month), 'done': done, 'total': total, 'salary_month': salary_month, 'salaries': salaries,
        'year_total': year_total, 'title': 'Rekapitulasaun Mekániku', 'legend': 'Rekapitulasaun Mekániku',
        'link_antes': LINK_RECAP,
    }
    return render(request, 'repairs/recap.html', context)


@login_required
@allowed_users(allowed_roles=['owner', 'admin'])
def salary_list(request):
    objects = Salary.objects.select_related('technician')
    tech = request.GET.get('tech', '')
    if tech.isdigit():
        objects = objects.filter(technician_id=int(tech))
    context = {
        'objects': objects[:200], 'techs': User.objects.filter(role=User.TECHNICIAN), 'tech': tech,
        'total': objects.aggregate(s=Sum('amount'))['s'] or Decimal('0'),
        'title': 'Saláriu Mekániku', 'legend': 'Saláriu Mekániku', 'link_antes': LINK_SALARY,
    }
    return render(request, 'repairs/salary_list.html', context)


@login_required
@allowed_users(allowed_roles=['owner'])
def salary_add(request):
    form = SalaryForm(request.POST or None, initial={'period': timezone.localdate().strftime('%Y-%m')})
    if form.is_valid():
        obj = form.save(commit=False)
        obj.created_by = request.user
        obj.save()
        log_activity(request.user, 'Fó saláriu %s %s' % (obj.technician.username, obj.period.strftime('%m/%Y')))
        messages.success(request, 'Saláriu rai ona ho susesu!')
        return redirect('salary-list')
    context = {'form': form, 'title': 'Fó Saláriu', 'legend': 'Fó Saláriu Mekániku', 'link_antes': LINK_SALARY}
    return render(request, 'inventory/form.html', context)


@login_required
@allowed_users(allowed_roles=['owner'])
def salary_delete(request, pk):
    obj = get_object_or_404(Salary, pk=pk)
    if request.method == 'POST':
        log_activity(request.user, 'Hamoos saláriu %s' % obj)
        obj.delete()
        messages.success(request, 'Saláriu hamoos ona.')
        return redirect('salary-list')
    context = {'obj': obj, 'title': 'Hamoos Saláriu', 'legend': 'Hamoos Saláriu', 'cancel_url': 'salary-list'}
    return render(request, 'repairs/confirm_delete.html', context)

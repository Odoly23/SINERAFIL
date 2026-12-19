from django.conf import settings

from config.auth_utils import get_role


def sinerafil(request):
    """Variabel global ba template: identidade ofisina, papél (role) no alerta stock."""
    ctx = {
        'SHOP_NAME': settings.SHOP_NAME,
        'SHOP_TAGLINE': settings.SHOP_TAGLINE,
        'SHOP_ADDRESS': settings.SHOP_ADDRESS,
        'SHOP_PHONE': settings.SHOP_PHONE,
        'SALES_NAME': settings.SALES_NAME,
    }
    user = request.user
    if user.is_authenticated:
        from inventory import replenishment
        ctx['role'] = get_role(user)
        ctx['role_label'] = user.get_role_display()
        ctx['alert_stock'] = replenishment.action_count()      # habis + kritiku + presiza pedidu
    return ctx

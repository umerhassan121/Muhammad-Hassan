"""Customer: "My Coupons" - abhi chalne wale coupons jo yeh customer use kar sakta hai."""
from django.shortcuts import render

from ..decorators import customer_login_required
from ..models import Coupon, SaleOrder
from ..shop_flags import flag_required


@flag_required('shop_coupons_enabled', redirect_to='my_account')
@customer_login_required
def my_coupons(request):
    profile = getattr(request.user, 'customer_profile', None)
    customer = profile.customer if profile else None
    has_order = bool(customer) and SaleOrder.objects.filter(customer=customer).exclude(status='cancelled').exists()
    coupons = []
    for c in Coupon.live().select_related('store').order_by('-created_at'):
        if c.status != 'live' or (c.store and not c.store.is_approved):
            continue
        if c.first_order_only and has_order:
            continue
        used = c.redemptions.filter(customer=customer).exclude(order__status='cancelled').count()
        if c.per_customer_limit and used >= c.per_customer_limit:
            continue
        coupons.append(c)
    return render(request, 'customer_portal/my_coupons.html', {'coupons': coupons})

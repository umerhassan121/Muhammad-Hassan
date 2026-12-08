"""Salesman ka access: salesman sirf apne route ki dukanen dekhe.

Salesman ke pages par @salesman_required lagayein, aur dukan hamesha
get_my_shop_or_404() se uthayein (seedha Customer.objects.get nahi).

Ye jaanch PERMISSION_MATRIX_MODE ('warn' / 'off') se dheeli nahi hoti.
"""
from functools import wraps

from django.contrib.auth.views import redirect_to_login
from django.core.exceptions import PermissionDenied
from django.db.models import F, OuterRef, Subquery
from django.shortcuts import get_object_or_404
from django.utils import timezone

from ..models import Customer
from ..models.trade.routes import Route, RouteStop
from .permissions import has_matrix_perm

TAKE_ORDERS_PERM = 'take_salesman_orders'
OWNER_GROUP = 'Owner'


def is_route_admin(user):
    """Superuser ya Owner: inhein sab routes aur sab wholesale dukanen milti hain."""
    if not (user and user.is_authenticated and user.is_active):
        return False
    return user.is_superuser or user.groups.filter(name=OWNER_GROUP).exists()


def can_take_orders(user):
    return is_route_admin(user) or has_matrix_perm(user, TAKE_ORDERS_PERM)


def salesman_required(view):
    """Login nahi -> login page (302). Permission nahi -> 403."""
    @wraps(view)
    def wrapper(request, *args, **kwargs):
        if not request.user.is_authenticated:
            return redirect_to_login(request.get_full_path())
        if not can_take_orders(request.user):
            raise PermissionDenied('Ye page sirf salesman ke liye hai.')
        return view(request, *args, **kwargs)
    return wrapper


def my_routes(user):
    """Salesman ke active routes. Superuser/Owner ke liye sab active routes."""
    if not (user and user.is_authenticated and user.is_active):
        return Route.objects.none()
    routes = Route.objects.filter(is_active=True)
    if not is_route_admin(user):
        routes = routes.filter(salesman=user)
    return routes.order_by('name', 'id')


def my_shops(user):
    """Salesman ke route ki wholesale dukanen, route aur sequence ki tarteeb se.

    Superuser/Owner ke liye sab wholesale dukanen (bina route wali aakhir mein).
    Har dukan par .stop_route_id aur .stop_sequence bhi milta hai.
    """
    if not (user and user.is_authenticated and user.is_active):
        return Customer.objects.none()
    stops = RouteStop.objects.filter(customer_id=OuterRef('pk'), route__in=my_routes(user))
    shops = Customer.objects.filter(customer_type='wholesale').annotate(
        stop_route_id=Subquery(stops.values('route_id')[:1]),
        stop_route_name=Subquery(stops.values('route__name')[:1]),
        stop_sequence=Subquery(stops.values('sequence')[:1]),
    )
    if not is_route_admin(user):
        shops = shops.filter(stop_route_id__isnull=False)
    return shops.order_by(
        F('stop_route_name').asc(nulls_last=True), 'stop_route_id',
        F('stop_sequence').asc(nulls_last=True), 'name', 'pk')


def today():
    """Aaj ki local date (USE_TZ ho ya na ho)."""
    now = timezone.now()
    return timezone.localtime(now).date() if timezone.is_aware(now) else now.date()


def todays_routes(user, date=None):
    """my_routes mein se wo jin ke days mein is date (default aaj) ka din ho."""
    date = date or today()
    routes = my_routes(user)
    return routes.filter(pk__in=[r.pk for r in routes if r.runs_on(date)])


def get_my_shop_or_404(user, pk):
    """Dukan salesman ke active route mein na ho (ya wholesale na ho) to 404."""
    return get_object_or_404(my_shops(user), pk=pk)

"""Salesman Route: admin pages (route list / banao / tabdeel karo, dukanen add aur tarteeb).

URLs (urls.py mein):
    routes/                         route_list
    routes/new/                     route_create
    routes/<pk>/                    route_edit   (naam/salesman/din, dukan add, remove, upar/neeche)

Ye pages sirf manage_salesman_routes permission walon (admin / Owner) ke liye hain.
"""
from functools import wraps

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.contrib.auth.models import User
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.db.models import Count
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from ...models import Customer
from ...models.trade.routes import WEEK_DAYS, Route, RouteStop
from ...security.permissions import has_matrix_perm
from ...security.salesman_access import is_route_admin

SALESMAN_GROUP = 'Salesman'


def route_admin_required(view):
    """Login + manage_salesman_routes permission (superuser / Owner)."""
    @wraps(view)
    @login_required
    def wrapper(request, *args, **kwargs):
        if not (is_route_admin(request.user)
                or has_matrix_perm(request.user, 'manage_salesman_routes')):
            raise PermissionDenied
        return view(request, *args, **kwargs)
    return wrapper


def salesman_choices():
    """Sirf Salesman group ke active users."""
    return User.objects.filter(is_active=True, groups__name=SALESMAN_GROUP).distinct().order_by('username')


def _shops_available_for(route):
    """Wholesale dukanen jo is route mein nahi aur kisi doosre active route mein bhi nahi."""
    busy = RouteStop.objects.filter(route__is_active=True).exclude(route=route).values('customer_id')
    taken = route.stops.values('customer_id') if route.pk else []
    return (Customer.objects.filter(customer_type='wholesale')
            .exclude(pk__in=busy).exclude(pk__in=taken).order_by('shop_name', 'name'))


def _renumber(route):
    """Tarteeb ko 1, 2, 3... mein saaf kar do."""
    for i, st in enumerate(route.stops.order_by('sequence', 'id'), start=1):
        if st.sequence != i:
            RouteStop.objects.filter(pk=st.pk).update(sequence=i)


def _clean_days(post):
    chosen = set(post.getlist('days'))
    return ','.join(c for c, _l in WEEK_DAYS if c in chosen)


@route_admin_required
def route_list(request):
    routes = (Route.objects.select_related('salesman')
              .annotate(stop_count=Count('stops')).order_by('-is_active', 'name'))
    return render(request, 'routes/route_list.html', {'routes': routes})


@route_admin_required
def route_create(request):
    return _route_form(request, None)


@route_admin_required
def route_edit(request, pk):
    return _route_form(request, get_object_or_404(Route, pk=pk))


def _route_form(request, route):
    new = route is None
    errors = []

    if request.method == 'POST':
        action = request.POST.get('action', 'save')
        if new or action == 'save':
            route = _save_route(request, route, errors)
            if route and not errors:
                messages.success(request, 'Route save ho gaya.')
                return redirect('route_edit', pk=route.pk)
        else:
            err = _stop_action(request, route, action)
            if err:
                messages.error(request, err)
            return redirect('route_edit', pk=route.pk)

    if route is None:
        route = Route(is_active=True)
    stops = list(route.stops.select_related('customer').order_by('sequence', 'id')) if route.pk else []
    if request.method == 'POST' and not route.pk:
        selected_days = request.POST.getlist('days')
    else:
        selected_days = route.days_list()
    return render(request, 'routes/route_form.html', {
        'route': route, 'is_new': route.pk is None, 'stops': stops, 'errors': errors,
        'week_days': WEEK_DAYS, 'selected_days': selected_days,
        'salesmen': salesman_choices(),
        'shops': _shops_available_for(route) if route.pk else [],
    })


def _save_route(request, route, errors):
    """Route ka naam / salesman / din / active save karo. Ghalti ho to errors mein daalo."""
    route = route or Route()
    route.name = (request.POST.get('name') or '').strip()
    route.days = _clean_days(request.POST)
    route.is_active = request.POST.get('is_active') == 'on' if route.pk else True
    sid = request.POST.get('salesman') or ''
    route.salesman = None
    if sid:
        route.salesman = salesman_choices().filter(pk=sid).first()
        if route.salesman is None:
            errors.append('Salesman Salesman group ka active user hona chahiye.')
    if not route.name:
        errors.append('Route ka naam likhein.')
    if not errors:
        try:
            route.clean()
        except ValidationError as e:
            errors.extend(e.messages)
    if errors:
        return route
    route.save()
    return route


def _stop_action(request, route, action):
    """Dukan add / remove / upar / neeche. Ghalti ho to message lauta do, warna None."""
    if action == 'add_stop':
        cust = Customer.objects.filter(pk=request.POST.get('customer') or 0).first()
        if cust is None:
            return 'Dukan chunein.'
        last = route.stops.order_by('-sequence').values_list('sequence', flat=True).first() or 0
        try:
            with transaction.atomic():
                RouteStop(route=route, customer=cust, sequence=last + 1).save()
        except ValidationError as e:
            return ' '.join(e.messages)
        return None

    stop = route.stops.filter(pk=request.POST.get('stop') or 0).first()
    if stop is None:
        return 'Dukan nahi mili.'
    with transaction.atomic():
        if action == 'remove_stop':
            stop.delete()
            _renumber(route)
        elif action in ('move_up', 'move_down'):
            _renumber(route)
            stop.refresh_from_db()
            step = -1 if action == 'move_up' else 1
            other = route.stops.filter(sequence=stop.sequence + step).first()
            if other:
                RouteStop.objects.filter(pk=stop.pk).update(sequence=other.sequence)
                RouteStop.objects.filter(pk=other.pk).update(sequence=stop.sequence)
    return None

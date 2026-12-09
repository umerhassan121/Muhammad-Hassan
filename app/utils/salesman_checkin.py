"""Salesman item 8: dukan par GPS check-in.

  check_in(salesman, customer, lat, lng, accuracy=None)
      Aaj ki visit par check-in likhta hai. Dukan salesman ke route mein ho (wahi jaanch jo order / wasooli mein).
      Dukan ki location (Customer.shop_lat / shop_lng) se haversine faasla; 200 m se zyada ho to 'far' ka nishan.
      Order KABHI nahi rukta, aur visit ka status (pending / ordered / no_order) nahi badalta.
      Pehle se 'verified' ho to wahi rehta hai (dobara check-in purana sahi nateeja nahi bigaarta).

Har ghalat soorat mein SalesmanOrderError (message dikhane ke liye), aur DB mein kuch nahi badalta.
"""
from django.conf import settings
from django.db import transaction
from django.utils import timezone

from ..models.trade.routes import RouteVisit
from ..security.salesman_access import today
from .checkin_rules import MAX_ACCURACY_M, RADIUS_M, classify, haversine_m, valid_point
from .salesman_orders import SalesmanOrderError, _locked_shop_and_route


def radius_m():
    return float(getattr(settings, 'SALESMAN_CHECKIN_RADIUS_M', RADIUS_M))


def check_in(salesman, customer, lat, lng, accuracy=None):
    point = valid_point(lat, lng)
    if point is None:
        raise SalesmanOrderError('The location data is not valid.')
    lat, lng = point
    try:
        accuracy = float(accuracy) if accuracy not in (None, '') else None
        if accuracy is not None and (accuracy != accuracy or accuracy < 0):
            accuracy = None
    except (TypeError, ValueError):
        accuracy = None

    with transaction.atomic():
        customer, route = _locked_shop_and_route(salesman, customer)
        if route is None:
            raise SalesmanOrderError('This shop is not on any active route.')
        visit, _ = RouteVisit.objects.get_or_create(
            visit_date=today(), route=route, customer=customer)
        if visit.check_status == 'verified':
            visit.already_checked_in = True
            return visit
        distance = None
        if customer.has_shop_location:
            distance = haversine_m(lat, lng, customer.shop_lat, customer.shop_lng)
        visit.salesman = salesman
        visit.check_lat, visit.check_lng = lat, lng
        visit.check_accuracy_m = round(accuracy, 1) if accuracy is not None else None
        visit.check_distance_m = int(round(distance)) if distance is not None else None
        visit.check_status = classify(distance, accuracy, radius_m(), MAX_ACCURACY_M)
        visit.check_at = timezone.now()
        visit.save(update_fields=['salesman', 'check_lat', 'check_lng', 'check_accuracy_m',
                                  'check_distance_m', 'check_status', 'check_at', 'updated_at'])
    visit.already_checked_in = False
    return visit

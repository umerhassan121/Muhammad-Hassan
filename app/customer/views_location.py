"""Customer location endpoints (shop par popup se)."""
from django.http import JsonResponse
from django.views.decorators.http import require_POST

from .geo import CUSTOMER_LOC_KEY, haversine_km, parse_coords, save_customer_location


def _area_from_gps(request, lat, lng):
    """GPS se "Deliver to" set karo, magar haath se chune hue area ko kabhi na badlo. True = header badla."""
    if request.session.get('delivery_area_manual'):
        return False
    from .views_customer_home import NEARBY_KM, _live_stores_qs
    from .reverse_geo import place_name

    near = [(haversine_km(lat, lng, s.latitude, s.longitude), s.city)
            for s in _live_stores_qs() if s.has_location]
    near = [(km, (city or '').strip()) for km, city in near if km <= NEARBY_KM]
    city = min(near)[1] if near else ''
    if not city:
        return False
    place = place_name(lat, lng) or city
    old = (request.session.get('delivery_area'), request.session.get('delivery_place'))
    request.session['delivery_area'] = city[:100]
    request.session['delivery_place'] = place
    return old != (city[:100], place)


@require_POST
def set_customer_location(request):
    """Customer ne popup mein 'Allow' kiya -> browser ki location yahan save hoti hai."""
    lat, lng, _acc, err = parse_coords(request)
    if err:
        return JsonResponse({'success': False, 'error': err}, status=400)
    save_customer_location(request, lat, lng)
    return JsonResponse({'success': True, 'area_changed': _area_from_gps(request, lat, lng)})


@require_POST
def clear_customer_location(request):
    """Customer apni saved location hata sakta hai."""
    request.session.pop(CUSTOMER_LOC_KEY, None)
    if request.session.pop('delivery_place', None) is not None:     # GPS se bana area bhi hatao
        request.session.pop('delivery_area', None)
    request.session.modified = True
    try:
        if request.user.is_authenticated and hasattr(request.user, 'customer_profile'):
            cp = request.user.customer_profile
            cp.latitude = cp.longitude = cp.location_updated_at = None
            cp.save(update_fields=['latitude', 'longitude', 'location_updated_at'])
    except Exception:
        pass
    return JsonResponse({'success': True})

"""GPS check-in ka khaalis hisaab (Django ke baghair test hota hai).

haversine_m(lat1, lng1, lat2, lng2) -> faasla meter mein
valid_point(lat, lng)               -> (lat, lng) ya None (ghalat / 0,0 / nan)
classify(distance_m, accuracy_m)    -> 'verified' / 'far' / 'weak_gps' / 'no_shop_location'

Shuru mein order rokta nahi: sirf visit par nishan lagta hai aur report mein nazar aata hai.
"""
import math

RADIUS_M = 200          # dukan se is faasle tak "dukan par"
MAX_ACCURACY_M = 150    # GPS ki ghalti is se zyada ho to nateeja bharosay ka nahi


def haversine_m(lat1, lng1, lat2, lng2):
    r = 6371008.8
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = p2 - p1, math.radians(lng2 - lng1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(min(1.0, math.sqrt(a)))


def valid_point(lat, lng):
    try:
        lat, lng = float(lat), float(lng)
    except (TypeError, ValueError):
        return None
    if not (math.isfinite(lat) and math.isfinite(lng)):
        return None
    if not (-90 <= lat <= 90 and -180 <= lng <= 180) or (lat == 0 and lng == 0):
        return None
    return lat, lng


def classify(distance_m, accuracy_m=None, radius_m=RADIUS_M, max_accuracy_m=MAX_ACCURACY_M):
    """distance_m None = dukan ki location save nahi."""
    if distance_m is None:
        return 'no_shop_location'
    if accuracy_m is not None and accuracy_m > max_accuracy_m:
        return 'weak_gps'
    return 'verified' if distance_m <= radius_m else 'far'

"""GPS (lat/lng) -> jagah ka naam (jaise "Chopperhatta, Khanewal"), customer app ke "Deliver to" header ke liye.

OpenStreetMap Nominatim istemal hota hai (muft, key nahi). Usool:
  - Sirf dikhane ke liye: stores ka area filter ab bhi store ki city se chalta hai (is file se kuch nahi badalta).
  - Kabhi exception nahi: kuch bhi ghalat ho (net, timeout, jawab khali) to '' wapas aata hai aur app purana naam dikhati hai.
  - Cache: lat/lng 3 decimal (~110 m) par 7 din, taake Nominatim ki hadd (1 request/second) na tootay.
  - Band karna ho: server env `REVERSE_GEOCODE=0`. Apni User-Agent email: env `REVERSE_GEOCODE_CONTACT`.
"""
import logging
import os

import requests
from django.core.cache import cache

logger = logging.getLogger(__name__)

URL = 'https://nominatim.openstreetmap.org/reverse'
TIMEOUT = 4
CACHE_SECONDS = 7 * 24 * 3600

# Chhote se bare tak: pehla jo mile wo "mohalla / gaon", phir shehar.
_LOCAL = ('neighbourhood', 'suburb', 'quarter', 'hamlet', 'village', 'residential', 'city_district')
_CITY = ('city', 'town', 'municipality', 'county', 'state_district')


def _name_from(address):
    local = next((address[k] for k in _LOCAL if address.get(k)), '')
    city = next((address[k] for k in _CITY if address.get(k)), '')
    if local and city and local.lower() != city.lower():
        return f'{local}, {city}'
    return local or city or ''


def place_name(lat, lng):
    """Jagah ka naam ('' = nahi mila). Kabhi exception nahi uthati."""
    try:
        if os.environ.get('REVERSE_GEOCODE', '1').strip() == '0':
            return ''
        key = f'revgeo:{round(float(lat), 3)}:{round(float(lng), 3)}'
        hit = cache.get(key)
        if hit is not None:
            return hit
        contact = os.environ.get('REVERSE_GEOCODE_CONTACT', '').strip()
        r = requests.get(
            URL, timeout=TIMEOUT,
            params={'format': 'jsonv2', 'lat': f'{float(lat):.5f}', 'lon': f'{float(lng):.5f}',
                    'zoom': 16, 'addressdetails': 1, 'accept-language': 'en'},
            headers={'User-Agent': f'KhanewalConnect-customer-app/1.0 {contact}'.strip()})
        if r.status_code != 200:
            logger.info('reverse geocode HTTP %s', r.status_code)
            return ''
        name = _name_from((r.json() or {}).get('address') or {})[:80]
        cache.set(key, name, CACHE_SECONDS)       # khali naam bhi cache: baar baar na poochein
        return name
    except Exception:
        logger.info('reverse geocode failed', exc_info=True)
        return ''

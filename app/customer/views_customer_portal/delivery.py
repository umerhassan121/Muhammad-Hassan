"""delivery - part of views_customer_portal (split from the old single file; logic unchanged)."""

import json
import logging

from django.http import JsonResponse
from django.views.decorators.http import require_POST
from django.core.cache import cache
from decimal import Decimal
from ...models import DeliverySettings

logger = logging.getLogger('app.customer.views_customer_portal')


DEFAULT_DELIVERY = {
    'standard_charge': Decimal('100.00'),
    'express_charge': Decimal('300.00'),
    'free_threshold': Decimal('1000.00'),
    'free_enabled': True,
    'express_enabled': True,
    'pickup_enabled': True,
    'standard_time': '2-4 working days',
    'express_time': 'Same day (within city)',
    'city_charges': {
        'karachi': Decimal('100'),
        'lahore': Decimal('120'),
        'islamabad': Decimal('150'),
        'rawalpindi': Decimal('150'),
        'faisalabad': Decimal('130'),
        'multan': Decimal('140'),
        'peshawar': Decimal('180'),
        'quetta': Decimal('250'),
        'other': Decimal('200'),
    },
}


def get_delivery_settings():
    """
    ✅ Delivery settings get karo — admin configurable
    Cache for 5 minutes
    """
    cache_key = 'delivery_settings'
    settings = cache.get(cache_key)
    
    if settings is None:
        try:
            # Try to get from DB
            db_settings = DeliverySettings.objects.filter(is_active=True).first()
            
            if db_settings:
                settings = {
                    'standard_charge': db_settings.standard_charge,
                    'express_charge': db_settings.express_charge,
                    'free_threshold': db_settings.free_delivery_threshold,
                    'free_enabled': db_settings.free_delivery_enabled,
                    'express_enabled': db_settings.express_delivery_enabled,
                    'pickup_enabled': db_settings.store_pickup_enabled,
                    'standard_time': db_settings.standard_delivery_time,
                    'express_time': db_settings.express_delivery_time,
                    'city_charges': db_settings.city_charges or DEFAULT_DELIVERY['city_charges'],
                }
            else:
                settings = DEFAULT_DELIVERY
        except Exception as e:
            logger.warning(f"Delivery settings error: {e}")
            settings = DEFAULT_DELIVERY
        
        cache.set(cache_key, settings, 300)
    
    return settings


def extract_city_from_address(address):
    """Extract the city from the address"""
    if not address:
        return 'other'
    
    address_lower = address.lower()
    cities = ['karachi', 'lahore', 'islamabad', 'rawalpindi', 'faisalabad', 
              'multan', 'peshawar', 'quetta']
    
    for city in cities:
        if city in address_lower:
            return city
    
    return 'other'






AREA_SESSION_KEY = 'delivery_area'


def get_delivery_area(request):
    """
    Customer ka "Deliver to" location.
    1) session mein jo customer ne khud chuna
    2) login customer ka default address ka shehar
    3) address text mein se pehchana hua shehar
    Kuch na mile to '' (page par "Select location" dikhta hai).
    """
    chosen = (request.session.get(AREA_SESSION_KEY) or '').strip()
    if chosen:
        return chosen
    try:
        if request.user.is_authenticated and hasattr(request.user, 'customer_profile'):
            customer = request.user.customer_profile.customer
            addr = customer.addresses.filter(is_default=True).first() if hasattr(customer, 'addresses') else None
            if addr and addr.city:
                return addr.city.strip()[:100]
            city = extract_city_from_address(customer.address)
            if city != 'other':
                return city.title()
    except Exception as exc:
        logger.warning(f"Delivery area lookup error: {exc}")
    return ''


@require_POST
def set_delivery_area(request):
    """Customer apna "Deliver to" location chunta (ya clear karta) hai. Sirf session mein save hota hai."""
    area = (request.POST.get('area') or '').strip()
    if not area and request.body:
        try:
            area = (json.loads(request.body).get('area') or '').strip()
        except (ValueError, AttributeError):
            area = ''
    area = ' '.join(area.split())[:100]        # extra spaces hatao, lambai 100 tak
    if area:
        request.session[AREA_SESSION_KEY] = area
    else:
        request.session.pop(AREA_SESSION_KEY, None)
    request.session['delivery_area_manual'] = True      # haath se chuna: GPS isay nahi badlega
    request.session.pop('delivery_place', None)
    request.session.modified = True
    return JsonResponse({'success': True, 'area': area})


def calculate_delivery_charges(subtotal, customer=None, delivery_type='standard'):
    """
    ✅ SMART DELIVERY CALCULATION
    
    Args:
        subtotal: Cart subtotal
        customer: Customer object (for city-based)
        delivery_type: 'standard', 'express', 'pickup'
    
    Returns:
        dict with charges, time, options
    """
    settings = get_delivery_settings()
    
    # ========================================== #
    # STORE PICKUP — Always FREE                 #
    # ========================================== #
    if delivery_type == 'pickup':
        return {
            'charges': Decimal('0.00'),
            'type': 'pickup',
            'time_estimate': 'Ready for pickup in 2-4 hours',
            'message': '🏪 Store pickup',
            'is_free': True,
        }
    
    # ========================================== #
    # EXPRESS DELIVERY                           #
    # ========================================== #
    if delivery_type == 'express' and settings['express_enabled']:
        return {
            'charges': settings['express_charge'],
            'type': 'express',
            'time_estimate': settings['express_time'],
            'message': '⚡ Express delivery',
            'is_free': False,
        }
    
    # ========================================== #
    # FREE DELIVERY CHECK                        #
    # ========================================== #
    if (settings['free_enabled'] and 
        subtotal >= settings['free_threshold']):
        return {
            'charges': Decimal('0.00'),
            'type': 'standard',
            'time_estimate': settings['standard_time'],
            'message': '🎁 FREE delivery unlocked!',
            'is_free': True,
        }
    
    # ========================================== #
    # CITY-BASED STANDARD DELIVERY               #
    # ========================================== #
    city = 'other'
    if customer and customer.address:
        city = extract_city_from_address(customer.address)
    
    city_charges = settings.get('city_charges', {})
    standard_charge = city_charges.get(city, settings['standard_charge'])
    
    # Convert to Decimal if needed
    if not isinstance(standard_charge, Decimal):
        standard_charge = Decimal(str(standard_charge))
    
    return {
        'charges': standard_charge,
        'type': 'standard',
        'time_estimate': settings['standard_time'],
        'message': '🚚 Standard delivery',
        'is_free': False,
        'city': city,
    }


def get_delivery_options(subtotal, customer=None):
    """
    ✅ All delivery options — for customer to choose
    """
    settings = get_delivery_settings()
    
    options = []
    
    # Standard
    standard = calculate_delivery_charges(subtotal, customer, 'standard')
    options.append({
        'type': 'standard',
        'label': '🚚 Standard Delivery',
        'charges': standard['charges'],
        'time': standard['time_estimate'],
        'is_free': standard['is_free'],
        'is_default': True,
    })
    
    # Express (agar enabled)
    if settings['express_enabled']:
        express = calculate_delivery_charges(subtotal, customer, 'express')
        options.append({
            'type': 'express',
            'label': '⚡ Express Delivery',
            'charges': express['charges'],
            'time': express['time_estimate'],
            'is_free': False,
            'is_default': False,
        })
    
    # Store Pickup (agar enabled)
    if settings['pickup_enabled']:
        pickup = calculate_delivery_charges(subtotal, customer, 'pickup')
        options.append({
            'type': 'pickup',
            'label': '🏪 Store Pickup',
            'charges': Decimal('0.00'),
            'time': pickup['time_estimate'],
            'is_free': True,
            'is_default': False,
        })
    
    return options

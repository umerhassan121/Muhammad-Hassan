"""tracking - part of views_customer_portal (split from the old single file; logic unchanged)."""

from django.shortcuts import render, redirect, get_object_or_404
from django.contrib import messages
from django.http import JsonResponse
from django.utils.timezone import now
from ...models import CompanyInfo, SaleOrder, CustomerOrder
from ...decorators import customer_login_required
from ...security.security_utils import safe_error


def track_order_public(request):
    """Public tracking page - track by entering the Order #"""
    from ...models import OrderTracking, DeliveryInfo
    
    order = None
    delivery_info = None
    tracking_history = []
    error = None
    
    if request.method == 'POST':
        order_no = request.POST.get('order_no', '').strip().upper()
        phone = request.POST.get('phone', '').strip()
        
        if not order_no:
            error = '❌ Order number is required'
        else:
            try:
                # Try CustomerOrder first
                order = CustomerOrder.objects.filter(
                    order_number__iexact=order_no
                ).first()
                
                # If not found, try SaleOrder
                if not order:
                    order = SaleOrder.objects.filter(
                        order_no__iexact=order_no
                    ).first()
                
                if order:
                    # Verify phone if provided
                    if phone:
                        if order.customer.contact_number != phone:
                            error = '❌ Phone number does not match'
                            order = None
                    else:
                        # Show order if no phone required
                        pass
                
                if not order and not error:
                    error = f'❌ Order "{order_no}" not found'
                
                if order:
                    # Get tracking history
                    tracking_history = order.tracking_history.all().order_by('timestamp')
                    
                    # Get delivery info
                    try:
                        delivery_info = order.delivery_info
                    except Exception:
                        delivery_info = None
                        
            except Exception as e:
                error = f'❌ Error: {safe_error(e)}'
    
    company = CompanyInfo.objects.first()
    
    context = {
        'company_name': company.name if company else 'Shop',
        'company': company,
        'order': order,
        'delivery_info': delivery_info,
        'tracking_history': tracking_history,
        'error': error,
        'search_order_no': request.POST.get('order_no', '') if request.method == 'POST' else '',
        'search_phone': request.POST.get('phone', '') if request.method == 'POST' else '',
    }
    return render(request, 'customer_portal/track_order_public.html', context)


@customer_login_required
def customer_order_tracking(request, order_id):
    """Customer portal - View tracking for their order"""
    from ...models import OrderTracking
    
    if not hasattr(request.user, 'customer_profile'):
        return redirect('shop_home')
    
    customer = request.user.customer_profile.customer
    
    # Get order
    try:
        order = SaleOrder.objects.get(id=order_id, customer=customer)
    except SaleOrder.DoesNotExist:
        messages.error(request, 'Order not found!')
        return redirect('my_orders')
    
    tracking_history = order.tracking_history.all().order_by('timestamp')
    
    try:
        delivery_info = order.delivery_info
    except Exception:
        delivery_info = None
    
    context = {
        'company_name': CompanyInfo.objects.first().name if CompanyInfo.objects.exists() else 'Shop',
        'order': order,
        'tracking_history': tracking_history,
        'delivery_info': delivery_info,
    }
    return render(request, 'customer_portal/order_tracking.html', context)


@customer_login_required
def order_live_location(request, order_id):
    """Customer ke order ka rider-live-location (JSON). Sirf apna order, sirf delivery ke dauran."""
    if not hasattr(request.user, 'customer_profile'):
        return JsonResponse({'active': False}, status=403)
    cp = request.user.customer_profile
    order = get_object_or_404(SaleOrder, id=order_id, customer=cp.customer)
    from ...models import DeliveryInfo, VendorProfile
    di = (DeliveryInfo.objects.filter(sale_order=order, rider__isnull=False,
          status__in=['picked_up', 'in_transit']).select_related('rider').first())
    if not di:
        return JsonResponse({'active': False})          # delivered/cancelled -> tracking band
    loc = getattr(di.rider, 'live_location', None)
    vp = VendorProfile.objects.filter(vendor_id=order.vendor_id).first() if order.vendor_id else None
    data = {'active': True, 'rider': di.rider.name, 'phone': di.rider.phone,
            'store': [vp.latitude, vp.longitude] if vp and vp.latitude is not None and vp.longitude is not None else None,
            'dest': [cp.latitude, cp.longitude] if cp.latitude is not None and cp.longitude is not None else None,
            'pos': None}
    if loc:
        age = max(0, int((now() - loc.updated_at).total_seconds()))
        data['pos'] = [loc.latitude, loc.longitude]
        data['age_sec'] = age
        data['stale'] = age > 120                       # 2 min se purani = "location ruk gayi"
    return JsonResponse(data)

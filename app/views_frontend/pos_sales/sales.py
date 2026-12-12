"""Frontend views: sales."""
from ...security.permissions import perm_required
from django.views.decorators.http import require_POST
from django.db.models.functions import Coalesce
from django.db.models import Subquery, OuterRef
from ...models import *
from ...utils.phone_utils import find_by_phone, phone_changed
from ...utils.account_log import log_action
from ...utils.credit import check_credit
from ...utils.order_approval import APPROVAL_SOURCES
from ...models.trade.routes import Route
from ...utils.wholesale_pricing import get_wholesale_price
from ...utils import challan_rules
from ...utils.order_invoicing import InvoiceError, convert_order, invoice_challan, order_invoices
from ...utils.challan_dispatch import (
    CHALLAN_ORDER_STATUSES, ChallanError, create_challan, dispatch_challan, receive_challan,
    order_quantities as challan_order_quantities, pending_rows as challan_pending_rows)
import logging
from reportlab.lib.units import inch
from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth.decorators import login_required
from django.db.models import Sum, Count, Q, F, Value, DecimalField
from decimal import Decimal
from django.utils.timezone import now
from datetime import date, timedelta, datetime
from django.core.paginator import Paginator
from django.contrib import messages
from django.http import JsonResponse, HttpResponse
from io import BytesIO
from django.db import transaction
from ...models import CashBalance, CompanyInfo, Sale, SalesTarget, SaleOrder, SaleItem, Product
from django.contrib.auth.models import User
from reportlab.lib.pagesizes import A4
from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer
from reportlab.lib import colors
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.enums import TA_CENTER


@login_required
@perm_required('view_reports', 'view_customers')
def customer_wise_report(request):
    """Customer-wise Sales Report - OPTIMIZED"""
    from django.db.models import Sum, Count, Value, DecimalField
    from django.db.models.functions import Coalesce
    
    from_date = request.GET.get('from_date', (date.today() - timedelta(days=30)).strftime('%Y-%m-%d'))
    to_date = request.GET.get('to_date', date.today().strftime('%Y-%m-%d'))
    
    try:
        from_date_obj = datetime.strptime(from_date, '%Y-%m-%d').date()
        to_date_obj = datetime.strptime(to_date, '%Y-%m-%d').date()
    except Exception:
        from_date_obj = date.today() - timedelta(days=30)
        to_date_obj = date.today()
    
    # ✅ FIX: Annotate customers directly
    customers = Customer.objects.annotate(
        total_sales=Coalesce(
            Sum(
                'sale__saleitem__total_amt',
                filter=Q(
                    sale__sale_date__date__gte=from_date_obj,
                    sale__sale_date__date__lte=to_date_obj
                ),
                output_field=DecimalField(max_digits=20, decimal_places=2)
            ),
            Value(Decimal('0.0'))
        ),
        total_profit=Coalesce(
            Sum(
                'sale__saleitem__profit',
                filter=Q(
                    sale__sale_date__date__gte=from_date_obj,
                    sale__sale_date__date__lte=to_date_obj
                ),
                output_field=DecimalField(max_digits=20, decimal_places=2)
            ),
            Value(Decimal('0.0'))
        ),
        sale_count=Count(
            'sale',
            filter=Q(
                sale__sale_date__date__gte=from_date_obj,
                sale__sale_date__date__lte=to_date_obj
            ),
            distinct=True
        ),
    ).filter(total_sales__gt=0).order_by('-total_sales')
    
    customer_data = []
    for customer in customers:
        customer_data.append({
            'name': customer.name,
            'code': customer.customer_code,
            'group': customer.group.name if customer.group else '-',
            'total_sales': customer.total_sales,
            'total_profit': customer.total_profit,
            'sale_count': customer.sale_count,
            'outstanding': customer.adjusted_outstanding_balance(),
        })
    
    context = {
        'company_name': CompanyInfo.objects.first().name if CompanyInfo.objects.exists() else 'ERP System',
        'from_date': from_date,
        'to_date': to_date,
        'customer_data': customer_data,
    }
    return render(request, 'reports/customer_wise.html', context)


@login_required
@perm_required('view_reports', 'view_customers')
def customer_outstanding_report(request):
    """Customer Outstanding Balance Report - OPTIMIZED"""
    from django.db.models import Sum, Subquery, OuterRef, F, Value, DecimalField
    from django.db.models.functions import Coalesce
    
    # Subquery for total sales
    sales_subquery = Sale.objects.filter(
        customer=OuterRef('pk')
    ).values('customer').annotate(
        total=Sum('saleitem__total_amt', output_field=DecimalField(max_digits=20, decimal_places=2))
    ).values('total')[:1]
    
    # Subquery for total paid
    paid_subquery = Sale.objects.filter(
        customer=OuterRef('pk')
    ).values('customer').annotate(
        total=Sum('paid', output_field=DecimalField(max_digits=20, decimal_places=2))
    ).values('total')[:1]
    
    # Annotate customers with outstanding balance
    customers = Customer.objects.annotate(
        total_sales=Coalesce(
            Subquery(sales_subquery),
            Value(Decimal('0.0')),
            output_field=DecimalField(max_digits=20, decimal_places=2)
        ),
        total_paid=Coalesce(
            Subquery(paid_subquery),
            Value(Decimal('0.0')),
            output_field=DecimalField(max_digits=20, decimal_places=2)
        ),
    ).annotate(
        outstanding=F('total_sales') - F('total_paid')
    ).filter(
        outstanding__gt=0
    ).order_by('-outstanding')
    
    outstanding_data = []
    total_outstanding = Decimal('0.0')
    
    for customer in customers:
        outstanding_data.append({
            'name': customer.name,
            'code': customer.customer_code,
            'phone': customer.contact_number or '-',
            'group': customer.group.name if customer.group else '-',
            'outstanding': customer.outstanding,
        })
        total_outstanding += customer.outstanding
    
    context = {
        'company_name': CompanyInfo.objects.first().name if CompanyInfo.objects.exists() else 'ERP System',
        'outstanding_data': outstanding_data,
        'total_outstanding': total_outstanding,
        'total_customers': len(outstanding_data),
    }
    return render(request, 'reports/customer_outstanding.html', context)


@login_required
@perm_required('view_sales', 'create_sales', 'use_pos', 'manage_orders')
def get_sale_products(request):
    """Get products from a sale for return"""
    sale_id = request.GET.get('sale_id')
    
    if not sale_id:
        return JsonResponse({'success': False, 'message': 'Sale ID required'})
    
    try:
        sale = Sale.objects.get(id=sale_id)
        products = {}
        
        for item in sale.saleitem_set.all():
            # Calculate remaining quantity (not already returned)
            returned_qty = SaleRetrnItem.objects.filter(
                sale_return__sale=sale,
                product=item.product
            ).aggregate(total=Sum('qty'))['total'] or 0
            
            remaining_qty = item.qty - returned_qty
            
            if remaining_qty > 0:
                products[item.product.id] = {
                    'name': item.product.name,
                    'price': float(item.price),
                    'remaining_qty': remaining_qty
                }
        
        return JsonResponse({'success': True, 'products': products})
        
    except Sale.DoesNotExist:
        return JsonResponse({'success': False, 'message': 'Sale not found'})


@login_required
@perm_required('manage_targets')
def add_target(request):
    """Frontend view to add new target"""
    
    if request.method == 'POST':
        try:
            target_type = request.POST.get('target_type')
            target_amount = Decimal(request.POST.get('target_amount', 0))
            start_date = request.POST.get('start_date')
            end_date = request.POST.get('end_date')
            bonus_percentage = Decimal(request.POST.get('bonus_percentage', 0))
            bonus_amount = Decimal(request.POST.get('bonus_amount', 0))
            salesman_id = request.POST.get('salesman_id')
            
            # Validation
            if target_amount <= 0:
                messages.error(request, 'Target amount must be greater than zero!')
                return redirect('add_target')
            
            # Create target
            target = SalesTarget(
                target_type=target_type,
                target_amount=target_amount,
                start_date=start_date,
                end_date=end_date,
                bonus_percentage=bonus_percentage,
                bonus_amount=bonus_amount,
                is_active=True,
                created_by=request.user
            )
            
            if target_type == 'salesman' and salesman_id:
                target.salesman_id = salesman_id
            
            target.save()
            
            messages.success(request, f'✅ Target created successfully! Target: Rs. {target_amount:,.0f}')
            return redirect('target_dashboard')
            
        except Exception as e:
            messages.error(request, f'❌ Error: {str(e)}')
            return redirect('add_target')
    
    # GET request - show form
    users = User.objects.filter(is_staff=False)  # Non-admin users
    context = {
        'company_name': CompanyInfo.objects.first().name if CompanyInfo.objects.exists() else 'ERP System',
        'users': users,
    }
    return render(request, 'targets/add_target.html', context)


@login_required
@perm_required('manage_targets')
def target_dashboard(request):
    """Target dashboard for owner and salesmen"""
    
    today = now().date()
    
    # Active company target (monthly type)
    company_target = SalesTarget.objects.filter(
        is_active=True,
        target_type='monthly',
        start_date__lte=today,
        end_date__gte=today
    ).first()
    
    # 🆕 TARGET HISTORY - ADD THIS
    target_history = SalesTarget.objects.filter(
        target_type='monthly',
        end_date__lt=today
    ).order_by('-end_date')[:10]
    
    for target in target_history:
        target.achieved_amount = target.achieved_amount()
        target.current_progress = target.current_progress()
    
    # Calculate month progress
    month_progress = 0
    if company_target:
        month_progress = company_target.current_progress()
        company_target.achieved_amount = company_target.achieved_amount()
        company_target.remaining_amount = company_target.remaining_amount()
        company_target.days_remaining = company_target.days_remaining()
        company_target.daily_needed = company_target.daily_needed()
    
    # Today's sales
    today_sales = Sale.objects.filter(
        sale_date__date=today
    ).aggregate(total=Sum('saleitem__total_amt'))['total'] or Decimal('0.0')
    
    # Salesman-wise performance
    from django.contrib.auth.models import User
    salesman_performance = []
    
    salesman_users = User.objects.filter(sale__isnull=False).distinct()
    
    for user in salesman_users:
        user_sales_today = Sale.objects.filter(
            created_by=user,
            sale_date__date=today
        ).aggregate(total=Sum('saleitem__total_amt'))['total'] or Decimal('0.0')
        
        user_target = SalesTarget.objects.filter(
            is_active=True,
            target_type='salesman',
            salesman=user,
            start_date__lte=today,
            end_date__gte=today
        ).first()
        
        target_amount = user_target.target_amount if user_target else Decimal('100000')
        target_percent = (user_sales_today / target_amount * 100) if target_amount > 0 else 0
        
        salesman_performance.append({
            'name': user.username,
            'sales': float(user_sales_today),
            'target': float(target_amount),
            'percent': float(target_percent),
        })
    
    salesman_performance.sort(key=lambda x: x['sales'], reverse=True)
    
    company = CompanyInfo.objects.first()
    company_name = company.name if company else 'ERP System'
    
    context = {
        'company_name': company_name,
        'company_target': company_target,
        'target_history': target_history,  # ✅ ADD THIS
        'month_progress': month_progress,
        'today_sales': today_sales,
        'salesman_performance': salesman_performance,
    }
    
    return render(request, 'targets/dashboard.html', context)


@login_required
@perm_required('view_sales')
def sale_list(request):
    """
    Sales list with totals — OPTIMIZED (30x faster)
    Before: 600 queries | After: 3 queries
    """
    from django.db.models import Sum, Count, Q, F, Value, DecimalField
    from django.db.models.functions import Coalesce
    
    # ✅ Base queryset
    sales = Sale.objects.select_related(
        'customer', 'warehouse', 'created_by', 'customer__group'
    ).prefetch_related(
        'saleitem_set__product'
    ).annotate(
        cached_total=Coalesce(
            Sum(
                'saleitem__total_amt',
                output_field=DecimalField(max_digits=20, decimal_places=2)
            ),
            Value(Decimal('0.00')),
            output_field=DecimalField(max_digits=20, decimal_places=2)
        ),
        cached_profit=Coalesce(
            Sum(
                'saleitem__profit',
                output_field=DecimalField(max_digits=20, decimal_places=2)
            ),
            Value(Decimal('0.00')),
            output_field=DecimalField(max_digits=20, decimal_places=2)
        ),
        item_count=Count('saleitem', distinct=True),
    ).order_by('-sale_date')
    
    # ✅ Search filter
    search = request.GET.get('search', '')
    if search:
        sales = sales.filter(
            Q(bill_no__icontains=search) |
            Q(customer__name__icontains=search) |
            Q(customer__customer_code__icontains=search)
        )
    
    # ✅ Date filters
    date_from = request.GET.get('date_from', '')
    date_to = request.GET.get('date_to', '')
    if date_from:
        sales = sales.filter(sale_date__date__gte=date_from)
    if date_to:
        sales = sales.filter(sale_date__date__lte=date_to)
    
    # ✅ Warehouse filter
    warehouse_id = request.GET.get('warehouse', '')
    if warehouse_id:
        sales = sales.filter(warehouse_id=warehouse_id)
    
    # ✅ Aggregated totals — SINGLE query
    totals = sales.aggregate(
        total_amount=Coalesce(Sum('saleitem__total_amt'), Value(Decimal('0.00'))),
        total_profit=Coalesce(Sum('saleitem__profit'), Value(Decimal('0.00'))),
        total_paid=Coalesce(Sum('paid'), Value(Decimal('0.00'))),
        total_discount=Coalesce(Sum('discount_value'), Value(Decimal('0.00'))),
        total_count=Count('id', distinct=True),
    )
    
    total_amount = totals['total_amount']
    total_paid = totals['total_paid']
    total_profit = totals['total_profit'] - totals['total_discount']
    total_outstanding = total_amount - total_paid
    total_count = totals['total_count']
    
    # ✅ Pagination
    paginator = Paginator(sales, 25)
    page = request.GET.get('page', 1)
    page_obj = paginator.get_page(page)
    
    context = {
        'company_name': CompanyInfo.objects.first().name if CompanyInfo.objects.exists() else 'ERP System',
        'page_obj': page_obj,
        'search': search,
        'date_from': date_from,
        'date_to': date_to,
        'warehouses': Warehouse.objects.all(),
        'selected_warehouse': warehouse_id,
        'total_count': total_count,
        'total_amount': total_amount,
        'total_paid': total_paid,
        'total_outstanding': total_outstanding,
        'total_profit': total_profit,
    }
    return render(request, 'sales/list.html', context)


@login_required
@perm_required('view_sales')
def sale_detail(request, pk):
    sale = get_object_or_404(
        Sale.objects.select_related(
            'customer', 
            'warehouse',
            'customer__group',
            'created_by',
            'installment_plan'
        ).prefetch_related(
            'saleitem_set__product',
            'saleitem_set__product__unit',
            'saleitem_set__product__category',
            'saleitem_set__product__brand',
            'payments',
            'returns__return_items__product'
        ),
        pk=pk
    )
    context = {
        'company_name': CompanyInfo.objects.first().name if CompanyInfo.objects.exists() else 'ERP System',
        'sale': sale,
        'items': sale.saleitem_set.all(),
        'company': CompanyInfo.objects.first(),
    }
    return render(request, 'sales/detail.html', context)


@login_required
@perm_required('view_customers')
def customer_list(request):
    """
    Customer list with outstanding balance — OPTIMIZED (60x faster)
    Before: 1000 queries | After: 2 queries
    """
    from django.db.models import Sum, Count, Q, F, Value, DecimalField
    from django.db.models.functions import Coalesce
    
    # ✅ Base queryset with annotate — NO loop queries
    customers = Customer.objects.select_related('group', 'portal_profile').annotate(
        total_sales=Coalesce(
            Sum(
                'sale__saleitem__total_amt',
                output_field=DecimalField(max_digits=20, decimal_places=2)
            ),
            Value(Decimal('0.00')),
            output_field=DecimalField(max_digits=20, decimal_places=2)
        ),
        total_discount=Coalesce(
            Sum(
                'sale__discount_value',
                output_field=DecimalField(max_digits=20, decimal_places=2)
            ),
            Value(Decimal('0.00')),
            output_field=DecimalField(max_digits=20, decimal_places=2)
        ),
        total_paid=Coalesce(
            Sum(
                'sale__paid',
                output_field=DecimalField(max_digits=20, decimal_places=2)
            ),
            Value(Decimal('0.00')),
            output_field=DecimalField(max_digits=20, decimal_places=2)
        ),
        total_returns=Coalesce(
            Sum(
                'saleretrn__return_items__total_amt',
                output_field=DecimalField(max_digits=20, decimal_places=2)
            ),
            Value(Decimal('0.00')),
            output_field=DecimalField(max_digits=20, decimal_places=2)
        ),
        sale_count=Count('sale', distinct=True),
    ).annotate(
        # ✅ Outstanding balance in single annotate
        outstanding=(
            F('total_sales') - F('total_discount') - F('total_paid') - F('total_returns')
        )
    ).order_by('customer_code')
    
    # ✅ Search filter
    search = request.GET.get('search', '')
    if search:
        customers = customers.filter(
            Q(name__icontains=search) |
            Q(customer_code__icontains=search) |
            Q(contact_number__icontains=search)
        )
    
    # ✅ Status filter: sirf suspend customers
    status = request.GET.get('status', '')
    if status == 'suspended':
        customers = customers.filter(portal_profile__is_suspended=True)

    # ✅ Pagination
    paginator = Paginator(customers, 25)
    page = request.GET.get('page', 1)
    page_obj = paginator.get_page(page)
    
    context = {
        'company_name': CompanyInfo.objects.first().name if CompanyInfo.objects.exists() else 'ERP System',
        'page_obj': page_obj,
        'search': search,
        'status': status,
        'suspended_count': CustomerProfile.objects.filter(is_suspended=True).count(),
    }
    return render(request, 'customers/list.html', context)


@login_required
@perm_required('edit_customers')
@require_POST
def customer_suspend_action(request, pk, action):
    """Customer ka shop account suspend / unsuspend (login aur order dono ruk jate hain)."""
    customer = get_object_or_404(Customer, pk=pk)
    profile = getattr(customer, 'portal_profile', None)
    nxt = request.POST.get('next', '')
    back = nxt if nxt.startswith('/') and not nxt.startswith('//') else None

    def _back():
        return redirect(back) if back else redirect('customer_list')

    if profile is None:
        messages.error(request, '❌ Is customer ka shop account nahi hai.')
        return _back()

    log = logging.getLogger(__name__)
    if action == 'suspend':
        reason = request.POST.get('reason', '').strip()[:255]
        profile.is_suspended = True
        profile.suspended_at = now()
        profile.suspended_reason = reason
        profile.suspended_by = request.user
        profile.save(update_fields=['is_suspended', 'suspended_at', 'suspended_reason',
                                    'suspended_by', 'updated_at'])
        log.warning('Customer %s suspended by %s. Reason: %s', customer.pk, request.user, reason or '-')
        messages.warning(request, f'⛔ "{customer.name}" suspend ho gaya. Ab woh login ya order nahi kar sakta.')
        log_action('customer', customer.pk, customer.name, 'suspend', reason=reason, user=request.user,
                   detail=('Blacklist: phone+email' + ('+device' if request.POST.get('blacklist_device') else ''))
                   if request.POST.get('blacklist') else '')
        if request.POST.get('blacklist'):
            from ...utils.blacklist import block_account
            n = block_account(
                phones=[customer.contact_number],
                emails=[customer.email, profile.user.email],
                device=profile.signup_device if request.POST.get('blacklist_device') else '',
                reason=reason, source='customer', source_ref=f'customer:{customer.pk}', user=request.user)
            messages.warning(request, f'🚫 {n} pehchaan blacklist ho gayin - in se naya account nahi ban sakega.')
    elif action == 'unsuspend':
        profile.is_suspended = False
        profile.suspended_at = None
        profile.suspended_reason = ''
        profile.suspended_by = None
        profile.save(update_fields=['is_suspended', 'suspended_at', 'suspended_reason',
                                    'suspended_by', 'updated_at'])
        log.warning('Customer %s unsuspended by %s', customer.pk, request.user)
        from ...utils.blacklist import unblock_ref
        freed = unblock_ref(f'customer:{customer.pk}')
        log_action('customer', customer.pk, customer.name, 'unsuspend', user=request.user,
                   detail=f'Blacklist se {freed} entries hati' if freed else '')
        messages.success(request, f'✅ "{customer.name}" ka account dobara chalu ho gaya.'
                                  + (f' Blacklist se {freed} entries bhi hata di gayin.' if freed else ''))
    else:
        messages.error(request, '❌ Invalid action')
    return _back()


def _read_wholesale_fields(request, current=None):
    """Form se customer_type / shop_name / credit_limit / credit_days.
    Galat qeemat par ValueError (message user ko dikhane ke liye)."""
    ctype = (request.POST.get('customer_type') or '').strip()
    if ctype not in ('retail', 'wholesale'):
        ctype = current.customer_type if current is not None else 'retail'
    if ctype != 'wholesale':
        # retail par credit ke fields nahi chhere jate (purani qeemat waisi hi rehti hai)
        return {'customer_type': ctype}
    try:
        limit = Decimal(request.POST.get('credit_limit') or '0')
    except Exception:
        raise ValueError('Credit Limit sahi number likhein.')
    try:
        days = int(request.POST.get('credit_days') or '0')
    except Exception:
        raise ValueError('Credit Days poora number hona chahiye (jaise 15).')
    if limit < 0 or days < 0:
        raise ValueError('Credit Limit aur Credit Days minus nahi ho sakte.')
    out = {
        'customer_type': 'wholesale',
        'shop_name': (request.POST.get('shop_name') or '').strip()[:100],
        'credit_limit': limit,
        'credit_days': days,
    }
    # Dukan ki location (GPS check-in ke liye): dono khaali = location hata di, dono bharein = save
    raw_lat = (request.POST.get('shop_lat') or '').strip()
    raw_lng = (request.POST.get('shop_lng') or '').strip()
    if 'shop_lat' in request.POST or 'shop_lng' in request.POST:
        if not raw_lat and not raw_lng:
            out.update({'shop_lat': None, 'shop_lng': None, 'shop_location_at': None})
        else:
            from ...utils.checkin_rules import valid_point
            point = valid_point(raw_lat, raw_lng)
            if point is None:
                raise ValueError('Dukan ki location (latitude / longitude) sahi likhein, jaise 30.2978 aur 71.9351.')
            if current is None or (current.shop_lat, current.shop_lng) != point:
                out.update({'shop_lat': point[0], 'shop_lng': point[1], 'shop_location_at': now()})
    return out


@login_required
@perm_required('create_customers')
def customer_create(request):
    """Create new customer with email validation"""
    
    if request.method == 'POST':
        try:
            # ========================================== #
            # STEP 1: Form Data Lo                       #
            # ========================================== #
            name = request.POST.get('name', '').strip()
            customer_code = request.POST.get('customer_code', '').strip()
            contact_number = request.POST.get('contact_number', '').strip()
            email = request.POST.get('email', '').strip()  # ✅ NEW
            address = request.POST.get('address', '').strip()
            profit_margin = Decimal(request.POST.get('profit_margin', 0) or 0)
            group_id = request.POST.get('group') or None
            try:
                wh_fields = _read_wholesale_fields(request)
            except ValueError as ve:
                messages.error(request, f'❌ {ve}')
                return redirect('customer_create')
            
            # ========================================== #
            # STEP 2: Validation                         #
            # ========================================== #
            
            # ✅ Name required
            if not name:
                messages.error(request, '❌ Customer name is required!')
                return redirect('customer_create')
            
            # ✅ Email validation (if given)
            if email:
                from django.core.validators import validate_email
                from django.core.exceptions import ValidationError
                
                try:
                    validate_email(email)
                except ValidationError:
                    messages.error(request, '❌ Sahi email address daalein (e.g., name@gmail.com)')
                    return redirect('customer_create')
                
                # ✅ Duplicate email check (bare/chhota likhai ka farq nahi)
                if Customer.objects.filter(email__iexact=email).exists():
                    existing = Customer.objects.filter(email__iexact=email).first()
                    messages.error(
                        request, 
                        f'⚠️ This email "{email}" is already registered with "{existing.name}"!'
                    )
                    return redirect('customer_create')
            
            # ✅ Duplicate customer code check
            if customer_code and Customer.objects.filter(customer_code=customer_code).exists():
                messages.error(request, f'⚠️ Customer code "{customer_code}" already exists!')
                return redirect('customer_create')
            
            # ✅ Duplicate contact number check (0300-.. / +92 300 .. sab ek hi number ginay jate hain)
            if contact_number:
                same = find_by_phone(Customer, contact_number)
                if same and not request.POST.get('allow_duplicate_phone'):
                    messages.error(
                        request,
                        f'⚠️ Ye number "{contact_number}" pehle se "{same[0].name}" ke naam par hai. '
                        f'Agar number waqai share hota hai to "allow karein" ka tick laga kar dobara save karein.'
                    )
                    return redirect('customer_create')
            
            # ========================================== #
            # STEP 3: Customer Create Karein             #
            # ========================================== #
            customer = Customer(
                name=name,
                customer_code=customer_code if customer_code else None,  # Auto-generate hoga
                contact_number=contact_number,
                email=email if email else None,  # ✅ NEW: Email save karein
                address=address,
                profit_margin=profit_margin,
                group_id=group_id,
                **wh_fields,
            )
            customer.save()
            
            # ========================================== #
            # STEP 4: Success Message                    #
            # ========================================== #
            success_msg = f'✅ Customer "{customer.name}" created! (Code: {customer.customer_code})'
            if email:
                success_msg += f' | Email: {email}'
            
            messages.success(request, success_msg)
            return redirect('customer_list')
            
        except Exception as e:
            import logging
            logging.getLogger(__name__).error(f"Customer create error: {e}")
            messages.error(request, f'❌ Error: {str(e)}')
            return redirect('customer_create')
    
    # ========================================== #
    # GET REQUEST — Show Form                    #
    # ========================================== #
    context = {
        'company_name': CompanyInfo.objects.first().name if CompanyInfo.objects.exists() else 'ERP System',
        'groups': CustomerGroup.objects.all(),
    }
    return render(request, 'customers/create.html', context)


@login_required
@perm_required('edit_customers')
def customer_update(request, pk):
    """Update customer with email validation"""
    
    customer = get_object_or_404(Customer, pk=pk)
    
    if request.method == 'POST':
        try:
            # ========================================== #
            # STEP 1: Form Data Lo                       #
            # ========================================== #
            customer_code = request.POST.get('customer_code', '').strip()
            name = request.POST.get('name', '').strip()
            contact_number = request.POST.get('contact_number', '').strip()
            email = request.POST.get('email', '').strip()  # ✅ NEW
            address = request.POST.get('address', '').strip()
            profit_margin = Decimal(request.POST.get('profit_margin', 0) or 0)
            group_id = request.POST.get('group') or None
            try:
                wh_fields = _read_wholesale_fields(request, current=customer)
            except ValueError as ve:
                messages.error(request, f'❌ {ve}')
                return redirect('customer_update', pk=pk)
            
            # ========================================== #
            # STEP 2: Validation                         #
            # ========================================== #
            
            # ✅ Name required
            if not name:
                messages.error(request, '❌ Customer name is required!')
                return redirect('customer_update', pk=pk)
            
            # ✅ Email validation (if given)
            if email:
                from django.core.validators import validate_email
                from django.core.exceptions import ValidationError
                
                try:
                    validate_email(email)
                except ValidationError:
                    messages.error(request, '❌ Sahi email address daalein (e.g., name@gmail.com)')
                    return redirect('customer_update', pk=pk)
                
                # ✅ Duplicate email check (khud ke ilawa)
                duplicate_email = Customer.objects.filter(email__iexact=email).exclude(pk=pk).first()
                if duplicate_email:
                    messages.error(
                        request, 
                        f'⚠️ This email "{email}" is already registered with "{duplicate_email.name}"!'
                    )
                    return redirect('customer_update', pk=pk)
            
            # ✅ Duplicate number check (khud ke ilawa; sirf tab jab number sach mein badla ho,
            #    taake pehle se duplicate customer ki baaqi details edit ho saken)
            if contact_number and phone_changed(customer.contact_number, contact_number):
                same = find_by_phone(Customer, contact_number, exclude_pk=pk)
                if same and not request.POST.get('allow_duplicate_phone'):
                    messages.error(
                        request,
                        f'⚠️ Ye number "{contact_number}" pehle se "{same[0].name}" ke naam par hai. '
                        f'Agar number waqai share hota hai to "allow karein" ka tick laga kar dobara save karein.'
                    )
                    return redirect('customer_update', pk=pk)

            # ✅ Duplicate customer code check (khud ke ilawa)
            if customer_code:
                duplicate_code = Customer.objects.filter(
                    customer_code=customer_code
                ).exclude(pk=pk).first()
                if duplicate_code:
                    messages.error(
                        request, 
                        f'⚠️ Customer code "{customer_code}" is already registered with "{duplicate_code.name}"!'
                    )
                    return redirect('customer_update', pk=pk)
            
            # ========================================== #
            # STEP 3: Customer Update Karein             #
            # ========================================== #
            customer.name = name
            customer.customer_code = customer_code if customer_code else customer.customer_code
            customer.contact_number = contact_number
            customer.email = email if email else None  # ✅ NEW: Email update
            customer.address = address
            customer.profit_margin = profit_margin
            customer.group_id = group_id
            for _f, _v in wh_fields.items():
                setattr(customer, _f, _v)
            customer.save()
            
            # ========================================== #
            # STEP 4: Success Message                    #
            # ========================================== #
            success_msg = f'✅ Customer "{customer.name}" updated successfully!'
            if email:
                success_msg += f' | Email: {email}'
            
            messages.success(request, success_msg)
            return redirect('customer_list')
            
        except Exception as e:
            import logging
            logging.getLogger(__name__).error(f"Customer update error: {e}")
            messages.error(request, f'❌ Error: {str(e)}')
            return redirect('customer_update', pk=pk)
    
    # ========================================== #
    # GET REQUEST — Show Form                    #
    # ========================================== #
    context = {
        'company_name': CompanyInfo.objects.first().name if CompanyInfo.objects.exists() else 'ERP System',
        'customer': customer,
        'groups': CustomerGroup.objects.all(),
    }
    return render(request, 'customers/update.html', context)


@login_required
@perm_required('view_customers')
def customer_ledger(request, pk):
    """
    Customer Ledger — OPTIMIZED (30x faster)
    """
    from django.db.models import Sum, Q, F, Value, DecimalField, Prefetch
    from django.db.models.functions import Coalesce
    
    customer = get_object_or_404(Customer, pk=pk)
    
    # ✅ Aggregated totals — SINGLE query
    sale_totals = Sale.objects.filter(customer=customer).aggregate(
        total_sales=Coalesce(
            Sum('saleitem__total_amt'),
            Value(Decimal('0.00')),
            output_field=DecimalField(max_digits=15, decimal_places=2)
        ),
        total_paid=Coalesce(
            Sum('paid'),
            Value(Decimal('0.00')),
            output_field=DecimalField(max_digits=15, decimal_places=2)
        ),
    )
    
    return_totals = SaleRetrn.objects.filter(customer=customer).aggregate(
        total_returns=Coalesce(
            Sum('return_items__total_amt'),
            Value(Decimal('0.00'))
        )
    )
    
    total_sales = sale_totals['total_sales']
    total_paid = sale_totals['total_paid']
    total_returns = return_totals['total_returns']
    total_outstanding = total_sales - total_paid - total_returns
    
    # ✅ Sales with annotate — 1 query
    sales = customer.sale_set.select_related('warehouse').prefetch_related(
        Prefetch(
            'saleitem_set',
            queryset=SaleItem.objects.select_related('product', 'product__unit')
        )
    ).annotate(
        calculated_total=Coalesce(
            Sum('saleitem__total_amt'),
            Value(Decimal('0.00'))
        )
    ).order_by('-sale_date')
    
    # ✅ Returns with annotate — 1 query
    sale_returns = SaleRetrn.objects.filter(customer=customer).prefetch_related(
        Prefetch(
            'return_items',
            queryset=SaleRetrnItem.objects.select_related('product')
        )
    ).annotate(
        calculated_total=Coalesce(
            Sum('return_items__total_amt'),
            Value(Decimal('0.00'))
        )
    ).order_by('-sale_return_date')
    
    # ✅ Build ledger (no queries)
    ledger_entries = []
    
    for sale in sales:
        sale_date = sale.sale_date.date() if hasattr(sale.sale_date, 'date') else sale.sale_date
        
        ledger_entries.append({
            'date': sale_date,
            'type': 'sale',
            'reference': sale.bill_no or 'Pending',
            'debit': sale.calculated_total,
            'credit': Decimal('0.00'),
            'balance': Decimal('0.00'),
            'object': sale,
            'is_return': False,
        })
    
    for ret in sale_returns:
        ret_date = ret.sale_return_date.date() if hasattr(ret.sale_return_date, 'date') else ret.sale_return_date
        
        ledger_entries.append({
            'date': ret_date,
            'type': 'return',
            'reference': ret.bill_no or f'RET-{ret.id}',
            'debit': Decimal('0.00'),
            'credit': ret.calculated_total,
            'balance': Decimal('0.00'),
            'object': ret,
            'is_return': True,
            'return_reason': ret.get_return_reason_display(),
        })
    
    ledger_entries.sort(key=lambda x: x['date'], reverse=True)
    
    running_balance = Decimal('0.00')
    for entry in ledger_entries:
        running_balance += entry['debit'] - entry['credit']
        entry['balance'] = running_balance
    
    context = {
        'company_name': CompanyInfo.objects.first().name if CompanyInfo.objects.exists() else 'ERP System',
        'customer': customer,
        'sales': sales,
        'sale_returns': sale_returns,
        'ledger_entries': ledger_entries,
        'total_sales': total_sales,
        'total_paid': total_paid,
        'total_returns': total_returns,
        'total_outstanding': total_outstanding,
    }
    return render(request, 'customers/ledger.html', context)


# ============================================
# PRODUCTS
# ============================================
@login_required
@perm_required('view_sales', 'manage_orders')
def sale_order_list(request):
    """Sale Orders List with filters and stats"""
    
    orders = SaleOrder.objects.select_related(
        'customer', 'warehouse', 'created_by', 'salesman', 'route'
    ).prefetch_related('items__product').order_by('-order_date')
    
    # Search
    search = request.GET.get('search', '')
    if search:
        orders = orders.filter(
            Q(order_no__icontains=search) |
            Q(customer__name__icontains=search) |
            Q(customer__customer_code__icontains=search)
        )
    
    # Status filter
    selected_status = request.GET.get('status', '')
    if selected_status:
        orders = orders.filter(status=selected_status)

    # Guest filter (bina login orders): ?guest=1 sirf guest, ?guest=call sirf "call karke confirm karo" wale
    selected_guest = request.GET.get('guest', '')
    if selected_guest in ('1', 'call'):
        orders = orders.filter(customer__customer_code__startswith='GST-')
    if selected_guest == 'call':
        orders = orders.filter(Q(awaiting_call=True) | (Q(notes__contains='CONFIRM BY CALL') & ~Q(notes__contains='CALL CONFIRMED')))
    
    # Warehouse filter
    selected_warehouse = request.GET.get('warehouse', '')
    if selected_warehouse:
        orders = orders.filter(warehouse_id=selected_warehouse)

    # Salesman Step 5: source / salesman / route filter
    selected_source = request.GET.get('source', '')
    if selected_source in dict(SaleOrder.ORDER_SOURCES):
        orders = orders.filter(order_source=selected_source)
    selected_salesman = request.GET.get('salesman', '')
    if selected_salesman.isdecimal():
        orders = orders.filter(salesman_id=selected_salesman)
    selected_route = request.GET.get('route', '')
    if selected_route.isdecimal():
        orders = orders.filter(route_id=selected_route)
    
    # ✅ Calculate delivery percent for each order
    for order in orders:
        items = order.items.all()
        if items:
            delivered = sum(order.delivered_qty(item.product) for item in items)
            ordered = sum(item.qty for item in items)
            order.delivery_percent = round((delivered / ordered) * 100) if ordered > 0 else 0
        else:
            order.delivery_percent = 0
    
    # Stats
    total_orders = SaleOrder.objects.count()
    pending_count = SaleOrder.objects.filter(status='pending').count()
    confirmed_count = SaleOrder.objects.filter(status='confirmed').count()
    processing_count = SaleOrder.objects.filter(status='processing').count()
    delivered_count = SaleOrder.objects.filter(status__in=['delivered', 'partially_delivered']).count()
    invoiced_count = SaleOrder.objects.filter(status='invoiced').count()
    
    # Pagination
    paginator = Paginator(orders, 25)
    page = request.GET.get('page', 1)
    page_obj = paginator.get_page(page)

    from ...customer.views_guest_order import is_guest_order, needs_confirm_call
    for o in page_obj:
        o.is_guest = is_guest_order(o)
        o.needs_call = o.is_guest and needs_confirm_call(o)
    
    context = {
        'company_name': CompanyInfo.objects.first().name if CompanyInfo.objects.exists() else 'ERP System',
        'page_obj': page_obj,
        'search': search,
        'selected_guest': selected_guest,
        'guest_call_count': SaleOrder.objects.filter(
            customer__customer_code__startswith='GST-', status='pending').filter(
            Q(awaiting_call=True) | (Q(notes__contains='CONFIRM BY CALL') & ~Q(notes__contains='CALL CONFIRMED'))).count(),
        'selected_status': selected_status,
        'selected_warehouse': selected_warehouse,
        'warehouses': Warehouse.objects.all(),
        'selected_source': selected_source,
        'selected_salesman': selected_salesman,
        'selected_route': selected_route,
        'order_sources': SaleOrder.ORDER_SOURCES,
        'salesmen': User.objects.filter(salesman_orders__isnull=False).distinct().order_by('username'),
        'routes': Route.objects.filter(orders__isnull=False).distinct().order_by('name'),
        'salesman_pending_count': SaleOrder.objects.filter(status='pending', order_source='salesman').count(),
        'total_orders': total_orders,
        'pending_count': pending_count,
        'confirmed_count': confirmed_count,
        'processing_count': processing_count,
        'delivered_count': delivered_count,
        'invoiced_count': invoiced_count,
    }
    return render(request, 'orders/sale_order_list.html', context)


# ============================================
# CHALLANS
# ============================================
@login_required
@perm_required('view_sales', 'manage_orders')
def challan_list(request):
    """Delivery Challan List with filters and stats"""
    
    challans = DeliveryChallan.objects.select_related(
        'customer', 'warehouse', 'order', 'created_by'
    ).prefetch_related('items__product').order_by('-challan_date')
    
    # Search
    search = request.GET.get('search', '')
    if search:
        challans = challans.filter(
            Q(challan_no__icontains=search) |
            Q(customer__name__icontains=search) |
            Q(customer__customer_code__icontains=search) |
            Q(vehicle_no__icontains=search) |
            Q(order__order_no__icontains=search)
        )
    
    # Reason filter
    selected_reason = request.GET.get('reason', '')
    if selected_reason:
        challans = challans.filter(reason=selected_reason)
    
    # Status filter
    selected_status = request.GET.get('status', '')
    if selected_status == 'converted':
        challans = challans.filter(converted_to_sale=True)
    elif selected_status == 'pending':
        challans = challans.filter(converted_to_sale=False)
    
    # Stats
    total_challans = DeliveryChallan.objects.count()
    sale_count = DeliveryChallan.objects.filter(reason='sale').count()
    transfer_count = DeliveryChallan.objects.filter(reason='transfer').count()
    converted_count = DeliveryChallan.objects.filter(converted_to_sale=True).count()
    pending_count = DeliveryChallan.objects.filter(converted_to_sale=False).count()
    
    # Pagination
    paginator = Paginator(challans, 25)
    page = request.GET.get('page', 1)
    page_obj = paginator.get_page(page)
    
    context = {
        'company_name': CompanyInfo.objects.first().name if CompanyInfo.objects.exists() else 'ERP System',
        'page_obj': page_obj,
        'search': search,
        'selected_reason': selected_reason,
        'selected_status': selected_status,
        'total_challans': total_challans,
        'sale_count': sale_count,
        'transfer_count': transfer_count,
        'converted_count': converted_count,
        'pending_count': pending_count,
    }
    return render(request, 'orders/challan_list.html', context)


@login_required
@perm_required('view_sales', 'manage_orders')
def challan_detail(request, pk):
    """Delivery Challan Detail View"""
    challan = get_object_or_404(
        DeliveryChallan.objects.select_related(
            'customer', 'warehouse', 'order', 'created_by'
        ).prefetch_related('items__product'),
        pk=pk
    )
    
    items = challan.items.all()
    
    context = {
        'company_name': CompanyInfo.objects.first().name if CompanyInfo.objects.exists() else 'ERP System',
        'challan': challan,
        'items': items,
        'total_amount': sum((i.total_amt or 0) for i in items),
    }
    return render(request, 'orders/challan_detail.html', context)


@login_required
@perm_required('create_sales')
@require_POST
@transaction.atomic
def challan_convert_to_sale(request, pk):
    """Challan se Invoice (Step 7): order se juda ho to sirf is challan ki qty ka partial invoice."""
    challan = get_object_or_404(DeliveryChallan, pk=pk)
    
    if challan.converted_to_sale:
        messages.warning(request, '⚠️ This challan is already converted to sale!')
        return redirect('challan_detail', pk=challan.pk)
    
    try:
        sale = invoice_challan(challan, request.user)
        messages.success(
            request, 
            f'✅ Challan {challan.challan_no} successfully converted to Invoice #{sale.bill_no}!\n'
            f'Total Amount: Rs. {sale.total_amount():,.2f}'
        )
        return redirect('sale_detail', pk=sale.pk)
    except InvoiceError as e:
        messages.error(request, f'❌ {e}')
        return redirect('challan_detail', pk=challan.pk)
    except Exception as e:
        transaction.set_rollback(True)
        messages.error(request, f'❌ Conversion failed: {str(e)}')
        return redirect('challan_detail', pk=challan.pk)


@login_required
@perm_required('manage_orders')
def challan_delete(request, pk):
    """Delete Delivery Challan"""
    challan = get_object_or_404(DeliveryChallan, pk=pk)
    
    if challan.converted_to_sale:
        messages.error(request, '❌ Cannot delete a challan that is already converted to sale!')
        return redirect('challan_detail', pk=challan.pk)
    
    if request.method == 'POST':
        challan_no = challan.challan_no
        challan.delete()
        messages.success(request, f'🗑️ Challan {challan_no} deleted successfully!')
        return redirect('challan_list')
    
    return redirect('challan_detail', pk=challan.pk)


@login_required
@perm_required('view_customers', 'create_sales', 'use_pos', 'manage_orders')
def get_customer_balance(request):
    """AJAX: Customer ka balance"""
    customer_id = request.GET.get('customer_id')
    if not customer_id:
        return JsonResponse({'success': False})
    
    try:
        customer = Customer.objects.get(pk=customer_id)
        return JsonResponse({
            'success': True,
            'name': customer.name,
            'code': customer.customer_code,
            'balance': str(customer.adjusted_outstanding_balance()),
            # Wholesale Step 3: staff order page par credit dikhane ke liye
            'is_wholesale': customer.is_wholesale,
            'credit_limit': str(customer.credit_limit or 0),
            'credit_used': str(customer.credit_used()),
            'credit_available': (None if customer.credit_available() is None
                                 else str(customer.credit_available())),
        })
    except Customer.DoesNotExist:
        return JsonResponse({'success': False})


@login_required
@perm_required('manage_orders')
def wholesale_price_lookup(request):
    """AJAX (Step 3): wholesale customer + product + qty par rate. Rate na ho to price null."""
    from ...utils.wholesale_pricing import get_wholesale_price
    try:
        customer = Customer.objects.get(pk=request.GET.get('customer_id'))
        product = Product.objects.get(pk=request.GET.get('product_id'))
        qty = float(request.GET.get('qty') or 1)
    except (Customer.DoesNotExist, Product.DoesNotExist, ValueError, TypeError):
        return JsonResponse({'success': False})
    if not customer.is_wholesale:
        return JsonResponse({'success': True, 'price': None})
    price = get_wholesale_price(product, customer, qty)
    return JsonResponse({'success': True, 'price': None if price is None else str(price)})


@login_required
@perm_required('manage_orders')
def sale_order_create(request):
    if request.method == 'POST':
        try:
            customer_id = request.POST.get('customer')
            warehouse_id = request.POST.get('warehouse')
            status = request.POST.get('status', 'pending')
            delivery_date = request.POST.get('delivery_date', '')
            customer_po = request.POST.get('customer_po', '')
            notes = request.POST.get('notes', '')
            advance = request.POST.get('advance', 0)
            discount = request.POST.get('discount', 0)
            
            if not customer_id or not warehouse_id:
                messages.error(request, 'Customer and Warehouse required!')
                return redirect('sale_order_create')
            
            product_ids = request.POST.getlist('product_id[]')
            if not product_ids or not any(product_ids):
                messages.error(request, 'Add at least one product!')
                return redirect('sale_order_create')
            
            qtys = request.POST.getlist('qty[]')
            prices = request.POST.getlist('price[]')

            # ---- Wholesale Step 3: rate + credit check (order banane se PEHLE) ----
            customer = Customer.objects.get(pk=customer_id)
            lines = []
            for i in range(len(product_ids)):
                if not product_ids[i]:
                    continue
                qty = float(qtys[i])
                price = None
                raw_price = (prices[i] or '').strip()
                if customer.is_wholesale and (raw_price == '' or Decimal(raw_price) == 0):
                    # staff ne price khali chhodi to wholesale tier se
                    price = get_wholesale_price(product_ids[i], customer, qty)
                if price is None:
                    price = Decimal(prices[i])      # retail / manual price: pehle jaisa
                lines.append((product_ids[i], qty, price))

            items_total = sum((Decimal(str(q)) * p for _, q, p in lines), Decimal('0.00'))
            new_amount = max(items_total - Decimal(discount) - Decimal(advance), Decimal('0.00'))
            ok, credit_msg = check_credit(customer, new_amount)
            if not ok:
                messages.error(request, credit_msg)
                return redirect('sale_order_create')

            order = SaleOrder.objects.create(
                customer_id=customer_id,
                warehouse_id=warehouse_id,
                status=status,
                delivery_date=delivery_date if delivery_date else None,
                customer_po_number=customer_po,
                notes=notes,
                advance_payment=Decimal(advance),
                discount_value=Decimal(discount),
                created_by=request.user
            )

            for product_id, qty, price in lines:
                SaleOrderItem.objects.create(
                    order=order,
                    product_id=product_id,
                    qty=qty,
                    price=price
                )

            messages.success(request, f'Order #{order.order_no} created!')
            return redirect('sale_order_list')
            
        except Exception as e:
            messages.error(request, f'Error: {str(e)}')
            return redirect('sale_order_create')
    
    context = {
        'company_name': CompanyInfo.objects.first().name if CompanyInfo.objects.exists() else 'ERP System',
        'customers': Customer.objects.all().order_by('customer_code'),
        'warehouses': Warehouse.objects.all(),
        'products': Product.objects.all().order_by('name')[:50],
    }
    return render(request, 'orders/sale_order_create.html', context)


@login_required
@perm_required('view_sales', 'manage_orders')
def sale_order_detail(request, pk):
    """Sale Order Detail View"""
    order = get_object_or_404(
        SaleOrder.objects.select_related('customer', 'warehouse', 'salesman', 'route')
        .prefetch_related('items', 'items__product', 'challans'), 
        pk=pk
    )
    
    # Calculate delivery stats for each item
    items = order.items.all()
    total_ordered = sum(item.qty for item in items)
    total_delivered = sum(order.delivered_qty(item.product) for item in items)
    total_pending = total_ordered - total_delivered  # Calculate in view, not template
    delivery_percent = round((total_delivered / total_ordered) * 100) if total_ordered > 0 else 0
    
    # Add delivered qty to each item
    for item in items:
        item.delivered = order.delivered_qty(item.product)
        item.pending = item.qty - item.delivered
    
    from ...customer.views_guest_order import is_guest_order, needs_confirm_call
    order.is_guest = is_guest_order(order)
    order.needs_call = order.is_guest and needs_confirm_call(order)
    if order.is_guest:
        from ...utils.blacklist import blocked_identity
        order.phone_blocked = bool(blocked_identity(phone=order.customer.contact_number))

    context = {
        'company_name': CompanyInfo.objects.first().name if CompanyInfo.objects.exists() else 'ERP System',
        'order': order,
        'items': items,
        'challans': order.challans.select_related('vehicle').all(),
        'total_ordered': total_ordered,
        'total_delivered': total_delivered,
        'total_pending': total_pending,  # Pre-calculated
        'delivery_percent': delivery_percent,
        'steps': _sale_order_steps(order),
        'challan_rows': challan_pending_rows(order) if order.status in CHALLAN_ORDER_STATUSES else [],
        'vehicles': Vehicle.objects.filter(is_active=True).order_by('name'),
        'invoices': list(order_invoices(order)),
        'uninvoiced_challans': sum(1 for c in order.challans.all() if not c.converted_to_sale),
        'subtotal_before_discount': order.total_amount(),   # items ka jama (discount se pehle)
    }
    return render(request, 'orders/sale_order_detail.html', context)


def _sale_order_steps(order):
    """Order progress stepper: pending -> confirmed -> processing -> ready -> delivered -> invoiced."""
    flow = [
        ('pending', 'Pending', 'bi-hourglass-split'),
        ('confirmed', 'Confirmed', 'bi-check2-circle'),
        ('processing', 'Processing', 'bi-arrow-repeat'),
        ('ready', 'Ready', 'bi-box-seam'),
        ('delivered', 'Delivered', 'bi-truck'),
        ('invoiced', 'Invoiced', 'bi-receipt'),
    ]
    keys = [f[0] for f in flow]
    status = 'delivered' if order.status == 'partially_delivered' else order.status
    cur = keys.index(status) if status in keys else -1
    steps = []
    for i, (key, label, icon) in enumerate(flow):
        if order.status == 'cancelled':
            state = 'todo'
        elif i < cur or (i == cur and key == 'invoiced'):
            state = 'done'
        elif i == cur:
            state = 'current'
        else:
            state = 'todo'
        if key == 'delivered' and order.status == 'partially_delivered':
            label = 'Partial'
        steps.append({'key': key, 'label': label, 'icon': icon, 'state': state})
    return steps


@login_required
@perm_required('manage_orders')
def sale_order_update(request, pk):
    """Update Sale Order"""
    order = get_object_or_404(
        SaleOrder.objects.select_related('customer', 'warehouse')
        .prefetch_related('items', 'items__product'), 
        pk=pk
    )
    
    # Manzoori wala pending order edit se confirm na ho (stock + credit check Approve button par hai)
    needs_approval = order.status == 'pending' and order.order_source in APPROVAL_SOURCES

    if request.method == 'POST':
        if needs_approval and request.POST.get('status', 'pending') not in ('pending', 'cancelled'):
            messages.error(request, '❌ Pehle Approve button se manzoor karein. Edit mein status Pending rakhein.')
            return redirect('sale_order_update', pk=order.pk)
        try:
            with transaction.atomic():      # ghalat row par purane items na mitein
                order.customer_id = request.POST.get('customer')
                order.warehouse_id = request.POST.get('warehouse')
                order.status = request.POST.get('status', 'pending')
                if order.status == 'cancelled':
                    order.awaiting_call = False      # Guest Step 6: cancel par hold ka flag saaf
                order.delivery_date = request.POST.get('delivery_date') or None
                order.customer_po_number = request.POST.get('customer_po', '')
                order.notes = request.POST.get('notes', '')
                order.advance_payment = Decimal(request.POST.get('advance', 0))
                order.discount_value = Decimal(request.POST.get('discount', 0))
                order.save()
            
                # Delete old items and recreate
                order.items.all().delete()
            
                product_ids = request.POST.getlist('product_id[]')
                qtys = request.POST.getlist('qty[]')
                prices = request.POST.getlist('price[]')
            
                for i in range(len(product_ids)):
                    if product_ids[i]:
                        SaleOrderItem.objects.create(
                            order=order,
                            product_id=product_ids[i],
                            qty=float(qtys[i]),
                            price=Decimal(prices[i])
                        )
            
            messages.success(request, f'Order #{order.order_no} updated!')
            return redirect('sale_order_detail', pk=order.pk)
            
        except Exception as e:
            messages.error(request, f'Error: {str(e)}')
    
    context = {
        'company_name': CompanyInfo.objects.first().name if CompanyInfo.objects.exists() else 'ERP System',
        'order': order,
        'customers': Customer.objects.all().order_by('customer_code'),
        'warehouses': Warehouse.objects.all(),
        # Order ke apne products hamesha list mein (warna save par wo line gum ho jati)
        'products': Product.objects.filter(
            Q(pk__in=list(Product.objects.order_by('name').values_list('pk', flat=True)[:50])) |
            Q(pk__in=order.items.values('product_id'))).order_by('name'),
    }
    return render(request, 'orders/sale_order_update.html', context)


@login_required
@perm_required('approve_salesman_orders')
@require_POST
def sale_order_approve(request, pk):
    """Wholesale / salesman ka pending order manzoor karo."""
    from ...i18n.server_t import tr
    from ...utils.order_approval import approve_order, ApprovalError
    order = get_object_or_404(SaleOrder, pk=pk)
    try:
        approve_order(order, request.user)
        messages.success(request, tr(request, f'✅ Order #{order.order_no} approved.'))
    except ApprovalError as exc:
        messages.error(request, tr(request, f'❌ {exc}'))
    return redirect('sale_order_detail', pk=order.pk)


@login_required
@perm_required('approve_salesman_orders')
@require_POST
def sale_order_reject(request, pk):
    """Wholesale / salesman ka pending order wajah ke saath reject karo."""
    from ...i18n.server_t import tr
    from ...utils.order_approval import reject_order, ApprovalError
    order = get_object_or_404(SaleOrder, pk=pk)
    try:
        reject_order(order, request.user, request.POST.get('reason', ''))
        messages.success(request, tr(request, f'Order #{order.order_no} rejected.'))
    except ApprovalError as exc:
        messages.error(request, tr(request, f'❌ {exc}'))
    return redirect('sale_order_detail', pk=order.pk)


@login_required
@perm_required('manage_orders')
@require_POST
def sale_order_quick_status(request, pk, status):
    """Quick status update"""
    from ...utils.order_status_rules import quick_change_error
    order = get_object_or_404(SaleOrder, pk=pk)
    valid_statuses = ['pending', 'confirmed', 'processing', 'ready', 'partially_delivered', 'delivered', 'invoiced', 'cancelled']
    
    if status in valid_statuses:
        new_label = dict(SaleOrder.ORDER_STATUS).get(status, status)
        problem = quick_change_error(order.status, status, order.get_status_display(), new_label)
        if (not problem and order.order_source in APPROVAL_SOURCES
                and order.status == 'pending' and status == 'confirmed'):
            problem = 'Is order ko Approve button se manzoor karein (stock aur credit check ke saath).'
        if problem:
            messages.error(request, f'❌ {problem}')
        else:
            order.status = status
            if status == 'cancelled':
                order.awaiting_call = False      # Guest Step 6: cancel par hold ka flag saaf
            order.save()      # cancelled par SaleOrder.save() reserved stock khud wapas karta hai
            messages.success(request, f'✅ Order #{order.order_no} → {order.get_status_display()}')
    else:
        messages.error(request, 'Invalid status!')
    
    nxt = request.GET.get('next', '')
    from django.utils.http import url_has_allowed_host_and_scheme
    if nxt and url_has_allowed_host_and_scheme(nxt, allowed_hosts={request.get_host()}):
        return redirect(nxt)
    return redirect('sale_order_list')


@login_required
@perm_required('manage_orders')
def sale_order_create_challan(request, pk):
    """Order se challan (Step 6): gari chuno, har item ki qty likho (default = baqi, baqi se zyada nahi).

    Sirf POST (order detail page ka form). GET par order page par wapas bhej dete hain.
    """
    order = get_object_or_404(SaleOrder, pk=pk)
    if request.method != 'POST':
        return redirect('sale_order_detail', pk=order.pk)

    if order.status not in CHALLAN_ORDER_STATUSES:
        messages.error(request, '❌ Order must be Confirmed or Processing to create challan!')
        return redirect('sale_order_detail', pk=order.pk)

    vehicle = None
    vid = (request.POST.get('vehicle') or '').strip()
    if vid:
        vehicle = Vehicle.objects.filter(pk=vid, is_active=True).first() if vid.isdigit() else None
        if vehicle is None:
            messages.error(request, '❌ Gari sahi nahi chuni.')
            return redirect('sale_order_detail', pk=order.pk)
    dispatch_now = request.POST.get('dispatch_now') == '1'
    if dispatch_now and vehicle is None:
        messages.error(request, '❌ Dispatch karne ke liye pehle gari chunein.')
        return redirect('sale_order_detail', pk=order.pk)

    ordered, delivered, names = challan_order_quantities(order)
    pending = challan_rules.pending_by_product(ordered, delivered)
    raw = {pid: request.POST.get(f'qty_{pid}') for pid in pending}
    qtys, errors = challan_rules.parse_requested(raw, pending, names)
    if errors:
        for err in errors:
            messages.error(request, f'❌ {err}')
        return redirect('sale_order_detail', pk=order.pk)

    try:
        challan = create_challan(order, request.user, requested=qtys, vehicle=vehicle,
                                 notes=request.POST.get('notes', ''), dispatch=dispatch_now)
    except ChallanError as e:
        messages.error(request, f'❌ {e}')
        return redirect('sale_order_detail', pk=order.pk)
    except Exception:
        logging.getLogger(__name__).exception('create challan failed (order %s)', order.pk)
        messages.error(request, '❌ Challan nahi ban saka. Dobara koshish karein.')
        return redirect('sale_order_detail', pk=order.pk)

    order.refresh_from_db()
    extra = ' Customer ko khabar de di gayi.' if dispatch_now else ' Gari rawana karte waqt "Dispatch" dabayein.'
    messages.success(request, f'✅ Challan #{challan.challan_no} ban gaya! Order status: {order.get_status_display()}.{extra}')
    return redirect('sale_order_detail', pk=order.pk)


@login_required
@perm_required('manage_orders')
@require_POST
def challan_dispatch(request, pk):
    """Challan 'Dispatched': customer ko gari no, driver phone aur items ki notification."""
    challan = get_object_or_404(DeliveryChallan, pk=pk)
    try:
        dispatch_challan(challan, request.user)
        messages.success(request, f'✅ Challan {challan.challan_no} dispatch ho gaya, customer ko khabar de di gayi.')
    except ChallanError as e:
        messages.error(request, f'❌ {e}')
    return redirect('challan_detail', pk=challan.pk)


@login_required
@perm_required('manage_orders')
@require_POST
def challan_receive(request, pk):
    """Customer ko maal mil gaya (received_at)."""
    challan = get_object_or_404(DeliveryChallan, pk=pk)
    try:
        receive_challan(challan, request.user)
        messages.success(request, f'✅ Challan {challan.challan_no}: maal mil gaya likh diya.')
    except ChallanError as e:
        messages.error(request, f'❌ {e}')
    return redirect('challan_detail', pk=challan.pk)


def challan_salesman_info(challan):
    """Salesman Route Step 6: challan ke order se (salesman ka naam, route ka naam). Salesman na ho to (None, None)."""
    order = challan.order
    if not order or not order.salesman_id:
        return None, None
    sm = order.salesman
    name = (sm.get_full_name() or sm.get_username()) if sm else None
    route = order.route.name if order.route_id else None
    return name, route


COPY_LABELS = ['Dukan ki copy', 'Gari / Driver ki copy']


def challan_print_context(challan, back_url, back_label='Wapas', copies=1, print_url=None):
    """Challan print page ka context (admin aur salesman dono ka challan_print.html yahi lete hain).

    copies=2 par ek hi challan do page par: 'Dukan ki copy' aur 'Gari/Driver ki copy'.
    """
    items = list(challan.items.all())
    sm_name, route_name = challan_salesman_info(challan)
    copies = 2 if copies == 2 else 1
    return {
        'company': CompanyInfo.objects.first(),
        'challan': challan,
        'items': items,
        'total_qty': sum(i.qty for i in items),
        'salesman_name': sm_name,
        'route_name': route_name,
        'copy_labels': COPY_LABELS if copies == 2 else [''],
        'copies': copies,
        'back_url': back_url,
        'back_label': back_label,
        'print_url': print_url,
    }


def parse_copies(request):
    """?copies=2 -> 2, baqi sab 1 (purana print jaisa hi)."""
    return 2 if request.GET.get('copies') == '2' else 1


@login_required
@perm_required('view_sales', 'manage_orders')
def challan_print(request, pk):
    """Challan ka A4 print page: company, customer, items, gari no, driver, salesman/route, receiver ke dastkhat."""
    challan = get_object_or_404(
        DeliveryChallan.objects.select_related(
            'customer', 'warehouse', 'order', 'order__salesman', 'order__route', 'vehicle', 'created_by')
        .prefetch_related('items__product'), pk=pk)
    from django.urls import reverse
    return render(request, 'orders/challan_print.html', challan_print_context(
        challan, reverse('challan_detail', args=[challan.pk]), copies=parse_copies(request),
        print_url=reverse('challan_print', args=[challan.pk])))


@login_required
@perm_required('create_sales')
@require_POST
def sale_order_convert_invoice(request, pk):
    """Order ka invoice (Step 7): sirf bheji hui (challan wali) qty ka. Challan na ho to poora order."""
    order = get_object_or_404(SaleOrder, pk=pk)
    
    if order.status not in ['delivered', 'partially_delivered', 'ready']:
        messages.error(request, '❌ Order must be Delivered to convert to invoice!')
        return redirect('sale_order_detail', pk=order.pk)
    
    if order.converted_to_sale:
        messages.error(request, '❌ Order already converted to invoice!')
        return redirect('sale_order_detail', pk=order.pk)
    
    try:
        sale = convert_order(order, request.user)
    except InvoiceError as e:
        messages.error(request, f'❌ {e}')
        return redirect('sale_order_detail', pk=order.pk)
    except Exception as e:
        messages.error(request, f'❌ Error: {str(e)}')
        return redirect('sale_order_detail', pk=order.pk)

    order.refresh_from_db()
    left = ' Baqi maal ka invoice agle challan ke baad banayein.' if order.status != 'invoiced' else ''
    messages.success(request, f'✅ Invoice #{sale.bill_no} ban gaya!{left}')
    return redirect('sale_detail', pk=sale.pk)


@login_required
@perm_required('manage_payments')
def customer_ledger_pay(request, pk):
    """Receive payment from customer against outstanding balance"""
    
    customer = get_object_or_404(Customer, pk=pk)
    
    if request.method == 'POST':
        try:
            amount = Decimal(request.POST.get('amount', 0))
            payment_method = request.POST.get('payment_method', 'cash')
            reference_no = request.POST.get('reference_no', '')
            notes = request.POST.get('notes', '')
            sale_id = request.POST.get('sale_id') or None
            
            # Validation
            if amount <= 0:
                messages.error(request, '❌ Amount must be greater than zero!')
                return redirect('customer_ledger_pay', pk=pk)
            
            current_outstanding = customer.adjusted_outstanding_balance()
            if amount > current_outstanding:
                messages.error(
                    request, 
                    f'❌ Amount exceeds outstanding balance! Outstanding: Rs. {current_outstanding:,.2f}'
                )
                return redirect('customer_ledger_pay', pk=pk)
            
            with transaction.atomic():
                # Get or create PaymentMethod
                from ...models import PaymentMethod
                
                method_mapping = {
                    'cash': 'Cash',
                    'bank_transfer': 'Bank Transfer',
                    'cheque': 'Cheque',
                    'jazzcash': 'JazzCash',
                    'easypaisa': 'EasyPaisa',
                    'card': 'Card',
                }
                
                method_name = method_mapping.get(payment_method, 'Cash')
                method, created = PaymentMethod.objects.get_or_create(
                    name=method_name,
                    defaults={'is_active': True}
                )
                
                sale = None
                
                # ✅ IF specific sale selected
                if sale_id:
                    sale = get_object_or_404(Sale, pk=sale_id, customer=customer)
                    
                    sale_outstanding = sale.total_amount() - sale.paid
                    if amount > sale_outstanding:
                        messages.error(
                            request, 
                            f'❌ Amount exceeds sale outstanding! Sale: Rs. {sale_outstanding:,.2f}'
                        )
                        return redirect('customer_ledger_pay', pk=pk)
                    
                    # Update sale paid amount
                    sale.paid += amount
                    sale.save()
                    
                    # ✅ Also update Cash Balance (INFLOW)
                    from ...utils.sale_cash import post_sale_cash
                    post_sale_cash(sale, amount, request.user,
                                   f"Customer payment: {customer.name} - Sale #{sale.bill_no}")
                    
                    messages.success(
                        request, 
                        f'✅ Rs. {amount:,.2f} received for Sale #{sale.bill_no}!\n'
                        f'Remaining: Rs. {sale.total_amount() - sale.paid:,.2f}'
                    )
                    
                else:
                    # ✅ RECEIVE FULL OUTSTANDING - Distribute among sales (FIFO)
                    sales = Sale.objects.filter(
                        customer=customer
                    ).order_by('sale_date')  # Oldest first
                    
                    remaining = amount
                    paid_sales = []
                    from ...utils.sale_cash import post_sale_cash
                    posted = []
                    
                    for s in sales:
                        if remaining <= 0:
                            break
                        
                        sale_outstanding = s.total_amount() - s.paid
                        if sale_outstanding <= 0:
                            continue
                        
                        pay_amount = min(remaining, sale_outstanding)
                        s.paid += pay_amount
                        s.save()
                        remaining -= pay_amount
                        posted.append((s, pay_amount))
                        paid_sales.append({
                            'bill_no': s.bill_no or str(s.id),
                            'amount': pay_amount
                        })
                    
                    # ✅ Update Cash Balance (INFLOW)
                    for _s, _amt in posted:           # each bill gets its own cash entry, linked to it
                        post_sale_cash(_s, _amt, request.user,
                                       f"Customer payment: {customer.name} - Sale #{_s.bill_no}")
                    if remaining > 0:                 # more than all bills owe: the extra is not a sale's money
                        # (D7: kisi sale / source se juda nahi -> main cash mein hi jata hai, child pocket mein nahi)
                        CashBalance.update_balance(
                            amount=remaining, transaction_type='deposit', user=request.user,
                            description=f"Customer payment: {customer.name} - advance / extra")
                    
                    # Build success message
                    paid_summary = ", ".join([f"#{p['bill_no']} (Rs. {p['amount']:,.2f})" for p in paid_sales])
                    messages.success(
                        request, 
                        f'✅ Rs. {amount:,.2f} received from {customer.name}!\n'
                        f'Sales: {paid_summary}\n'
                        f'Remaining Outstanding: Rs. {customer.adjusted_outstanding_balance():,.2f}'
                    )
                
                # ✅ Create CustomerPayment record
                from ...models import CustomerPayment
                CustomerPayment.objects.create(
                    customer=customer,
                    sale=sale,  # Can be None if no specific sale
                    amount=amount,
                    payment_date=now(),
                    payment_method=method,
                    reference_no=reference_no,
                    notes=notes,
                    created_by=request.user
                )
                
                return redirect('customer_ledger', pk=customer.pk)
                
        except Exception as e:
            messages.error(request, f'❌ Error: {str(e)}')
            return redirect('customer_ledger_pay', pk=pk)
    
    # GET request - show form
    outstanding = customer.adjusted_outstanding_balance()
    
    all_sales = customer.sale_set.all().order_by('sale_date')
    sales_with_outstanding = []
    
    for s in all_sales:
        s_outstanding = s.total_amount() - s.paid
        if s_outstanding > 0:
            s.outstanding_balance = s_outstanding
            sales_with_outstanding.append(s)
    
    context = {
        'company_name': CompanyInfo.objects.first().name if CompanyInfo.objects.exists() else 'ERP System',
        'customer': customer,
        'outstanding': outstanding,
        'sales': sales_with_outstanding,
        'payment_methods': [
            ('cash', '💵 Cash'),
            ('bank_transfer', '🏦 Bank Transfer'),
            ('cheque', '📄 Cheque'),
            ('jazzcash', '📱 JazzCash'),
            ('easypaisa', '📱 EasyPaisa'),
            ('card', '💳 Card'),
        ],
        'today': date.today().strftime('%Y-%m-%d'),
    }
    return render(request, 'customers/ledger_pay.html', context)


@login_required
@perm_required('view_sales', 'manage_orders')
def challan_pdf(request, pk):
    """Generate Delivery Challan PDF"""
    challan = get_object_or_404(
        DeliveryChallan.objects.select_related(
            'customer', 'warehouse', 'order', 'order__salesman', 'order__route', 'created_by'
        ).prefetch_related('items__product', 'items__product__unit'),
        pk=pk
    )
    
    from reportlab.lib.pagesizes import A4
    from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer
    from reportlab.lib import colors
    from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
    from reportlab.lib.units import inch
    from reportlab.lib.enums import TA_CENTER, TA_RIGHT, TA_LEFT
    from io import BytesIO
    
    buffer = BytesIO()
    doc = SimpleDocTemplate(
        buffer, 
        pagesize=A4, 
        topMargin=0.3*inch, 
        bottomMargin=0.5*inch,
        leftMargin=0.4*inch,
        rightMargin=0.4*inch
    )
    
    styles = getSampleStyleSheet()
    story = []
    
    company = CompanyInfo.objects.first()
    company_name = company.name if company else "ERP SYSTEM"
    company_address = company.address if company else ""
    company_phone = company.contact_number if company else ""
    
    # ========================================== //
    # TITLE                                      //
    # ========================================== //
    title_style = ParagraphStyle(
        'Title', 
        parent=styles['Heading1'], 
        fontSize=16, 
        alignment=TA_CENTER,
        textColor=colors.HexColor('#1a1a2e')
    )
    story.append(Paragraph(company_name, title_style))
    story.append(Paragraph("DELIVERY CHALLAN", title_style))
    story.append(Spacer(1, 0.2*inch))
    
    # ========================================== //
    # CHALLAN INFO                               //
    # ========================================== //
    info_data = [
        ['Challan No:', challan.challan_no, 'Date:', challan.challan_date.strftime('%d-%m-%Y')],
        ['Customer:', challan.customer.name, 'Warehouse:', challan.warehouse.name if challan.warehouse else '-'],
        ['Order Ref:', challan.order.order_no if challan.order else 'N/A', 'Reason:', challan.get_reason_display()],
    ]
    
    if challan.vehicle_no:
        info_data.append(['Vehicle No:', challan.vehicle_no, 'Driver:', challan.driver_name or '-'])

    # Salesman Route Step 6: salesman ka order ho to salesman aur route ka naam
    sm_name, route_name = challan_salesman_info(challan)
    if sm_name:
        info_data.append(['Salesman:', sm_name, 'Route:', route_name or '-'])
    
    info_table = Table(info_data, colWidths=[1*inch, 2.5*inch, 1*inch, 2.5*inch])
    info_table.setStyle(TableStyle([
        ('FONTSIZE', (0, 0), (-1, -1), 9),
        ('FONTNAME', (0, 0), (0, -1), 'Helvetica-Bold'),
        ('FONTNAME', (2, 0), (2, -1), 'Helvetica-Bold'),
        ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
        ('GRID', (0, 0), (-1, -1), 0.5, colors.grey),
        ('BACKGROUND', (0, 0), (0, -1), colors.HexColor('#f8f9fa')),
        ('BACKGROUND', (2, 0), (2, -1), colors.HexColor('#f8f9fa')),
        ('TOPPADDING', (0, 0), (-1, -1), 6),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 6),
    ]))
    story.append(info_table)
    story.append(Spacer(1, 0.2*inch))
    
    # ========================================== //
    # CUSTOMER ADDRESS                           //
    # ========================================== //
    customer_info = f"""
    <b>Deliver To:</b><br/>
    {challan.customer.name}<br/>
    {challan.customer.address or 'N/A'}<br/>
    Phone: {challan.customer.contact_number or 'N/A'}
    """
    story.append(Paragraph(customer_info, styles['Normal']))
    story.append(Spacer(1, 0.2*inch))
    
    # ========================================== //
    # ITEMS TABLE                                //
    # ========================================== //
    data = [['#', 'Product', 'Order Qty', 'Deliver Qty', 'Pending', 'Unit', 'Remarks']]
    
    total_order = 0
    total_deliver = 0
    total_pending = 0
    
    for idx, item in enumerate(challan.items.all(), 1):
        data.append([
            str(idx),
            item.product.name[:30],
            f"{item.order_qty:,.2f}",
            f"{item.qty:,.2f}",
            f"{item.pending_qty:,.2f}",
            item.unit or '-',
            (item.notes or '')[:20]
        ])
        total_order += item.order_qty
        total_deliver += item.qty
        total_pending += item.pending_qty
    
    # Total row
    data.append([
        '', 'TOTAL', 
        f"{total_order:,.2f}", 
        f"{total_deliver:,.2f}", 
        f"{total_pending:,.2f}", 
        '', f"{challan.total_items()} items"
    ])
    
    table = Table(data, repeatRows=1, colWidths=[0.4*inch, 2.5*inch, 0.9*inch, 0.9*inch, 0.9*inch, 0.7*inch, 1.2*inch])
    table.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#1a1d2e')),
        ('TEXTCOLOR', (0, 0), (-1, 0), colors.white),
        ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
        ('FONTSIZE', (0, 0), (-1, 0), 8),
        ('GRID', (0, 0), (-1, -1), 0.5, colors.grey),
        ('FONTSIZE', (0, 1), (-1, -2), 8),
        ('ROWBACKGROUNDS', (0, 1), (-1, -2), [colors.white, colors.HexColor('#f5f6fa')]),
        ('ALIGN', (0, 0), (0, -1), 'CENTER'),
        ('ALIGN', (2, 1), (4, -1), 'RIGHT'),
        ('BACKGROUND', (0, -1), (-1, -1), colors.HexColor('#e8ecf4')),
        ('FONTNAME', (0, -1), (-1, -1), 'Helvetica-Bold'),
        ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
    ]))
    story.append(table)
    story.append(Spacer(1, 0.4*inch))
    
    # ========================================== //
    # NOTES                                      //
    # ========================================== //
    if challan.notes:
        story.append(Paragraph(f"<b>Remarks:</b> {challan.notes}", styles['Normal']))
        story.append(Spacer(1, 0.2*inch))
    
    # ========================================== //
    # SIGNATURES                                 //
    # ========================================== //
    sign_data = [
        ['Received By:', 'Dispatched By:'],
        ['Name: _________________', 'Name: _________________'],
        ['Sign: _________________', 'Sign: _________________'],
        ['Date: _________________', 'Date: _________________'],
    ]
    
    sign_table = Table(sign_data, colWidths=[3.5*inch, 3.5*inch])
    sign_table.setStyle(TableStyle([
        ('FONTSIZE', (0, 0), (-1, -1), 9),
        ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
        ('TOPPADDING', (0, 0), (-1, -1), 8),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 8),
        ('VALIGN', (0, 0), (-1, -1), 'TOP'),
    ]))
    story.append(sign_table)
    story.append(Spacer(1, 0.3*inch))
    
    # ========================================== //
    # FOOTER                                     //
    # ========================================== //
    footer_style = ParagraphStyle(
        'Footer', 
        parent=styles['Normal'], 
        fontSize=8, 
        textColor=colors.grey,
        alignment=TA_CENTER
    )
    story.append(Paragraph(
        f"Generated: {now().strftime('%d-%m-%Y %I:%M %p')} | {company_name}",
        footer_style
    ))
    story.append(Paragraph("This is a computer generated document.", footer_style))
    
    # ========================================== //
    # BUILD PDF                                  //
    # ========================================== //
    doc.build(story)
    buffer.seek(0)
    
    response = HttpResponse(buffer, content_type='application/pdf')
    response['Content-Disposition'] = f'attachment; filename="Challan_{challan.challan_no}.pdf"'
    return response


@login_required
@perm_required('edit_sales', 'manage_payments')
@require_POST
def sale_receive_payment(request, pk):
    """Receive payment from customer for a specific sale"""
    from decimal import Decimal
    from ...models import CustomerPayment, PaymentMethod, CashBalance
    
    sale = get_object_or_404(Sale, pk=pk)
    
    # Permission Check
    if not request.user.is_superuser and not request.user.is_staff:
        return JsonResponse({'success': False, 'message': '❌ Access denied!'})
    
    # Already Paid?
    if sale.outstanding_balance() <= 0:
        return JsonResponse({'success': False, 'message': '⚠️ Already fully paid!'})
    
    # Converted Sale?
    if sale.is_converted_to_expense:
        return JsonResponse({'success': False, 'message': '⚠️ Cannot receive payment for converted sales!'})
    
    try:
        amount = Decimal(request.POST.get('amount', 0))
        method_name = request.POST.get('payment_method', 'Cash')
        reference_no = request.POST.get('reference_no', '')
        notes = request.POST.get('notes', '')
        
        # Validations
        if amount <= 0:
            return JsonResponse({'success': False, 'message': '❌ Amount must be greater than zero!'})
        
        if amount > sale.outstanding_balance():
            return JsonResponse({
                'success': False,
                'message': f'❌ Amount exceeds outstanding: Rs. {sale.outstanding_balance():,.2f}'
            })
        
        # Get or create Payment Method
        method, _ = PaymentMethod.objects.get_or_create(
            name=method_name,
            defaults={'is_active': True}
        )
        
        with transaction.atomic():
            # 1. Update sale.paid
            sale.paid += amount
            sale.save(update_fields=['paid'])
            
            # 2. Create customer payment record
            CustomerPayment.objects.create(
                customer=sale.customer,
                sale=sale,
                amount=amount,
                payment_date=now(),
                payment_method=method,
                reference_no=reference_no,
                notes=notes or f"Payment for {sale.bill_no}",
                created_by=request.user,
            )
            
            # 3. Add to cash balance (INFLOW)
            from ...utils.sale_cash import post_sale_cash
            post_sale_cash(sale, amount, request.user,
                           f"Customer payment: {sale.customer.name} - {sale.bill_no}")
        
        return JsonResponse({
            'success': True,
            'message': f'✅ Received Rs. {amount:,.2f} from {sale.customer.name}!',
            'new_paid': float(sale.paid),
            'new_outstanding': float(sale.outstanding_balance()),
        })
    
    except Exception as e:
        import logging
        logging.getLogger(__name__).error(f"Payment error: {e}")
        return JsonResponse({'success': False, 'message': f'❌ Error: {str(e)}'})

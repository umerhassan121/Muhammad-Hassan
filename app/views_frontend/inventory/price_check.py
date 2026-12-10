"""Workers ke liye price aur stock screen (sirf dekhne ke liye)."""
from django.core.paginator import Paginator
from django.db.models import FloatField, Q, Sum, Value
from django.db.models.functions import Coalesce
from django.shortcuts import render
from django.views.decorators.http import require_GET

from app.models import Product
from app.security.permissions import perm_required


@require_GET
@perm_required('view_products')
def price_check(request):
    q = request.GET.get('q', '').strip()
    products = (Product.objects.filter(is_active=True)
                .select_related('unit')
                .annotate(total_stock=Coalesce(Sum('inventory__stock'), Value(0.0), output_field=FloatField()))
                .order_by('name', 'pk'))
    if q:
        products = products.filter(Q(name__icontains=q) | Q(barcode__icontains=q) | Q(serial_no__icontains=q))
    page = Paginator(products, 30).get_page(request.GET.get('page'))
    return render(request, 'products/price_check.html', {'page': page, 'q': q})

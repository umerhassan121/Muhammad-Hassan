"""Kya order karna hai: kam stock wale maal ki ek list (kuch save nahi hota)."""
import math

from django.db.models import F, FloatField, Sum, Value
from django.db.models.functions import Coalesce
from django.shortcuts import render
from django.views.decorators.http import require_GET

from app.models import Product
from app.security.permissions import perm_required


@require_GET
@perm_required('view_inventory')
def what_to_order(request):
    items = list(Product.objects.filter(is_active=True)
                 .select_related('unit')
                 .annotate(total_stock=Coalesce(Sum('inventory__stock'), Value(0.0), output_field=FloatField()))
                 .filter(total_stock__lt=F('low_stock_threshold'))
                 .order_by('total_stock', 'name'))
    for p in items:
        p.suggest = max(1, math.ceil(p.low_stock_threshold * 2 - p.total_stock))
    return render(request, 'products/what_to_order.html', {'items': items})

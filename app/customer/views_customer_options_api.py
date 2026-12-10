"""Product ke option groups (size / extras) app ke liye."""
from django.http import JsonResponse

from ..models.trade.product_options import ordered_groups
from .views_customer_api import _err, customer_api
from .views_customer_cart import _load_products


@customer_api(['GET'])
def api_product_options(request, profile, pk):
    product = _load_products([pk]).get(pk)
    if product is None:
        return _err('Yeh product nahi mila.', 404)
    return JsonResponse({'ok': True, 'groups': [{
        'name': g.name, 'multiple': g.kind == 'multiple', 'required': g.is_required,
        'max': g.max_select, 'parent': g.parent_option_id,
        'options': [{'id': o.id, 'name': o.name, 'price': float(o.extra_price), 'available': o.is_available}
                    for o in g.options.all()],
    } for g in ordered_groups(product)]})

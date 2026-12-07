from datetime import timedelta
from django.utils import timezone
from app.models import Sale, SaleRetrn
s = Sale.objects.get(pk=1)
r = SaleRetrn.objects.get(pk=1)
print('BEFORE', timezone.localtime(s.sale_date), timezone.localtime(r.sale_return_date))
SaleRetrn.objects.filter(pk=1).update(sale_return_date=s.sale_date + timedelta(minutes=5))
r.refresh_from_db()
print('AFTER ', timezone.localtime(s.sale_date), timezone.localtime(r.sale_return_date))

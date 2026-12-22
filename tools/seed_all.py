"""1,000 TEST_ entries. Sirf 'test' naam wale folder mein chalta hai.  python tools/seed_all.py [ginti]   (pehle: python manage.py migrate)"""
import os
import sys
from datetime import date
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if 'test' not in ROOT.name.lower():
    raise SystemExit(f"Ruk gaya: folder '{ROOT.name}' ke naam mein 'test' nahi. Asli data par kabhi na chalayein.")
sys.path.insert(0, str(ROOT))
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'P1.settings')
import django  # noqa: E402
django.setup()
from django.contrib.auth.models import User  # noqa: E402
from app.models import (Customer, Expense, ExpenseCategory, Product, Purchase, PurchaseItem, Sale,  # noqa: E402
                        SaleItem, Vendor, Warehouse)

N = int(sys.argv[1]) if len(sys.argv) > 1 else 1000
user = User.objects.filter(is_superuser=True).first() or User.objects.create_superuser('TEST_admin', 't@x.com', 'x')
wh = Warehouse.objects.create(name='TEST_wh')
products = [Product.objects.create(name=f'TEST_product {i}') for i in range(N)]
customers = [Customer.objects.create(name=f'TEST_customer {i}', customer_code=f'TEST_C{i}') for i in range(N)]
vendors = [Vendor.objects.create(name=f'TEST_vendor {i}', vendor_code=f'TEST_V{i}') for i in range(N)]
for i in range(N):
    bill = Purchase.objects.create(vendor=vendors[i % 50], warehouse=wh, bill_no=f'TEST_B{i}', created_by=user)
    PurchaseItem.objects.create(purchase=bill, product=products[i], qty=10, price=Decimal('100'))
for i in range(N):
    sale = Sale.objects.create(customer=customers[i % 100], warehouse=wh, bill_no=f'TEST_S{i}', created_by=user)
    SaleItem.objects.create(sale=sale, product=products[i], qty=2, price=Decimal('150'))
cat = ExpenseCategory.objects.create(name='TEST_cat')
for i in range(N):
    Expense.objects.create(category=cat, amount=Decimal('10'), created_by=user, description='TEST_x', expense_date=date.today())
print('seed mukammal', N)

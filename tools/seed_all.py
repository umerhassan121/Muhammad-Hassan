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
from app.customer.views_vendor_portal import _stock_warehouse  # noqa: E402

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

# --- Vendor apni purchase / kharch / profit ---
from app.customer import vendor_books as books  # noqa: E402
from app.models import VendorProfile  # noqa: E402

owner = User.objects.create_user('TEST_vendor_owner', 'v@x.com', 'x')
shop = Vendor.objects.create(name='TEST_shop', vendor_code='TEST_SHOP')
profile = VendorProfile.objects.create(vendor=shop, user=owner, business_name='TEST_shop', is_approved=True)
own = [Product.objects.create(name=f'TEST_item {i}', vendor=shop, price=Decimal('200'), approval_status='approved')
       for i in range(N)]
for i in range(N):
    books.add_purchase(profile, owner, own[i].pk, f'TEST_supplier {i % 20}', '10', '100')
for i in range(N):
    sale = Sale.objects.create(customer=customers[i % 100], warehouse=_stock_warehouse(), bill_no=f'TEST_VS{i}', created_by=user)
    SaleItem.objects.create(sale=sale, product=own[i], qty=2, price=Decimal('200'))
for i in range(N):
    books.add_expense(profile, owner, 'rent', '10')
print('seed mukammal', N)

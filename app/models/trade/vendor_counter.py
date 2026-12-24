"""Vendor counter (dukaan) sale. Alag tables: shop ke Sale / cash ledger / commission se koi talluq nahi."""
from decimal import Decimal

from django.db import models


class VendorCounterCustomer(models.Model):
    vendor = models.ForeignKey('Vendor', on_delete=models.CASCADE, related_name='counter_customers')
    name = models.CharField(max_length=100)
    phone = models.CharField(max_length=20, blank=True, default='')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['name', 'id']


class VendorCounterSale(models.Model):
    PAYMENTS = [('cash', 'Cash'), ('online', 'Online'), ('udhaar', 'Udhaar')]

    vendor = models.ForeignKey('Vendor', on_delete=models.CASCADE, related_name='counter_sales')
    profile = models.ForeignKey('VendorProfile', on_delete=models.CASCADE, related_name='counter_sales')
    staff = models.ForeignKey('VendorStaff', null=True, blank=True, on_delete=models.SET_NULL, related_name='+')
    customer = models.ForeignKey(VendorCounterCustomer, null=True, blank=True, on_delete=models.PROTECT,
                                 related_name='sales')
    sale_no = models.PositiveIntegerField()
    client_uuid = models.UUIDField()
    payment_method = models.CharField(max_length=10, choices=PAYMENTS, default='cash')
    discount = models.DecimalField(max_digits=15, decimal_places=2, default=Decimal('0'))
    total = models.DecimalField(max_digits=15, decimal_places=2)
    paid = models.DecimalField(max_digits=15, decimal_places=2)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    cancelled_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ['-id']
        constraints = [
            models.UniqueConstraint(fields=['vendor', 'client_uuid'], name='vcsale_vendor_uuid'),
            models.UniqueConstraint(fields=['vendor', 'sale_no'], name='vcsale_vendor_no'),
        ]


class VendorCounterSaleItem(models.Model):
    sale = models.ForeignKey(VendorCounterSale, on_delete=models.CASCADE, related_name='items')
    product = models.ForeignKey('Product', on_delete=models.PROTECT, related_name='+')
    name = models.CharField(max_length=255)
    qty = models.FloatField()
    price = models.DecimalField(max_digits=10, decimal_places=2)
    total = models.DecimalField(max_digits=15, decimal_places=2)
    cost = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)
    batches = models.JSONField(default=list, blank=True)  # [[batch_id, qty]] - cancel par wapsi ke liye


class VendorCounterPayment(models.Model):
    customer = models.ForeignKey(VendorCounterCustomer, on_delete=models.PROTECT, related_name='payments')
    amount = models.DecimalField(max_digits=15, decimal_places=2)
    client_uuid = models.UUIDField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=['customer', 'client_uuid'], name='vcpay_customer_uuid')]


class VendorCounterReturn(models.Model):
    """Counter sale ki wapsi (poori ya kuch items). Asal sale record nahi badalta."""
    vendor = models.ForeignKey('Vendor', on_delete=models.CASCADE, related_name='counter_returns')
    sale = models.ForeignKey(VendorCounterSale, on_delete=models.CASCADE, related_name='returns')
    return_no = models.PositiveIntegerField()
    client_uuid = models.UUIDField()
    method = models.CharField(max_length=10, default='cash')       # cash / online
    reason = models.CharField(max_length=100)
    total = models.DecimalField(max_digits=15, decimal_places=2)
    credit = models.DecimalField(max_digits=15, decimal_places=2, default=Decimal('0'))  # udhaar se kata
    items = models.JSONField(default=list)  # [{item_id, product_id, name, qty, amount, cost}]
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ['-id']
        constraints = [
            models.UniqueConstraint(fields=['vendor', 'client_uuid'], name='counter_return_uuid_once'),
            models.UniqueConstraint(fields=['vendor', 'return_no'], name='counter_return_no_once'),
        ]

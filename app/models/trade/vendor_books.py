"""Vendor ki apni khareed (purchase) ka record. Additive: nayi table, purani koi table nahi badli.

`unit_cost` vendor ki asli khareed qeemat hai. StockBatch.price se alag hai (woh shop par vendor ka hissa hai).
"""
import uuid
from decimal import Decimal

from django.conf import settings
from django.db import models


class VendorPurchase(models.Model):
    profile = models.ForeignKey('VendorProfile', on_delete=models.CASCADE, related_name='own_purchases')
    product = models.ForeignKey('Product', on_delete=models.SET_NULL, null=True, related_name='vendor_purchases')
    product_name = models.CharField(max_length=200)          # product delete ho jaye to bhi record parha ja sake
    supplier = models.CharField(max_length=100)
    qty = models.DecimalField(max_digits=12, decimal_places=3)
    unit_cost = models.DecimalField(max_digits=12, decimal_places=2)
    purchase_date = models.DateField()
    note = models.CharField(max_length=200, blank=True, default='')
    request_key = models.CharField(max_length=64, blank=True, default='')
    bill_key = models.CharField(max_length=64, blank=True, default='')     # ek bill ke items ki mushtarka key
    bill_no = models.CharField(max_length=30, blank=True, default='')      # supplier ka bill number (optional)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, related_name='+')
    created_at = models.DateTimeField(auto_now_add=True)
    cancelled_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ['-purchase_date', '-id']
        indexes = [models.Index(fields=['profile', '-purchase_date'], name='vpurchase_profile_date')]
        constraints = [models.UniqueConstraint(fields=['profile', 'request_key'], name='vpurchase_once',
                                               condition=~models.Q(request_key=''))]

    @property
    def total(self):
        return (self.qty * self.unit_cost).quantize(self.unit_cost)

    @property
    def returned_qty(self):
        """Supplier ko wapas ki hui quantity. List mein prefetch_related('returns') lagayein."""
        return sum((x.qty for x in self.returns.all()), Decimal('0'))

    @property
    def returned_total(self):
        return (self.returned_qty * self.unit_cost).quantize(self.unit_cost)

    @property
    def net_total(self):
        return self.total - self.returned_total


class VendorPurchaseReturn(models.Model):
    """Purchase ke item ki kuch quantity supplier ko wapas. Asal purchase record nahi badalta."""
    profile = models.ForeignKey('VendorProfile', on_delete=models.CASCADE, related_name='own_purchase_returns')
    purchase = models.ForeignKey(VendorPurchase, on_delete=models.CASCADE, related_name='returns')
    qty = models.DecimalField(max_digits=12, decimal_places=3)
    return_date = models.DateField()
    reason = models.CharField(max_length=100, blank=True, default='')
    request_key = models.CharField(max_length=64, blank=True, default='')
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, related_name='+')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['id']
        constraints = [models.UniqueConstraint(fields=['profile', 'request_key'], name='vpreturn_once',
                                               condition=~models.Q(request_key=''))]


class VendorPurchasePayment(models.Model):
    """Vendor ne apne supplier ko bill par jo diya. Sirf record: company cash ko nahi chhoota."""
    profile = models.ForeignKey('VendorProfile', on_delete=models.CASCADE, related_name='own_purchase_payments')
    bill_key = models.CharField(max_length=64)
    amount = models.DecimalField(max_digits=14, decimal_places=2)
    request_key = models.CharField(max_length=64, blank=True, default='')
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, related_name='+')
    created_at = models.DateTimeField(auto_now_add=True)
    cancelled_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        indexes = [models.Index(fields=['profile', 'bill_key'], name='vpayment_profile_bill')]
        constraints = [models.UniqueConstraint(fields=['profile', 'request_key'], name='vpayment_once',
                                               condition=~models.Q(request_key=''))]


class VendorSupplier(models.Model):
    """Vendor ke apne supplier ki detail. Admin ke Vendor model se alag."""
    profile = models.ForeignKey('VendorProfile', on_delete=models.CASCADE, related_name='own_suppliers')
    name = models.CharField(max_length=100)
    phone = models.CharField(max_length=20, blank=True, default='')
    address = models.CharField(max_length=200, blank=True, default='')

    class Meta:
        ordering = ['name']
        constraints = [models.UniqueConstraint(fields=['profile', 'name'], name='vsupplier_once')]


class VendorExpense(models.Model):
    """Vendor ka apna kharch (kiraya, bijli...). Shop ke Expense table se bilkul alag."""
    CATEGORY_CHOICES = [('rent', 'Kiraya'), ('utility', 'Bijli / gas / pani'), ('salary', 'Tankhwah'),
                        ('transport', 'Gaari / transport'), ('packing', 'Packing ka saman'), ('other', 'Doosra')]

    profile = models.ForeignKey('VendorProfile', on_delete=models.CASCADE, related_name='own_expenses')
    category = models.CharField(max_length=10, choices=CATEGORY_CHOICES)
    amount = models.DecimalField(max_digits=12, decimal_places=2)
    expense_date = models.DateField()
    note = models.CharField(max_length=200, blank=True, default='')
    request_key = models.CharField(max_length=64, blank=True, default='')
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, related_name='+')
    created_at = models.DateTimeField(auto_now_add=True)
    cancelled_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ['-expense_date', '-id']
        indexes = [models.Index(fields=['profile', '-expense_date'], name='vexpense_profile_date')]
        constraints = [models.UniqueConstraint(fields=['profile', 'request_key'], name='vexpense_once',
                                               condition=~models.Q(request_key=''))]


def _bill_photo_path(instance, filename):
    # naam andaze se na mile (media URL khula hota hai)
    return f'vendor_bills/{uuid.uuid4().hex}.jpg'


class VendorPurchaseBillPhoto(models.Model):
    """Supplier ke bill ki photo, har bill_key par ek."""
    profile = models.ForeignKey('VendorProfile', on_delete=models.CASCADE, related_name='bill_photos')
    bill_key = models.CharField(max_length=64)
    image = models.FileField(upload_to=_bill_photo_path)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=['profile', 'bill_key'], name='vbillphoto_once')]

"""Models: trade/customers (split from the former sales.py)."""
from django.db import models
from app.security.field_crypto import EncryptedCharField, EncryptedTextField
from decimal import Decimal
from django.utils.timezone import now
from django.db.models import Sum
from django.contrib.auth.models import User
from django.utils.translation import gettext_lazy as _

                               # ( Sale Part )
# CustomerGroup model to group customers together
class CustomerGroup(models.Model):
    name = models.CharField(max_length=20, unique=True)
    description = models.TextField(null=True, blank=True)

    def total_outstanding_balance(self):
        return sum(customer.adjusted_outstanding_balance() for customer in self.customers.all())

    class Meta:
        verbose_name_plural = '2.1 Customer Groups'

    def __str__(self):
        return self.name


# Customer model to store customer 
class Customer(models.Model):
    customer_code = models.CharField(
        max_length=50, 
        unique=True, 
        null=True,          # ✅ Temporarily allow null for the migration
        blank=True,         # ✅ Temporarily allow blank in the form
        verbose_name=_("Customer Code"),
        help_text="Enter unique customer code manually (e.g., CUS-001, WALKIN)"
    )
    name = models.CharField(max_length=100)
    contact_number = models.CharField(max_length=15, null=True, blank=True)
    
    
    # ✅ ADD THIS LINE
    email = models.EmailField(max_length=100, blank=True, null=True, verbose_name="Email")
   
    ref_name_1 = models.CharField(max_length=100, null=True, blank=True)
    ref_contact_number_1 = models.CharField(max_length=15, null=True, blank=True)
    ref_name_2 = models.CharField(max_length=100, null=True, blank=True)
    ref_contact_number_2 = models.CharField(max_length=15, null=True, blank=True)
    address = EncryptedTextField(null=True, blank=True)
    profit_margin = models.DecimalField(
        max_digits=5, 
        decimal_places=2, 
        default=Decimal('0.00'), 
        help_text="Set profit margin percentage (e.g., 20.00 for 20%)"
    )
    group = models.ForeignKey(
        'CustomerGroup', 
        on_delete=models.SET_NULL, 
        null=True, 
        blank=True, 
        related_name='customers'
    )

    # ---- Wholesale (chhoti dukan) ----
    CUSTOMER_TYPES = [
        ('retail', 'Retail'),
        ('wholesale', 'Wholesale'),
    ]
    customer_type = models.CharField(
        max_length=10, choices=CUSTOMER_TYPES, default='retail', verbose_name="Customer Type")
    shop_name = models.CharField(max_length=100, blank=True, default='', verbose_name="Shop Name")
    credit_limit = models.DecimalField(
        max_digits=15, decimal_places=2, default=Decimal('0.00'), verbose_name="Credit Limit",
        help_text="Udhaar ki hadd (Rs). 0 = koi hadd nahi")
    credit_days = models.PositiveIntegerField(
        default=0, verbose_name="Credit Days",
        help_text="Invoice ki payment ki muddat (din). 0 = foran")
    # Dukan ki asal jagah (admin save karta hai). Customer ki apni portal location (latitude/longitude) se alag,
    # kyunke wo har baar customer ke phone ki maujooda jagah se badal jati hai. Salesman GPS check-in isi se naapta hai.
    shop_lat = models.FloatField(null=True, blank=True, verbose_name="Shop latitude")
    shop_lng = models.FloatField(null=True, blank=True, verbose_name="Shop longitude")
    shop_location_at = models.DateTimeField(null=True, blank=True)

    # Ye orders abhi invoice nahi hue, is liye unki raqam bhi customer ki credit mein ginti hai
    OPEN_ORDER_STATUSES = ('pending', 'confirmed', 'processing', 'ready', 'partially_delivered', 'delivered')

    class Meta:
        verbose_name_plural = '2. Customers'
        indexes = [
            models.Index(fields=['customer_code']),
            models.Index(fields=['name']),
            models.Index(fields=['group']),
        ]

    def __str__(self):
        if self.customer_code:
            return f"{self.customer_code} - {self.name}"
        return self.name

    def adjusted_outstanding_balance(self):
        # Calculate the total outstanding balance from sales
        total_outstanding = self.sale_set.aggregate(
            total=(Sum('saleitem__total_amt') - Sum('discount_value')) - Sum('paid')
        )['total'] or Decimal('0.0')

        # Calculate the total amount returned in sale returns
        total_returned = SaleRetrn.objects.filter(sale__customer=self).aggregate(
            total_returned=Sum('return_items__total_amt')
        )['total_returned'] or Decimal('0.0')

        # Subtract the returned amount from the outstanding balance
        adjusted_balance = total_outstanding - total_returned

        return adjusted_balance

    @property
    def is_wholesale(self):
        return self.customer_type == 'wholesale'

    @property
    def has_shop_location(self):
        return self.shop_lat is not None and self.shop_lng is not None

    def _invoice_outstanding(self):
        """Invoices (Sale) ka baqi udhaar: items - discount - paid - returns.

        Items, discount aur paid alag alag aggregate hote hain. Ek hi query mein
        Sum('saleitem__total_amt') ke saath Sum('paid') karne se paid/discount har item ki row
        ke hisaab se kayi baar jama ho jate hain (jin sales mein 2+ items hon).
        """
        from .sales import Sale, SaleItem
        from .sale_returns import SaleRetrn
        zero = Decimal('0.00')
        items = SaleItem.objects.filter(sale__customer=self).aggregate(t=Sum('total_amt'))['t'] or zero
        sales = Sale.objects.filter(customer=self).aggregate(d=Sum('discount_value'), p=Sum('paid'))
        returned = SaleRetrn.objects.filter(sale__customer=self).aggregate(
            t=Sum('return_items__total_amt'))['t'] or zero
        return items - (sales['d'] or zero) - (sales['p'] or zero) - returned

    def _open_orders_amount(self):
        """Khule orders (jo abhi invoice nahi hue) ki baqi raqam: items - discount + delivery fee - advance."""
        from .sale_orders import SaleOrder
        zero = Decimal('0.00')
        total = zero
        orders = SaleOrder.objects.filter(
            customer=self, status__in=self.OPEN_ORDER_STATUSES, converted_to_sale__isnull=True,
        ).prefetch_related('items')
        for order in orders:
            amount = (order.total_after_discount() + (order.delivery_fee or zero)
                      - (order.advance_payment or zero))
            if amount > 0:
                total += amount
        return total

    def credit_used(self):
        """Ab tak ki udhaar: invoices ka baqi (minus mein nahi) + khule orders ki raqam."""
        return max(self._invoice_outstanding(), Decimal('0.00')) + self._open_orders_amount()

    def credit_available(self):
        """Bachi hui credit. credit_limit 0 ho (koi hadd nahi) to None; hadd paar ho to 0."""
        limit = self.credit_limit or Decimal('0.00')
        if limit <= 0:
            return None
        return max(limit - self.credit_used(), Decimal('0.00'))

    def save(self, *args, **kwargs):
        # ✅ If customer_code is empty, auto-generate it
        if not self.customer_code:
            last_customer = Customer.objects.exclude(
                customer_code__isnull=True
            ).exclude(
                customer_code=''
            ).order_by('-id').first()
            
            if last_customer and last_customer.customer_code and last_customer.customer_code.startswith('CUS-'):
                try:
                    last_num = int(last_customer.customer_code.split('-')[1])
                    new_num = str(last_num + 1).zfill(4)
                except (ValueError, IndexError):
                    new_num = '0001'
            else:
                new_num = '0001'
            
            self.customer_code = f'CUS-{new_num}'
        
        super().save(*args, **kwargs)


class CustomerPayment(models.Model):
    """Customer payment record - Separate from SalePayment"""
    
    customer = models.ForeignKey('Customer', on_delete=models.CASCADE, related_name='payments')
    sale = models.ForeignKey('Sale', on_delete=models.SET_NULL, null=True, blank=True, related_name='customer_payments')  # ✅ Changed
    amount = models.DecimalField(max_digits=15, decimal_places=2)
    payment_date = models.DateTimeField(default=now)
    payment_method = models.ForeignKey('PaymentMethod', on_delete=models.SET_NULL, null=True)
    reference_no = models.CharField(max_length=100, blank=True, null=True)
    notes = models.TextField(blank=True, null=True)
    created_by = models.ForeignKey(User, on_delete=models.SET_NULL, null=True)
    created_at = models.DateTimeField(auto_now_add=True)
    
    class Meta:
        verbose_name_plural = "Customer Payments"
        ordering = ['-payment_date']
        indexes = [
            models.Index(fields=['customer', 'payment_date']),
            models.Index(fields=['sale']),
        ]
    
    def __str__(self):
        return f"{self.customer.name} - Rs. {self.amount:,.2f} - {self.payment_date.strftime('%d-%m-%Y')}"

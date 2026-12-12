"""Models: trade/sale_orders (split from the former sales.py)."""
from django.db import models
from django.db import transaction
from django.core.exceptions import ValidationError
from decimal import Decimal
from datetime import datetime
from django.utils.timezone import now
from django.db.models import Sum, F, Value
from django.db.models.functions import Greatest
from django.contrib.auth.models import User
from ..inventory.catalog import Product, Warehouse, Inventory
from .customers import Customer
from .sales import SaleItem

# 
class SaleOrder(models.Model):
    ORDER_SOURCES = [
        ('staff', 'Staff'),
        ('retail_portal', 'Retail Portal'),
        ('wholesale_portal', 'Wholesale Portal'),
        ('salesman', 'Salesman'),
    ]
    ORDER_STATUS = [
        ('pending', 'Pending'),
        ('confirmed', 'Confirmed'),
        ('processing', 'Processing'),
        ('ready', 'Ready to Ship'),
        ('partially_delivered', 'Partially Delivered'),  # ✅ New
        ('delivered', 'Delivered'),
        ('invoiced', 'Invoiced'),
        ('cancelled', 'Cancelled'),
    ]
    
    order_no = models.CharField(max_length=20, unique=True, verbose_name="Order Number")
    customer = models.ForeignKey(Customer, on_delete=models.CASCADE, related_name='orders')
    # Offline order: phone ka diya hua id, taake dobara sync par do order na banein
    client_uuid = models.UUIDField(null=True, blank=True, unique=True, editable=False)
    warehouse = models.ForeignKey(Warehouse, on_delete=models.CASCADE, related_name='orders')
    order_date = models.DateTimeField(default=now, verbose_name="Order Date")
    delivery_date = models.DateField(null=True, blank=True, verbose_name="Expected Delivery Date")
    status = models.CharField(max_length=20, choices=ORDER_STATUS, default='pending')
    notes = models.TextField(blank=True, null=True, verbose_name="Order Notes")
    discount_value = models.DecimalField(max_digits=15, decimal_places=2, default=Decimal('0.00'))
    advance_payment = models.DecimalField(max_digits=15, decimal_places=2, default=Decimal('0.00'), verbose_name="Advance Payment")
    created_by = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, editable=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    customer_po_number = models.CharField(
    max_length=50,
    blank=True,
    null=True,
    verbose_name="Customer PO Number",
    help_text="Purchase Order number in the customer system"
)
    converted_to_sale = models.ForeignKey('Sale', on_delete=models.SET_NULL, null=True, blank=True, related_name='converted_from_order')

    # ---- Multi-vendor (shop page par store ke order) ----
    vendor = models.ForeignKey(
        'Vendor', on_delete=models.SET_NULL, null=True, blank=True,
        related_name='portal_sale_orders', verbose_name="Store (Vendor)",
        help_text="Khali = shop ka apna order. Bhara = is store ke dashboard par dikhega."
    )
    delivery_fee = models.DecimalField(max_digits=10, decimal_places=2, default=Decimal('0.00'))
    coupon_code = models.CharField(max_length=30, blank=True, default='')
    gst_amount = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal('0.00'),
                                     help_text="Total mein shamil GST (qeematein tax-inclusive hain)")
    payment_method = models.CharField(max_length=20, blank=True, default='')
    # Offers: wallet se ada hui raqam (cash due = total - wallet) aur Pro se maaf hui delivery fee
    wallet_paid = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal('0.00'))
    pro_delivery_waived = models.DecimalField(max_digits=10, decimal_places=2, default=Decimal('0.00'))
    prep_minutes = models.PositiveSmallIntegerField(
        null=True, blank=True, help_text="Vendor accept karte waqt batata hai: tayyar hone mein kitne minute")
    reject_reason = models.CharField(max_length=200, blank=True, default='')
    scheduled_for = models.DateTimeField(
        null=True, blank=True, db_index=True,
        help_text="Customer ne order baad ke waqt ke liye rakha (khali = jaldi se jaldi)")
    vendor_responded_at = models.DateTimeField(null=True, blank=True)
    # Vendor performance dashboard: accept / ready ka asal waqt (vendor_responded_at har action par badal jata hai)
    accepted_at = models.DateTimeField(null=True, blank=True)
    ready_at = models.DateTimeField(null=True, blank=True)
    delivery_lat = models.DecimalField(max_digits=10, decimal_places=7, null=True, blank=True)
    delivery_lng = models.DecimalField(max_digits=10, decimal_places=7, null=True, blank=True)
    # Order ke waqt ka address (customer profile baad mein badle to bhi is order ka address wahi rahe)
    delivery_address = models.TextField(blank=True, default='', verbose_name="Delivery Address")
    # ---- Bari gari (bike se na ho sakne wale bhaari order): store kiraya khud likhta hai, customer manzoor karta hai ----
    big_vehicle_state = models.CharField(
        max_length=10, blank=True, default='',
        help_text="'' = aam order | proposed = customer ki manzoori baqi | approved | declined")
    big_vehicle_type = models.CharField(max_length=60, blank=True, default='')
    big_vehicle_fee = models.DecimalField(max_digits=10, decimal_places=2, default=Decimal('0.00'))
    big_vehicle_note = models.CharField(max_length=200, blank=True, default='')
    big_vehicle_driver_phone = models.CharField(max_length=20, blank=True, default='')
    vehicle_no = models.CharField(max_length=30, null=True, blank=True, verbose_name="Big vehicle number")
    big_vehicle_proposed_at = models.DateTimeField(null=True, blank=True)
    # Store ne list se online gari chuni ho to wo driver (khali = store ne gari manually likhi)
    big_vehicle_driver = models.ForeignKey(
        'RiderProfile', null=True, blank=True, on_delete=models.SET_NULL, related_name='big_vehicle_jobs')
    # Chuni hui gari ka jawab: '' = manual / koi driver nahi | pending = driver ke jawab ka intezar | accepted
    big_vehicle_driver_state = models.CharField(max_length=10, blank=True, default='')
    
    # ---- Wholesale Step 4: order kahan se aaya aur kis ne manzoor kiya ----
    order_source = models.CharField(max_length=20, choices=ORDER_SOURCES, default='staff', db_index=True)
    approved_by = models.ForeignKey(User, null=True, blank=True, on_delete=models.SET_NULL, related_name='+')
    approved_at = models.DateTimeField(null=True, blank=True)

    # ---- Salesman Route Step 1: kis salesman ne, kis route se order liya ----
    salesman = models.ForeignKey(User, null=True, blank=True, on_delete=models.SET_NULL, related_name='salesman_orders')
    route = models.ForeignKey('Route', null=True, blank=True, on_delete=models.SET_NULL, related_name='orders')

    # ---- Guest Step 6: bade guest order ka asal hold ----
    # True = admin ke "Call confirmed" tak vendor ko order dikhe hi nahi (list / poll / counts / notification sab band).
    awaiting_call = models.BooleanField(
        default=False, db_index=True,
        help_text="Bade guest order par admin ke call confirm karne tak vendor se chhupa rehta hai")
    call_confirmed_at = models.DateTimeField(
        null=True, blank=True,
        help_text="Admin ne kab call confirm kiya (vendor ke jawab ki ghari yahan se shuru hoti hai)")

    # ✅ NEW field: Client IP (to detect duplicates)
    client_ip = models.GenericIPAddressField(
        null=True, 
        blank=True,
        verbose_name="Client IP"
    )
    
    class Meta:
        verbose_name_plural = '5.0 Sale Orders'
        indexes = [
            models.Index(fields=['order_no']),
            models.Index(fields=['customer']),
            models.Index(fields=['status']),
            models.Index(fields=['customer', 'created_at']),   # ✅ NAYA
            models.Index(fields=['client_ip']),                # ✅ NAYA
            models.Index(fields=['vendor', 'status'], name='app_saleord_vendor__idx'),
        ]
    
    def __str__(self):
        return f"Order #{self.order_no} - {self.customer.name}"
    
    def ship_address(self):
        """Is order ka delivery address (purane orders: customer ka address)."""
        return (self.delivery_address or getattr(self.customer, 'address', '') or '').strip()

    def can_change_address(self):
        """Address sirf tab badal sakta hai jab order abhi pending ho (store ne accept na kiya ho)."""
        return self.status == 'pending'

    def total_amount(self):
        return sum(item.total_amt for item in self.items.all())
    
    def total_after_discount(self):
        return self.total_amount() - self.discount_value
    
    def outstanding_advance(self):
        return self.total_after_discount() - self.advance_payment
    
    def delivered_qty(self, product):
        """Calculate total delivered qty for a product across all challans"""
        from django.db.models import Sum
        total = DeliveryChallanItem.objects.filter(
            challan__order=self,
            product=product
        ).aggregate(total=Sum('qty'))['total']
        return total or 0
    
    def pending_qty(self, product, order_qty):
        """Calculate pending qty"""
        return order_qty - self.delivered_qty(product)
    
    def update_delivery_status(self):
        """Auto-update status based on deliveries"""
        if self.status in ['cancelled', 'invoiced']:
            return
        
        items = self.items.all()
        if not items:
            return
        
        all_delivered = True
        any_delivered = False
        
        for item in items:
            delivered = self.delivered_qty(item.product)
            if delivered > 0:
                any_delivered = True
            if delivered < item.qty:
                all_delivered = False
        
        if all_delivered and any_delivered:
            self.status = 'delivered'
        elif any_delivered and not all_delivered:
            self.status = 'partially_delivered'
        
        self.save(update_fields=['status'])
    
    def release_reservations(self):
        """Order ki reserved items ka reserved_stock wapas karo (idempotent).

        Cancel hone par chalta hai (save() se). Har item ka reserved flag False kar diya jata hai,
        isliye dobara chalane par double kam nahi hota. Item ke flag queryset.update se badalte hain
        (SaleOrderItem.save() nahi chalta, warna wo dobara reserved_stock kam kar deta).
        Return: kitni items ki reservation wapas hui.
        """
        with transaction.atomic():
            items = list(self.items.filter(reserved=True))
            # Step 7: jo qty partial invoice ho chuki, uska reserved_stock invoice par hi kam ho chuka hai
            invoiced = {
                r['product_id']: r['t'] or 0
                for r in DeliveryChallanItem.objects.filter(challan__order=self, challan__converted_to_sale=True)
                .values('product_id').annotate(t=Sum('qty'))
            } if items else {}
            for item in items:
                already = min(invoiced.get(item.product_id, 0), item.qty)
                invoiced[item.product_id] = invoiced.get(item.product_id, 0) - already
                to_release = item.qty - already
                if to_release > 0:
                    Inventory.objects.filter(
                        product_id=item.product_id, warehouse_id=self.warehouse_id
                    ).update(reserved_stock=Greatest(F('reserved_stock') - to_release,
                                                     Value(0.0, output_field=models.FloatField())))
            if items:
                SaleOrderItem.objects.filter(pk__in=[i.pk for i in items]).update(reserved=False)
        return len(items)

    def save(self, *args, **kwargs):
        if not self.order_no:
            today = datetime.now().strftime('%Y%m%d')
            last_order = SaleOrder.objects.filter(order_no__startswith=f'ORD-{today}').order_by('-order_no').first()
            if last_order:
                last_num = int(last_order.order_no.split('-')[-1])
                new_num = str(last_num + 1).zfill(4)
            else:
                new_num = '0001'
            self.order_no = f'ORD-{today}-{new_num}'
        
        if not self.created_by:
            self.created_by = kwargs.pop('user', None)

        # Naye web / store order khud retail_portal mark ho jate hain (retail views ko chheray bina).
        # Ye shart sirf 'staff' par chalti hai, is liye order_source='salesman' kabhi reset nahi hota.
        if self.pk is None and self.order_source == 'staff' and (
                self.vendor_id or 'WEB ORDER' in (self.notes or '')):
            self.order_source = 'retail_portal'

        super().save(*args, **kwargs)

        # Cancel hone par (admin, staff button, customer, vendor reject/expire, delivery failure -
        # sab SaleOrder.save() se guzarte hain) reserved stock khud wapas aa jata hai.
        if self.status == 'cancelled':
            self.release_reservations()


class BigVehicleOffer(models.Model):
    """Bari gari ke kiraye ki history: store ne kab, kitna kiraya bheja aur customer/system ne kya kiya.

    SaleOrder.big_vehicle_* mein sirf maujooda (aakhri) kiraya hota hai; har bheja gaya kiraya yahan
    ek row ban kar rehta hai, taake naya kiraya bhejne par purana record zaya na ho.
    """
    OUTCOMES = [
        ('proposed', 'Waiting for the customer'),
        ('approved', 'Approved by the customer'),
        ('declined', 'Declined by the customer'),
        ('expired', 'Expired (no response)'),
        ('superseded', 'Replaced by a new fare'),
    ]
    order = models.ForeignKey(SaleOrder, on_delete=models.CASCADE, related_name='big_vehicle_offers')
    vehicle_type = models.CharField(max_length=60)
    fee = models.DecimalField(max_digits=10, decimal_places=2)
    note = models.CharField(max_length=200, blank=True, default='')
    outcome = models.CharField(max_length=12, choices=OUTCOMES, default='proposed')
    proposed_at = models.DateTimeField(default=now)
    responded_at = models.DateTimeField(null=True, blank=True)
    proposed_by = models.ForeignKey(User, null=True, blank=True, on_delete=models.SET_NULL, related_name='+')
    driver = models.ForeignKey('RiderProfile', null=True, blank=True, on_delete=models.SET_NULL, related_name='+')

    class Meta:
        verbose_name_plural = '5.0.2 Big Vehicle Offers'
        ordering = ['-proposed_at', '-id']
        indexes = [models.Index(fields=['order', 'outcome'], name='bigveh_order_outcome_idx')]

    def __str__(self):
        return f"{self.order_id}: {self.vehicle_type} Rs. {self.fee} ({self.outcome})"


class SaleOrderItem(models.Model):
    order = models.ForeignKey(SaleOrder, on_delete=models.CASCADE, related_name='items')
    product = models.ForeignKey(Product, on_delete=models.CASCADE)
    qty = models.FloatField()
    price = models.DecimalField(max_digits=10, decimal_places=2)
    total_amt = models.DecimalField(max_digits=15, decimal_places=2, editable=False, default=Decimal('0.0'))
    reserved = models.BooleanField(default=False, help_text="Reserve this stock for the order")
    gst_rate = models.DecimalField(max_digits=5, decimal_places=2, default=Decimal('0.00'),
                                   help_text="Order ke waqt ka GST % (is qeemat mein shamil)")
    # Product options (size / extras): text order mein dikhane ke liye, key = chune hue option ids
    # (ek hi product alag options ke sath ek order mein do line ban sakta hai), extra = price mein jura hissa
    options_text = models.CharField(max_length=255, blank=True, default='')
    options_key = models.CharField(max_length=100, blank=True, default='')
    options_extra = models.DecimalField(max_digits=10, decimal_places=2, default=0,
                                        help_text="Options ki extra raqam (per unit), price mein shamil")
    note = models.CharField(max_length=200, blank=True, default='', help_text="Customer ki special instruction (jaise: pyaaz na daalein)")
    
    class Meta:
        verbose_name_plural = '5.0.1 Sale Order Items'
        unique_together = ('order', 'product', 'options_key')
    
    def __str__(self):
        return f"{self.qty} x {self.product.name} @ {self.price}"
    
    @transaction.atomic
    def save(self, *args, **kwargs):
        if self.qty <= 0:
            raise ValidationError("Quantity must be greater than zero.")
        
        self.total_amt = Decimal(self.qty) * self.price
        
        is_new = self.pk is None
        old_reserved = False
        old_qty = 0
        
        if not is_new:
            old_item = SaleOrderItem.objects.get(pk=self.pk)
            old_reserved = old_item.reserved
            old_qty = old_item.qty
        
        super().save(*args, **kwargs)
        
        if self.reserved and self.order.status not in ['cancelled', 'invoiced']:
            try:
                inventory = Inventory.objects.get(
                    product=self.product, 
                    warehouse=self.order.warehouse
                )
                
                if is_new:
                    qty_to_reserve = self.qty
                else:
                    if old_reserved:
                        qty_to_reserve = self.qty - old_qty
                    else:
                        qty_to_reserve = self.qty
                
                if qty_to_reserve > 0:
                    if inventory.available_stock < qty_to_reserve:
                        raise ValidationError(
                            f"Insufficient stock to reserve. Available: {inventory.available_stock}, Required: {qty_to_reserve}"
                        )
                    inventory.reserved_stock += qty_to_reserve
                    inventory.save()
                    
            except Inventory.DoesNotExist:
                raise ValidationError(f"No inventory for {self.product.name} in {self.order.warehouse.name}")
        
        elif not self.reserved and not is_new and old_reserved:
            try:
                inventory = Inventory.objects.get(
                    product=self.product, 
                    warehouse=self.order.warehouse
                )
                inventory.reserved_stock = max(0, inventory.reserved_stock - old_qty)
                inventory.save()
            except Inventory.DoesNotExist:
                pass


# ============================================
# DELIVERY CHALLAN MODEL
# ============================================
class DeliveryChallan(models.Model):
    CHALLAN_REASONS = [
        ('sale', 'Sale'),
        ('transfer', 'Stock Transfer'),
        ('job_work', 'Job Work'),
        ('approval', 'On Approval'),
        ('return', 'Return to Vendor'),
        ('other', 'Other'),
    ]
    
    challan_no = models.CharField(max_length=20, unique=True, verbose_name="Challan Number")
    order = models.ForeignKey(SaleOrder, on_delete=models.CASCADE, related_name='challans', null=True, blank=True)
    customer = models.ForeignKey(Customer, on_delete=models.CASCADE, verbose_name="Customer/Receiver")
    warehouse = models.ForeignKey(Warehouse, on_delete=models.CASCADE)
    challan_date = models.DateTimeField(default=now, verbose_name="Challan Date")
    reason = models.CharField(max_length=20, choices=CHALLAN_REASONS, default='sale', verbose_name="Reason for Dispatch")
    vehicle_no = models.CharField(max_length=30, blank=True, null=True, verbose_name="Vehicle Number")
    transport_name = models.CharField(max_length=100, blank=True, null=True, verbose_name="Transport Company")
    driver_name = models.CharField(max_length=100, blank=True, null=True, verbose_name="Driver Name")
    driver_contact = models.CharField(max_length=15, blank=True, null=True, verbose_name="Driver Contact")
    notes = models.TextField(blank=True, null=True, verbose_name="Remarks")
    created_by = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, editable=False)
    created_at = models.DateTimeField(auto_now_add=True)
    converted_to_sale = models.BooleanField(default=False, verbose_name="Converted to Invoice")
    # Wholesale Step 6: apni gari se delivery
    vehicle = models.ForeignKey('app.Vehicle', on_delete=models.SET_NULL, null=True, blank=True,
                                related_name='challans', verbose_name="Vehicle")
    dispatched_at = models.DateTimeField(null=True, blank=True, verbose_name="Dispatched At")
    received_at = models.DateTimeField(null=True, blank=True, verbose_name="Received At")
    
    class Meta:
        verbose_name_plural = '5.2 Delivery Challans'
        indexes = [
            models.Index(fields=['challan_no']),
            models.Index(fields=['customer']),
            models.Index(fields=['order']),
        ]
    
    def __str__(self):
        return f"Challan #{self.challan_no} - {self.customer.name}"
    
    def total_qty(self):
        return sum(item.qty for item in self.items.all())
    
    def total_items(self):
        return self.items.count()
    
    def save(self, *args, **kwargs):
        if not self.challan_no:
            today = datetime.now().strftime('%Y%m%d')
            last_challan = DeliveryChallan.objects.filter(
                challan_no__startswith=f'DC-{today}'
            ).order_by('-challan_no').first()
            if last_challan:
                last_num = int(last_challan.challan_no.split('-')[-1])
                new_num = str(last_num + 1).zfill(4)
            else:
                new_num = '0001'
            self.challan_no = f'DC-{today}-{new_num}'
        
        if not self.created_by:
            self.created_by = kwargs.pop('user', None)

        # Gari chunne par uska number / driver khud bhar jaye (jo khali ho; haath se likha hua nahi badalta)
        if self.vehicle_id:
            v = self.vehicle
            if not self.vehicle_no:
                self.vehicle_no = v.vehicle_no
            if not self.driver_name and v.driver_name:
                self.driver_name = v.driver_name
            if not self.driver_contact and v.driver_phone:
                self.driver_contact = v.driver_phone[:15]
        
        super().save(*args, **kwargs)
        
        # ✅ Order status update after save
        if self.order and self.order.status not in ['cancelled', 'invoiced']:
            self.order.update_delivery_status()


class DeliveryChallanItem(models.Model):
    challan = models.ForeignKey(DeliveryChallan, on_delete=models.CASCADE, related_name='items')
    product = models.ForeignKey(Product, on_delete=models.CASCADE)
    order_qty = models.FloatField(default=0, verbose_name="Order Qty")
    qty = models.FloatField(verbose_name="Delivery Qty")
    pending_qty = models.FloatField(default=0, verbose_name="Pending Qty")
    unit = models.CharField(max_length=20, blank=True, null=True)
    price = models.DecimalField(max_digits=10, decimal_places=2, default=Decimal('0.00'), verbose_name="Price (Optional)")
    total_amt = models.DecimalField(max_digits=15, decimal_places=2, editable=False, default=Decimal('0.0'))
    sale_item = models.ForeignKey(SaleItem, on_delete=models.SET_NULL, null=True, blank=True, related_name='challan_items')
    notes = models.CharField(max_length=255, blank=True, null=True, verbose_name="Item Remarks")
    
    class Meta:
        verbose_name_plural = '5.2.1 Delivery Challan Items'
    
    def __str__(self):
        return f"{self.qty}/{self.order_qty} x {self.product.name}"
    
    def save(self, *args, **kwargs):
        if not self.unit and self.product.unit:
            self.unit = self.product.unit.name
        
        self.total_amt = Decimal(self.qty) * self.price
        
        # ✅ Pending qty auto-calculate
        if self.order_qty > 0:
            self.pending_qty = max(0, self.order_qty - self.qty)
        
        super().save(*args, **kwargs)

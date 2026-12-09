"""Models: trade/routes - Salesman ka Route, route ki dukanen aur roz ki visit.

Route     = route ka naam, us ka salesman aur din (jaise 'mon,thu').
RouteStop = route ki ek dukan (sirf wholesale customer) aur uski tarteeb.
RouteVisit = har din har dukan ka status: baqi / order bheja / order nahi mila.

Customer par koi naya field nahi; salesman ka dukan se talluq sirf Route ke zariye hai.
"""
from django.contrib.auth.models import User
from django.core.exceptions import ValidationError
from django.db import models
from django.utils.timezone import now

# Din ke codes: date.weekday() (Mon=0) ke hisaab se tarteeb
WEEK_DAYS = [
    ('mon', 'Mon'), ('tue', 'Tue'), ('wed', 'Wed'), ('thu', 'Thu'),
    ('fri', 'Fri'), ('sat', 'Sat'), ('sun', 'Sun'),
]
_DAY_CODES = [c for c, _l in WEEK_DAYS]


def day_code(d):
    """Kisi date ka din ka code: date(2026,12,7) -> 'mon'."""
    return _DAY_CODES[d.weekday()]


class Route(models.Model):
    name = models.CharField(max_length=80, help_text="Jaise 'Saddar Route'")
    salesman = models.ForeignKey(
        User, null=True, blank=True, on_delete=models.SET_NULL, related_name='salesman_routes')
    days = models.CharField(
        max_length=40, blank=True, default='', help_text="Din, jaise 'mon,thu'")
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['name']
        verbose_name = 'Salesman Route'
        verbose_name_plural = '5.6 Salesman Routes'

    def __str__(self):
        return self.name

    # ---- din ----
    def days_list(self):
        """Din ke codes ki list (sirf durust codes, hafte ki tarteeb mein)."""
        chosen = {d.strip().lower() for d in (self.days or '').split(',') if d.strip()}
        return [c for c in _DAY_CODES if c in chosen]

    def days_display(self):
        labels = dict(WEEK_DAYS)
        return ', '.join(labels[c] for c in self.days_list())

    def runs_on(self, d=None):
        """Kya ye route is date (default aaj) ke din chalta hai?"""
        d = d or now().date()
        return day_code(d) in self.days_list()

    def clean(self):
        super().clean()
        bad = [d.strip() for d in (self.days or '').split(',')
               if d.strip() and d.strip().lower() not in _DAY_CODES]
        if bad:
            raise ValidationError({'days': 'Ghalat din: %s' % ', '.join(bad)})
        if self.pk and self.is_active:
            # Route active karte waqt us ki dukan kisi doosre active route mein na ho
            for stop in self.stops.select_related('customer'):
                other = stop.other_active_route()
                if other:
                    raise ValidationError(
                        "Dukan '%s' pehle se active route '%s' mein hai." % (stop.customer.name, other.name))


class RouteStop(models.Model):
    route = models.ForeignKey(Route, on_delete=models.CASCADE, related_name='stops')
    customer = models.ForeignKey('Customer', on_delete=models.CASCADE, related_name='route_stops')
    sequence = models.PositiveIntegerField(default=1, help_text='Pehli, doosri, teesri dukan...')

    class Meta:
        ordering = ['route', 'sequence', 'id']
        constraints = [
            models.UniqueConstraint(fields=['route', 'customer'], name='uniq_routestop_route_customer'),
        ]
        verbose_name = 'Route Stop'
        verbose_name_plural = 'Route Stops'

    def __str__(self):
        return '%s #%s - %s' % (self.route_id, self.sequence, self.customer_id)

    def other_active_route(self):
        """Is dukan ka koi doosra active route (agar hai), warna None."""
        qs = RouteStop.objects.filter(customer_id=self.customer_id, route__is_active=True)
        if self.pk:
            qs = qs.exclude(pk=self.pk)
        qs = qs.exclude(route_id=self.route_id)
        hit = qs.select_related('route').first()
        return hit.route if hit else None

    def clean(self):
        super().clean()
        if self.customer_id and not self.customer.is_wholesale:
            raise ValidationError({'customer': 'Route mein sirf wholesale dukan ho sakti hai.'})
        if self.route_id and self.customer_id:
            same = RouteStop.objects.filter(route_id=self.route_id, customer_id=self.customer_id)
            if self.pk:
                same = same.exclude(pk=self.pk)
            if same.exists():
                raise ValidationError({'customer': 'Ye dukan is route mein pehle se hai.'})
        if self.route_id and self.customer_id and self.route.is_active:
            other = self.other_active_route()
            if other:
                raise ValidationError({
                    'customer': "Ye dukan pehle se active route '%s' mein hai." % other.name})

    def save(self, *args, **kwargs):
        # Model par seedha save ho (shell / import) tab bhi qaida na tootay
        self.clean()
        super().save(*args, **kwargs)


class RouteVisit(models.Model):
    STATUS = [
        ('pending', 'Pending'),
        ('ordered', 'Ordered'),
        ('no_order', 'No order'),
    ]
    visit_date = models.DateField(db_index=True)
    route = models.ForeignKey(Route, on_delete=models.CASCADE, related_name='visits')
    customer = models.ForeignKey('Customer', on_delete=models.CASCADE, related_name='route_visits')
    salesman = models.ForeignKey(
        User, null=True, blank=True, on_delete=models.SET_NULL, related_name='route_visits')
    status = models.CharField(max_length=10, choices=STATUS, default='pending')
    order = models.ForeignKey(
        'SaleOrder', null=True, blank=True, on_delete=models.SET_NULL, related_name='route_visits')
    note = models.CharField(max_length=255, blank=True, default='')
    updated_at = models.DateTimeField(auto_now=True)

    # GPS check-in (item 8). Location sirf "Check in" dabane ke waqt li jati hai.
    CHECK_STATUS = [
        ('verified', 'At the shop'),
        ('far', 'Far from the shop'),
        ('weak_gps', 'Weak GPS'),
        ('no_shop_location', 'Shop location not saved'),
    ]
    check_lat = models.FloatField(null=True, blank=True)
    check_lng = models.FloatField(null=True, blank=True)
    check_at = models.DateTimeField(null=True, blank=True)
    check_accuracy_m = models.FloatField(null=True, blank=True)
    check_distance_m = models.PositiveIntegerField(null=True, blank=True)
    check_status = models.CharField(max_length=16, blank=True, default='', choices=CHECK_STATUS)

    class Meta:
        ordering = ['-visit_date', 'route', 'id']
        constraints = [
            models.UniqueConstraint(fields=['visit_date', 'route', 'customer'],
                                    name='uniq_routevisit_day_route_customer'),
        ]
        verbose_name = 'Route Visit'
        verbose_name_plural = 'Route Visits'

    def __str__(self):
        return '%s %s %s' % (self.visit_date, self.customer_id, self.status)


class SalesmanCollection(models.Model):
    """Dukan par salesman ki wasooli. Salesman seedha khata nahi badalta:

    pending -> Admin verify kare -> CustomerPayment banti hai (khata / cash update) -> verified
    pending -> Admin reject kare -> khata nahi badalta -> rejected
    Hisaab utils/salesman_collections.py mein hai; model par seedha status na badlein.
    """
    METHODS = [('cash', 'Cash'), ('cheque', 'Cheque'), ('bank', 'Bank')]
    STATUS = [('pending', 'Pending verification'), ('verified', 'Verified'), ('rejected', 'Rejected')]

    salesman = models.ForeignKey(
        User, null=True, blank=True, on_delete=models.SET_NULL, related_name='salesman_collections')
    customer = models.ForeignKey('Customer', on_delete=models.CASCADE, related_name='salesman_collections')
    route = models.ForeignKey(
        Route, null=True, blank=True, on_delete=models.SET_NULL, related_name='collections')
    amount = models.DecimalField(max_digits=15, decimal_places=2)
    method = models.CharField(max_length=10, choices=METHODS, default='cash')
    note = models.CharField(max_length=255, blank=True, default='')
    status = models.CharField(max_length=10, choices=STATUS, default='pending', db_index=True)
    created_at = models.DateTimeField(default=now)
    verified_by = models.ForeignKey(
        User, null=True, blank=True, on_delete=models.SET_NULL, related_name='verified_collections')
    verified_at = models.DateTimeField(null=True, blank=True)
    reject_reason = models.CharField(max_length=200, blank=True, default='')
    payment = models.ForeignKey(
        'CustomerPayment', null=True, blank=True, on_delete=models.SET_NULL,
        related_name='salesman_collections')

    class Meta:
        ordering = ['-created_at', '-id']
        verbose_name = 'Salesman Collection'
        verbose_name_plural = 'Salesman Collections'

    def __str__(self):
        return 'SMC-%s %s %s' % (self.pk, self.amount, self.status)

    @property
    def receipt_no(self):
        return 'SMC-%05d' % (self.pk or 0)


class SalesmanCommissionRule(models.Model):
    """Commission ka rate. salesman khaali = sab ke liye; salesman wala rule aam rule se upar."""
    APPLIES = [('payment', 'On payment collected'), ('invoice', 'On invoice')]

    salesman = models.ForeignKey(User, null=True, blank=True, on_delete=models.CASCADE,
                                 related_name='commission_rules', help_text='Blank = all salesmen')
    percent = models.DecimalField(max_digits=5, decimal_places=2)
    applies_on = models.CharField(max_length=10, choices=APPLIES, default='payment')
    from_date = models.DateField(default=now)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ['-from_date', '-id']

    def __str__(self):
        return '%s: %s%% (%s)' % (self.salesman or 'All', self.percent, self.applies_on)

    def clean(self):
        if self.percent is not None and not 0 <= self.percent <= 100:
            raise ValidationError({'percent': 'Percent must be between 0 and 100.'})

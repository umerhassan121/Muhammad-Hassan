"""Wholesale Step 2: rate list (tiers).

Misaal: product ke 3 tiers -> 1+ = Rs 100, 10+ = Rs 90, 50+ = Rs 85.
customer_group khali ho to rate sab wholesale customers ke liye hai.
"""
from decimal import Decimal

from django.db import models


class WholesalePrice(models.Model):
    product = models.ForeignKey(
        'Product', on_delete=models.CASCADE, related_name='wholesale_prices')
    customer_group = models.ForeignKey(
        'CustomerGroup', on_delete=models.CASCADE, null=True, blank=True,
        related_name='wholesale_prices',
        help_text='Khali = sab wholesale customers ke liye')
    min_qty = models.FloatField(default=1, help_text='Is qty ya us se zyada par ye rate')
    price = models.DecimalField(max_digits=10, decimal_places=2, default=Decimal('0.00'))
    is_active = models.BooleanField(default=True)

    class Meta:
        unique_together = ('product', 'customer_group', 'min_qty')
        ordering = ['product', 'customer_group', 'min_qty']
        verbose_name = 'Wholesale Price'
        verbose_name_plural = '2.2 Wholesale Prices'

    def __str__(self):
        grp = self.customer_group.name if self.customer_group_id else 'All'
        return f'{self.product} | {grp} | {self.min_qty:g}+ = {self.price}'

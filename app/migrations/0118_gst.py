import os
import re
from decimal import Decimal

from django.db import migrations, models


def _previous_migration():
    here = os.path.dirname(os.path.abspath(__file__))
    names = sorted(f[:-3] for f in os.listdir(here)
                   if re.match(r'^\d{4}_.+\.py$', f) and f[:-3] < '0118_gst')
    return names[-1]


_PREVIOUS = _previous_migration()


class Migration(migrations.Migration):
    """GST (tax-inclusive): Product.gst_rate, SaleOrderItem.gst_rate, SaleOrder.gst_amount."""

    # Parent: is file se pehle ki sab se aakhri migration (jo bhi aap ke project mein ho).
    # Isi liye yeh Termux wale project (aakhri 0115) aur server wale (0117) dono par chalti hai.
    # Sab jagah migrate ho jane ke baad chahein to yahan seedha naam likh sakte hain.
    dependencies = [
        ('app', _PREVIOUS),
    ]

    operations = [
        migrations.AddField(
            model_name='product', name='gst_rate',
            field=models.DecimalField(blank=True, decimal_places=2, max_digits=5, null=True,
                                      help_text='Khali = shop ka GST rate. 0 = tax se mustasna. Warna is product ka apna rate.',
                                      verbose_name='GST % (this product)'),
        ),
        migrations.AddField(
            model_name='saleorderitem', name='gst_rate',
            field=models.DecimalField(decimal_places=2, default=Decimal('0.00'), max_digits=5,
                                      help_text='Order ke waqt ka GST % (is qeemat mein shamil)'),
        ),
        migrations.AddField(
            model_name='saleorder', name='gst_amount',
            field=models.DecimalField(decimal_places=2, default=Decimal('0.00'), max_digits=12,
                                      help_text='Total mein shamil GST (qeematein tax-inclusive hain)'),
        ),
    ]

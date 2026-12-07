import os
import re

from django.db import migrations, models


def _previous_migration():
    """Latest migration before this one (same approach as 0118_gst) - repo mein jo bhi aakhri ho."""
    here = os.path.dirname(os.path.abspath(__file__))
    names = sorted(f[:-3] for f in os.listdir(here)
                   if re.match(r'^\d{4}_.+\.py$', f) and f[:-3] < '0142_product_purchase_rate'
                   and 'purchase_rate' not in f)
    return names[-1]


def add_column_if_missing(apps, schema_editor):
    """Product.purchase_rate: agar column pehle se ho (kisi purani auto migration se) to dobara add nahi karta."""
    Product = apps.get_model('app', 'Product')
    table = Product._meta.db_table
    conn = schema_editor.connection
    with conn.cursor() as cur:
        cols = [c.name for c in conn.introspection.get_table_description(cur, table)]
    if 'purchase_rate' not in cols:
        schema_editor.add_field(Product, Product._meta.get_field('purchase_rate'))


class Migration(migrations.Migration):

    dependencies = [
        ('app', _previous_migration()),
    ]

    operations = [
        migrations.SeparateDatabaseAndState(
            state_operations=[
                migrations.AddField(
                    model_name='product',
                    name='purchase_rate',
                    field=models.DecimalField(
                        blank=True, null=True, max_digits=10, decimal_places=2,
                        help_text='Vendor ka kharid rate (sirf profit hisaab ke liye; customer ko nahi dikhta)',
                        verbose_name='Purchase Rate'),
                ),
            ],
            database_operations=[
                migrations.RunPython(add_column_if_missing, migrations.RunPython.noop),
            ],
        ),
    ]

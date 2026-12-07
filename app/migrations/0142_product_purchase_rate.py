import os
import re

from django.db import migrations, models

_HERE = os.path.dirname(os.path.abspath(__file__))
# Agar purani 0141_product_purchase_rate.py repo mein ab bhi hai to wohi column banati hai;
# 0142 sirf dono branches ko jodti hai (merge). Na ho to 0142 khud column banati hai.
_OLD_EXISTS = os.path.exists(os.path.join(_HERE, '0141_product_purchase_rate.py'))


def _previous_migration():
    """Latest migration before this one, purchase_rate wali migrations ke ilawa."""
    names = sorted(f[:-3] for f in os.listdir(_HERE)
                   if re.match(r'^\d{4}_.+\.py$', f) and f[:-3] < '0141_z'
                   and 'purchase_rate' not in f)
    return names[-1]


def add_column_if_missing(apps, schema_editor):
    Product = apps.get_model('app', 'Product')
    table = Product._meta.db_table
    conn = schema_editor.connection
    with conn.cursor() as cur:
        cols = [c.name for c in conn.introspection.get_table_description(cur, table)]
    if 'purchase_rate' not in cols:
        schema_editor.add_field(Product, Product._meta.get_field('purchase_rate'))


if _OLD_EXISTS:
    _deps = [('app', _previous_migration()), ('app', '0141_product_purchase_rate')]
    _ops = []
else:
    _deps = [('app', _previous_migration())]
    _ops = [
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


class Migration(migrations.Migration):
    dependencies = _deps
    operations = _ops

from django.db import migrations, models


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
        ('app', '0140_vehicle_remove_deliverysettings_pickup_time_and_more'),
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

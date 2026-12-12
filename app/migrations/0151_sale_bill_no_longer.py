from django.db import migrations, models


class Migration(migrations.Migration):
    """Sale.bill_no 17 -> 40 akshar: 'INV-' + order_no (21 akshar) MySQL par fit nahi hota tha."""

    dependencies = [('app', '0150_category_image')]

    operations = [
        migrations.AlterField(
            model_name='sale',
            name='bill_no',
            field=models.CharField(max_length=40),
        ),
    ]

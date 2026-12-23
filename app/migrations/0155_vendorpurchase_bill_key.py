from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [('app', '0154_vendorexpense')]

    operations = [
        migrations.AddField(
            model_name='vendorpurchase',
            name='bill_key',
            field=models.CharField(blank=True, default='', max_length=64),
        ),
    ]

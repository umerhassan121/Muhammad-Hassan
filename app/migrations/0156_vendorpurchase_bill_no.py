from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [('app', '0155_vendorpurchase_bill_key')]

    operations = [
        migrations.AddField(
            model_name='vendorpurchase',
            name='bill_no',
            field=models.CharField(blank=True, default='', max_length=30),
        ),
    ]

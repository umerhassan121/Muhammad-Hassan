import decimal

from django.db import migrations, models


class Migration(migrations.Migration):
    """Wholesale Step 1: Customer par customer_type, shop_name, credit_limit, credit_days.

    Sab fields ki default hai, is liye purane customers retail rehte hain aur kuch nahi toot-ta.
    """

    dependencies = [
        ('app', '0138_sourcedue'),
    ]

    operations = [
        migrations.AddField(
            model_name='customer',
            name='customer_type',
            field=models.CharField(choices=[('retail', 'Retail'), ('wholesale', 'Wholesale')], default='retail', max_length=10, verbose_name='Customer Type'),
        ),
        migrations.AddField(
            model_name='customer',
            name='shop_name',
            field=models.CharField(blank=True, default='', max_length=100, verbose_name='Shop Name'),
        ),
        migrations.AddField(
            model_name='customer',
            name='credit_limit',
            field=models.DecimalField(decimal_places=2, default=decimal.Decimal('0.00'), help_text='Udhaar ki hadd (Rs). 0 = koi hadd nahi', max_digits=15, verbose_name='Credit Limit'),
        ),
        migrations.AddField(
            model_name='customer',
            name='credit_days',
            field=models.PositiveIntegerField(default=0, help_text='Invoice ki payment ki muddat (din). 0 = foran', verbose_name='Credit Days'),
        ),
    ]

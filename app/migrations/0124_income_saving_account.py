from django.db import migrations, models


class Migration(migrations.Migration):
    """Income Sources: saving entries remember where the money is kept (cash / bank / wallet)."""

    dependencies = [
        ('app', '0123_income_source_saving'),
    ]

    operations = [
        migrations.AddField(
            model_name='savingentry', name='account',
            field=models.CharField(choices=[('cash', 'Cash'), ('bank', 'Bank'), ('jazzcash', 'JazzCash'),
                                            ('easypaisa', 'EasyPaisa')], default='cash', max_length=10),
        ),
    ]

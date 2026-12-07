from django.db import migrations, models


class Migration(migrations.Migration):
    """Income Sources: manual entries and saving use the main Cash Balance; the cash / bank split is removed."""

    dependencies = [
        ('app', '0124_income_saving_account'),
    ]

    operations = [
        migrations.RemoveField(model_name='savingentry', name='account'),
        migrations.AddField(model_name='incomeentry', name='cash_tracked',
                            field=models.BooleanField(default=False)),
        migrations.AddField(model_name='incomeentry', name='cash_net',
                            field=models.DecimalField(decimal_places=2, default=0, max_digits=15)),
        migrations.AddField(model_name='savingentry', name='cash_tracked',
                            field=models.BooleanField(default=False)),
    ]

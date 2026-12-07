from django.db import migrations, models


class Migration(migrations.Migration):
    """Income Sources: saving target (goal) per source."""

    dependencies = [
        ('app', '0126_income_source_category'),
    ]

    operations = [
        migrations.AddField(model_name='incomesource', name='saving_target',
                            field=models.DecimalField(blank=True, decimal_places=2, max_digits=15, null=True)),
        migrations.AddField(model_name='incomesource', name='saving_target_date',
                            field=models.DateField(blank=True, null=True)),
    ]

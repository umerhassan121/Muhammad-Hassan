import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):
    """Income Sources: optional automatic link to Sales / POS."""

    dependencies = [
        ('app', '0120_income_sources'),
    ]

    operations = [
        migrations.AddField(
            model_name='incomesource', name='link_type',
            field=models.CharField(choices=[('manual', 'Manual daily entry'), ('sales', 'Automatic from Sales / POS')],
                                   default='manual', max_length=10),
        ),
        migrations.AddField(
            model_name='incomesource', name='link_warehouse',
            field=models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT,
                                    related_name='income_sources', to='app.warehouse'),
        ),
    ]

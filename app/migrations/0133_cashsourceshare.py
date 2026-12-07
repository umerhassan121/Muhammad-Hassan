import django.db.models.deletion
from decimal import Decimal
from django.db import migrations, models


class Migration(migrations.Migration):
    """Real per-source record of every main-cash movement (CashSourceShare)."""

    dependencies = [
        ('app', '0132_parentdue_purchase_item'),
    ]

    operations = [
        migrations.CreateModel(
            name='CashSourceShare',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('origin', models.CharField(db_index=True, max_length=20)),
                ('amount', models.DecimalField(decimal_places=2, default=Decimal('0'), max_digits=15)),
                ('created_at', models.DateTimeField(auto_now_add=True)),
                ('source', models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.CASCADE, related_name='cash_shares', to='app.incomesource')),
                ('txn', models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.CASCADE, related_name='source_shares', to='app.cashtransaction')),
            ],
            options={
                'verbose_name': 'Cash Source Share',
                'verbose_name_plural': 'Cash Source Shares',
            },
        ),
        migrations.AddIndex(
            model_name='cashsourceshare',
            index=models.Index(fields=['source', 'origin'], name='app_cashshare_src_org_idx'),
        ),
    ]

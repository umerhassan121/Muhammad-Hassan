import decimal

import django.db.models.deletion
import django.utils.timezone
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):
    """Child source's own cash (SourceCash) and its ledger (SourceCashTransaction). Nothing uses them yet."""

    dependencies = [
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
        ('app', '0135_profittarget'),
    ]

    operations = [
        migrations.CreateModel(
            name='SourceCash',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('balance', models.DecimalField(decimal_places=2, default=decimal.Decimal('0'), max_digits=15)),
                ('updated_at', models.DateTimeField(auto_now=True)),
                ('source', models.OneToOneField(on_delete=django.db.models.deletion.CASCADE, related_name='pocket', to='app.incomesource')),
            ],
            options={
                'verbose_name': 'Source Cash (child pocket)',
                'verbose_name_plural': 'Source Cash (child pockets)',
            },
        ),
        migrations.CreateModel(
            name='SourceCashTransaction',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('date', models.DateTimeField(default=django.utils.timezone.now)),
                ('direction', models.CharField(choices=[('in', 'Cash aaya'), ('out', 'Cash gaya')], max_length=3)),
                ('amount', models.DecimalField(decimal_places=2, max_digits=15)),
                ('balance_after', models.DecimalField(decimal_places=2, default=decimal.Decimal('0'), max_digits=15)),
                ('origin', models.CharField(db_index=True, max_length=20)),
                ('description', models.CharField(blank=True, default='', max_length=255)),
                ('cash_txn', models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name='+', to='app.cashtransaction')),
                ('created_by', models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name='+', to=settings.AUTH_USER_MODEL)),
                ('purchase', models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name='+', to='app.purchase')),
                ('sale', models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name='+', to='app.sale')),
                ('source', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='pocket_txns', to='app.incomesource')),
            ],
            options={
                'verbose_name': 'Source Cash Transaction',
                'verbose_name_plural': 'Source Cash Transactions',
                'ordering': ['-date', '-id'],
            },
        ),
        migrations.AddIndex(
            model_name='sourcecashtransaction',
            index=models.Index(fields=['source', 'date'], name='app_srccash_src_date_idx'),
        ),
    ]

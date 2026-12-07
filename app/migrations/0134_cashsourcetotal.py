import django.db.models.deletion
from decimal import Decimal
from django.db import migrations, models


def build_totals(apps, schema_editor):
    """If the opening snapshot / shares already exist (step 18 was deployed first), add the stored totals up now."""
    Share = apps.get_model('app', 'CashSourceShare')
    Total = apps.get_model('app', 'CashSourceTotal')
    sums = {}
    for sid, origin, amt in (Share.objects.exclude(origin='marker').exclude(source__isnull=True)
                             .values_list('source_id', 'origin', 'amount')):
        sums[(sid, origin)] = sums.get((sid, origin), Decimal('0')) + amt
    Total.objects.bulk_create([Total(source_id=sid, origin=origin, amount=tot)
                               for (sid, origin), tot in sums.items() if tot])


class Migration(migrations.Migration):
    """Stored per-source cash totals (CashSourceTotal) - the dashboard reads these instead of the whole history."""

    dependencies = [
        ('app', '0133_cashsourceshare'),
    ]

    operations = [
        migrations.CreateModel(
            name='CashSourceTotal',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('origin', models.CharField(max_length=20)),
                ('amount', models.DecimalField(decimal_places=2, default=Decimal('0'), max_digits=15)),
                ('source', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='cash_totals', to='app.incomesource')),
            ],
            options={
                'verbose_name': 'Cash Source Total',
                'verbose_name_plural': 'Cash Source Totals',
            },
        ),
        migrations.AddConstraint(
            model_name='cashsourcetotal',
            constraint=models.UniqueConstraint(fields=('source', 'origin'), name='app_cashtotal_src_org_uniq'),
        ),
        migrations.RunPython(build_totals, migrations.RunPython.noop),
    ]

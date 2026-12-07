import datetime
import os
import re
from decimal import Decimal

import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


def _previous_migration():
    """Same approach as 0118_gst: depend on whatever the latest earlier migration of this project is."""
    here = os.path.dirname(os.path.abspath(__file__))
    names = sorted(f[:-3] for f in os.listdir(here)
                   if re.match(r'^\d{4}_.+\.py$', f) and f[:-3] < '0120_income_sources')
    return names[-1]


_PREVIOUS = _previous_migration()


class Migration(migrations.Migration):
    """Income Sources: parent/child sources + daily income/expense entries."""

    dependencies = [
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
        ('app', _PREVIOUS),
    ]

    operations = [
        migrations.CreateModel(
            name='IncomeSource',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('name', models.CharField(max_length=120)),
                ('code', models.CharField(editable=False, max_length=20, unique=True)),
                ('description', models.TextField(blank=True, default='')),
                ('is_active', models.BooleanField(default=True)),
                ('created_at', models.DateTimeField(auto_now_add=True)),
                ('updated_at', models.DateTimeField(auto_now=True)),
                ('created_by', models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL,
                                                 related_name='income_sources_created', to=settings.AUTH_USER_MODEL)),
                ('parent', models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT,
                                             related_name='children', to='app.incomesource')),
            ],
            options={
                'verbose_name': 'Income Source',
                'verbose_name_plural': 'Income Sources',
                'ordering': ['name'],
            },
        ),
        migrations.CreateModel(
            name='IncomeEntry',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('entry_date', models.DateField(default=datetime.date.today)),
                ('income', models.DecimalField(decimal_places=2, default=Decimal('0'), max_digits=15)),
                ('expense', models.DecimalField(decimal_places=2, default=Decimal('0'), max_digits=15)),
                ('note', models.CharField(blank=True, default='', max_length=255)),
                ('created_at', models.DateTimeField(auto_now_add=True)),
                ('updated_at', models.DateTimeField(auto_now=True)),
                ('created_by', models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL,
                                                 related_name='income_entries_created', to=settings.AUTH_USER_MODEL)),
                ('source', models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name='entries',
                                             to='app.incomesource')),
            ],
            options={
                'verbose_name': 'Income Entry',
                'verbose_name_plural': 'Income Entries',
                'ordering': ['-entry_date', 'source__name'],
            },
        ),
        migrations.AddIndex(
            model_name='incomeentry',
            index=models.Index(fields=['entry_date'], name='app_incentry_date_idx'),
        ),
        migrations.AddConstraint(
            model_name='incomeentry',
            constraint=models.UniqueConstraint(fields=['source', 'entry_date'], name='uniq_income_entry_day'),
        ),
    ]

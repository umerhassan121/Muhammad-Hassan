import django.db.models.deletion
from datetime import date
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):
    """Income Sources: manual saving (jama / nikalo) per source."""

    dependencies = [
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
        ('app', '0122_income_source_expense_basis'),
    ]

    operations = [
        migrations.CreateModel(
            name='SavingEntry',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('entry_date', models.DateField(default=date.today)),
                ('kind', models.CharField(choices=[('in', 'Saving jama (deposit)'), ('out', 'Saving nikala (withdraw)')],
                                          default='in', max_length=3)),
                ('amount', models.DecimalField(decimal_places=2, max_digits=15)),
                ('note', models.CharField(blank=True, default='', max_length=255)),
                ('created_at', models.DateTimeField(auto_now_add=True)),
                ('created_by', models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL,
                                                 related_name='income_savings_created', to=settings.AUTH_USER_MODEL)),
                ('source', models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name='savings',
                                             to='app.incomesource')),
            ],
            options={'verbose_name': 'Source Saving', 'verbose_name_plural': 'Source Savings',
                     'ordering': ['-entry_date', '-id']},
        ),
        migrations.AddIndex(
            model_name='savingentry',
            index=models.Index(fields=['source', 'entry_date'], name='app_incsaving_src_date_idx'),
        ),
    ]

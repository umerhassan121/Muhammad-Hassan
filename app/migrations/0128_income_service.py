import django.db.models.deletion
from datetime import date
from decimal import Decimal

from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):
    """Income Sources: Service Income (service given to a customer, with udhaar and payments)."""

    dependencies = [
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
        ('app', '0127_income_saving_target'),
    ]

    operations = [
        migrations.CreateModel(
            name='ServiceIncome',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('entry_date', models.DateField(default=date.today)),
                ('service_name', models.CharField(max_length=120)),
                ('amount', models.DecimalField(decimal_places=2, max_digits=15)),
                ('cost', models.DecimalField(decimal_places=2, default=Decimal('0'), max_digits=15)),
                ('note', models.CharField(blank=True, default='', max_length=255)),
                ('created_at', models.DateTimeField(auto_now_add=True)),
                ('created_by', models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL,
                                                 related_name='income_services_created', to=settings.AUTH_USER_MODEL)),
                ('customer', models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL,
                                               related_name='income_services', to='app.customer')),
                ('source', models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name='services',
                                             to='app.incomesource')),
            ],
            options={'verbose_name': 'Service Income', 'verbose_name_plural': 'Service Incomes',
                     'ordering': ['-entry_date', '-id']},
        ),
        migrations.CreateModel(
            name='ServicePayment',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('pay_date', models.DateField(default=date.today)),
                ('amount', models.DecimalField(decimal_places=2, max_digits=15)),
                ('note', models.CharField(blank=True, default='', max_length=255)),
                ('created_at', models.DateTimeField(auto_now_add=True)),
                ('created_by', models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL,
                                                 related_name='income_service_payments_created',
                                                 to=settings.AUTH_USER_MODEL)),
                ('service', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='payments',
                                              to='app.serviceincome')),
            ],
            options={'verbose_name': 'Service Payment', 'verbose_name_plural': 'Service Payments',
                     'ordering': ['pay_date', 'id']},
        ),
        migrations.AddIndex(
            model_name='serviceincome',
            index=models.Index(fields=['source', 'entry_date'], name='app_incservice_src_date_idx'),
        ),
    ]

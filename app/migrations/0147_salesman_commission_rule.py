from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion
import django.utils.timezone


class Migration(migrations.Migration):
    dependencies = [('app', '0146_saleorder_client_uuid'),
                    migrations.swappable_dependency(settings.AUTH_USER_MODEL)]
    operations = [migrations.CreateModel(
        name='SalesmanCommissionRule',
        fields=[
            ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
            ('percent', models.DecimalField(decimal_places=2, max_digits=5)),
            ('applies_on', models.CharField(choices=[('payment', 'On payment collected'), ('invoice', 'On invoice')], default='payment', max_length=10)),
            ('from_date', models.DateField(default=django.utils.timezone.now)),
            ('is_active', models.BooleanField(default=True)),
            ('salesman', models.ForeignKey(blank=True, help_text='Blank = all salesmen', null=True, on_delete=django.db.models.deletion.CASCADE, related_name='commission_rules', to=settings.AUTH_USER_MODEL)),
        ],
        options={'ordering': ['-from_date', '-id']},
    )]

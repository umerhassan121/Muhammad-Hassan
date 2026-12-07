import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):
    """Monthly profit targets (Kul + per source) for the Profit Forecast page."""

    dependencies = [
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
        ('app', '0134_cashsourcetotal'),
    ]

    operations = [
        migrations.CreateModel(
            name='ProfitTarget',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('monthly_target', models.DecimalField(decimal_places=2, max_digits=15)),
                ('previous_target', models.DecimalField(blank=True, decimal_places=2, max_digits=15, null=True)),
                ('updated_at', models.DateTimeField(auto_now=True)),
                ('source', models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.CASCADE, related_name='profit_targets', to='app.incomesource')),
                ('updated_by', models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name='+', to=settings.AUTH_USER_MODEL)),
            ],
            options={
                'verbose_name': 'Profit Target',
                'verbose_name_plural': 'Profit Targets',
            },
        ),
        migrations.AddConstraint(
            model_name='profittarget',
            constraint=models.UniqueConstraint(fields=('source',), name='app_profittarget_src_uniq'),
        ),
    ]

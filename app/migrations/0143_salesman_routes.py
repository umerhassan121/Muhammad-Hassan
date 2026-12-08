# Salesman Route Step 1: Route, RouteStop, RouteVisit + SaleOrder.salesman / route

import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('app', '0142_delete_shopwishlist'),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name='Route',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('name', models.CharField(help_text="Jaise 'Saddar Route'", max_length=80)),
                ('days', models.CharField(blank=True, default='', help_text="Din, jaise 'mon,thu'", max_length=40)),
                ('is_active', models.BooleanField(default=True)),
                ('created_at', models.DateTimeField(auto_now_add=True)),
                ('salesman', models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name='salesman_routes', to=settings.AUTH_USER_MODEL)),
            ],
            options={
                'verbose_name': 'Salesman Route',
                'verbose_name_plural': '5.6 Salesman Routes',
                'ordering': ['name'],
            },
        ),
        migrations.AddField(
            model_name='saleorder',
            name='salesman',
            field=models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name='salesman_orders', to=settings.AUTH_USER_MODEL),
        ),
        migrations.AddField(
            model_name='saleorder',
            name='route',
            field=models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name='orders', to='app.route'),
        ),
        migrations.AlterField(
            model_name='saleorder',
            name='order_source',
            field=models.CharField(choices=[('staff', 'Staff'), ('retail_portal', 'Retail Portal'), ('wholesale_portal', 'Wholesale Portal'), ('salesman', 'Salesman')], db_index=True, default='staff', max_length=20),
        ),
        migrations.CreateModel(
            name='RouteStop',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('sequence', models.PositiveIntegerField(default=1, help_text='Pehli, doosri, teesri dukan...')),
                ('customer', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='route_stops', to='app.customer')),
                ('route', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='stops', to='app.route')),
            ],
            options={
                'verbose_name': 'Route Stop',
                'verbose_name_plural': 'Route Stops',
                'ordering': ['route', 'sequence', 'id'],
            },
        ),
        migrations.CreateModel(
            name='RouteVisit',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('visit_date', models.DateField(db_index=True)),
                ('status', models.CharField(choices=[('pending', 'Baqi'), ('ordered', 'Order bheja'), ('no_order', 'Order nahi mila')], default='pending', max_length=10)),
                ('note', models.CharField(blank=True, default='', max_length=255)),
                ('updated_at', models.DateTimeField(auto_now=True)),
                ('customer', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='route_visits', to='app.customer')),
                ('order', models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name='route_visits', to='app.saleorder')),
                ('route', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='visits', to='app.route')),
                ('salesman', models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name='route_visits', to=settings.AUTH_USER_MODEL)),
            ],
            options={
                'verbose_name': 'Route Visit',
                'verbose_name_plural': 'Route Visits',
                'ordering': ['-visit_date', 'route', 'id'],
            },
        ),
        migrations.AddConstraint(
            model_name='routestop',
            constraint=models.UniqueConstraint(fields=('route', 'customer'), name='uniq_routestop_route_customer'),
        ),
        migrations.AddConstraint(
            model_name='routevisit',
            constraint=models.UniqueConstraint(fields=('visit_date', 'route', 'customer'), name='uniq_routevisit_day_route_customer'),
        ),
    ]

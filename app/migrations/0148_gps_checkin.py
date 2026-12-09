from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [('app', '0147_salesman_commission_rule')]
    operations = [
        migrations.AddField(model_name='customer', name='shop_lat',
                            field=models.FloatField(blank=True, null=True, verbose_name='Shop latitude')),
        migrations.AddField(model_name='customer', name='shop_lng',
                            field=models.FloatField(blank=True, null=True, verbose_name='Shop longitude')),
        migrations.AddField(model_name='customer', name='shop_location_at',
                            field=models.DateTimeField(blank=True, null=True)),
        migrations.AddField(model_name='routevisit', name='check_lat',
                            field=models.FloatField(blank=True, null=True)),
        migrations.AddField(model_name='routevisit', name='check_lng',
                            field=models.FloatField(blank=True, null=True)),
        migrations.AddField(model_name='routevisit', name='check_at',
                            field=models.DateTimeField(blank=True, null=True)),
        migrations.AddField(model_name='routevisit', name='check_accuracy_m',
                            field=models.FloatField(blank=True, null=True)),
        migrations.AddField(model_name='routevisit', name='check_distance_m',
                            field=models.PositiveIntegerField(blank=True, null=True)),
        migrations.AddField(model_name='routevisit', name='check_status',
                            field=models.CharField(blank=True, choices=[('verified', 'At the shop'), ('far', 'Far from the shop'), ('weak_gps', 'Weak GPS'), ('no_shop_location', 'Shop location not saved')], default='', max_length=16)),
    ]

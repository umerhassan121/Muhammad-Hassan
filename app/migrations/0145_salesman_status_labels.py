# Salesman Step 4: status labels English mein (sirf choices ke label badle, database mein kuch nahi badalta)

from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('app', '0144_salesman_collection'),
    ]

    operations = [
        migrations.AlterField(
            model_name='routevisit',
            name='status',
            field=models.CharField(choices=[('pending', 'Pending'), ('ordered', 'Ordered'), ('no_order', 'No order')], default='pending', max_length=10),
        ),
        migrations.AlterField(
            model_name='salesmancollection',
            name='status',
            field=models.CharField(choices=[('pending', 'Pending verification'), ('verified', 'Verified'), ('rejected', 'Rejected')], db_index=True, default='pending', max_length=10),
        ),
    ]

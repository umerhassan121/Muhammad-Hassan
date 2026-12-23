from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):

    dependencies = [('app', '0157_vendorpurchasepayment')]

    operations = [
        migrations.CreateModel(
            name='VendorSupplier',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('name', models.CharField(max_length=100)),
                ('phone', models.CharField(blank=True, default='', max_length=20)),
                ('address', models.CharField(blank=True, default='', max_length=200)),
                ('profile', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='own_suppliers', to='app.vendorprofile')),
            ],
            options={'ordering': ['name']},
        ),
        migrations.AddConstraint(model_name='vendorsupplier',
                                 constraint=models.UniqueConstraint(fields=('profile', 'name'), name='vsupplier_once')),
    ]

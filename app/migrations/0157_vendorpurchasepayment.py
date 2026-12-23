from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):

    dependencies = [('app', '0156_vendorpurchase_bill_no'), migrations.swappable_dependency(settings.AUTH_USER_MODEL)]

    operations = [
        migrations.CreateModel(
            name='VendorPurchasePayment',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('bill_key', models.CharField(max_length=64)),
                ('amount', models.DecimalField(decimal_places=2, max_digits=14)),
                ('request_key', models.CharField(blank=True, default='', max_length=64)),
                ('created_at', models.DateTimeField(auto_now_add=True)),
                ('cancelled_at', models.DateTimeField(blank=True, null=True)),
                ('created_by', models.ForeignKey(null=True, on_delete=django.db.models.deletion.SET_NULL, related_name='+', to=settings.AUTH_USER_MODEL)),
                ('profile', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='own_purchase_payments', to='app.vendorprofile')),
            ],
        ),
        migrations.AddIndex(model_name='vendorpurchasepayment',
                            index=models.Index(fields=['profile', 'bill_key'], name='vpayment_profile_bill')),
        migrations.AddConstraint(model_name='vendorpurchasepayment',
                                 constraint=models.UniqueConstraint(condition=models.Q(('request_key', ''), _negated=True),
                                                                    fields=('profile', 'request_key'), name='vpayment_once')),
    ]

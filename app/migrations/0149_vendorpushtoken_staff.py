from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [('app', '0148_gps_checkin')]
    operations = [migrations.AddField(
        model_name='vendorpushtoken', name='staff',
        field=models.ForeignKey(blank=True, null=True, on_delete=models.CASCADE,
                                related_name='push_tokens', to='app.vendorstaff'))]

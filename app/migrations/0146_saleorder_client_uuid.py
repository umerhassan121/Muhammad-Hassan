from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [('app', '0145_salesman_status_labels')]
    operations = [migrations.AddField(
        model_name='saleorder', name='client_uuid',
        field=models.UUIDField(blank=True, editable=False, null=True, unique=True))]

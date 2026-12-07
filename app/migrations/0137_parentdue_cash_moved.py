from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('app', '0136_sourcecash'),
    ]

    operations = [
        migrations.AddField(
            model_name='parentdue',
            name='cash_moved',
            field=models.BooleanField(default=False),
        ),
    ]

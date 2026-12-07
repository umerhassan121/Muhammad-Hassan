from django.db import migrations


class Migration(migrations.Migration):
    """A source may now have several manual entries on the same day."""

    dependencies = [
        ('app', '0128_income_service'),
    ]

    operations = [
        migrations.RemoveConstraint(
            model_name='incomeentry',
            name='uniq_income_entry_day',
        ),
    ]

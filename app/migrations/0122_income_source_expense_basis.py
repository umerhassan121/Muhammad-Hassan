from django.db import migrations, models


class Migration(migrations.Migration):
    """Income Sources: expense of a Sales-linked source can come from Purchases."""

    dependencies = [
        ('app', '0121_income_source_sales_link'),
    ]

    operations = [
        migrations.AddField(
            model_name='incomesource', name='expense_basis',
            field=models.CharField(choices=[('cogs', 'Cost of goods sold (only what was sold)'),
                                            ('purchase', 'Purchases (everything bought that day)')],
                                   default='cogs', max_length=10),
        ),
    ]

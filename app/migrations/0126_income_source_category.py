import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):
    """Income Sources: automatic link by Product Category."""

    dependencies = [
        ('app', '0125_income_cash_link'),
    ]

    operations = [
        migrations.AlterField(
            model_name='incomesource', name='link_type',
            field=models.CharField(choices=[('manual', 'Manual daily entry'),
                                            ('sales', 'Automatic from Sales / POS (by warehouse)'),
                                            ('category', 'Automatic by Product Category')],
                                   default='manual', max_length=10),
        ),
        migrations.CreateModel(
            name='IncomeSourceCategory',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('category', models.OneToOneField(on_delete=django.db.models.deletion.CASCADE,
                                                  related_name='income_source_link', to='app.category')),
                ('source', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE,
                                             related_name='category_links', to='app.incomesource')),
            ],
            options={'verbose_name': 'Income Source Category', 'verbose_name_plural': 'Income Source Categories'},
        ),
    ]

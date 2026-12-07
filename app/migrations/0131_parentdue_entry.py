import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):
    """A parent-due row can remember the daily entry that created it."""

    dependencies = [
        ('app', '0130_income_parent_due'),
    ]

    operations = [
        migrations.AddField(
            model_name='parentdue',
            name='entry',
            field=models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name='due_rows', to='app.incomeentry'),
        ),
    ]

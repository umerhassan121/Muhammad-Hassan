import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):
    """A parent-due row can remember the purchase item that created it."""

    dependencies = [
        ('app', '0131_parentdue_entry'),
    ]

    operations = [
        migrations.AddField(
            model_name='parentdue',
            name='purchase_item',
            field=models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.CASCADE, related_name='parent_due_rows', to='app.purchaseitem'),
        ),
    ]

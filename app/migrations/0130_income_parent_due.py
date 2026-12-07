import datetime

import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):
    """Child source owes its parent for purchases made with the parent's money (memo ledger)."""

    dependencies = [
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
        ('app', '0129_income_entry_many_per_day'),
    ]

    operations = [
        migrations.CreateModel(
            name='ParentDue',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('entry_date', models.DateField(default=datetime.date.today)),
                ('kind', models.CharField(choices=[('use', 'Parent ka paisa use kiya'), ('repay', 'Parent ko wapas diya')], default='use', max_length=6)),
                ('amount', models.DecimalField(decimal_places=2, max_digits=15)),
                ('note', models.CharField(blank=True, default='', max_length=255)),
                ('created_at', models.DateTimeField(auto_now_add=True)),
                ('created_by', models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name='income_parent_dues_created', to=settings.AUTH_USER_MODEL)),
                ('source', models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name='parent_dues', to='app.incomesource')),
            ],
            options={
                'verbose_name': 'Parent Due',
                'verbose_name_plural': 'Parent Dues',
                'ordering': ['-entry_date', '-id'],
            },
        ),
        migrations.AddIndex(
            model_name='parentdue',
            index=models.Index(fields=['source', 'entry_date'], name='app_incdue_src_date_idx'),
        ),
    ]

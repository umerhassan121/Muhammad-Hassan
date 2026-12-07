import datetime

import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):
    """SourceDue: source-se-source udhaar ka ledger (Part B, Step 11). Purane data ko nahi chhoo-ti."""

    dependencies = [
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
        ('app', '0137_parentdue_cash_moved'),
    ]

    operations = [
        migrations.CreateModel(
            name='SourceDue',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('kind', models.CharField(choices=[('lend', 'Udhaar liya'), ('repay', 'Wapas diya')], default='lend', max_length=6)),
                ('amount', models.DecimalField(decimal_places=2, max_digits=15)),
                ('entry_date', models.DateField(default=datetime.date.today)),
                ('note', models.CharField(blank=True, default='', max_length=255)),
                ('created_at', models.DateTimeField(auto_now_add=True)),
                ('borrower', models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name='dues_borrowed', to='app.incomesource')),
                ('created_by', models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name='source_dues_created', to=settings.AUTH_USER_MODEL)),
                ('lender', models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name='dues_lent', to='app.incomesource')),
            ],
            options={
                'verbose_name': 'Source Due (udhaar)',
                'verbose_name_plural': 'Source Dues (udhaar)',
                'ordering': ['-entry_date', '-id'],
            },
        ),
        migrations.AddIndex(
            model_name='sourcedue',
            index=models.Index(fields=['lender', 'borrower'], name='app_srcdue_pair_idx'),
        ),
    ]

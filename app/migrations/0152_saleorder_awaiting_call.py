from django.db import migrations, models


def backfill_legacy_call_flag(apps, schema_editor):
    """Purane pending guest orders jin ke notes mein 'CONFIRM BY CALL' hai (aur 'CALL CONFIRMED' nahi) unhein hold par daalo."""
    SaleOrder = apps.get_model('app', 'SaleOrder')
    (SaleOrder.objects.filter(status='pending', notes__contains='CONFIRM BY CALL')
     .exclude(notes__contains='CALL CONFIRMED')
     .update(awaiting_call=True))


class Migration(migrations.Migration):
    """Guest Step 6: SaleOrder.awaiting_call (asal hold) + call_confirmed_at. Purane notes wale pending orders ka backfill."""

    dependencies = [('app', '0151_sale_bill_no_longer')]

    operations = [
        migrations.AddField(
            model_name='saleorder', name='awaiting_call',
            field=models.BooleanField(db_index=True, default=False,
                                      help_text='Bade guest order par admin ke call confirm karne tak vendor se chhupa rehta hai'),
        ),
        migrations.AddField(
            model_name='saleorder', name='call_confirmed_at',
            field=models.DateTimeField(blank=True, null=True,
                                       help_text='Admin ne kab call confirm kiya (vendor ke jawab ki ghari yahan se shuru hoti hai)'),
        ),
        migrations.RunPython(backfill_legacy_call_flag, migrations.RunPython.noop),
    ]

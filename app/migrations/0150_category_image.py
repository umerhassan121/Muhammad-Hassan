from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [('app', '0149_vendorpushtoken_staff')]
    operations = [migrations.AddField(
        model_name='category', name='image',
        field=models.ImageField(
            blank=True, null=True, upload_to='categories/', verbose_name='Category picture',
            help_text="Shop home par is category ke icon ki jagah ye picture dikhegi (square photo behtar). Khali = purana icon."))]

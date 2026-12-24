from django.contrib.auth.hashers import identify_hasher, make_password
from django.db import migrations, models


def hash_passwords(apps, schema_editor):
    """Older versions saved passwords as plain text."""
    for store in apps.get_model('store', 'Store')._default_manager.all():
        try:
            identify_hasher(store.store_password)
        except ValueError:
            store.store_password = make_password(store.store_password)
            store.save(update_fields=['store_password'])


class Migration(migrations.Migration):
    dependencies = [('store', '0002_category_category_image')]
    operations = [
        migrations.AddField('product', 'product_stock', models.PositiveIntegerField(default=0)),
        migrations.AlterField('store', 'store_password', models.CharField(max_length=128)),
        migrations.RunPython(hash_passwords, migrations.RunPython.noop),
    ]

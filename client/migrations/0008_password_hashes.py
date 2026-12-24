from django.contrib.auth.hashers import identify_hasher, make_password
from django.db import migrations, models


def hash_passwords(apps, schema_editor):
    """Older versions saved passwords as plain text."""
    for client in apps.get_model('client', 'Client')._default_manager.all():
        try:
            identify_hasher(client.client_password)
        except ValueError:
            client.client_password = make_password(client.client_password)
            client.save(update_fields=['client_password'])


class Migration(migrations.Migration):
    dependencies = [('client', '0007_reviews')]
    operations = [
        migrations.AlterField('client', 'client_password', models.CharField(max_length=128)),
        migrations.RunPython(hash_passwords, migrations.RunPython.noop),
    ]

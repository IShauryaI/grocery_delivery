from django.contrib.auth.hashers import make_password
from django.core.management import call_command
from django.core.management.base import BaseCommand

from client.models import Client
from store.models import Store

PASSWORD = 'demo-password'


class Command(BaseCommand):
    help = 'Fill an empty shop with sample products and demo accounts, for local use only'

    def handle(self, *args, **options):
        call_command('loaddata', 'fixtures/shop.json')
        Store.objects.filter(store_email__endswith='@example.com').update(store_password=make_password(PASSWORD))
        Client.objects.update_or_create(client_email='shopper@example.com', defaults={
            'client_name': 'Demo Shopper', 'client_mobile': '0000000000', 'client_address': 'Demo address',
            'client_password': make_password(PASSWORD), 'City_id': 1,
        })
        self.stdout.write('Log in as shopper@example.com, or as store1@example.com on /store/')

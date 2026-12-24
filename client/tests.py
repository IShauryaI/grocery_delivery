import hashlib
import hmac
from unittest.mock import patch

from django.core import mail
from django.core.management import call_command
from django.test import Client as Browser
from django.test import TestCase, override_settings

from store.models import Product, Store

from .models import Cart, Client, Order, OrderDetails, Reviews

PASSWORD = 'demo-password'
KEYS = {'RAZORPAY_KEY_ID': 'test-id', 'RAZORPAY_KEY_SECRET': 'test-secret'}


class ShopTest(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command('demo', verbosity=0, stdout=open('/dev/null', 'w'))
        cls.milk = Product.objects.get(product_name='Amul Milk')
        Product.objects.filter(pk=cls.milk.pk).update(product_stock=3, product_new_price='57.85')

    def shopper(self, email='shopper@example.com'):
        browser = Browser()
        if email != 'shopper@example.com':
            data = {'client_name': 'B', 'client_mobile': '1', 'client_email': email, 'client_address': 'x', 'City': 1, 'client_password': PASSWORD}
            self.assertEqual(browser.post('/ClinetSignup', data).content, b'success')
        self.assertEqual(browser.post('/ClinetLogin', {'email': email, 'password': PASSWORD}).content, b'success')
        return browser

    def store(self, number=1):
        browser = Browser()
        answer = browser.post('/store/StoreLogin', {'store_email': f'store{number}@example.com', 'store_password': PASSWORD})
        self.assertEqual(answer.content, b'success')
        return browser

    def stock(self):
        return Product.objects.get(pk=self.milk.pk).product_stock


class OrderTests(ShopTest):
    def test_order_takes_stock_and_ignores_the_price_sent_by_the_browser(self):
        browser = self.shopper()
        for _ in range(2):
            browser.post(f'/AddToCart/{self.milk.id}')
        cart = browser.get('/sendCartData').json()
        self.assertEqual((cart['subtotal'], cart['delivery'], cart['total']), ('115.70', '5.79', '121.49'))
        self.assertEqual(browser.post('/ConfirmOrder', {'payment_mtd': 'cod', 'amount': '1'}).content, b'success')
        self.assertEqual(Order.objects.get().total_price, 121.49)
        self.assertEqual((self.stock(), Cart.objects.count()), (1, 0))
        self.assertEqual(mail.outbox[0].to, ['shopper@example.com'])

    def test_cannot_add_more_than_the_stock(self):
        browser = self.shopper()
        answers = [browser.post(f'/AddToCart/{self.milk.id}').content.decode() for _ in range(4)]
        self.assertEqual(answers, ['success'] * 3 + ['Only 3 of Amul Milk in stock.'])

    def test_the_last_item_goes_to_one_shopper_only(self):
        Product.objects.filter(pk=self.milk.pk).update(product_stock=1)
        first, second = self.shopper(), self.shopper('b@example.com')
        for browser in (first, second):
            browser.post(f'/AddToCart/{self.milk.id}')
        answers = [b.post('/ConfirmOrder', {'payment_mtd': 'cod'}).content.decode() for b in (first, second)]
        self.assertEqual(answers, ['success', 'Only 0 of Amul Milk in stock.'])
        self.assertEqual((self.stock(), Order.objects.count(), Cart.objects.count()), (0, 1, 1))

    def test_empty_cart(self):
        self.assertEqual(self.shopper().post('/ConfirmOrder', {'payment_mtd': 'cod'}).content, b'Your cart is empty.')

    def test_shoppers_cannot_touch_each_others_things(self):
        first, second = self.shopper(), self.shopper('b@example.com')
        first.post(f'/AddToCart/{self.milk.id}')
        row = Cart.objects.get().id
        for url in ('IncreaseCartQuantity', 'DecreaseCartQuantity'):
            self.assertEqual(second.post(f'/{url}/{row}').status_code, 404)
        first.post('/ConfirmOrder', {'payment_mtd': 'cod'})
        order = Order.objects.get().id
        self.assertEqual((len(first.get(f'/showOrderDetails/{order}').json()), second.get(f'/showOrderDetails/{order}').json()), (1, []))

    def test_opening_a_link_changes_nothing(self):
        browser = self.shopper()
        self.assertEqual(browser.get(f'/AddToCart/{self.milk.id}').status_code, 405)
        self.assertEqual(self.store().get(f'/store/DeleteProduct/{self.milk.id}').status_code, 405)


class PaymentTests(ShopTest):
    def pay(self, browser, signature):
        return browser.post('/ConfirmOrder', {'payment_mtd': 'online', 'payment_id': 'pay_1', 'signature': signature}).content.decode()

    def test_online_payment_is_off_without_keys(self):
        browser = self.shopper()
        browser.post(f'/AddToCart/{self.milk.id}')
        self.assertEqual(browser.post('/StartPayment').status_code, 400)
        self.assertEqual(self.pay(browser, 'x'), 'The payment could not be confirmed.')

    @override_settings(**KEYS)
    def test_only_a_correct_signature_places_the_order_and_only_once(self):
        browser = self.shopper()
        browser.post(f'/AddToCart/{self.milk.id}')
        good = hmac.new(b'test-secret', b'order_1|pay_1', hashlib.sha256).hexdigest()
        with patch('client.payments.start', return_value={'id': 'order_1', 'amount': 6074}) as start:
            browser.post('/StartPayment')
            self.assertEqual(self.pay(browser, 'fake'), 'The payment could not be confirmed.')
            browser.post('/StartPayment')
            self.assertEqual(self.pay(browser, good), 'success')
            self.assertEqual(str(start.call_args.args[0]), '60.74')
        self.assertEqual(self.pay(browser, good), 'The payment could not be confirmed.')
        self.assertEqual(Order.objects.get().payment_mtd, 'o')

    @override_settings(**KEYS)
    def test_adding_items_after_paying_is_refused(self):
        browser = self.shopper()
        browser.post(f'/AddToCart/{self.milk.id}')
        with patch('client.payments.start', return_value={'id': 'order_1', 'amount': 6074}):
            browser.post('/StartPayment')
        browser.post(f'/AddToCart/{self.milk.id}')
        good = hmac.new(b'test-secret', b'order_1|pay_1', hashlib.sha256).hexdigest()
        self.assertIn('price changed', self.pay(browser, good))
        self.assertEqual(Order.objects.count(), 0)


class AccountTests(ShopTest):
    def test_passwords_are_hashed_and_checked(self):
        self.shopper('b@example.com')
        self.assertNotIn(PASSWORD, Client.objects.get(client_email='b@example.com').client_password)
        self.assertEqual(Browser().post('/ClinetLogin', {'email': 'b@example.com', 'password': 'wrong'}).content, b'fail')

    def test_change_password(self):
        browser = self.shopper()
        change = lambda old, new, again: browser.post(  # noqa: E731
            '/UpdateClientPassword', {'old_password': old, 'new_password': new, 'confirm_password': again}).content
        self.assertEqual(change('wrong', 'next', 'next'), b'wrong')
        self.assertEqual(change(PASSWORD, 'next', 'other'), b'notSame')
        self.assertEqual(change(PASSWORD, 'next', 'next'), b'success')

    def test_same_email_cannot_sign_up_twice(self):
        data = {'client_name': 'B', 'client_mobile': '1', 'client_email': 'SHOPPER@example.com', 'client_address': 'x', 'City': 1, 'client_password': 'x'}
        self.assertEqual(Browser().post('/ClinetSignup', data).content, b'fail')

    def test_every_page_opens(self):
        for url in ('/', '/ClientLoginSignup', '/ShowProducts', f'/ShowProductDetails/{self.milk.id}', '/ShowProductsByCategory/Dairy',
                    '/ShowProductSearch/milk', '/AllStores', '/ShowStoreDetails/1', '/ShowStoreDetails/1/Dairy', '/ShowStoreSearch/mart', '/viewStoreReviews/1', '/store/'):
            self.assertEqual(Browser().get(url).status_code, 200, url)
        browser = self.shopper()
        for url in ('/ClientDashboard', '/CheckoutPage', '/orderSuccess', '/ReviewStore/1'):
            self.assertEqual(Browser().get(url).status_code, 302, url)
            self.assertEqual(browser.get(url).status_code, 200, url)
        store = self.store()
        for url in ('/store/', '/store/ManageProducts', '/store/ManageOrders', '/store/ManageReviews', '/store/ManageProfile'):
            self.assertEqual(store.get(url).status_code, 200, url)


class StoreTests(ShopTest):
    def test_a_store_cannot_change_another_stores_products(self):
        other = self.store(2)
        self.assertEqual(other.post(f'/store/DeleteProduct/{self.milk.id}').status_code, 404)
        self.assertEqual(Browser().post(f'/store/DeleteProduct/{self.milk.id}').content, b'noSession')
        self.assertTrue(Product.objects.filter(pk=self.milk.pk).exists())

    def test_update_stock_and_price(self):
        data = {'id': self.milk.id, 'product_name': 'Milk', 'product_description': 'x', 'Category': 'Dairy', 'product_price': 100, 'product_offer': 10, 'product_stock': 40}
        self.assertEqual(self.store().post('/store/updateProduct', data).content, b'success')
        self.milk.refresh_from_db()
        self.assertEqual((float(self.milk.product_new_price), self.milk.product_stock), (90, 40))
        self.assertEqual(self.store().post('/store/updateProduct', {**data, 'product_offer': 150}).content, b'failure')

    def test_delivery_and_review(self):
        browser = self.shopper()
        review = {'Store_id': 1, 'review_score': 4, 'review_title': 'Good', 'review_description': 'x'}
        browser.post('/ReviewStore', review)
        self.assertEqual(Reviews.objects.count(), 0)  # Nothing bought yet
        browser.post(f'/AddToCart/{self.milk.id}')
        browser.post('/ConfirmOrder', {'payment_mtd': 'cod'})
        item = OrderDetails.objects.get()
        self.assertEqual(self.store(2).post('/store/deliverProduct', {'order_id': item.id, 'order_delivery_status': 'd'}).status_code, 404)
        self.store().post('/store/deliverProduct', {'order_id': item.id, 'order_delivery_status': 'd'})
        self.assertEqual(Order.objects.get().order_status, 'd')
        browser.post('/ReviewStore', review)
        browser.post('/ReviewStore', {**review, 'review_score': 2})
        self.assertEqual((Reviews.objects.count(), Store.objects.get(id=1).store_rating), (1, 2))

from datetime import datetime

from decimal import Decimal

from django.conf import settings
from django.contrib.auth.hashers import check_password, make_password
from django.core.mail import send_mail
from django.db.models import Avg, Count
from django.http import HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.views.generic import View

from . import payments
from .forms import *
from .orders import CannotOrder, change_quantity, line_total, place_order, totals


class ShopperOnly(View):
    """Only a logged-in shopper gets in. `self.shopper` is their id."""

    def dispatch(self, request, *args, **kwargs):
        if 'client_info' not in request.session:
            return HttpResponse('noSession') if request.method == 'POST' else redirect('ClientLoginSignup')
        self.shopper = request.session['client_info']['id']
        return super().dispatch(request, *args, **kwargs)


def remember(request, client):
    request.session['client_info'] = {
        'id': client.id, 'name': client.client_name, 'email': client.client_email,
        'mobile': client.client_mobile, 'city': client.City_id,
    }


class Index(View):
    def get(self, request):
        category = Category.objects.all()
        Cities = City.objects.all()

        if 'client_info' in request.session:
            randomProducts = Product.objects.filter(product_status='a',
                                                    Store__City_id=request.session['client_info']['city']).order_by(
                "?")[:8]
            randomStores = Store.objects.filter(store_status='a',
                                                City_id=request.session['client_info']['city']).order_by("?")[:4]
        else:
            randomProducts = Product.objects.filter(product_status='a').order_by("?")[:8]
            randomStores = Store.objects.filter(store_status='a').order_by("?")[:4]

        return render(request, 'client/index.html',
                      {'title': 'Welcome to Daily Delivery', 'category': category, 'randomProducts': randomProducts,
                       'Cities': Cities, 'randomStores': randomStores})


class ClientLoginSignup(View):
    def get(self, request):
        if "client_info" not in request.session:
            category = Category.objects.all()
            clientRegisterForm = ClientForm()
            return render(request, 'client/clientloginSignup.html',
                          {'title': 'Login & Register', 'clientRegisterForm': clientRegisterForm, 'category': category})
        else:
            return redirect('ClientDashboard')


class ClinetLogin(View):
    def post(self, request):
        client = Client.objects.filter(client_email__iexact=request.POST.get('email', '').strip()).first()
        if client is None or not check_password(request.POST.get('password', ''), client.client_password):
            return HttpResponse('fail')
        request.session.cycle_key()
        remember(request, client)
        return HttpResponse('success')


class ClinetSignup(View):
    def post(self, request):
        form = ClientForm(request.POST)
        if not form.is_valid() or Client.objects.filter(client_email__iexact=form.cleaned_data['client_email']).exists():
            return HttpResponse('fail')
        client = form.save(commit=False)
        client.client_password = make_password(form.cleaned_data['client_password'])
        client.save()
        return HttpResponse('success')


class ClientDashboard(View):
    def get(self, request):
        if "client_info" in request.session:
            clinetInfo = Client.objects.get(id=request.session['client_info']['id'])
            cities = City.objects.all()
            category = Category.objects.all()
            orders = Order.objects.filter(Client_id=request.session['client_info']['id']).order_by('-order_date')
            reviewStore = (OrderDetails.objects.filter(Client_id=request.session['client_info']['id']).values('Store',
                                                                                                              'Store__store_name',
                                                                                                              'Store__store_image',
                                                                                                              'Store__store_rating')
                           .annotate(itemCount=Count('Store'))
                           .order_by())
            # reviewedStores = Reviews.objects.filter(Client_id=request.session['client_info']['id'])
            return render(request, 'client/clinetDashboard.html',
                          {'title': 'Client Dashboard', 'clinetInfo': clinetInfo, 'cities': cities,
                           'category': category, 'orders': orders, 'reviewStore': reviewStore, })
        else:
            return redirect('ClientLoginSignup')


class clientLogout(View):
    def get(self, request):
        request.session.pop('client_info', None)
        return redirect('ClientLoginSignup')


class UpdateClientProfile(ShopperOnly):
    def post(self, request):
        client = Client.objects.get(id=self.shopper)
        email = request.POST['client_email'].strip()
        if Client.objects.filter(client_email__iexact=email).exclude(id=client.id).exists():
            return HttpResponse('fail')
        client.client_address = request.POST['client_address']
        client.client_email = email
        client.client_mobile = request.POST['client_mobile']
        client.City = get_object_or_404(City, id=request.POST['client_city'])
        client.save()
        remember(request, client)
        return HttpResponse('success')


class UpdateClientPassword(ShopperOnly):
    def post(self, request):
        client = Client.objects.get(id=self.shopper)
        old, new = request.POST['old_password'], request.POST['new_password']
        if new != request.POST['confirm_password']:
            return HttpResponse('notSame')
        if not check_password(old, client.client_password):
            return HttpResponse('wrong')
        if old == new:
            return HttpResponse('same')
        client.client_password = make_password(new)
        client.save(update_fields=['client_password'])
        return HttpResponse('success')


# ______________________________________________________________________________________________________________________________________________________

class ShowProducts(View):
    def get(self, request):
        if 'client_info' in request.session:
            productList = Product.objects.filter(Store__City_id=request.session['client_info']['city'],
                                                 product_status='a').order_by('?')
            # get group by of all categories that have been listed by the store
            StoreProductCategories = (
                Product.objects.filter(Store__City_id=request.session['client_info']['city'], product_status='a')
                .values('Category')
                .annotate(itemCount=Count('Category'))
                .order_by())
        else:
            productList = Product.objects.filter(product_status='a').order_by('?')
            # get group by of all categories that have been listed by the store
            StoreProductCategories = (Product.objects.filter(product_status='a')
                                      .values('Category')
                                      .annotate(itemCount=Count('Category'))
                                      .order_by())
        category = Category.objects.all()
        return render(request, 'client/Products.html', {'title': 'All Products', 'productList': productList,
                                                        'StoreProductCategories': StoreProductCategories,
                                                        'current': 'All Products', 'category': category})


class ShowProductDetails(View):
    def get(self, request, *args, **kwargs):
        productId = kwargs['id']
        productInfo = get_object_or_404(Product, id=productId, product_status='a')
        category = Category.objects.all()
        return render(request, 'client/ProductDetails.html',
                      {'title': 'All Products', 'productInfo': productInfo, 'category': category})


class ShowProductsByCategory(View):
    def get(self, request, *args, **kwargs):
        Category_id = kwargs['category']
        category = Category.objects.all()
        if 'client_info' in request.session:
            productList = Product.objects.filter(Store__City_id=request.session['client_info']['city'],
                                                 product_status='a', Category_id=Category_id).order_by('?')
            # get group by of all categories that have been listed by the store
            StoreProductCategories = (
                Product.objects.filter(Store__City_id=request.session['client_info']['city'], product_status='a')
                .values('Category')
                .annotate(itemCount=Count('Category'))
                .order_by())
        else:
            productList = Product.objects.filter(product_status='a', Category_id=Category_id).order_by('?')
            # get group by of all categories that have been listed by the store
            StoreProductCategories = (Product.objects.filter(product_status='a')
                                      .values('Category')
                                      .annotate(itemCount=Count('Category'))
                                      .order_by())
        return render(request, 'client/Products.html', {'title': 'All Products', 'productList': productList,
                                                        'StoreProductCategories': StoreProductCategories,
                                                        'current': kwargs.get('category', 'Search results'), 'category': category})


class ShowProductSearch(View):
    def get(self, request, *args, **kwargs):
        search = kwargs['search']
        category = Category.objects.all()
        if 'client_info' in request.session:
            productList = Product.objects.filter(Store__City_id=request.session['client_info']['city'],
                                                 product_status='a', product_name__icontains=search).order_by('?')
            # get group by of all categories that have been listed by the store
            StoreProductCategories = (
                Product.objects.filter(Store__City_id=request.session['client_info']['city'], product_status='a')
                .values('Category')
                .annotate(itemCount=Count('Category'))
                .order_by())
        else:
            productList = Product.objects.filter(product_status='a', product_name__icontains=search).order_by('?')
            # get group by of all categories that have been listed by the store
            StoreProductCategories = (Product.objects.filter(product_status='a')
                                      .values('Category')
                                      .annotate(itemCount=Count('Category'))
                                      .order_by())
        return render(request, 'client/Products.html', {'title': 'All Products', 'productList': productList,
                                                        'StoreProductCategories': StoreProductCategories,
                                                        'current': kwargs.get('category', 'Search results'), 'category': category})


# ______________________________________________________________________________________________________________________________________________________

class AllStores(View):
    def get(self, request):
        category = Category.objects.all()
        if 'client_info' in request.session:
            storeList = Store.objects.filter(store_status='a', City_id=request.session['client_info']['city'])
        else:
            storeList = Store.objects.filter(store_status='a')
        return render(request, 'client/stores.html',
                      {'title': 'DailyDelivery Stores', 'category': category, 'storeList': storeList})


class ShowStoreSearch(View):
    def get(self, request, *args, **kwargs):
        search = kwargs['search']
        category = Category.objects.all()
        if 'client_info' in request.session:
            storeList = Store.objects.filter(City_id=request.session['client_info']['city'],
                                             store_status='a', store_name__icontains=search).order_by('?')
            # get group by of all categories that have been listed by the store
        else:
            storeList = Store.objects.filter(store_status='a', store_name__icontains=search).order_by('?')

        return render(request, 'client/stores.html',
                      {'title': 'DailyDelivery Stores', 'category': category, 'storeList': storeList})


class ShowStoreDetails(View):
    def get(self, request, *args, **kwargs):
        storeId = kwargs['id']
        storeInfo = get_object_or_404(Store, id=storeId, store_status='a')
        category = Category.objects.all()
        if 'category' in kwargs:
            categoryId = kwargs['category']
            StoreProducts = Product.objects.filter(Store_id=storeId, Category=categoryId, product_status='a')
            current = categoryId

        else:
            StoreProducts = Product.objects.filter(Store_id=storeId, product_status='a')
            current = 'All Products'

        # get group by of all categories that have been listed by the store
        StoreProductCategories = (Product.objects.filter(Store_id=storeId, product_status='a')
                                  .values('Category')
                                  .annotate(itemCount=Count('Category'))
                                  .order_by())

        return render(request, 'client/storeDetails.html',
                      {'title': f"{storeInfo.store_name}'s Details", 'storeInfo': storeInfo,
                       'StoreProducts': StoreProducts, 'StoreProductCategories': StoreProductCategories,
                       'current': current, 'category': category, })


class viewStoreReviews(View):
    def get(self, request, *args, **kwargs):
        storeId = kwargs['id']
        storeInfo = get_object_or_404(Store, id=storeId, store_status='a')
        reviews = Reviews.objects.filter(Store_id=storeId)

        StoreProductCategories = (Product.objects.filter(Store_id=storeId, product_status='a')
                                  .values('Category')
                                  .annotate(itemCount=Count('Category'))
                                  .order_by())

        return render(request, 'client/clientStoreReviews.html',
                      {'title': f"{storeInfo.store_name}'s Details", 'storeInfo': storeInfo,
                       'StoreProductCategories': StoreProductCategories,
                       'reviews': reviews, })


# ______________________________________________________________________________________________________________________________________________________


class ChangeCart(ShopperOnly):
    change = 1

    def post(self, request, id):
        try:
            change_quantity(self.shopper, self.product_id(id), self.change)
        except CannotOrder as problem:
            return HttpResponse(str(problem))
        return HttpResponse('success')

    def product_id(self, id):
        """The cart buttons send a cart row, and it must be the shopper's own."""
        return get_object_or_404(Cart, id=id, Client_id=self.shopper).Product_id


class AddToCart(ChangeCart):
    def product_id(self, id):
        return id


class sendCartData(View):
    def get(self, request):
        shopper = request.session.get('client_info', {}).get('id')
        items = Cart.objects.filter(Client_id=shopper).select_related('Product', 'Store')
        rows = [
            {'id': item.id, 'Product': item.Product.product_name, 'Store': item.Store.store_name,
             'cart_quantity': item.cart_quantity, 'cart_total_price': line_total(item)}
            for item in items
        ]
        return JsonResponse({'items': rows, **totals(items)})


class DecreaseCartQuantity(ChangeCart):
    change = -1


class IncreaseCartQuantity(ChangeCart):
    pass


# ______________________________________________________________________________________________________________________________________________________


class CheckoutPage(ShopperOnly):
    def get(self, request):
        return render(request, 'client/checkoutPage.html', {
            'title': 'Checkout Order', 'category': Category.objects.all(), 'online_payment': payments.is_on(),
        })


class StartPayment(ShopperOnly):
    """Ask Razorpay for an order with a price that the server worked out."""

    def post(self, request):
        total = totals(Cart.objects.filter(Client_id=self.shopper).select_related('Product'))['total']
        if not payments.is_on() or total <= 0:
            return JsonResponse({'error': 'Online payment is not available.'}, status=400)
        order = payments.start(total)
        request.session['payment'] = {'order_id': order['id'], 'total': str(total)}
        return JsonResponse({'key': settings.RAZORPAY_KEY_ID, 'order_id': order['id'], 'amount': order['amount']})


class ConfirmOrder(ShopperOnly):
    def post(self, request):
        method, paid = 'c', None
        if request.POST.get('payment_mtd') == 'online':
            payment = request.session.pop('payment', None)
            real = payment and payments.is_on() and payments.is_real(
                payment['order_id'], request.POST.get('payment_id', ''), request.POST.get('signature', '')
            )
            if not real:
                return HttpResponse('The payment could not be confirmed.')
            method, paid = 'o', Decimal(payment['total'])
        try:
            order = place_order(self.shopper, method, paid)
        except CannotOrder as problem:
            return HttpResponse(str(problem))
        client = order.Client
        send_mail(
            f'Order {order.id} is placed',
            f'Dear {client.client_name},\n\nThank you for your order. The total is {order.total_price:.2f} rupees.\n'
            f'Your order number is {order.id}.',
            settings.DEFAULT_FROM_EMAIL, [client.client_email], fail_silently=True,
        )
        return HttpResponse('success')


class orderSuccess(ShopperOnly):
    def get(self, request):
        return render(request, 'client/orderSuccess.html', {'title': 'order Successful'})


# ______________________________________________________________________________________________________________________________________________________


class showOrderDetails(ShopperOnly):
    def get(self, request, *args, **kwargs):
        orderId = kwargs['id']
        orderDetails = OrderDetails.objects.filter(Order_id=orderId, Client_id=self.shopper)
        orderDetailsList = []
        for rows in orderDetails:
            orderDetailsList.append({
                'id': rows.id,
                'store_name': rows.Store.store_name,
                'product_name': rows.Product.product_name,
                'product_image': str(rows.Product.product_image),
                'product_price': rows.Product.product_new_price,
                'total_price': rows.item_total_price,
                'product_quantity': rows.item_quantity,
                'product_delivery_status': rows.order_delivery_status
            })
        return JsonResponse(orderDetailsList, safe=False)


# ______________________________________________________________________________________________________________________________________________________


class ReviewStore(ShopperOnly):
    def get(self, request, id):
        return render(request, 'client/clientReviewStore.html', {'title': f'Review {id}', 'reviewStore': get_object_or_404(Store, id=id)})

    def post(self, request, id=None):
        store = get_object_or_404(Store, id=request.POST['Store_id'])
        if not OrderDetails.objects.filter(Store=store, Client_id=self.shopper).exists():
            return redirect('ClientDashboard')  # Only people who bought something can review
        score = min(max(round(float(request.POST['review_score'])), 1), 5)
        Reviews.objects.update_or_create(Store=store, Client_id=self.shopper, defaults={
            'review_score': score, 'review_title': request.POST['review_title'],
            'review_description': request.POST['review_description'], 'review_date': datetime.now().date(),
        })
        store.store_rating = round(Reviews.objects.filter(Store=store).aggregate(average=Avg('review_score'))['average'], 1)
        store.save(update_fields=['store_rating'])
        return redirect('ClientDashboard')



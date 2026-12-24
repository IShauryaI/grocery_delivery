from django.contrib.auth.hashers import check_password, make_password
from django.http import HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.views.generic import View

from .forms import *
from .models import *
from client.models import *

#______________________________________________________________________________________________________________________________________________________

# STORE RELATED

class StoreOnly(View):
    """Only a logged-in, accepted store gets in. `self.store` is that store."""

    must_be_accepted = True

    def dispatch(self, request, *args, **kwargs):
        self.store = Store.objects.filter(id=request.session.get('store_info', {}).get('id')).first()
        if self.store is None or (self.must_be_accepted and self.store.store_status != 'a'):
            return HttpResponse('noSession') if request.method == 'POST' else redirect('Index')
        return super().dispatch(request, *args, **kwargs)


class Index(View):
    def get(self, request):
        store_form = StoreForm()
        product = []
        orderDetails = []
        if 'store_info' in request.session:
            product = Product.objects.filter(Store_id=request.session['store_info']['id'], product_status='a')
            orderDetails = OrderDetails.objects.filter(Store_id=request.session['store_info']['id'], order_delivery_status='d')
        return render(request, 'store/index.html', {'title': 'Index | Grocery Delivery Store ', 'store_form': store_form, 'product': product, 'orderDetails': orderDetails})


class StoreSignup(View):
    def post(self, request):
        form = StoreForm(request.POST, request.FILES)
        if not form.is_valid() or Store.objects.filter(store_email__iexact=form.cleaned_data['store_email']).exists():
            return HttpResponse('fail')
        store = form.save(commit=False)
        store.store_password = make_password(form.cleaned_data['store_password'])
        store.save()
        return HttpResponse('success')


class StoreLogin(View):
    def post(self, request):
        store = Store.objects.filter(store_email__iexact=request.POST.get('store_email', '').strip()).first()
        if store is None or not check_password(request.POST.get('store_password', ''), store.store_password):
            return HttpResponse('fail')
        request.session.cycle_key()
        request.session['store_info'] = {
            'id': store.id, 'name': store.store_name, 'email': store.store_email,
            'status': store.store_status, 'rating': store.store_rating,
        }
        return HttpResponse('success')


class StoreLogout(View):
    def get(self, request):
        request.session.pop('store_info', None)
        return redirect('Index')

#______________________________________________________________________________________________________________________________________________________

# PRODUCT RELATED

class ManageProducts(View):
    def get(self, request):
        if 'store_info' in request.session and request.session['store_info']['status'] == 'a':
            addProductForm = ProductForm()
            categories = Category.objects.all()
            return render(request, 'store/manageProducts.html', {'title': 'Store Products | Grocery Delivery Store', 'addProductForm':addProductForm, 'categories': categories})
        else:
            return redirect('Index')


class ViewStoreProduct(StoreOnly):
    def get(self, request):
        return JsonResponse(list(Product.objects.filter(Store=self.store).values()), safe=False)


class DeleteProduct(StoreOnly):
    def post(self, request, id):
        get_object_or_404(Product, id=id, Store=self.store).delete()
        return HttpResponse('success')


def set_price(product):
    """Work out the selling price. Return False when the numbers make no sense."""
    price, offer = int(product.product_price), int(product.product_offer)
    product.product_new_price = str(round(price * (100 - offer) / 100, 2))
    return price > 0 and 0 <= offer < 100


class AddProduct(StoreOnly):
    def post(self, request):
        form = ProductForm(request.POST, request.FILES)
        if not form.is_valid():
            return HttpResponse('failure')
        product = form.save(commit=False)
        product.Store = self.store
        if not set_price(product):
            return HttpResponse('failure')
        product.save()
        return HttpResponse('success')


class updateProduct(StoreOnly):
    def post(self, request):
        product = get_object_or_404(Product, id=request.POST['id'], Store=self.store)
        product.product_name = request.POST['product_name']
        product.product_description = request.POST['product_description']
        product.Category = get_object_or_404(Category, pk=request.POST['Category'])
        try:
            product.product_price = int(request.POST['product_price'])
            product.product_offer = int(request.POST['product_offer'])
            product.product_stock = max(0, int(request.POST['product_stock']))
        except ValueError:
            return HttpResponse('failure')
        if not set_price(product):
            return HttpResponse('failure')
        if request.FILES.get('product_image'):
            product.product_image = request.FILES['product_image']
        product.save()
        return HttpResponse('success')


class ManageOrders(View):
    def get(self, request):
        if 'store_info' in request.session and request.session['store_info']['status'] == 'a':
            DeliveredOrderItems = OrderDetails.objects.filter(Store_id=request.session['store_info']['id'], order_delivery_status='d')
            PendingOrderItems = OrderDetails.objects.filter(Store_id=request.session['store_info']['id'], order_delivery_status='p')

            return render(request, 'store/manageOrders.html', {'title': 'Store Orders | Grocery Delivery Store', 'PendingOrderItems':PendingOrderItems, 'DeliveredOrderItems':DeliveredOrderItems })
        else:
            return redirect('Index')

class deliverProduct(StoreOnly):
    def post(self, request):
        item = get_object_or_404(OrderDetails, id=request.POST['order_id'], Store=self.store)
        if request.POST['order_delivery_status'] not in dict(OrderDetails.orderstatus):
            return HttpResponse('fail')
        item.order_delivery_status = request.POST['order_delivery_status']
        item.save(update_fields=['order_delivery_status'])
        # The whole order is delivered when every item is
        waiting = OrderDetails.objects.filter(Order=item.Order, order_delivery_status='p').exists()
        Order.objects.filter(id=item.Order_id).update(order_status='p' if waiting else 'd')
        return HttpResponse('success')


class ManageReviews(View):
    def get(self, request):
        if 'store_info' in request.session and request.session['store_info']['status'] == 'a':
            reviews = Reviews.objects.filter(Store_id=request.session['store_info']['id'])
            return render(request, 'store/manageReviews.html', {'title': 'Store Reviews | Grocery Delivery Store', 'reviews':reviews})
        else:
            return redirect('Index')

#______________________________________________________________________________________________________________________________________________________


class ManageStoreProfile(StoreOnly):
    must_be_accepted = False

    def get(self, request):
        if 'store_info' in request.session:
            storeInfo = Store.objects.get(id=request.session['store_info']['id'])
            return render(request, 'store/manageProfile.html', {'title': 'Store Profile | Grocery Delivery Store', 'storeInfo':storeInfo})
        else:
            return redirect('Index')

class UpdateStoreProfile(StoreOnly):
    must_be_accepted = False

    def post(self, request):
        storeInfo = Store.objects.get(id=request.session['store_info']['id'])

        storeInfo.store_email = request.POST['store_email']
        storeInfo.store_mobile = request.POST['store_mobile']

        if 'store_image' in request.FILES:
            storeInfo.store_image=request.FILES['store_image']
        storeInfo.save()
        return HttpResponse('success')


class UpdateStorePassword(StoreOnly):
    must_be_accepted = False

    def post(self, request):
        old, new = request.POST['old_password'], request.POST['new_password']
        if new != request.POST['confirm_password']:
            return HttpResponse('notSame')
        if not check_password(old, self.store.store_password):
            return HttpResponse('wrong')
        if old == new:
            return HttpResponse('same')
        self.store.store_password = make_password(new)
        self.store.save(update_fields=['store_password'])
        return HttpResponse('success')



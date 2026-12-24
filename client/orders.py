"""Cart totals, stock and placing an order. Prices always come from the database."""

from decimal import ROUND_HALF_UP, Decimal

from django.db import transaction
from django.utils import timezone

from store.models import Product

from .models import Cart, Order, OrderDetails

CENT = Decimal('0.01')
DELIVERY_RATE, HIGHEST_DELIVERY = Decimal('0.05'), Decimal('40')


class CannotOrder(Exception):
    """The message is safe to show to the shopper."""


def money(value) -> Decimal:
    return Decimal(str(value)).quantize(CENT, ROUND_HALF_UP)


def line_total(item: Cart) -> Decimal:
    return money(item.Product.product_new_price) * item.cart_quantity


def totals(items) -> dict[str, Decimal]:
    subtotal = sum((line_total(item) for item in items), Decimal(0))
    delivery = min(money(subtotal * DELIVERY_RATE), HIGHEST_DELIVERY)
    return {'subtotal': subtotal, 'delivery': delivery, 'total': subtotal + delivery}


def change_quantity(client_id: int, product_id: int, change: int) -> None:
    product = Product.objects.filter(id=product_id, product_status='a', Store__store_status='a').first()
    if product is None:
        raise CannotOrder('This product is not for sale.')
    item = Cart.objects.filter(Client_id=client_id, Product=product).first()
    quantity = (item.cart_quantity if item else 0) + change
    if quantity > product.product_stock and change > 0:
        raise CannotOrder(f'Only {product.product_stock} of {product.product_name} in stock.')
    if quantity <= 0:
        if item:
            item.delete()
        return
    item = item or Cart(Client_id=client_id, Product=product, Store_id=product.Store_id)
    item.cart_quantity = quantity
    item.cart_total_price = str(money(product.product_new_price) * quantity)
    item.save()


@transaction.atomic
def place_order(client_id: int, payment: str, paid: Decimal | None = None) -> Order:
    """Save the order and take the items out of stock, or change nothing at all."""
    items = list(Cart.objects.filter(Client_id=client_id).select_related('Product').order_by('Product_id'))
    if not items:
        raise CannotOrder('Your cart is empty.')
    # Lock the products, so two shoppers cannot buy the last one
    stock = {p.id: p for p in Product.objects.select_for_update().filter(id__in=[i.Product_id for i in items]).order_by('id')}
    for item in items:
        item.Product = stock[item.Product_id]
        if item.cart_quantity > item.Product.product_stock:
            raise CannotOrder(f'Only {item.Product.product_stock} of {item.Product.product_name} in stock.')
    amount = totals(items)['total']
    if paid is not None and paid != amount:
        raise CannotOrder('The price changed. Please check your cart and pay again.')
    order = Order.objects.create(Client_id=client_id, order_date=timezone.localdate(), total_price=float(amount), payment_mtd=payment)
    for item in items:
        OrderDetails.objects.create(
            Order=order, Product=item.Product, Store_id=item.Store_id, Client_id=client_id,
            item_quantity=item.cart_quantity, item_total_price=str(line_total(item)),
        )
        item.Product.product_stock -= item.cart_quantity
        item.Product.save(update_fields=['product_stock'])
        item.delete()
    return order

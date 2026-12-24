"""Online payment with Razorpay. The server sets the price and checks the signature."""

from decimal import Decimal

import razorpay
from django.conf import settings


def is_on() -> bool:
    return bool(settings.RAZORPAY_KEY_ID and settings.RAZORPAY_KEY_SECRET)


def _client() -> razorpay.Client:
    return razorpay.Client(auth=(settings.RAZORPAY_KEY_ID, settings.RAZORPAY_KEY_SECRET))


def start(total: Decimal) -> dict:
    return _client().order.create({'amount': int(total * 100), 'currency': 'INR'})


def is_real(order_id: str, payment_id: str, signature: str) -> bool:
    try:
        return bool(_client().utility.verify_payment_signature(
            {'razorpay_order_id': order_id, 'razorpay_payment_id': payment_id, 'razorpay_signature': signature}
        ))
    except razorpay.errors.SignatureVerificationError:
        return False

// The server sets the price and checks every online payment. This file only opens the payment window.

async function payOnline(mobile, email, formdata) {
    const response = await send('/StartPayment');
    const order = await response.json();
    if (!response.ok) {
        swal({title: 'Payment not available', text: order.error, icon: 'warning'});
        return;
    }
    new Razorpay({
        key: order.key,
        order_id: order.order_id,
        amount: order.amount,
        currency: 'INR',
        name: 'Daily Delivery',
        prefill: {contact: mobile, email},
        handler: (paid) => {
            formdata.append('payment_id', paid.razorpay_payment_id);
            formdata.append('signature', paid.razorpay_signature);
            confirmOrder(formdata);
        },
    }).open();
}

async function confirmOrder(formdata) {
    const answer = await (await send('/ConfirmOrder', formdata)).text();
    if (answer === 'success') {
        window.location.href = '/orderSuccess';
    } else if (answer === 'noSession') {
        window.location.href = '/ClientLoginSignup';
    } else {
        swal({title: 'Order not placed', text: answer, icon: 'warning'});
        getCartEntries();
    }
}

# Grocery Delivery

An online grocery shop where several stores sell in one place. Shoppers fill a cart and order. Stores manage their products, stock and deliveries. An admin approves new stores and products.

## What it does

| Who | What they can do |
| --- | --- |
| Shopper | Search products in their city, order with cash or online payment, follow orders, review stores they bought from |
| Store | Add products, set prices and stock, mark items as delivered, read reviews |
| Admin | Approve stores and products, manage categories and cities |

## Rules that keep orders correct

- **Stock:** products are locked while an order is saved, so two shoppers cannot buy the last item. If anything goes wrong, nothing is saved.
- **Prices:** the server works out every total. A price sent by the browser is ignored.
- **Online payment:** the server creates the Razorpay order and checks the signature. Each payment can place one order only.
- **Accounts:** passwords are saved as hashes. Shoppers and stores can open and change only their own data.

## Run it with Docker

```bash
git clone https://github.com/IShauryaI/grocery_delivery.git
cd grocery_delivery
cp .env.example .env      # then fill in the first two values
docker compose up --build
```

In a second terminal, add sample products and demo accounts:

```bash
docker compose exec web python manage.py demo
```

Open `http://localhost:8000` and log in as `shopper@example.com`, or open `http://localhost:8000/store/` and log in as `store1@example.com`. The password for both is `demo-password`.

## Run it without Docker

```bash
python -m venv venv
source venv/bin/activate
pip install -r requirements.txt    # needs the MySQL client library
export DEBUG=True
python manage.py migrate
python manage.py demo
python manage.py runserver
```

This uses a local SQLite file.

## Test it

```bash
DEBUG=True python manage.py test
```

There are 16 tests. They cover stock, totals, payment checks, accounts, and what each person may change. On every pull request, GitHub also starts the shop with Docker and MySQL and places an order.

## How it is built

- **Django 5.2** and **MySQL**, or SQLite for local work
- **Bootstrap** pages with plain JavaScript
- **Razorpay** for online payment, with cash on delivery as the default
- **Docker** and **GitHub Actions**

| File | What it does |
| --- | --- |
| `client/orders.py` | Cart totals, stock and placing an order |
| `client/payments.py` | Online payment |
| `client/views.py` | Shopper pages |
| `store/views.py` | Store pages |

## Limits

- If a price changes or stock runs out after an online payment, the order is refused and the refund has to be made by hand in Razorpay.
- Online payment is tested with made-up keys, not with the real Razorpay service.

## License

MIT, see [LICENSE](LICENSE).

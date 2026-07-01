# FastAPI Ecommerce Application

Small ecommerce web application built with FastAPI, SQLAlchemy, and a REST API consumed by a browser UI.

## Architecture

```text
+----------------------+
|    Web Browser       |
+----------+-----------+
           |
      HTTPS/REST
           |
+----------v-----------+
|    Nginx (Optional)  |
+----------+-----------+
           |
+----------v-----------+
|    FastAPI App       |
+----------+-----------+
           |
+----------+-----------+----------+
|          |                      |
|          |                      |
v          v                      v
Authentication  Business Logic    Product Search
           \          /
            \        /
             v      v
          SQLAlchemy ORM
                |
      PostgreSQL/MySQL/SQLite
                |
       +--------+--------+
       |                 |
 Product Images      Order Data
 Static Files        Database
```

## Features

- Product catalog with category filtering, price filters, search, sorting, pricing, inventory, details, and images.
- User registration and token-based login.
- Authenticated order creation with stock checks and order history.
- Authenticated product ratings and comments.
- SQLAlchemy ORM models for users, tokens, products, orders, order items, and ratings.
- SQLite default for quick local runs; PostgreSQL/MySQL can be used via `DATABASE_URL`.

## Setup

```bash
cd ecommerce_app
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

## Run

```bash
uvicorn app.main:app --reload --port 8000
```

Open `http://127.0.0.1:8000`.

The first run creates the database tables and seeds demo products automatically.

## Database

The default database is local SQLite:

```bash
DATABASE_URL=sqlite:///./ecommerce.db
```

Examples for production-style databases:

```bash
DATABASE_URL=postgresql+psycopg://shop_user:shop_password@localhost:5432/shop_db
DATABASE_URL=mysql+pymysql://shop_user:shop_password@localhost:3306/shop_db
```

## API Quick Start

Register:

```bash
curl -X POST http://127.0.0.1:8000/api/auth/register \
  -H "Content-Type: application/json" \
  -d '{"email":"customer@example.com","full_name":"Asha Rao","password":"secret123"}'
```

Login:

```bash
curl -X POST http://127.0.0.1:8000/api/auth/login \
  -H "Content-Type: application/json" \
  -d '{"email":"customer@example.com","password":"secret123"}'
```

List products:

```bash
curl "http://127.0.0.1:8000/api/products?search=coffee&sort=price_asc"
```

Create an order:

```bash
curl -X POST http://127.0.0.1:8000/api/orders \
  -H "Content-Type: application/json" \
  -H "Authorization: Bearer YOUR_TOKEN" \
  -d '{
    "items": [{"product_id": 1, "quantity": 2}],
    "shipping": {
      "name": "Asha Rao",
      "address": "221 Baker Street",
      "city": "Bengaluru",
      "state": "Karnataka",
      "postal_code": "560001"
    }
  }'
```

Rate a product:

```bash
curl -X POST http://127.0.0.1:8000/api/products/1/ratings \
  -H "Content-Type: application/json" \
  -H "Authorization: Bearer YOUR_TOKEN" \
  -d '{"score": 5, "comment": "Excellent quality."}'
```

## Tests

```bash
pytest
```

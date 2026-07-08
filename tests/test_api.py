from fastapi.testclient import TestClient

from app.main import create_app


def make_client(tmp_path):
    database_url = f"sqlite:///{tmp_path / 'test.db'}"
    app = create_app(database_url=database_url)
    return TestClient(app)


def register(client, email="customer@example.com"):
    response = client.post(
        "/api/auth/register",
        json={"email": email, "full_name": "Asha Rao", "password": "secret123"},
    )
    assert response.status_code == 201
    return response.json()["access_token"]


def test_lists_seeded_products(tmp_path):
    with make_client(tmp_path) as client:
        response = client.get("/api/products")

    assert response.status_code == 200
    products = response.json()
    assert len(products) >= 6
    assert {"id", "name", "price", "inventory", "average_rating"} <= set(products[0])


def test_register_login_and_me(tmp_path):
    with make_client(tmp_path) as client:
        token = register(client)
        login_response = client.post(
            "/api/auth/login",
            json={"email": "customer@example.com", "password": "secret123"},
        )
        me_response = client.get("/api/me", headers={"Authorization": f"Bearer {token}"})

    assert login_response.status_code == 200
    assert me_response.status_code == 200
    assert me_response.json()["email"] == "customer@example.com"


def test_create_order_reduces_inventory_and_lists_order(tmp_path):
    with make_client(tmp_path) as client:
        token = register(client)
        product = client.get("/api/products").json()[0]
        order_response = client.post(
            "/api/orders",
            headers={"Authorization": f"Bearer {token}"},
            json={
                "items": [{"product_id": product["id"], "quantity": 2}],
                "shipping": {
                    "name": "Asha Rao",
                    "address": "221 Baker Street",
                    "city": "Bengaluru",
                    "state": "Karnataka",
                    "postal_code": "560001",
                },
            },
        )
        updated_product = client.get(f"/api/products/{product['slug']}").json()
        orders_response = client.get("/api/orders", headers={"Authorization": f"Bearer {token}"})

    assert order_response.status_code == 201
    assert order_response.json()["total_cents"] == product["price_cents"] * 2
    assert updated_product["inventory"] == product["inventory"] - 2
    assert len(orders_response.json()) == 1


def test_rate_product_updates_average(tmp_path):
    with make_client(tmp_path) as client:
        token = register(client)
        product = client.get("/api/products").json()[0]
        rating_response = client.post(
            f"/api/products/{product['id']}/ratings",
            headers={"Authorization": f"Bearer {token}"},
            json={"score": 5, "comment": "Excellent quality."},
        )
        product_response = client.get(f"/api/products/{product['slug']}")
        ratings_response = client.get(f"/api/products/{product['id']}/ratings")

    assert rating_response.status_code == 201
    assert product_response.json()["average_rating"] == 5.0
    assert product_response.json()["rating_count"] == 1
    assert ratings_response.json()[0]["comment"] == "Excellent quality."


def test_search_and_price_filters(tmp_path):
    with make_client(tmp_path) as client:
        response = client.get("/api/products", params={"search": "coffee", "max_price": 5000})

    assert response.status_code == 200
    products = response.json()
    assert len(products) == 1
    assert "Coffee" in products[0]["name"]


def test_price_sort_directions(tmp_path):
    with make_client(tmp_path) as client:
        asc_response = client.get("/api/products", params={"sort": "price_asc"})
        desc_response = client.get("/api/products", params={"sort": "price_desc"})

    assert asc_response.status_code == 200
    assert desc_response.status_code == 200

    asc_prices = [product["price_cents"] for product in asc_response.json()]
    desc_prices = [product["price_cents"] for product in desc_response.json()]

    assert asc_prices == sorted(asc_prices)
    assert desc_prices == sorted(desc_prices, reverse=True)
    assert desc_prices == list(reversed(asc_prices))

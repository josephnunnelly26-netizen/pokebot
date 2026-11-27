from fastapi.testclient import TestClient

from app.main import app
from conftest import H


def test_health_public():
    with TestClient(app) as c:
        r = c.get("/api/health")
        assert r.status_code == 200
        assert r.json()["database"] is True


def test_requires_login():
    with TestClient(app) as c:
        assert c.get("/api/products").status_code == 401
        assert c.get("/api/overview").status_code == 401


def test_csrf_header_required(client):
    r = client.post("/api/products", json={"name": "x", "retailer_key": "demo"}, headers={"X-Requested-With": ""})
    assert r.status_code == 403


def test_login_rate_limit():
    with TestClient(app) as c:
        codes = [c.post("/api/auth/login", json={"username": "admin", "password": "wrong"}, headers=H).status_code
                 for _ in range(7)]
        assert codes[:5] == [401] * 5 and codes[-1] == 429


def test_product_crud(client):
    r = client.post("/api/products", json={"name": "Test ETB", "retailer_key": "demo", "msrp": 49.99,
                                           "max_price": 55, "priority": "high"})
    assert r.status_code == 200, r.text
    pid = r.json()["id"]
    assert client.get(f"/api/products/{pid}").json()["name"] == "Test ETB"
    body = r.json() | {"name": "Edited ETB"}
    assert client.put(f"/api/products/{pid}", json=body).json()["name"] == "Edited ETB"
    dup = client.post(f"/api/products/{pid}/duplicate").json()
    assert dup["name"].endswith("(copy)") and dup["enabled"] is False
    assert client.post(f"/api/products/{pid}/pause").json()["enabled"] is False
    assert client.post(f"/api/products/{pid}/resume").json()["enabled"] is True
    assert client.delete(f"/api/products/{dup['id']}").json()["ok"]
    bad = client.post("/api/products", json={"name": "x", "retailer_key": "demo", "purchase_mode": "steal"})
    assert bad.status_code == 422


def test_settings_secrets_are_encrypted_and_masked(client):
    from app.db import SessionLocal
    from app.models import Setting
    url = "https://discord.com/api/webhooks/123/abcdefghijkl"
    r = client.put("/api/settings", json={"notifications": {"discord": {"enabled": False, "webhook_url": url}}})
    shown = r.json()["notifications"]["discord"]["webhook_url"]
    assert url not in shown and shown.startswith("••••••")
    with SessionLocal() as db:
        raw = db.get(Setting, "notifications").value["discord"]["webhook_url"]
    assert raw.startswith("enc:") and url not in raw
    # sending the masked value back keeps the saved secret
    client.put("/api/settings", json={"notifications": {"discord": {"webhook_url": shown}}})
    with SessionLocal() as db:
        from app.services import settings_store as ss
        assert ss.secret(db, "notifications", "discord", "webhook_url") == url


def test_retailers_listed(client):
    keys = {r["key"] for r in client.get("/api/retailers").json()}
    assert {"bestbuy", "walmart", "amazon", "target", "pokemoncenter", "demo"} <= keys


def test_retailer_credentials_masked(client):
    r = client.put("/api/retailers/bestbuy", json={"credentials": {"api_key": "SECRETKEY123456"}})
    assert "SECRETKEY" not in str(r.json())
    assert r.json()["configured"] is True


def test_overview(client):
    r = client.get("/api/overview")
    assert r.status_code == 200
    assert "counts" in r.json() and "server" in r.json()


def test_manual_purchase_and_budget(client):
    client.put("/api/settings", json={"budgets": {"daily": 100}})
    ok = client.post("/api/purchases", json={"product_name": "Tin", "unit_price": 20, "quantity": 2,
                                             "tax": 2.8, "est_resale_price": 35})
    assert ok.status_code == 200, ok.text
    assert ok.json()["total_cost"] == 42.8
    over = client.post("/api/purchases", json={"product_name": "Box", "unit_price": 90})
    assert over.status_code == 409
    forced = client.post("/api/purchases?force=true", json={"product_name": "Box", "unit_price": 90})
    assert forced.status_code == 200
    b = client.get("/api/budget").json()
    assert b["periods"]["daily"]["spent"] == 132.8
    client.put("/api/settings", json={"budgets": {"daily": None}})

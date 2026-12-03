"""Price negotiation, shop with cart and stock, file links."""
import io
from urllib.parse import urlsplit

import pytest

from conftest import ADMIN, CLIENT, JPEG, STRANGER, auth
from test_flow import onboard

pytestmark = pytest.mark.asyncio


async def new_service_order(client, price=25_000_000):
    o = (await client.post("/api/orders", headers=auth(CLIENT), data={"service_id": 1, "description": "x"})).json()
    await client.post(f"/api/orders/{o['id']}/price", headers=auth(ADMIN), json={"price": price})
    return o["id"]


async def balance(client):
    return (await client.get("/api/home", headers=auth(CLIENT))).json()["balance"]


async def test_negotiation_rounds_and_agreement(client, sent):
    await onboard(client)
    oid = await new_service_order(client)

    # client counters 20M -> negotiation, admin is notified, no debt yet
    r = await client.post(f"/api/orders/{oid}/counter", headers=auth(CLIENT), json={"amount": 20_000_000, "comment": "бюджет"})
    assert r.status_code == 200, r.text
    o = r.json()
    assert o["work_status"] == "negotiation" and o["client_offer"] == 20_000_000
    assert any(m["event"] == "counter_offer" and "20 000 000" in m["text"] for m in sent)
    assert (await balance(client))["debt"] == 0
    # client cannot accept while it's DarkSpace's move
    assert (await client.post(f"/api/orders/{oid}/accept", headers=auth(CLIENT))).status_code == 409

    # admin counters 22M -> back to the client
    r = await client.post(f"/api/orders/{oid}/price", headers=auth(ADMIN), json={"price": 22_000_000, "comment": "последняя"})
    assert r.json()["work_status"] == "priced" and r.json()["price"] == 22_000_000
    assert any(m["event"] == "price_set" and "новую цену" in m["text"] for m in sent)

    # client counters again (no limit), admin accepts the client's price
    await client.post(f"/api/orders/{oid}/counter", headers=auth(CLIENT), json={"amount": 21_000_000})
    assert (await client.post(f"/api/orders/{oid}/accept-counter", headers=auth(CLIENT))).status_code == 403
    r = await client.post(f"/api/orders/{oid}/accept-counter", headers=auth(ADMIN))
    o = r.json()
    assert o["work_status"] == "in_progress" and o["price"] == 21_000_000 and o["agreed_by"] == "admin"
    assert [(x["by"], x["amount"], x["result"]) for x in o["offers"]] == [
        ("admin", 25_000_000, "countered"), ("client", 20_000_000, "countered"),
        ("admin", 22_000_000, "countered"), ("client", 21_000_000, "accepted")]
    assert (await balance(client))["debt"] == 21_000_000
    assert any(m["event"] == "counter_accepted" for m in sent)


async def test_counter_validation_and_admin_cancel(client, sent):
    await onboard(client)
    oid = await new_service_order(client, 1000)
    assert (await client.post(f"/api/orders/{oid}/counter", headers=auth(CLIENT), json={"amount": 1000})).json()["error"] == "err.same_price"
    assert (await client.post(f"/api/orders/{oid}/counter", headers=auth(CLIENT), json={"amount": 0})).status_code == 422
    await client.post(f"/api/orders/{oid}/counter", headers=auth(CLIENT), json={"amount": 500})
    r = await client.post(f"/api/orders/{oid}/cancel", headers=auth(ADMIN), json={"reason": "слишком дёшево"})
    assert r.json()["work_status"] == "cancelled" and r.json()["cancelled_by"] == "admin"
    assert any(m["event"] == "order_cancelled" and "слишком дёшево" in m["text"] for m in sent)
    assert (await balance(client))["debt"] == 0


async def test_shop_cart_stock_and_flow(client, sent):
    await onboard(client)
    products = (await client.get("/api/products", headers=auth(CLIENT))).json()
    assert len(products) == 6
    mouse = next(p for p in products if p["icon"] == "mouse")
    kb = next(p for p in products if p["icon"] == "keyboard")

    # more than in stock is refused
    r = await client.post("/api/shop/orders", headers=auth(CLIENT), json={"items": [{"product_id": mouse["id"], "qty": 999}]})
    assert r.status_code == 409 and r.json()["error"] == "err.stock"

    r = await client.post("/api/shop/orders", headers=auth(CLIENT), json={
        "items": [{"product_id": mouse["id"], "qty": 3}, {"product_id": kb["id"], "qty": 2}], "comment": "в офис 2 этаж"})
    o = r.json()
    total = mouse["price"] * 3 + kb["price"] * 2
    assert o["kind"] == "product" and o["work_status"] == "review" and o["price"] == total and len(o["items"]) == 2
    assert any(m["event"] == "shop_order" and "Мышь" in m["text"] for m in sent)
    assert (await balance(client))["debt"] == 0
    # shop orders are not negotiable
    assert (await client.post(f"/api/orders/{o['id']}/price", headers=auth(ADMIN), json={"price": 1})).status_code == 409

    # admin confirms: stock is taken, debt appears
    r = await client.post(f"/api/orders/{o['id']}/approve", headers=auth(ADMIN))
    assert r.json()["work_status"] == "in_progress"
    stock = {p["id"]: p["stock"] for p in (await client.get("/api/products", headers=auth(ADMIN))).json()}
    assert stock[mouse["id"]] == mouse["stock"] - 3 and stock[kb["id"]] == kb["stock"] - 2
    assert (await balance(client))["debt"] == total

    # delivered -> client confirms receipt
    await client.post(f"/api/orders/{o['id']}/complete", headers=auth(ADMIN))
    assert any(m["event"] == "ask_done" and "получили" in m["text"].lower() for m in sent)
    r = await client.post(f"/api/orders/{o['id']}/confirm", headers=auth(CLIENT), json={"ok": True})
    assert r.json()["work_status"] == "done"


async def test_shop_cancel_returns_stock(client):
    await onboard(client)
    mouse = next(p for p in (await client.get("/api/products", headers=auth(CLIENT))).json() if p["icon"] == "mouse")
    o = (await client.post("/api/shop/orders", headers=auth(CLIENT), json={"items": [{"product_id": mouse["id"], "qty": 5}]})).json()
    # client may withdraw before confirmation
    assert (await client.post(f"/api/orders/{o['id']}/cancel", headers=auth(CLIENT), json={})).json()["work_status"] == "cancelled"

    o = (await client.post("/api/shop/orders", headers=auth(CLIENT), json={"items": [{"product_id": mouse["id"], "qty": 5}]})).json()
    await client.post(f"/api/orders/{o['id']}/approve", headers=auth(ADMIN))
    assert (await client.post(f"/api/orders/{o['id']}/cancel", headers=auth(CLIENT), json={})).status_code == 409
    await client.post(f"/api/orders/{o['id']}/cancel", headers=auth(ADMIN), json={"reason": "нет на складе"})
    after = next(p for p in (await client.get("/api/products", headers=auth(ADMIN))).json() if p["id"] == mouse["id"])
    assert after["stock"] == mouse["stock"]
    assert (await balance(client))["debt"] == 0


async def test_admin_manages_products(client):
    await onboard(client)
    data = {"name_ru": "Роутер Wi-Fi 6", "price": "890000", "stock": "4", "is_active": "true"}
    assert (await client.post("/api/products", headers=auth(CLIENT), data=data)).status_code == 403
    r = await client.post("/api/products", headers=auth(ADMIN), data=data, files={"photo": ("r.jpg", JPEG, "image/jpeg")})
    p = r.json()
    assert r.status_code == 200 and p["price"] == 890_000 and p["stock"] == 4 and p["photo_id"]
    # clients can see product photos
    assert (await client.get(f"/api/files/{p['photo_id']}", headers=auth(CLIENT))).status_code == 200
    # hide it: clients no longer see it
    r = await client.post(f"/api/products/{p['id']}", headers=auth(ADMIN),
                          data={**data, "price": "850000", "is_active": "false"})
    assert r.json()["price"] == 850_000 and r.json()["is_active"] is False
    assert all(x["id"] != p["id"] for x in (await client.get("/api/products", headers=auth(CLIENT))).json())
    assert len((await client.get("/api/products", headers=auth(ADMIN))).json()) == 7


async def test_signed_file_link_and_heic(client):
    from PIL import Image
    from pillow_heif import from_pillow

    await onboard(client)
    buf = io.BytesIO()
    from_pillow(Image.new("RGB", (20, 20), (0, 90, 200))).save(buf, format="HEIF")
    oid = await new_service_order(client, 1000)
    await client.post(f"/api/orders/{oid}/accept", headers=auth(CLIENT))
    r = await client.post(f"/api/orders/{oid}/payments", headers=auth(CLIENT), data={"amount": 1000},
                          files={"receipt": ("IMG_0001.HEIC", buf.getvalue(), "image/heic")})
    f = r.json()["payments"][0]["files"][0]
    assert f["mime"] == "image/jpeg" and f["name"] == "IMG_0001.jpg"

    r = await client.get(f"/api/files/{f['id']}/link", headers=auth(CLIENT))
    url = urlsplit(r.json()["url"])
    assert (await client.get(f"/api/files/{f['id']}/link", headers=auth(STRANGER))).status_code == 404
    got = await client.get(f"{url.path}?{url.query}")
    assert got.status_code == 200 and got.content[:3] == b"\xff\xd8\xff"
    assert (await client.get(f"{url.path}?{url.query.replace('s=', 's=0')}")).status_code == 403

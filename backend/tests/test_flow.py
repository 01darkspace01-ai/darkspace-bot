import pytest

from conftest import ADMIN, CLIENT, JPEG, PDF, STRANGER, auth

pytestmark = pytest.mark.asyncio


async def onboard(client, telegram_id=CLIENT, name="ООО Meridian") -> int:
    r = await client.post("/api/access-requests", headers=auth(telegram_id), data={
        "company_name": name, "inn": "301234567", "sphere": "Завод", "address": "Ташкент",
        "contact_name": "Иванов Иван", "contact_position": "Директор", "phone": "+998901234567",
    }, files=[("files", ("license.pdf", PDF, "application/pdf"))])
    assert r.status_code == 200, r.text
    login = f"company{telegram_id}"
    r = await client.post(f"/api/access-requests/{r.json()['id']}/approve", headers=auth(ADMIN),
                          json={"login": login, "password": "secret123"})
    assert r.status_code == 200, r.text
    # the client signs in with the login and password the admin made up
    r2 = await client.post("/api/auth/login", headers=auth(telegram_id), json={"login": login, "password": "secret123"})
    assert r2.status_code == 200, r2.text
    return r.json()["company_id"]


async def test_unsigned_requests_are_rejected(client):
    assert (await client.get("/api/me")).status_code == 401
    assert (await client.get("/api/me", headers={"X-Telegram-Init-Data": "user=%7B%22id%22%3A1%7D&hash=bad"})).status_code == 401


async def test_roles(client):
    assert (await client.get("/api/me", headers=auth(ADMIN))).json()["role"] == "main_admin"
    me = (await client.get("/api/me", headers=auth(STRANGER, "uz"))).json()
    assert me["role"] == "guest" and me["language"] == "uz"
    # guests and clients cannot reach admin endpoints
    assert (await client.get("/api/companies", headers=auth(STRANGER))).status_code == 403
    assert (await client.get("/api/dashboard", headers=auth(STRANGER))).status_code == 403


async def test_access_request_approve_and_login(client, sent):
    company_id = await onboard(client)
    assert any(m["event"] == "access_request" and m["to"] == ADMIN for m in sent)
    approved = [m for m in sent if m["event"] == "access_approved"]
    assert approved and approved[0]["to"] == CLIENT
    me = (await client.get("/api/me", headers=auth(CLIENT))).json()
    assert me["role"] == "company_admin" and me["company"]["id"] == company_id

    # Same credentials re-bind the account to another Telegram account
    text = approved[0]["text"]
    login = text.split("<code>")[1].split("</code>")[0]
    password = text.split("<code>")[2].split("</code>")[0]
    assert (await client.post("/api/auth/login", headers=auth(STRANGER), json={"login": login, "password": "x"})).status_code == 401
    assert (await client.post("/api/auth/login", headers=auth(STRANGER), json={"login": login, "password": password})).status_code == 200
    assert (await client.get("/api/me", headers=auth(STRANGER))).json()["role"] == "company_admin"


async def test_reject_access_request(client, sent):
    r = await client.post("/api/access-requests", headers=auth(STRANGER), data={
        "company_name": "Alpha", "inn": "1", "contact_name": "A", "phone": "1"})
    rid = r.json()["id"]
    dup = await client.post("/api/access-requests", headers=auth(STRANGER), data={
        "company_name": "Alpha", "inn": "1", "contact_name": "A", "phone": "1"})
    assert dup.status_code == 409
    r = await client.post(f"/api/access-requests/{rid}/reject", headers=auth(ADMIN), json={"reason": "Нет договора"})
    assert r.json()["status"] == "rejected"
    assert any(m["event"] == "access_rejected" and "Нет договора" in m["text"] for m in sent)
    me = (await client.get("/api/me", headers=auth(STRANGER))).json()
    assert me["pending_request"]["status"] == "rejected"


async def test_full_order_and_payment_cycle(client, sent):
    company_id = await onboard(client)
    services = (await client.get("/api/services", headers=auth(CLIENT))).json()
    assert len(services) == 14
    cctv = next(s for s in services if s["code"] == "cctv")

    r = await client.post("/api/orders", headers=auth(CLIENT), data={
        "service_id": cctv["id"], "description": "Нужно 8 камер", "urgency": "urgent"},
        files=[("files", ("photo.jpg", JPEG, "image/jpeg"))])
    assert r.status_code == 200, r.text
    order = r.json()
    oid = order["id"]
    assert order["work_status"] == "review" and len(order["files"]) == 1

    # client cannot set its own price; paying before acceptance is not possible
    assert (await client.post(f"/api/orders/{oid}/price", headers=auth(CLIENT), json={"price": 1})).status_code == 403
    pay = await client.post(f"/api/orders/{oid}/payments", headers=auth(CLIENT), data={"amount": 100},
                            files={"receipt": ("r.jpg", JPEG, "image/jpeg")})
    assert pay.status_code == 409

    r = await client.post(f"/api/orders/{oid}/price", headers=auth(ADMIN), json={"price": 5_000_000})
    assert r.json()["work_status"] == "priced"
    assert any(m["event"] == "price_set" and "5 000 000 сум" in m["text"] for m in sent)
    home = (await client.get("/api/home", headers=auth(CLIENT))).json()
    assert home["balance"]["debt"] == 0  # no debt before the price is accepted

    r = await client.post(f"/api/orders/{oid}/accept", headers=auth(CLIENT))
    assert r.json()["work_status"] == "in_progress"
    home = (await client.get("/api/home", headers=auth(CLIENT))).json()
    assert home["balance"] == {"ordered": 5_000_000, "paid": 0, "pending": 0, "debt": 5_000_000, "overpaid": 0}

    # partial payment: a receipt is pending until the admin confirms it
    r = await client.post(f"/api/orders/{oid}/payments", headers=auth(CLIENT), data={"amount": 2_000_000},
                          files={"receipt": ("r.jpg", JPEG, "image/jpeg")})
    assert r.json()["payment_status"] == "checking"
    pid = r.json()["payments"][0]["id"]
    assert any(m["event"] == "receipt" for m in sent)
    assert (await client.get("/api/home", headers=auth(CLIENT))).json()["balance"]["debt"] == 5_000_000

    r = await client.post(f"/api/payments/{pid}/approve", headers=auth(ADMIN))
    assert r.json()["status"] == "approved"
    assert (await client.post(f"/api/payments/{pid}/approve", headers=auth(ADMIN))).status_code == 409
    assert any(m["event"] == "payment_approved" and "3 000 000" in m["text"] for m in sent)

    # a rejected receipt does not count
    r = await client.post(f"/api/orders/{oid}/payments", headers=auth(CLIENT), data={"amount": 3_000_000},
                          files={"receipt": ("r.pdf", PDF, "application/pdf")})
    pid2 = r.json()["payments"][-1]["id"]
    await client.post(f"/api/payments/{pid2}/reject", headers=auth(ADMIN), json={"reason": "Деньги не пришли"})
    order = (await client.get(f"/api/orders/{oid}", headers=auth(CLIENT))).json()
    assert order["payment_status"] == "partial" and order["paid"] == 2_000_000

    # completion: admin marks done, client says "no", then "yes"
    assert (await client.post(f"/api/orders/{oid}/complete", headers=auth(ADMIN))).json()["work_status"] == "awaiting_confirmation"
    r = await client.post(f"/api/orders/{oid}/confirm", headers=auth(CLIENT), json={"ok": False, "comment": "2 камеры не работают"})
    assert r.json()["work_status"] == "in_progress"
    assert any(m["event"] == "not_done" and "2 камеры" in m["text"] for m in sent)
    await client.post(f"/api/orders/{oid}/complete", headers=auth(ADMIN))
    r = await client.post(f"/api/orders/{oid}/confirm", headers=auth(CLIENT), json={"ok": True})
    assert r.json()["work_status"] == "done"

    # dashboard and calendar reflect it
    dash = (await client.get("/api/dashboard", headers=auth(ADMIN))).json()
    assert dash["active_companies"] == 1 and dash["total_debt"] == 3_000_000
    assert dash["received_month"] == 2_000_000
    assert dash["top_debtors"][0]["company_id"] == company_id
    cal = (await client.get("/api/calendar", headers=auth(CLIENT))).json()
    assert {e["type"] for e in cal["events"]} == {"order", "payment"}
    assert cal["totals"] == {"ordered": 5_000_000, "paid": 2_000_000, "debt": 3_000_000}


async def test_decline_price_creates_no_debt(client):
    await onboard(client)
    r = await client.post("/api/orders", headers=auth(CLIENT), data={"service_id": 1, "description": "x"})
    oid = r.json()["id"]
    await client.post(f"/api/orders/{oid}/price", headers=auth(ADMIN), json={"price": 1_000_000})
    r = await client.post(f"/api/orders/{oid}/decline", headers=auth(CLIENT))
    assert r.json()["work_status"] == "cancelled"
    assert (await client.get("/api/home", headers=auth(CLIENT))).json()["balance"]["debt"] == 0


async def test_company_isolation_and_files(client):
    await onboard(client, CLIENT, "A")
    await onboard(client, STRANGER, "B")
    r = await client.post("/api/orders", headers=auth(CLIENT), data={"service_id": 1, "description": "secret"},
                          files=[("files", ("p.jpg", JPEG, "image/jpeg"))])
    oid, fid = r.json()["id"], r.json()["files"][0]["id"]
    assert (await client.get(f"/api/orders/{oid}", headers=auth(STRANGER))).status_code == 404
    assert (await client.get(f"/api/files/{fid}", headers=auth(STRANGER))).status_code == 404
    assert (await client.get("/api/orders", headers=auth(STRANGER))).json() == []
    f = await client.get(f"/api/files/{fid}", headers=auth(CLIENT))
    assert f.status_code == 200 and f.content == JPEG
    assert (await client.get(f"/api/files/{fid}", headers=auth(ADMIN))).status_code == 200


async def test_bad_upload_type(client):
    await onboard(client)
    r = await client.post("/api/orders", headers=auth(CLIENT), data={"service_id": 1, "description": "x"},
                          files=[("files", ("evil.html", b"<html>", "text/html"))])
    assert r.status_code == 400 and r.json()["error"] == "err.file_type"


async def test_terminate_and_restore(client, sent):
    company_id = await onboard(client)
    r = await client.post("/api/orders", headers=auth(CLIENT), data={"service_id": 1, "description": "x"})
    oid = r.json()["id"]
    await client.post(f"/api/orders/{oid}/price", headers=auth(ADMIN), json={"price": 700})
    await client.post(f"/api/orders/{oid}/accept", headers=auth(CLIENT))

    r = await client.post(f"/api/companies/{company_id}/terminate", headers=auth(ADMIN), json={"reason": "debt"})
    assert r.status_code == 200
    assert any(m["event"] == "terminated" for m in sent)
    assert (await client.get("/api/me", headers=auth(CLIENT))).json()["role"] == "blocked"
    assert (await client.get("/api/home", headers=auth(CLIENT))).status_code == 403
    company = (await client.get(f"/api/companies/{company_id}", headers=auth(ADMIN))).json()
    assert company["status"] == "terminated" and company["balance"]["debt"] == 700  # history and debt stay

    bad = await client.post(f"/api/companies/{company_id}/restore", headers=auth(ADMIN), json={"new_credentials": True})
    assert bad.status_code == 400  # new credentials must be made up by the admin
    r = await client.post(f"/api/companies/{company_id}/restore", headers=auth(ADMIN),
                          json={"new_credentials": True, "login": "meridian.new", "password": "newpass1"})
    assert r.json()["login"] and r.json()["password"]
    assert (await client.get("/api/me", headers=auth(CLIENT))).json()["role"] == "company_admin"
    companies = (await client.get("/api/companies", headers=auth(ADMIN))).json()
    assert companies[0]["status"] == "active"

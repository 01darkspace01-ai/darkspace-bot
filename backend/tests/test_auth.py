"""Login and password: main admin account, admin-made company credentials, logout, password change."""
import pytest

from conftest import ADMIN, CLIENT, STRANGER, auth
from test_flow import onboard

pytestmark = pytest.mark.asyncio
OTHER = 4000


async def role(client, tg):
    return (await client.get("/api/me", headers=auth(tg))).json()["role"]


async def test_main_admin_signs_in_with_login(client, sent):
    assert await role(client, STRANGER) == "guest"
    bad = await client.post("/api/auth/login", headers=auth(STRANGER), json={"login": "adminofdarkspace", "password": "nope"})
    assert bad.status_code == 401
    r = await client.post("/api/auth/login", headers=auth(STRANGER), json={"login": "AdminOfDarkSpace", "password": "darkadminspace"})
    assert r.status_code == 200
    assert await role(client, STRANGER) == "main_admin"
    # a second device can be signed in too, and both get admin notifications
    await client.post("/api/auth/login", headers=auth(OTHER), json={"login": "adminofdarkspace", "password": "darkadminspace"})
    assert await role(client, OTHER) == "main_admin"
    await client.post("/api/access-requests", headers=auth(CLIENT), data={"company_name": "A", "inn": "1", "contact_name": "A", "phone": "1"})
    to = {m["to"] for m in sent if m["event"] == "access_request"}
    assert {ADMIN, STRANGER, OTHER} <= to

    # logout
    await client.post("/api/auth/logout", headers=auth(OTHER))
    assert await role(client, OTHER) == "guest"

    # change password: old one stops working
    assert (await client.post("/api/auth/password", headers=auth(STRANGER), json={"old": "x", "new": "newsecret"})).status_code == 400
    assert (await client.post("/api/auth/password", headers=auth(STRANGER), json={"old": "darkadminspace", "new": "123"})).status_code == 400
    assert (await client.post("/api/auth/password", headers=auth(STRANGER), json={"old": "darkadminspace", "new": "newsecret"})).status_code == 200
    assert (await client.post("/api/auth/login", headers=auth(OTHER), json={"login": "adminofdarkspace", "password": "darkadminspace"})).status_code == 401
    assert (await client.post("/api/auth/login", headers=auth(OTHER), json={"login": "adminofdarkspace", "password": "newsecret"})).status_code == 200


async def test_admin_makes_up_company_credentials(client, sent):
    r = await client.post("/api/access-requests", headers=auth(CLIENT), data={"company_name": "Navoi Textile", "inn": "1", "contact_name": "A", "phone": "1"})
    rid = r.json()["id"]
    for login, pw, code in [("ab", "secret1", "err.login_format"), ("Navoi Textile", "secret1", "err.login_format"),
                            ("navoi", "123", "err.password_short"), ("adminofdarkspace", "secret1", "err.login_taken")]:
        bad = await client.post(f"/api/access-requests/{rid}/approve", headers=auth(ADMIN), json={"login": login, "password": pw})
        assert bad.json()["error"] == code, login
    r = await client.post(f"/api/access-requests/{rid}/approve", headers=auth(ADMIN), json={"login": "Navoi", "password": "textile2026"})
    company_id = r.json()["company_id"]
    msg = next(m for m in sent if m["event"] == "access_approved")
    assert "navoi" in msg["text"] and "textile2026" in msg["text"]
    # not linked until the client signs in
    assert await role(client, CLIENT) == "guest"
    await client.post("/api/auth/login", headers=auth(CLIENT), json={"login": "navoi", "password": "textile2026"})
    assert await role(client, CLIENT) == "company_admin"

    # admin changes login/password and signs the old Telegram out
    r = await client.post(f"/api/companies/{company_id}/credentials", headers=auth(ADMIN),
                          json={"login": "navoi.textile", "password": "fresh-pass", "unlink": True})
    assert r.json() == {"login": "navoi.textile", "telegram_linked": False}
    assert await role(client, CLIENT) == "guest"
    assert (await client.post("/api/auth/login", headers=auth(CLIENT), json={"login": "navoi", "password": "textile2026"})).status_code == 401
    assert (await client.post("/api/auth/login", headers=auth(CLIENT), json={"login": "navoi.textile", "password": "fresh-pass"})).status_code == 200
    # only the main admin may do this
    assert (await client.post(f"/api/companies/{company_id}/credentials", headers=auth(CLIENT),
                              json={"login": "x1x", "password": "zzzzzz"})).status_code == 403


async def test_company_logout_and_password(client):
    await onboard(client)
    assert (await client.post("/api/auth/password", headers=auth(CLIENT), json={"old": "secret123", "new": "better123"})).status_code == 200
    await client.post("/api/auth/logout", headers=auth(CLIENT))
    assert await role(client, CLIENT) == "guest"
    assert (await client.post("/api/auth/login", headers=auth(CLIENT), json={"login": f"company{CLIENT}", "password": "better123"})).status_code == 200

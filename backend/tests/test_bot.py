"""Drive the bot handlers with a fake Telegram (no network)."""
from datetime import datetime

import pytest
from aiogram import Bot
from aiogram.types import Update

from conftest import ADMIN, CLIENT, auth

pytestmark = pytest.mark.asyncio


class FakeBot(Bot):
    def __init__(self):
        super().__init__("123456:TESTTOKEN")
        self.calls = []

    async def __call__(self, method, request_timeout=None):
        self.calls.append(method)
        name = type(method).__name__
        if name in ("SendMessage", "EditMessageText"):
            from aiogram.types import Chat, Message
            return Message(message_id=len(self.calls), date=datetime.now(), chat=Chat(id=method.chat_id or 1, type="private"),
                           text=getattr(method, "text", ""))
        return True


def msg(uid, text, lang="ru"):
    return Update.model_validate({"update_id": 1, "message": {
        "message_id": 1, "date": 0, "chat": {"id": uid, "type": "private"},
        "from": {"id": uid, "is_bot": False, "first_name": "U", "language_code": lang}, "text": text}})


def cbq(uid, data):
    return Update.model_validate({"update_id": 2, "callback_query": {
        "id": "1", "chat_instance": "1", "data": data,
        "from": {"id": uid, "is_bot": False, "first_name": "U"},
        "message": {"message_id": 5, "date": 0, "chat": {"id": uid, "type": "private"}, "text": "x"}}})


async def test_start_language_and_quick_actions(client):
    from app.main import dp
    bot = FakeBot()

    await dp.feed_update(bot, msg(CLIENT, "/start", "uz"))
    first = bot.calls[-1]
    assert "Tilni tanlang" in first.text and "lang:uz" in str(first.reply_markup)

    bot.calls.clear()
    await dp.feed_update(bot, cbq(CLIENT, "lang:ru"))
    texts = [getattr(c, "text", "") or "" for c in bot.calls]
    assert any("Добро пожаловать" in t for t in texts)  # guest welcome in Russian

    # request access via API, then admin approves with the bot button
    r = await client.post("/api/access-requests", headers=auth(CLIENT), data={
        "company_name": "Meridian", "inn": "1", "contact_name": "A", "phone": "1"})
    rid = r.json()["id"]
    bot.calls.clear()
    # approving needs admin-made credentials: the old one-tap button points to the app
    await dp.feed_update(bot, cbq(ADMIN, f"acc_ok:{rid}"))
    assert (await client.get("/api/me", headers=auth(CLIENT))).json()["role"] == "guest"
    await client.post(f"/api/access-requests/{rid}/approve", headers=auth(ADMIN), json={"login": "meridian", "password": "secret123"})
    await client.post("/api/auth/login", headers=auth(CLIENT), json={"login": "meridian", "password": "secret123"})
    assert (await client.get("/api/me", headers=auth(CLIENT))).json()["role"] == "company_admin"

    # order -> price -> client accepts via bot button
    o = (await client.post("/api/orders", headers=auth(CLIENT), data={"service_id": 1, "description": "x"})).json()
    await client.post(f"/api/orders/{o['id']}/price", headers=auth(ADMIN), json={"price": 1000})
    await dp.feed_update(bot, cbq(CLIENT, f"price_ok:{o['id']}"))
    assert (await client.get(f"/api/orders/{o['id']}", headers=auth(CLIENT))).json()["work_status"] == "in_progress"

    # admin marks done; client says "no" with a comment typed into the chat
    await client.post(f"/api/orders/{o['id']}/complete", headers=auth(ADMIN))
    await dp.feed_update(bot, cbq(CLIENT, f"done_no:{o['id']}"))
    await dp.feed_update(bot, msg(CLIENT, "Камера не работает"))
    order = (await client.get(f"/api/orders/{o['id']}", headers=auth(CLIENT))).json()
    assert order["work_status"] == "in_progress" and order["decline_comment"] == "Камера не работает"

    # a client cannot confirm a receipt
    bot.calls.clear()
    await dp.feed_update(bot, cbq(CLIENT, "pay_ok:1"))
    assert any(type(c).__name__ == "AnswerCallbackQuery" and c.show_alert for c in bot.calls)
    await bot.session.close()


async def test_counter_offer_through_bot_chat(client):
    from app.main import dp
    from test_flow import onboard

    bot = FakeBot()
    await onboard(client)
    o = (await client.post("/api/orders", headers=auth(CLIENT), data={"service_id": 1, "description": "x"})).json()
    await client.post(f"/api/orders/{o['id']}/price", headers=auth(ADMIN), json={"price": 25_000_000})

    # client: "My price" -> types an amount with a comment
    await dp.feed_update(bot, cbq(CLIENT, f"price_cnt:{o['id']}"))
    await dp.feed_update(bot, msg(CLIENT, "сколько?"))  # not a number: asked again
    await dp.feed_update(bot, msg(CLIENT, "20 000 000 бюджет ограничен"))
    order = (await client.get(f"/api/orders/{o['id']}", headers=auth(CLIENT))).json()
    assert order["work_status"] == "negotiation" and order["client_offer"] == 20_000_000
    assert order["offers"][-1]["comment"] == "бюджет ограничен"

    # admin: counter with own price via chat, then client accepts with the button
    await dp.feed_update(bot, cbq(ADMIN, f"cnt_price:{o['id']}"))
    await dp.feed_update(bot, msg(ADMIN, "22000000"))
    await dp.feed_update(bot, cbq(CLIENT, f"price_ok:{o['id']}"))
    order = (await client.get(f"/api/orders/{o['id']}", headers=auth(CLIENT))).json()
    assert order["work_status"] == "in_progress" and order["price"] == 22_000_000

    # shop: admin confirms from the bot button
    mouse = (await client.get("/api/products", headers=auth(CLIENT))).json()[1]
    s = (await client.post("/api/shop/orders", headers=auth(CLIENT), json={"items": [{"product_id": mouse["id"], "qty": 1}]})).json()
    await dp.feed_update(bot, cbq(ADMIN, f"shop_ok:{s['id']}"))
    assert (await client.get(f"/api/orders/{s['id']}", headers=auth(CLIENT))).json()["work_status"] == "in_progress"
    await bot.session.close()

"""Shop order line -> dict (kept separate so queries.py can use it without import cycles)."""


def item_out(i) -> dict:
    return {"product_id": i.product_id, "icon": i.icon, "qty": i.qty, "price": i.price,
            "name": {"uz": i.name_uz or i.name_ru, "ru": i.name_ru, "en": i.name_en or i.name_ru}}

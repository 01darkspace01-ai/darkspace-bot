# DarkSpace Service

Закрытая B2B-платформа IT-услуг DarkSpace: **Telegram-бот + Telegram Mini App**.
Компании-партнёры заказывают услуги, DarkSpace назначает цену, клиент принимает её,
загружает чеки; долг, оплаты и календарь считаются автоматически.
Полное ТЗ: [`docs/SPEC.md`](docs/SPEC.md).

## Стек
- **backend/** — Python 3.12, FastAPI, aiogram 3 (webhook в том же процессе), SQLAlchemy 2 async, PostgreSQL.
- **frontend/** — React 18 + Vite + TypeScript, Telegram WebApp SDK. Собирается и отдаётся тем же FastAPI.
- Один Docker-контейнер, Render Blueprint в `render.yaml`.

## Как устроено
| Что | Где |
|---|---|
| Бизнес-правила (статусы, права, долг) | `backend/app/domain.py` |
| Расчёт баланса | `backend/app/finance.py` |
| Пуш-уведомления (язык получателя) | `backend/app/notify.py` |
| API для Mini App | `backend/app/api/routes.py` |
| Бот: /start, язык, кнопки быстрых действий | `backend/app/bot/` |
| Каталог из 14 услуг | `backend/app/catalog.py` |
| Переводы бота / Mini App | `backend/app/locales/*.json`, `frontend/src/locales/*.json` |

Безопасность: каждый запрос Mini App проверяет подпись `initData` Telegram; админ компании
видит только свою компанию (проверка на сервере); пароли — bcrypt; файлы лежат в закрытой
папке и отдаются только после проверки прав; расторжение — `is_active=false`, история не удаляется.

## Локальный запуск
```bash
python3 -m venv .venv && .venv/bin/pip install -r backend/requirements-dev.txt
cd frontend && npm ci && npm run build && cd ..
cp .env.example backend/.env   # заполнить BOT_TOKEN, ADMIN_IDS; PUBLIC_URL пустой = polling
cd backend && ../.venv/bin/uvicorn app.main:app --reload
```
Без Telegram: `DEV_AUTH=true`, затем `http://localhost:8000/?dev=<telegram_id>`.
Демо-данные (только для пустой базы!): `python -m scripts.seed_demo --admin <telegram_id>`.

Тесты: `cd backend && ../.venv/bin/pytest -q`
(с PostgreSQL: `TEST_DATABASE_URL=postgresql://... pytest -q`).

## Деплой: Render + Neon
База — Neon PostgreSQL; чеки и документы хранятся в ней же (`FILE_STORAGE=db`), диск Render не нужен.
1. Neon: создать проект (регион Frankfurt), скопировать connection string.
2. Render → **New → Blueprint** → репозиторий `darkspace-bot` (создаст сервис `darkspace`).
3. В Environment сервиса заполнить `DATABASE_URL` (строка Neon), `BOT_TOKEN`, `PUBLIC_URL` (адрес сервиса, `https://….onrender.com`). `ADMIN_IDS` уже в `render.yaml`.
4. После деплоя бот сам выставит описание, команды, кнопку меню и webhook.
5. Картинки бота — по инструкции [`docs/BOTFATHER.md`](docs/BOTFATHER.md).

# Создание бота в @BotFather (5 минут)

Название, описание, команды и кнопку меню бот **ставит себе сам** при запуске сервера
(на трёх языках). В BotFather нужно только создать бота и загрузить картинки.

## 1. Создать бота
1. Откройте [@BotFather](https://t.me/BotFather) → `/newbot`.
2. Имя: `DarkSpace Service`
3. Username (должен заканчиваться на `bot`), варианты:
   `DarkSpaceServiceBot`, `DarkSpaceUzBot`, `DarkSpaceB2BBot`.
4. BotFather пришлёт **токен** вида `1234567890:AAE...`.
   **Никому его не пересылайте и не вставляйте в чат.** Он вводится только в Render →
   сервис `darkspace` → Environment → `BOT_TOKEN`.

## 2. Картинки (файлы в `docs/bot/`)
- `/setuserpic` → выбрать бота → отправить `docs/bot/avatar.png` (аватар).
- `/mybots` → бот → **Edit Bot** → **Edit Description Picture** → отправить
  `docs/bot/description.png` (картинка, которую человек видит до нажатия «Начать»).

## 3. Mini App (по желанию, для красивой ссылки t.me/<bot>/app)
`/newapp` → выбрать бота → название `DarkSpace` → описание → фото 640×360
(`docs/bot/description.png`) → GIF пропустить (`/empty`) → URL = значение `PUBLIC_URL`
→ короткое имя `app`.

## 4. Ваш Telegram ID (для ADMIN_IDS)
Напишите [@userinfobot](https://t.me/userinfobot) — он ответит числом `Id`.
Это число вводится в Render → `ADMIN_IDS`. Несколько админов — через запятую.

## Что сделает сервер сам при старте
- имя бота и описание «что умеет этот бот» на uz / ru / en;
- короткое описание (в профиле бота);
- команды `/start`, `/app`, `/lang`;
- синюю кнопку меню «DarkSpace», которая открывает Mini App;
- webhook на `PUBLIC_URL/tg/webhook`.

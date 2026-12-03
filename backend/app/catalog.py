"""The 14 DarkSpace service cards. Seeded into the `services` table on startup."""

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from .models import Service

GROUPS = ["dev", "network", "security", "other"]

# code, group, icon (lucide name used by the Mini App), names (uz, ru, en), descriptions (uz, ru, en)
SERVICES = [
    ("mobile_apps", "dev", "smartphone",
     ("Mobil ilovalar ishlab chiqish", "Разработка мобильных приложений", "Mobile app development"),
     ("Biznesingiz uchun iOS va Android ilovalar", "Приложения iOS и Android для вашего бизнеса", "iOS and Android apps for your business")),
    ("web_apps", "dev", "monitor",
     ("Veb-saytlar va ilovalar ishlab chiqish", "Разработка веб-сайтов и приложений", "Website and web app development"),
     ("Korporativ saytlar va veb-servislar", "Корпоративные сайты и веб-сервисы", "Corporate websites and web services")),
    ("telegram_bots", "dev", "send",
     ("Telegram-botlar ishlab chiqish", "Разработка Telegram-ботов", "Telegram bot development"),
     ("Botlar va jarayonlarni avtomatlashtirish", "Боты и автоматизация процессов", "Bots and process automation")),
    ("lan", "network", "network",
     ("Lokal tarmoqlarni loyihalash va o'rnatish", "Проектирование и монтаж локальных сетей", "LAN design and installation"),
     ("LAN, strukturalashgan kabel tizimlari", "LAN, структурированные кабельные сети", "LAN and structured cabling")),
    ("cloud_pbx", "network", "cloud",
     ("Bulutli ATS", "Облачные АТС", "Cloud PBX"),
     ("Ofis uchun virtual telefon stansiyasi", "Виртуальная телефонная станция для офиса", "Virtual phone system for your office")),
    ("ip_telephony", "network", "phone",
     ("IP-telefoniya", "IP-телефония", "IP telephony"),
     ("Sozlash va xizmat ko'rsatish", "Настройка и обслуживание", "Setup and support")),
    ("corporate_email", "network", "mail",
     ("Korporativ pochta: sozlash va xizmat ko'rsatish", "Корпоративная почта: настройка и обслуживание", "Corporate email setup and support"),
     ("Kompaniya domenidagi pochta", "Почта на домене вашей компании", "Email on your company domain")),
    ("vpn", "network", "lock",
     ("Shifrlangan VPN-tunnellar", "Шифрованные VPN-туннели", "Encrypted VPN tunnels"),
     ("Filiallar va xodimlar uchun xavfsiz ulanish", "Безопасная связь филиалов и сотрудников", "Secure links for branches and staff")),
    ("cctv", "security", "cctv",
     ("Videokuzatuv tizimlarini o'rnatish", "Монтаж видеонаблюдения", "CCTV installation"),
     ("Loyihalash, o'rnatish va sozlash", "Проектирование, установка и настройка", "Design, installation and setup")),
    ("alarm", "security", "siren",
     ("Qo'riqlash-yong'in signalizatsiyasini o'rnatish", "Монтаж охранно-пожарной сигнализации", "Security and fire alarm installation"),
     ("Obyekt xavfsizligi va yong'in xavfsizligi", "Охрана объекта и пожарная безопасность", "Site security and fire safety")),
    ("infosec", "security", "shield-check",
     ("Axborot xavfsizligi", "Информационная безопасность", "Information security"),
     ("Audit, himoya va maslahat", "Аудит, защита и консультации", "Audit, protection and consulting")),
    ("biometric", "security", "fingerprint",
     ("Biometrik kontrollerlarni o'rnatish", "Установка биометрических контроллеров (СКУД)", "Biometric access control installation"),
     ("Kirish nazorati va ish vaqtini hisobga olish", "Контроль доступа и учёт рабочего времени", "Access control and time tracking")),
    ("smart_barrier", "security", "construction",
     ("Smart shlagbaumlarni o'rnatish", "Установка Smart-шлагбаумов", "Smart barrier installation"),
     ("Avtomatik kirish va avtomobillarni hisobga olish", "Автоматический въезд и учёт автомобилей", "Automatic entry and vehicle tracking")),
    ("other", "other", "circle-help",
     ("Boshqa / kerakli xizmat topilmadi", "Другое / не нашли нужное", "Other"),
     ("Muammoni tasvirlab bering, biz yordam beramiz", "Опишите задачу, мы поможем", "Describe your task and we will help")),
]


async def seed_services(session: AsyncSession) -> None:
    existing = {s.code: s for s in (await session.scalars(select(Service))).all()}
    for sort, (code, group, icon, names, descs) in enumerate(SERVICES):
        s = existing.get(code) or Service(code=code)
        s.group, s.icon, s.sort = group, icon, sort
        s.name_uz, s.name_ru, s.name_en = names
        s.description_uz, s.description_ru, s.description_en = descs
        session.add(s)
    await session.commit()


# Starter shop items. Seeded once (only while the products table is empty);
# after that the main admin edits names, prices and stock in the Mini App.
PRODUCTS = [
    ("keyboard", "keyboard", 150_000, 20,
     ("Klaviatura (simli, ofis uchun)", "Клавиатура проводная офисная", "Wired office keyboard"),
     ("USB, jim tugmalar, kirill-lotin", "USB, тихие клавиши, кириллица и латиница", "USB, quiet keys, Cyrillic and Latin")),
    ("mouse", "mouse", 120_000, 25,
     ("Simsiz sichqoncha", "Мышь беспроводная", "Wireless mouse"),
     ("2.4 GHz, uzoq ishlaydigan batareya", "2.4 ГГц, долгая работа от батареи", "2.4 GHz, long battery life")),
    ("monitor", "monitor", 1_900_000, 8,
     ("Monitor 24″ Full HD", "Монитор 24″ Full HD", "24″ Full HD monitor"),
     ("IPS, HDMI va DisplayPort", "IPS, HDMI и DisplayPort", "IPS, HDMI and DisplayPort")),
    ("webcam", "webcam", 450_000, 12,
     ("Veb-kamera Full HD mikrofon bilan", "Веб-камера Full HD с микрофоном", "Full HD webcam with microphone"),
     ("Videoqo'ng'iroqlar va uchrashuvlar uchun", "Для видеозвонков и совещаний", "For video calls and meetings")),
    ("headset", "headphones", 350_000, 15,
     ("Mikrofonli garnitura", "Гарнитура с микрофоном", "Headset with microphone"),
     ("USB, shovqinni kamaytirish", "USB, шумоподавление микрофона", "USB, noise-cancelling microphone")),
    ("ups", "battery-charging", 1_200_000, 6,
     ("UPS (uzluksiz quvvat manbai) 650 VA", "ИБП (бесперебойник) 650 VA", "UPS 650 VA"),
     ("Kompyuterni elektr uzilishidan himoya qiladi", "Защищает компьютер при отключении света", "Keeps a PC running during power cuts")),
]


async def seed_products(session: AsyncSession) -> None:
    from sqlalchemy import func

    from .models import Product

    if await session.scalar(select(func.count()).select_from(Product)):
        return
    for sort, (code, icon, price, stock, names, descs) in enumerate(PRODUCTS):
        p = Product(code=code, icon=icon, price=price, stock=stock, sort=sort, is_active=True)
        p.name_uz, p.name_ru, p.name_en = names
        p.description_uz, p.description_ru, p.description_en = descs
        session.add(p)
    await session.commit()

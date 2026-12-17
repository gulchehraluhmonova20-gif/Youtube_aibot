"""Xizmatlar katalogi va tariflar."""
from __future__ import annotations

SERVICES: list[dict] = [
    {
        "key": "name",
        "title": "Kanal nomi va @username",
        "desc": "Yo'nalishingizga mos, esda qoladigan nom va bo'sh @username tanlab beramiz.",
        "price": 2_000,
        "tag": "Oson",
        "icon": "✏️",
        "eta": "⚡ Avtomatik (10 soniya)",
    },
    {
        "key": "avatar",
        "title": "Profil rasmi (avatar)",
        "desc": "Kanalingiz uchun unikal logo/avatar. 2 xil variant + tuzatish.",
        "price": 4_000,
        "tag": "Dizayn",
        "icon": "🖼",
        "eta": "⚡ Avtomatik / 6 soat",
    },
    {
        "key": "banner",
        "title": "YouTube banner",
        "desc": "2048×1152 o'lchamdagi professional banner. 2 xil variant.",
        "price": 4_000,
        "tag": "Dizayn",
        "icon": "🎨",
        "eta": "⚡ Avtomatik / 6 soat",
    },
    {
        "key": "desc",
        "title": "Kanal tavsifi",
        "desc": "Qidiruvga moslashgan (SEO) tavsif, kalit so'zlar va havolalar bilan.",
        "price": 4_000,
        "tag": "Oson",
        "icon": "📝",
        "eta": "⚡ Avtomatik (10 soniya)",
    },
    {
        "key": "seo",
        "title": "SEO: teglar va kalit so'zlar",
        "desc": "Videolar uchun teglar, hashtaglar va tavsif shabloni to'plami.",
        "price": 6_000,
        "tag": "O'rta",
        "icon": "🔍",
        "eta": "⚡ Avtomatik (10 soniya)",
    },
    {
        "key": "thumb",
        "title": "Video muqovasi (thumbnail)",
        "desc": "CTR ni oshiradigan yorqin muqova. 2 xil variant.",
        "price": 8_000,
        "tag": "Dizayn",
        "icon": "🎬",
        "eta": "⚡ Avtomatik / 12 soat",
    },
    {
        "key": "script",
        "title": "Video ssenariy",
        "desc": "5–8 daqiqalik video uchun tayyor, qiziqarli ssenariy.",
        "price": 10_000,
        "tag": "O'rta",
        "icon": "📜",
        "eta": "⚡ Avtomatik (15 soniya)",
    },
    {
        "key": "audit",
        "title": "Kanal auditi",
        "desc": "Kanal holati, xatolar tahlili va 30 kunlik o'sish rejasi.",
        "price": 12_000,
        "tag": "Premium",
        "icon": "📊",
        "eta": "⚡ Avtomatik (15 soniya)",
    },
    {
        "key": "full",
        "title": "Kanalni 0 dan ochish",
        "desc": "Nom, avatar, banner, tavsif, SEO va 5 ta video g'oya — kompleks paket.",
        "price": 16_000,
        "tag": "Premium",
        "icon": "🚀",
        "eta": "48 soat",
    },
]

SERVICE_MAP: dict[str, dict] = {s["key"]: s for s in SERVICES}

TARIFFS: list[dict] = [
    {
        "code": "free",
        "title": "Free",
        "price": 0,
        "days": 0,
        "ai_credits": 0,
        "discount": 0,
        "badge": "Boshlang'ich",
        "features": [
            "AI chat — 400 so'm / xabar",
            "Barcha xizmatlar asosiy narxda",
            "Standart navbat (24 soat)",
            "Asosiy shablonlar",
        ],
    },
    {
        "code": "pro",
        "title": "Pro",
        "price": 30_000,
        "days": 30,
        "ai_credits": 100,
        "discount": 10,
        "badge": "Ommabop",
        "features": [
            "100 ta AI xabar sovg'a (keyin 400 so'm)",
            "Xizmatlarga 10% chegirma",
            "Tezkor navbat (6 soat)",
            "Premium shablonlar, suv belgisisiz",
            "Kanal auditi uchun checklist",
        ],
    },
    {
        "code": "ultra",
        "title": "Ultra Pro",
        "price": 35_000,
        "days": 30,
        "ai_credits": 500,
        "discount": 20,
        "badge": "VIP",
        "features": [
            "500 ta AI xabar sovg'a (keyin 400 so'm)",
            "Xizmatlarga 20% chegirma",
            "VIP navbat (1 soat)",
            "Shaxsiy menejer",
            "Barcha premium shablonlar",
            "Yangi funksiyalarga erta kirish",
        ],
    },
]

TARIFF_MAP: dict[str, dict] = {t["code"]: t for t in TARIFFS}


def discount_for(tariff: str) -> int:
    t = TARIFF_MAP.get(tariff or "free", TARIFF_MAP["free"])
    return int(t["discount"])


def price_with_discount(price: int, tariff: str) -> int:
    d = discount_for(tariff)
    if d <= 0:
        return price
    # 100 so'mga yaxlitlaymiz
    return int(round(price * (100 - d) / 100 / 100) * 100)

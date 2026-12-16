"""AI yordamchi (OpenAI-mos API) va kalit bo'lmaganda demo-shablon."""
from __future__ import annotations

import asyncio
import logging
import re

import httpx

from . import config

log = logging.getLogger(__name__)

SYSTEM_PROMPT = """Sen "KanalAI" — YouTube kanal ochish va rivojlantirish bo'yicha o'zbek tilidagi professional maslahatchisan.
Foydalanuvchiga kanal nomi, tavsifi, banner matni, avatar g'oyasi, SEO teglar, video g'oyalar va ssenariylar bo'yicha aniq, amaliy yordam ber.
Javobni qisqa va tuzilgan qilib ber: emoji sarlavhalar, punktlar. Ortiqcha uzun matn yozma.
Agar foydalanuvchi aniq savol bersa — avval shunga javob ber, keyin qisqa qo'shimcha maslahat.
Hech qachon "men AI emasman" dema. Har doim o'zbek tilida javob ber."""

STOPWORDS = {
    "youtube", "kanal", "kanalim", "kanalimga", "kanalimni", "kanalimiz",
    "uchun", "haqida", "ochmoqchiman", "ochish", "och", "nom", "nomi",
    "tavsif", "banner", "taklif", "qil", "qilib", "ber", "yozib", "yoz",
    "video", "goya", "g'oya", "kerak", "menga", "iltimos", "va", "ham",
    "bu", "bir", "ta", "qanday", "nima", "deb", "bilan", "esda", "qoladigan",
    "tuz", "tayyorla", "tayyorlab", "yordam", "mumkin", "bo'lsin", "kerakli",
    "men", "mening", "kanalim", "boshlash", "yangi", "yaxshi", "eng",
    "kanali", "kanaliga", "kanalda", "kanaldan", "kanalning", "kanallar",
    "kanalimiz", "kanalimizga", "kanalimizni", "kanalimizning",
    "matn", "matni", "yozing", "yozib", "bering", "tavsifi", "nomi",
    "g'oyasi", "goyasi", "haqidagi", "kerakli", "boshlang'ich", "tushunarli",
    "mumkinmi", "qanaqa", "qanday", "kerakmi", "bo'ladimi", "qilib",
    "seo", "tegl", "teglar", "teglari", "kalit", "so'zlar", "sozlar",
    "bo'yicha", "g'oyalar", "goyalar", "ssenariy",
}

RE_INTENT = re.compile(r"[a-zA-Zʻʼ'’]+")
TRANSIENT_STATUSES = {408, 409, 425, 429, 500, 502, 503, 504}


class AIError(Exception):
    pass


async def _request_model(
    client: httpx.AsyncClient, model: str, messages: list[dict]
) -> str:
    payload = {
        "model": model,
        "messages": messages,
        "temperature": 0.7,
        "max_tokens": 900,
    }
    headers = {
        "Authorization": f"Bearer {config.AI_API_KEY}",
        "Content-Type": "application/json",
    }
    resp = await client.post(
        f"{config.AI_BASE_URL}/chat/completions",
        headers=headers,
        json=payload,
    )
    if resp.status_code >= 400:
        log.warning("AI API xatosi %s (%s): %s", resp.status_code, model, resp.text[:240])
        raise _ApiStatusError(resp.status_code)
    data = resp.json()
    answer = (data["choices"][0]["message"]["content"] or "").strip()
    if not answer:
        raise AIError("AI bo'sh javob qaytardi")
    return answer


class _ApiStatusError(Exception):
    def __init__(self, status_code: int):
        super().__init__(str(status_code))
        self.status_code = status_code


async def ask_ai(history: list[dict], message: str, user_name: str = "") -> str:
    """AI dan javob oladi. Kalit bo'lmasa lokal shablon qaytaradi."""
    if not config.AI_API_KEY:
        return fallback_answer(message, user_name)

    messages = [{"role": "system", "content": SYSTEM_PROMPT}]
    for item in history[-10:]:
        role = item.get("role")
        content = (item.get("content") or "").strip()
        if role in ("user", "assistant") and content:
            messages.append({"role": role, "content": content[:4000]})
    messages.append({"role": "user", "content": message})

    models = [config.AI_MODEL]
    if config.AI_FALLBACK_MODEL and config.AI_FALLBACK_MODEL != config.AI_MODEL:
        models.append(config.AI_FALLBACK_MODEL)

    last_error: Exception | None = None
    async with httpx.AsyncClient(timeout=httpx.Timeout(25.0, connect=10.0)) as client:
        for index, model in enumerate(models):
            try:
                return await _request_model(client, model, messages)
            except _ApiStatusError as exc:
                last_error = exc
                if exc.status_code not in TRANSIENT_STATUSES:
                    # Noto'g'ri kalit yoki model — qayta urinish foydasiz.
                    raise AIError("AI xizmatida xatolik") from exc
            except (
                httpx.HTTPError,
                KeyError,
                IndexError,
                ValueError,
                TypeError,
                AttributeError,
            ) as exc:
                log.warning("AI so'rov xatosi (%s): %s", model, exc)
                last_error = exc
            if index < len(models) - 1:
                await asyncio.sleep(0.6)
    raise AIError("AI xizmatida xatolik") from last_error


def _extract_topic(message: str) -> str:
    tokens = [t for t in RE_INTENT.findall(message.lower().replace("’", "'")) if len(t) > 2]
    useful = [t for t in tokens if t not in STOPWORDS]
    if not useful:
        return "youtube"
    return " ".join(useful[:2])


def fallback_answer(message: str, user_name: str = "") -> str:
    """AI kaliti bo'lmaganda ishlaydigan foydali shablon."""
    raw = " ".join(message.strip().split())
    short = raw[:80] if raw else "YouTube kanali"
    low = raw.lower()
    topic = _extract_topic(raw)
    title = "YouTube" if topic == "youtube" else (topic[:1].upper() + topic[1:])
    footer = (
        "\n\nℹ️ Demo-shablon rejimi: to'liq AI suhbati uchun administrator "
        "AI kalitini ulashi kerak."
    )

    if "banner" in low:
        return f"""🎨 {title} kanali uchun banner g'oyalari

1️⃣ Minimal:
"{title.upper()} — HAR HAFTA YANGI VIDEO"
Kichik matn: "Obuna bo'ling 🔔"

2️⃣ Ishonch:
"BILIM — KUCH"
"{title} bilan o'sing"

3️⃣ Yorqin:
"YANGI VIDEO HAR JUMA"
"{title.upper()}"

📐 Texnik tavsiyalar:
• O'lcham: 2048×1152 px
• Mobil uchun muhim zona: markazdagi 1235×338 px
• 2–3 ta asosiy rang, katta shrift, ortiqcha detallsiz
• Matnni chetga yaqinlashtirmang — TV/telefonda kesiladi

💡 Keyingi qadam: ranglar va uslubni ayting — aniqroq variant tayyorlayman.""" + footer

    if "tavsif" in low or "description" in low:
        return f"""📝 {title} kanali uchun tavsif shabloni

"Assalomu alaykum! Bu kanalda {topic} haqida eng foydali va qiziqarli videolarni topasiz.

Har hafta yangi kontent, amaliy maslahatlar va tahlillar. {title} bilan bilim va ko'nikmalaringizni oshiring.

🔔 Obuna bo'ling va yangi videolarni o'tkazib yubormang!

📩 Hamkorlik: [email yoki Telegram]
#youtube #uzbekistan #{topic.replace(' ', '')}"

🔑 Qo'shimcha kalit so'zlar:
{topic}, {topic} darslari, {topic} uzbek tilida, {topic} boshlovchilar uchun

💡 Maslahat: tavsifning birinchi 2 satri qidiruvda ko'rinadi — asosiy kalit so'zni boshiga qo'ying.""" + footer

    if "tegl" in low or "seo" in low or "hashtag" in low or "kalit" in low:
        return f"""🔍 {title} uchun SEO to'plami

🏷 Asosiy teglar:
{topic}, {topic} uzbek tilida, {topic} darslari, {topic} 2026, {topic} boshlovchilar uchun, {topic} maslahatlar, {topic} video

#️⃣ Hashtaglar:
#{topic.replace(' ', '')} #youtube #uzbekistan #yangiVideo #trending #kanal

📄 Tavsif shabloni:
"Bu videoda {topic} haqida gapirib berdim. Agar foydali bo'lsa, like bosib, kanalga obuna bo'ling!"

💡 Maslahat: 8–12 ta teg yetarli. Har videoda bir xil teglarni ko'chirmang — mavzuga moslang.""" + footer

    if ("video" in low or "g'oya" in low or "goya" in low or "ssenariy" in low) and "nom" not in low:
        return f"""🔥 {title} kanali uchun 7 ta video g'oya

1. "{title}" bo'yicha 5 ta boshlang'ich maslahat
2. Eng ko'p uchraydigan 3 ta xato (va yechimi)
3. 30 kunlik challenge — natijalar va xulosalar
4. Yangi boshlovchilar uchun to'liq qo'llanma
5. Savol-javob: eng ko'p so'ralgan 10 savol
6. "Men qanday boshlaganman" — shaxsiy tajriba
7. Byudjeti 0 so'm bo'lgan variantlar

🎬 Ssenariy strukturasi (5–8 daqiqa):
• 0:00–0:20 — qiziqarli kirish (savol yoki fakt)
• 0:20–1:00 — muammo va va'da
• 1:00–5:30 — 3 asosiy fikr, har biriga misol
• 5:30–7:00 — xulosa + keyingi video taklifi
• 7:00–7:30 — obuna va izohga chaqiruv

💡 Birinchi 30 soniyada tomoshabinni ushlab qolish uchun savol yoki kutilmagan fakt bilan boshlang.""" + footer

    if "nom" in low or "nomi" in low or "username" in low or "brend" in low:
        return f"""📛 {title} uchun nom variantlari

1. {title} Lab
2. {title} Uz
3. Real {title}
4. {title} Academy
5. {title} Daily
6. {title} Studio
7. {title} bilan o'sish

✅ Yaxshi nom mezonlari:
• 2–3 so'z, oson talaffuz
• lotin harflarida, raqamsiz
• mavzuni darhol anglatadi
• @username bilan mos keladi

🔎 @username tekshirish: YouTube'da qidiruvga yozing — bo'sh bo'lsa band qiling.

💡 Agar nom tanlash qiyin bo'lsa, kanal yo'nalishi va auditoriyangizni yozing — 10 ta variant tayyorlayman.""" + footer

    return f"""🎯 {short} bo'yicha tayyor reja

📛 Kanal nomi uchun 5 variant:
1. {title} Lab
2. {title} Uz
3. Real {title}
4. {title} Academy
5. {title} Daily

📝 Kanal tavsifi:
"Assalomu alaykum! Bu kanalda {topic} haqida eng foydali va qiziqarli videolarni topasiz. Har hafta yangi kontent, amaliy maslahatlar va tahlillar. Obuna bo'ling va do'stlaringizga ulashing!"

🖼 Banner matni:
"{title.upper()} — HAR HAFTA YANGI VIDEO"
Kichik matn: "Obuna bo'ling 🔔 | Yangi videolar har juma"

🏷 SEO teglar:
#{topic.replace(' ', '')} #youtube #uzbekistan #kanal #video #trending

🔥 5 ta video g'oya:
1. "{title}" bo'yicha 5 ta boshlang'ich maslahat
2. Eng ko'p uchraydigan 3 ta xato
3. 30 kunlik challenge — natijalar
4. Yangi boshlovchilar uchun qo'llanma
5. Savol-javob: eng ko'p so'ralgan 10 savol

💡 Keyingi qadam: nom, banner, tavsif yoki ssenariydan birini tanlang — batafsil yozib beraman.""" + footer


def fallback_note() -> str:
    return "demo" if not config.AI_API_KEY else "ai"

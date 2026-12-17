"""AI yordamchi (OpenAI-mos API) va kalit bo'lmaganda demo-shablon."""
from __future__ import annotations

import asyncio
import base64
import io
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


# ==================== Rasm generatsiyasi va Xizmat AI ====================

class ImageError(AIError):
    pass


class ImageUnavailableError(ImageError):
    """Rasm API kvotasi tugagan yoki sozlanmagan."""


_IMG_VISUAL_WORDS = (
    "rasm", "surat", "kartinka", "avatar", "avatarka", "logo", "logotip",
    "banner", "muqova", "thumbnail", "oblojka", "dizayn", "photo", "image",
    "picture", "icon",
)
_IMG_ACTION_WORDS = (
    "chiz", "yasa", "qilib ber", "tayyorla", "yarat", "generat", "draw",
    "create", "make", "design", "ber", "qil", "tashla",
)
_TEXT_ONLY_HINTS = (
    "matn", "matni", "yoz", "yozib", "g'oya", "goya", "nom", "nomi",
    "tavsif", "tegl", "seo", "ssenariy", "maslahat", "reja", "nima deb",
)
_GEMINI_IMAGE_MODELS = (
    "gemini-2.5-flash-image",
    "gemini-3.1-flash-image",
    "gemini-nano-banana-3",
)
_TARGET_SIZES = {
    "avatar": (1024, 1024),
    "banner": (2048, 1152),
    "thumb": (1280, 720),
}


def detect_image_request(text: str) -> tuple[bool, str]:
    """Matndan rasm yaratish so'rovini aniqlaydi. (is_image, aspect_ratio)"""
    low = (text or "").lower().replace("’", "'").strip()
    if not low:
        return False, "1:1"

    has_visual = any(w in low for w in _IMG_VISUAL_WORDS)
    if not has_visual:
        return False, "1:1"

    has_explicit_pic = any(w in low for w in ("rasm", "surat", "kartinka", "chiz", "avatar", "logo", "muqova", "thumbnail", "oblojka", "image", "photo"))
    has_text_hint = any(w in low for w in _TEXT_ONLY_HINTS)
    if has_text_hint and not any(w in low for w in ("rasm", "surat", "kartinka", "chiz")):
        return False, "1:1"

    if has_explicit_pic or any(w in low for w in _IMG_ACTION_WORDS):
        aspect = "16:9" if any(w in low for w in ("banner", "muqova", "thumbnail", "oblojka", "16:9")) else "1:1"
        return True, aspect

    return False, "1:1"


def resize_image_for_kind(data: bytes, kind: str) -> bytes:
    """Rasmni xizmat turiga mos o'lchamga keltiradi (Pillow mavjud bo'lsa)."""
    target = _TARGET_SIZES.get(kind)
    if not target:
        return data
    try:
        from PIL import Image, ImageOps
    except ImportError:
        return data

    try:
        with Image.open(io.BytesIO(data)) as img:
            rgb = img.convert("RGB")
            fitted = ImageOps.fit(rgb, target, method=Image.Resampling.LANCZOS)
            buf = io.BytesIO()
            fitted.save(buf, format="PNG", optimize=True)
            return buf.getvalue()
    except Exception:
        return data


async def build_image_prompt(user_text: str, kind: str = "general", aspect: str = "1:1") -> str:
    """Foydalanuvchi matnidan sifatli inglizcha rasm prompti tuzadi."""
    style_hint = {
        "avatar": "centered minimal 3D/vector YouTube channel profile avatar logo, clean bold icon, high contrast, works well in circular crop, no tiny text",
        "banner": "wide 16:9 YouTube channel banner art, clean modern studio lighting, rich composition in the center safe zone, no cluttered small text",
        "thumb": "high-CTR eye-catching 16:9 YouTube video thumbnail background, dramatic studio lighting, vivid colors, bold focal subject, no gibberish text",
        "general": "vibrant modern high-detail studio digital illustration, clean composition, no distorted text",
    }.get(kind, "vibrant modern high-detail digital illustration")

    if config.AI_API_KEY:
        try:
            prompt_req = (
                f"Convert this user request into a concise, vivid English image generation prompt (max 65 words). "
                f"Target format: {aspect}, style: {style_hint}. "
                f"Return ONLY the English prompt with no quotes or explanation.\n\n"
                f"User request: {user_text[:600]}"
            )
            english = await ask_ai([], prompt_req, "")
            clean = " ".join(english.strip().strip('"\'`').split())
            if clean and len(clean) >= 10:
                return clean[:500]
        except AIError:
            pass

    return f"{style_hint}, inspired by: {' '.join(user_text.split())[:280]}"


async def _gen_gemini_image(client: httpx.AsyncClient, prompt: str, aspect: str) -> bytes:
    api_key = config.IMAGE_API_KEY or config.AI_API_KEY
    if not api_key:
        raise ImageUnavailableError("Gemini rasm kaliti yo'q")

    models: list[str] = []
    if config.IMAGE_MODEL:
        models.append(config.IMAGE_MODEL)
    for m in _GEMINI_IMAGE_MODELS:
        if m not in models:
            models.append(m)

    last_status = 0
    for model in models:
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
        headers = {"x-goog-api-key": api_key, "Content-Type": "application/json"}
        for use_aspect in (True, False):
            gen_cfg: dict = {"responseModalities": ["IMAGE"]}
            if use_aspect:
                gen_cfg["imageConfig"] = {"aspectRatio": aspect}
            payload = {"contents": [{"parts": [{"text": prompt}]}], "generationConfig": gen_cfg}
            try:
                resp = await client.post(url, headers=headers, json=payload)
            except httpx.HTTPError as exc:
                log.warning("Gemini image HTTP xatosi (%s): %s", model, exc)
                break

            last_status = resp.status_code
            if resp.status_code == 400 and use_aspect:
                continue
            if resp.status_code == 200:
                parts = resp.json().get("candidates", [{}])[0].get("content", {}).get("parts", [])
                for part in parts:
                    inline = part.get("inlineData") or part.get("inline_data")
                    if inline and inline.get("data"):
                        return base64.b64decode(inline["data"])
                break
            log.warning("Gemini image %s (%s): %s", resp.status_code, model, resp.text[:200])
            if resp.status_code in (401, 403):
                raise ImageUnavailableError("Gemini rasm kaliti yaroqsiz")
            break

    if last_status == 429:
        raise ImageUnavailableError("Gemini rasm kvotasi (429) tugagan yoki Billing yoqilmagan")
    raise ImageError("Gemini rasm yaratib bermadi")


async def _gen_hf_image(client: httpx.AsyncClient, prompt: str, aspect: str) -> bytes:
    if not config.HF_TOKEN:
        raise ImageUnavailableError("HF_TOKEN yo'q")
    w, h = (1280, 720) if aspect == "16:9" else (1024, 1024)
    url = f"https://router.huggingface.co/hf-inference/models/{config.HF_IMAGE_MODEL}"
    resp = await client.post(
        url,
        headers={"Authorization": f"Bearer {config.HF_TOKEN}", "Content-Type": "application/json"},
        json={"inputs": prompt, "parameters": {"width": w, "height": h}},
    )
    if resp.status_code == 200 and resp.content:
        return resp.content
    log.warning("HF image %s: %s", resp.status_code, resp.text[:200])
    if resp.status_code in (401, 402, 403, 429):
        raise ImageUnavailableError("Hugging Face rasm limiti yoki kalit xatosi")
    raise ImageError("Hugging Face rasm yaratmadi")


async def _gen_cloudflare_image(client: httpx.AsyncClient, prompt: str, aspect: str) -> bytes:
    if not (config.CLOUDFLARE_ACCOUNT_ID and config.CLOUDFLARE_API_TOKEN):
        raise ImageUnavailableError("Cloudflare kalitlari yo'q")
    w, h = (1280, 720) if aspect == "16:9" else (1024, 1024)
    url = (
        f"https://api.cloudflare.com/client/v4/accounts/"
        f"{config.CLOUDFLARE_ACCOUNT_ID}/ai/run/{config.CLOUDFLARE_IMAGE_MODEL}"
    )
    resp = await client.post(
        url,
        headers={"Authorization": f"Bearer {config.CLOUDFLARE_API_TOKEN}"},
        json={"prompt": prompt, "width": w, "height": h},
    )
    if resp.status_code == 200:
        ctype = resp.headers.get("content-type", "")
        if "application/json" in ctype:
            b64 = (resp.json().get("result") or {}).get("image")
            if b64:
                return base64.b64decode(b64)
        elif resp.content:
            return resp.content
    log.warning("Cloudflare image %s: %s", resp.status_code, resp.text[:200])
    raise ImageUnavailableError("Cloudflare rasm xatosi")


async def _gen_openai_image(client: httpx.AsyncClient, prompt: str, aspect: str) -> bytes:
    api_key = config.IMAGE_API_KEY or config.AI_API_KEY
    base = config.IMAGE_BASE_URL or config.AI_BASE_URL
    if not api_key or not base:
        raise ImageUnavailableError("OpenAI rasm kaliti yo'q")
    size = "1792x1024" if aspect == "16:9" else "1024x1024"
    resp = await client.post(
        f"{base}/images/generations",
        headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
        json={
            "model": config.IMAGE_MODEL or "gpt-image-1",
            "prompt": prompt,
            "size": size,
            "n": 1,
        },
    )
    if resp.status_code == 200:
        item = (resp.json().get("data") or [{}])[0]
        if item.get("b64_json"):
            return base64.b64decode(item["b64_json"])
        if item.get("url"):
            img_r = await client.get(item["url"])
            if img_r.status_code == 200:
                return img_r.content
    log.warning("OpenAI image %s: %s", resp.status_code, resp.text[:200])
    raise ImageUnavailableError("OpenAI rasm xatosi")


async def generate_image(prompt: str, aspect: str = "1:1", kind: str = "general") -> bytes:
    """Rasm yaratadi (Nano Banana / HF / Cloudflare / OpenAI)."""
    provider = config.IMAGE_PROVIDER
    order: list[str] = []
    if provider in ("huggingface", "cloudflare", "gemini", "openai"):
        order = [provider]
    else:
        if config.HF_TOKEN:
            order.append("huggingface")
        if config.CLOUDFLARE_ACCOUNT_ID and config.CLOUDFLARE_API_TOKEN:
            order.append("cloudflare")
        if config.IMAGE_API_KEY or (config.AI_API_KEY and "generativelanguage.googleapis.com" in config.AI_BASE_URL):
            order.append("gemini")
        elif config.IMAGE_BASE_URL and (config.IMAGE_API_KEY or config.AI_API_KEY):
            order.append("openai")

    if not order:
        raise ImageUnavailableError("Rasm yaratish uchun API kalit ulanmagan")

    runners = {
        "huggingface": _gen_hf_image,
        "cloudflare": _gen_cloudflare_image,
        "gemini": _gen_gemini_image,
        "openai": _gen_openai_image,
    }
    last_exc: Exception | None = None
    async with httpx.AsyncClient(timeout=httpx.Timeout(35.0, connect=10.0)) as client:
        for name in order:
            try:
                raw = await runners[name](client, prompt, aspect)
                return resize_image_for_kind(raw, kind)
            except ImageUnavailableError as exc:
                last_exc = exc
            except ImageError as exc:
                last_exc = exc

    if isinstance(last_exc, ImageUnavailableError):
        raise last_exc
    raise ImageError("Rasm yaratib bo'lmadi") from last_exc


SERVICE_PROMPTS = {
    "name": (
        "Foydalanuvchi buyurtmasi: YouTube kanal nomi va @username.\n"
        "7 ta kreativ, esda qoladigan kanal nomi va har biriga mos @username variantlarini tuz. "
        "Nega aynan shu nomlar yaxshi ekanini qisqa tushuntir."
    ),
    "desc": (
        "Foydalanuvchi buyurtmasi: YouTube kanal tavsifi (About).\n"
        "Qidiruvga mos (SEO), jozibali tayyor kanal tavsifini yoz (nusxalab qo'yishga tayyor), "
        "shuningdek 5 ta asosiy kalit so'z va hashtaglar ber."
    ),
    "seo": (
        "Foydalanuvchi buyurtmasi: YouTube SEO to'plami.\n"
        "Kanal va videolar uchun 15 ta kuchli kalit so'z/teg, 10 ta hashtag va "
        "har bir video ostiga qo'yiladigan tayyor tavsif shablonini tuz."
    ),
    "script": (
        "Foydalanuvchi buyurtmasi: 5–8 daqiqalik YouTube video ssenariysi.\n"
        "Vaqt belgilari bilan (0:00 hook, kirish, asosiy 3 ta bo'lim, xulosa va obuna chaqiruvi) "
        "to'liq, jonli va qiziqarli ssenariy yoz."
    ),
    "audit": (
        "Foydalanuvchi buyurtmasi: YouTube kanal auditi va 30 kunlik o'sish rejasi.\n"
        "Asosiy xatolar checklisti, CTR va retentionni oshirish bo'yicha aniq qadamlar hamda "
        "4 haftalik kontent rejasini tuz."
    ),
    "full": (
        "Foydalanuvchi buyurtmasi: YouTube kanalni 0 dan ochish paketi.\n"
        "1) 5 ta kanal nomi + @username\n"
        "2) Tayyor SEO kanal tavsifi\n"
        "3) Banner uchun shior matni\n"
        "4) 10 ta SEO teg va hashtag\n"
        "5) Birinchi 5 ta video uchun g'oya va sarlavha ber."
    ),
}


async def generate_service_text(
    service_key: str,
    title: str,
    details: str,
    first_name: str = "",
) -> str:
    """Matnli xizmat buyurtmasini avtomatik AI orqali bajaradi."""
    base_instruction = SERVICE_PROMPTS.get(service_key, f"Xizmat: {title}")
    user_details = (details or "").strip() or "Umumiy o'zbek tilidagi zamonaviy YouTube kanali."
    prompt = (
        f"{base_instruction}\n\n"
        f"Mijoz talabi / kanal mavzusi:\n{user_details}\n\n"
        "Javobni o'zbek tilida, aniq, chiroyli tuzilgan va darrov ishlatishga tayyor holda ber."
    )
    return await ask_ai([], prompt, first_name)

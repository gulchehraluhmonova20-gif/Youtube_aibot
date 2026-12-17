"""Loyiha konfiguratsiyasi (.env dan o'qiladi)."""
from __future__ import annotations

import hashlib
import hmac
import os
import re
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")


def _int(name: str, default: int) -> int:
    try:
        return int(os.getenv(name, str(default)))
    except (TypeError, ValueError):
        return default


def _detect_webapp_url() -> str:
    explicit = os.getenv("WEBAPP_URL", "").strip().rstrip("/")
    if explicit:
        return explicit
    vercel_host = (
        os.getenv("VERCEL_PROJECT_PRODUCTION_URL", "").strip()
        or os.getenv("VERCEL_URL", "").strip()
    )
    if vercel_host:
        clean = re.sub(r"^https?://", "", vercel_host).rstrip("/")
        return f"https://{clean}"
    return ""


def _detect_database_url() -> str:
    for key in ("DATABASE_URL", "POSTGRES_URL", "POSTGRES_PRISMA_URL"):
        val = os.getenv(key, "").strip()
        if val:
            if val.startswith("postgres://"):
                val = "postgresql://" + val[len("postgres://"):]
            return val
    return ""


BOT_TOKEN: str = os.getenv("BOT_TOKEN", "").strip()
BOT_USERNAME: str = os.getenv("BOT_USERNAME", "YoutubeKanaluzbot").strip().lstrip("@")
WEBAPP_URL: str = _detect_webapp_url()
WEBHOOK_SECRET: str = os.getenv("WEBHOOK_SECRET", "").strip()
HOST: str = os.getenv("HOST", "0.0.0.0")
PORT: int = _int("PORT", 8080)

DATABASE_URL: str = _detect_database_url()
DB_PATH: Path = Path(os.getenv("DB_PATH", str(BASE_DIR / "data" / "kanalai.db")))
WEBAPP_DIR: Path = BASE_DIR / "webapp"

ADMIN_IDS: set[int] = {
    int(x) for x in os.getenv("ADMIN_IDS", "").replace(" ", "").split(",") if x
}
SUPPORT_USERNAME: str = os.getenv("SUPPORT_USERNAME", "").strip().lstrip("@")

# Majburiy obuna kanali: @username yoki -100... chat_id (bo'sh bo'lsa o'chirilgan).
# Bot bu kanalda admin bo'lishi shart.
DEFAULT_REQUIRED_CHANNEL = "@Youtube_Kanalai"  # @username yoki -100... (Vercelda ham ishlashi uchun)
REQUIRED_CHANNEL: str = os.getenv("REQUIRED_CHANNEL", "").strip() or DEFAULT_REQUIRED_CHANNEL
# Kanal havolasi (public @username bo'lmasa yoki taklif havolasi kerak bo'lsa).
REQUIRED_CHANNEL_URL: str = os.getenv("REQUIRED_CHANNEL_URL", "").strip()


def required_channel_link() -> str:
    """Kanalga o'tish havolasi: REQUIRED_CHANNEL_URL yoki @username dan tuziladi."""
    if REQUIRED_CHANNEL_URL:
        return REQUIRED_CHANNEL_URL
    channel = REQUIRED_CHANNEL.strip()
    if channel.startswith(("https://t.me/", "http://t.me/")):
        return channel
    if channel.startswith("@") and len(channel) > 1:
        return f"https://t.me/{channel[1:]}"
    return ""

AI_API_KEY: str = os.getenv("AI_API_KEY", "").strip()
AI_BASE_URL: str = os.getenv("AI_BASE_URL", "https://api.openai.com/v1").rstrip("/")
AI_MODEL: str = os.getenv("AI_MODEL", "gpt-4o-mini")
AI_FALLBACK_MODEL: str = os.getenv("AI_FALLBACK_MODEL", "").strip()

IMAGE_PROVIDER: str = os.getenv("IMAGE_PROVIDER", "auto").strip().lower()
IMAGE_API_KEY: str = os.getenv("IMAGE_API_KEY", "").strip()
IMAGE_BASE_URL: str = os.getenv("IMAGE_BASE_URL", "").strip().rstrip("/")
IMAGE_MODEL: str = os.getenv("IMAGE_MODEL", "").strip()
HF_TOKEN: str = os.getenv("HF_TOKEN", "").strip()
HF_IMAGE_MODEL: str = os.getenv("HF_IMAGE_MODEL", "black-forest-labs/FLUX.1-schnell").strip()
CLOUDFLARE_ACCOUNT_ID: str = os.getenv("CLOUDFLARE_ACCOUNT_ID", "").strip()
CLOUDFLARE_API_TOKEN: str = os.getenv("CLOUDFLARE_API_TOKEN", "").strip()
CLOUDFLARE_IMAGE_MODEL: str = os.getenv("CLOUDFLARE_IMAGE_MODEL", "@cf/black-forest-labs/flux-1-schnell").strip()

DEV_MODE: bool = os.getenv("DEV_MODE", "0").strip() == "1"


def get_webhook_secret() -> str:
    """Telegram webhook so'rovlarini tekshirish uchun maxfiy kalit."""
    if WEBHOOK_SECRET:
        return WEBHOOK_SECRET
    if not BOT_TOKEN:
        return ""
    return hmac.new(b"kanalai-webhook", BOT_TOKEN.encode(), hashlib.sha256).hexdigest()[:32]


def reload_webapp_url() -> bool:
    """`.env` dagi WEBAPP_URL ni qayta o'qiydi (tunnel manzili o'zgarganda)."""
    global WEBAPP_URL
    url = ""
    try:
        for line in (BASE_DIR / ".env").read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if line.startswith("WEBAPP_URL="):
                url = line.split("=", 1)[1].strip().strip("'\"").rstrip("/")
                break
    except OSError:
        return False
    if url.startswith("https://") and url != WEBAPP_URL:
        WEBAPP_URL = url
        os.environ["WEBAPP_URL"] = url
        return True
    return False


# ===== Narxlar (so'm) =====
BONUS_AMOUNT: int = 20_000
BONUS_USERS: int = 15
MESSAGE_PRICE: int = 400
MIN_TOPUP: int = 5_000
MAX_TOPUP: int = 500_000
TOPUP_METHODS: tuple[str, ...] = ("Click", "Payme", "Naqd")

APP_NAME = "KanalAI"


def reload_webapp_url() -> bool:
    """`.env` dagi WEBAPP_URL ni qayta o'qiydi (tunnel manzili o'zgarganda)."""
    global WEBAPP_URL
    url = ""
    try:
        for line in (BASE_DIR / ".env").read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if line.startswith("WEBAPP_URL="):
                url = line.split("=", 1)[1].strip().strip("'\"").rstrip("/")
                break
    except OSError:
        return False
    if url.startswith("https://") and url != WEBAPP_URL:
        WEBAPP_URL = url
        os.environ["WEBAPP_URL"] = url
        return True
    return False

# ===== Narxlar (so'm) =====
BONUS_AMOUNT: int = 20_000
BONUS_USERS: int = 15
MESSAGE_PRICE: int = 400
MIN_TOPUP: int = 5_000
MAX_TOPUP: int = 500_000
TOPUP_METHODS: tuple[str, ...] = ("Click", "Payme", "Naqd")

APP_NAME = "KanalAI"

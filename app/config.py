"""Loyiha konfiguratsiyasi (.env dan o'qiladi)."""
from __future__ import annotations

import os
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")


def _int(name: str, default: int) -> int:
    try:
        return int(os.getenv(name, str(default)))
    except (TypeError, ValueError):
        return default


BOT_TOKEN: str = os.getenv("BOT_TOKEN", "").strip()
BOT_USERNAME: str = os.getenv("BOT_USERNAME", "YoutubeKanaluzbot").strip().lstrip("@")
WEBAPP_URL: str = os.getenv("WEBAPP_URL", "").strip().rstrip("/")
HOST: str = os.getenv("HOST", "0.0.0.0")
PORT: int = _int("PORT", 8080)

DB_PATH: Path = Path(os.getenv("DB_PATH", str(BASE_DIR / "data" / "kanalai.db")))
WEBAPP_DIR: Path = BASE_DIR / "webapp"

ADMIN_IDS: set[int] = {
    int(x) for x in os.getenv("ADMIN_IDS", "").replace(" ", "").split(",") if x
}
SUPPORT_USERNAME: str = os.getenv("SUPPORT_USERNAME", "").strip().lstrip("@")

AI_API_KEY: str = os.getenv("AI_API_KEY", "").strip()
AI_BASE_URL: str = os.getenv("AI_BASE_URL", "https://api.openai.com/v1").rstrip("/")
AI_MODEL: str = os.getenv("AI_MODEL", "gpt-4o-mini")
AI_FALLBACK_MODEL: str = os.getenv("AI_FALLBACK_MODEL", "").strip()

DEV_MODE: bool = os.getenv("DEV_MODE", "0").strip() == "1"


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

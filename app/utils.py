"""Kichik yordamchi funksiyalar."""
from __future__ import annotations

import html
import re


def fmt(amount: int | float | None) -> str:
    """1234567 -> '1 234 567'."""
    if amount is None:
        return "0"
    return f"{int(amount):,}".replace(",", " ")


def money(amount: int | float | None) -> str:
    return f"{fmt(amount)} so'm"


def esc(text: str | None) -> str:
    return html.escape(text or "", quote=False)


def shorten(text: str, limit: int = 3900) -> str:
    if len(text) <= limit:
        return text
    return text[: limit - 1].rstrip() + "…"


def ai_html(text: str | None, limit: int = 3500) -> str:
    """AI javobini Telegram HTML uchun xavfsiz formatlaydi (**qalin**, `kod`, sarlavhalar)."""
    safe = esc(shorten(text or "", limit))
    safe = re.sub(r"(?m)^#{1,3}\s+(.+)$", r"<b>\1</b>", safe)
    safe = re.sub(r"\*\*([^*\n]+)\*\*", r"<b>\1</b>", safe)
    safe = re.sub(r"`([^`\n]+)`", r"<code>\1</code>", safe)
    return safe

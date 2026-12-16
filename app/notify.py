"""Adminlarga Telegram orqali xabar yuborish."""
from __future__ import annotations

import logging

import httpx

from . import config, db

log = logging.getLogger(__name__)


async def notify_admins(text: str, reply_markup: dict | None = None) -> None:
    ids = await db.admin_ids()
    if not ids:
        log.info("Admin yo'q, xabar yuborilmadi: %s", text[:80])
        return

    url = f"https://api.telegram.org/bot{config.BOT_TOKEN}/sendMessage"
    async with httpx.AsyncClient(timeout=15) as client:
        for chat_id in ids:
            payload = {
                "chat_id": chat_id,
                "text": text[:4000],
                "parse_mode": "HTML",
                "disable_web_page_preview": True,
            }
            if reply_markup:
                payload["reply_markup"] = reply_markup
            try:
                await client.post(url, json=payload)
            except httpx.HTTPError as exc:
                log.warning("Admin %s ga xabar yuborilmadi: %s", chat_id, exc)


async def notify_user(tg_id: int, text: str) -> None:
    url = f"https://api.telegram.org/bot{config.BOT_TOKEN}/sendMessage"
    try:
        async with httpx.AsyncClient(timeout=15) as client:
            await client.post(
                url,
                json={"chat_id": tg_id, "text": text[:4000], "parse_mode": "HTML"},
            )
    except httpx.HTTPError as exc:
        log.warning("Userga xabar yuborilmadi: %s", exc)

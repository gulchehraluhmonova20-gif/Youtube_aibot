"""Majburiy kanal obunasi: tekshirish, tugmalar va middleware."""
from __future__ import annotations

import logging
import time

import httpx
from aiogram import BaseMiddleware, Bot
from aiogram.exceptions import TelegramAPIError
from aiogram.types import (
    CallbackQuery,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
)

from . import config

log = logging.getLogger(__name__)

SUB_CHECK_CALLBACK = "sub:check"

_SUBSCRIBED_STATUSES = {"member", "administrator", "creator"}
_CACHE_TTL_OK = 300
_CACHE_TTL_NO = 15
_cache: dict[int, tuple[bool, float]] = {}


def enabled() -> bool:
    """Majburiy obuna yoqilganmi (kanal sozlangan va DEV_MODE emas)."""
    return bool(config.REQUIRED_CHANNEL) and not config.DEV_MODE


def _is_exempt(tg_id: int) -> bool:
    return tg_id in config.ADMIN_IDS


def _cache_get(tg_id: int) -> bool | None:
    item = _cache.get(tg_id)
    if not item:
        return None
    ok, expires_at = item
    if time.time() >= expires_at:
        _cache.pop(tg_id, None)
        return None
    return ok


def _cache_set(tg_id: int, ok: bool) -> None:
    ttl = _CACHE_TTL_OK if ok else _CACHE_TTL_NO
    _cache[tg_id] = (ok, time.time() + ttl)


def join_text() -> str:
    return (
        "📢 <b>Majburiy obuna</b>\n\n"
        "Botdan foydalanish uchun avval kanalimizga obuna bo'ling.\n"
        "Obuna bo'lgach, <b>«✅ Obuna bo'ldim»</b> tugmasini bosing."
    )


def join_keyboard() -> InlineKeyboardMarkup:
    rows: list[list[InlineKeyboardButton]] = []
    link = config.required_channel_link()
    if link:
        rows.append([InlineKeyboardButton(text="📢 Kanalga obuna bo'lish", url=link)])
    rows.append([
        InlineKeyboardButton(text="✅ Obuna bo'ldim", callback_data=SUB_CHECK_CALLBACK)
    ])
    return InlineKeyboardMarkup(inline_keyboard=rows)


async def is_subscribed(bot: Bot, tg_id: int) -> bool:
    """Aiogram Bot orqali obunani tekshiradi (middleware uchun)."""
    if not enabled() or _is_exempt(tg_id):
        return True
    cached = _cache_get(tg_id)
    if cached is not None:
        return cached
    try:
        member = await bot.get_chat_member(config.REQUIRED_CHANNEL, tg_id)
        ok = member.status in _SUBSCRIBED_STATUSES
    except TelegramAPIError as exc:
        log.warning(
            "Obunani tekshirib bo'lmadi (%s). Bot kanalda admin ekanini tekshiring: %s",
            config.REQUIRED_CHANNEL,
            exc,
        )
        return True
    _cache_set(tg_id, ok)
    return ok


async def is_subscribed_http(tg_id: int) -> bool:
    """FastAPI/WebApp so'rovlari uchun Bot API orqali obunani tekshiradi."""
    if not enabled() or _is_exempt(tg_id):
        return True
    cached = _cache_get(tg_id)
    if cached is not None:
        return cached
    if not config.BOT_TOKEN:
        return True
    url = f"https://api.telegram.org/bot{config.BOT_TOKEN}/getChatMember"
    try:
        async with httpx.AsyncClient(timeout=8) as client:
            resp = await client.post(
                url,
                json={"chat_id": config.REQUIRED_CHANNEL, "user_id": tg_id},
            )
        data = resp.json()
        if not data.get("ok"):
            log.warning(
                "Obunani tekshirib bo'lmadi (%s): %s",
                config.REQUIRED_CHANNEL,
                data.get("description"),
            )
            return True
        ok = (data.get("result") or {}).get("status") in _SUBSCRIBED_STATUSES
    except (httpx.HTTPError, ValueError) as exc:
        log.warning("Obunani tekshirishda xatolik: %s", exc)
        return True
    _cache_set(tg_id, ok)
    return ok


class SubscriptionMiddleware(BaseMiddleware):
    """Obuna bo'lmagan foydalanuvchilarni bot handlerlariga o'tkazmaydi."""

    async def __call__(self, handler, event, data):
        if not enabled():
            return await handler(event, data)

        user = getattr(event, "from_user", None)
        if not user:
            return await handler(event, data)

        if isinstance(event, CallbackQuery) and event.data == SUB_CHECK_CALLBACK:
            return await handler(event, data)

        bot: Bot = data["bot"]
        if await is_subscribed(bot, user.id):
            return await handler(event, data)

        if isinstance(event, CallbackQuery):
            if event.message:
                try:
                    await event.message.answer(join_text(), reply_markup=join_keyboard())
                except Exception:
                    pass
            await event.answer("❗ Avval kanalga obuna bo'ling.", show_alert=True)
        else:
            await event.answer(join_text(), reply_markup=join_keyboard())
        return

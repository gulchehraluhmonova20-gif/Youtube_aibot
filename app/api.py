"""FastAPI: Telegram WebApp API + statik fayllar."""
from __future__ import annotations

import hashlib
import hmac
import json
import logging
import math
from datetime import datetime, timezone
from typing import Annotated
from urllib.parse import parse_qsl

from fastapi import Depends, FastAPI, Header, HTTPException
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from . import ai, catalog, config, db, notify
from .utils import esc, fmt

log = logging.getLogger(__name__)

app = FastAPI(title="KanalAI WebApp", docs_url=None, redoc_url=None, openapi_url=None)


# ==================== Auth ====================

def validate_init_data(init_data: str) -> dict | None:
    """Telegram WebApp initData ni tekshiradi."""
    try:
        pairs = dict(parse_qsl(init_data, keep_blank_values=True))
        received_hash = pairs.pop("hash", None)
        if not received_hash:
            return None

        data_check = "\n".join(f"{k}={v}" for k, v in sorted(pairs.items()))
        secret = hmac.new(b"WebAppData", config.BOT_TOKEN.encode(), hashlib.sha256).digest()
        calculated = hmac.new(secret, data_check.encode(), hashlib.sha256).hexdigest()
        if not hmac.compare_digest(calculated, received_hash):
            return None

        auth_date = int(pairs.get("auth_date", "0"))
        if abs(datetime.now(timezone.utc).timestamp() - auth_date) > 86400 * 2:
            return None

        return json.loads(pairs.get("user", "{}"))
    except (ValueError, KeyError, json.JSONDecodeError):
        return None


async def current_user(
    x_init_data: Annotated[str | None, Header(alias="X-Init-Data")] = None,
    x_dev_user: Annotated[str | None, Header(alias="X-Dev-User")] = None,
) -> dict:
    tg_user: dict | None = None

    if x_init_data:
        tg_user = validate_init_data(x_init_data)
        if not tg_user:
            raise HTTPException(401, "Telegram ma'lumotlari eskirgan. Botni qayta oching.")

    if not tg_user and config.DEV_MODE and x_dev_user and x_dev_user.isdigit():
        tg_user = {"id": int(x_dev_user), "first_name": "Demo", "username": "demo"}

    if not tg_user:
        raise HTTPException(401, "Ilovani Telegram bot orqali oching.")

    user = await db.ensure_user(
        int(tg_user["id"]),
        tg_user.get("username"),
        tg_user.get("first_name"),
    )
    return user


def days_left(user: dict) -> int:
    until = user.get("tariff_until")
    if not until:
        return 0
    try:
        delta = datetime.fromisoformat(until) - datetime.now(timezone.utc)
        return max(0, math.ceil(delta.total_seconds() / 86400))
    except ValueError:
        return 0


def user_json(user: dict) -> dict:
    tariff = catalog.TARIFF_MAP.get(user.get("tariff") or "free", catalog.TARIFF_MAP["free"])
    return {
        "tg_id": user["tg_id"],
        "first_name": user.get("first_name") or "Do'stim",
        "username": user.get("username"),
        "balance": int(user["balance"]),
        "tariff": user.get("tariff") or "free",
        "tariff_title": tariff["title"],
        "tariff_until": user.get("tariff_until"),
        "days_left": days_left(user),
        "discount": int(tariff["discount"]),
        "ai_credits": int(user.get("ai_credits") or 0),
        "is_admin": bool(user.get("is_admin")),
        "bonus_received": bool(user.get("bonus_given")),
    }


def catalog_json(tariff: str) -> list[dict]:
    result = []
    for s in catalog.SERVICES:
        final = catalog.price_with_discount(s["price"], tariff)
        result.append({**s, "final_price": final, "discount": catalog.discount_for(tariff)})
    return result


async def stats_json() -> dict:
    total = await db.count_users()
    return {
        "users": total,
        "bonus_left": max(0, config.BONUS_USERS - total),
    }


# ==================== Models ====================

class OrderIn(BaseModel):
    service_key: str = Field(min_length=1, max_length=40)
    details: str = Field(default="", max_length=1000)


class AiIn(BaseModel):
    message: str = Field(min_length=1, max_length=1500)


class TariffIn(BaseModel):
    code: str = Field(min_length=1, max_length=20)


class TopupIn(BaseModel):
    amount: int = Field(ge=config.MIN_TOPUP, le=config.MAX_TOPUP)
    method: str = Field(default="Click", max_length=20)


# ==================== Endpoints ====================

@app.get("/api/health")
async def health():
    return {
        "ok": True,
        "service": config.APP_NAME,
        "bot_username": config.BOT_USERNAME,
        "dev_mode": config.DEV_MODE,
    }


@app.get("/api/bootstrap")
async def bootstrap(user: dict = Depends(current_user)):
    stats = await stats_json()
    return {
        "user": user_json(user),
        "catalog": catalog_json(user.get("tariff") or "free"),
        "tariffs": catalog.TARIFFS,
        "stats": stats,
        "config": {
            "message_price": config.MESSAGE_PRICE,
            "bonus_amount": config.BONUS_AMOUNT,
            "bonus_users": config.BONUS_USERS,
            "min_topup": config.MIN_TOPUP,
            "max_topup": config.MAX_TOPUP,
            "topup_methods": list(config.TOPUP_METHODS),
            "support": config.SUPPORT_USERNAME,
        },
    }


@app.get("/api/me")
async def me(user: dict = Depends(current_user)):
    return {"user": user_json(user), "stats": await stats_json()}


@app.get("/api/orders")
async def orders(user: dict = Depends(current_user)):
    return {"orders": await db.list_orders(user["id"])}


@app.post("/api/orders")
async def create_order(data: OrderIn, user: dict = Depends(current_user)):
    try:
        order, updated = await db.create_order(user["tg_id"], data.service_key, data.details)
    except db.NotFound as exc:
        raise HTTPException(404, str(exc))
    except db.NotEnoughBalance as exc:
        raise HTTPException(
            402,
            {
                "code": "insufficient_funds",
                "message": f"Balans yetarli emas. Kerak: {fmt(exc.need)} so'm, mavjud: {fmt(exc.balance)} so'm.",
                "need": exc.need,
                "balance": exc.balance,
            },
        )

    details = (order.get("details") or "").strip() or "—"
    await notify.notify_admins(
        f"🆕 <b>Yangi buyurtma #{order['id']}</b>\n\n"
        f"👤 {esc(user.get('first_name'))} (@{esc(user.get('username') or '—')})\n"
        f"🆔 <code>{user['tg_id']}</code>\n"
        f"🛠 {esc(order['title'])}\n"
        f"💰 {fmt(order['price'])} so'm\n"
        f"📝 {esc(details[:600])}",
        reply_markup={
            "inline_keyboard": [[
                {"text": "✅ Bajarildi", "callback_data": f"order:done:{order['id']}"},
                {"text": "❌ Bekor (pul qaytarish)", "callback_data": f"order:cancel:{order['id']}"},
            ]]
        },
    )
    return {
        "ok": True,
        "order": order,
        "user": user_json(updated),
        "message": "Buyurtma qabul qilindi. Tez orada admin siz bilan bog'lanadi.",
    }


@app.get("/api/transactions")
async def transactions(user: dict = Depends(current_user)):
    return {"transactions": await db.list_transactions(user["id"])}


@app.get("/api/ai/history")
async def ai_history(user: dict = Depends(current_user)):
    return {
        "messages": await db.ai_history(user["id"], 40),
        "ai_credits": int(user.get("ai_credits") or 0),
    }


@app.post("/api/ai")
async def ai_chat(data: AiIn, user: dict = Depends(current_user)):
    text = data.message.strip()
    if not text:
        raise HTTPException(400, "Xabar bo'sh")

    history = await db.ai_history(user["id"], 10)
    try:
        method, amount = await db.charge_ai(user["tg_id"])
    except db.NotEnoughBalance as exc:
        raise HTTPException(
            402,
            {
                "code": "insufficient_funds",
                "message": f"AI xabar {fmt(config.MESSAGE_PRICE)} so'm. Balansingiz: {fmt(exc.balance)} so'm.",
                "need": exc.need,
                "balance": exc.balance,
            },
        )

    try:
        answer = await ai.ask_ai(history, text, user.get("first_name") or "")
    except ai.AIError:
        await db.refund_ai(user["id"], method, amount)
        raise HTTPException(502, "AI xizmatida xatolik. To'lov qaytarildi. Qayta urinib ko'ring.")

    await db.log_ai(user["id"], "user", text, 0)
    await db.log_ai(user["id"], "assistant", answer, amount)

    updated = await db.get_user(user["tg_id"])
    return {
        "answer": answer,
        "charged": amount,
        "method": method,
        "user": user_json(updated),
    }


@app.post("/api/tariffs/buy")
async def buy_tariff(data: TariffIn, user: dict = Depends(current_user)):
    try:
        updated, tariff = await db.buy_tariff(user["tg_id"], data.code)
    except db.NotFound:
        raise HTTPException(404, "Tarif topilmadi")
    except db.InvalidState as exc:
        raise HTTPException(400, str(exc))
    except db.NotEnoughBalance as exc:
        raise HTTPException(
            402,
            {
                "code": "insufficient_funds",
                "message": f"Balans yetarli emas. Kerak: {fmt(exc.need)} so'm.",
                "need": exc.need,
                "balance": exc.balance,
            },
        )

    await notify.notify_admins(
        f"⭐ <b>Yangi tarif</b>\n\n"
        f"👤 {esc(user.get('first_name'))} (@{esc(user.get('username') or '—')})\n"
        f"🆔 <code>{user['tg_id']}</code>\n"
        f"📦 {esc(tariff['title'])} — {fmt(tariff['price'])} so'm\n"
        f"💳 Yangi balans: {fmt(updated['balance'])} so'm"
    )
    return {
        "ok": True,
        "user": user_json(updated),
        "tariff": tariff,
        "message": f"{tariff['title']} tarifi faollashtirildi!",
    }


@app.post("/api/topup")
async def topup(data: TopupIn, user: dict = Depends(current_user)):
    if data.method not in config.TOPUP_METHODS:
        raise HTTPException(400, "To'lov usuli noto'g'ri")

    request, _ = await db.create_topup(user["tg_id"], data.amount, data.method)
    await notify.notify_admins(
        f"💳 <b>Balans to'ldirish so'rovi #{request['id']}</b>\n\n"
        f"👤 {esc(user.get('first_name'))} (@{esc(user.get('username') or '—')})\n"
        f"🆔 <code>{user['tg_id']}</code>\n"
        f"💰 {fmt(data.amount)} so'm — {esc(data.method)}\n\n"
        f"To'lovni tekshirib, tasdiqlang.",
        reply_markup={
            "inline_keyboard": [[
                {"text": "✅ To'landi", "callback_data": f"topup:ok:{request['id']}"},
                {"text": "❌ Rad etish", "callback_data": f"topup:no:{request['id']}"},
            ]]
        },
    )
    return {
        "ok": True,
        "request": request,
        "message": "So'rov yuborildi. Admin to'lovni tasdiqlagach balans to'ladi.",
    }


# ==================== Static WebApp ====================

if config.WEBAPP_DIR.exists():
    app.mount("/", StaticFiles(directory=str(config.WEBAPP_DIR), html=True), name="webapp")

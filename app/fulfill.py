"""Buyurtmalarni AI orqali avtomatik bajarish."""
from __future__ import annotations

import logging

from . import ai, db, notify
from .utils import ai_html, esc, fmt

log = logging.getLogger(__name__)

IMAGE_SERVICES: dict[str, str] = {
    "avatar": "1:1",
    "banner": "16:9",
    "thumb": "16:9",
}
TEXT_SERVICES: set[str] = {"name", "desc", "seo", "script", "audit"}


async def _notify_admin_manual(order: dict, user: dict, extra: str = "") -> None:
    details = (order.get("details") or "").strip() or "—"
    suffix = f"\n\nℹ️ {esc(extra)}" if extra else ""
    await notify.notify_admins(
        f"🆕 <b>Yangi buyurtma #{order['id']}</b>\n\n"
        f"👤 {esc(user.get('first_name'))} (@{esc(user.get('username') or '—')})\n"
        f"🆔 <code>{user['tg_id']}</code>\n"
        f"🛠 {esc(order['title'])}\n"
        f"💰 {fmt(order['price'])} so'm\n"
        f"📝 {esc(details[:600])}{suffix}",
        reply_markup={
            "inline_keyboard": [[
                {"text": "✅ Bajarildi", "callback_data": f"order:done:{order['id']}"},
                {"text": "❌ Bekor (pul qaytarish)", "callback_data": f"order:cancel:{order['id']}"},
            ]]
        },
    )


async def _notify_admin_auto_done(order: dict, user: dict) -> None:
    await notify.notify_admins(
        f"⚡ <b>Avtomatik bajarildi #{order['id']}</b>\n\n"
        f"👤 {esc(user.get('first_name'))} (@{esc(user.get('username') or '—')})\n"
        f"🛠 {esc(order['title'])} — {fmt(order['price'])} so'm"
    )


async def auto_fulfill_order(order: dict, user: dict) -> tuple[dict, str]:
    """Buyurtmani imkon bo'lsa darrov AI orqali bajaradi, bo'lmasa adminga yuboradi."""
    key = order["service_key"]
    details = (order.get("details") or "").strip()

    if key in IMAGE_SERVICES:
        aspect = IMAGE_SERVICES[key]
        try:
            prompt = await ai.build_image_prompt(
                f"{order['title']}. {details or 'Modern Uzbek YouTube channel'}",
                kind=key,
                aspect=aspect,
            )
            img_bytes = await ai.generate_image(prompt, aspect=aspect, kind=key)
            sent = await notify.notify_photo(
                user["tg_id"],
                img_bytes,
                caption=f"✅ <b>Buyurtma #{order['id']} tayyor!</b>\n🛠 {esc(order['title'])}",
                filename=f"{key}_{order['id']}.png",
            )
            if not sent:
                raise ai.ImageError("Telegramga rasm yuborib bo'lmadi")
            order, _ = await db.order_action(
                order["id"],
                "done",
                result_text="Tayyor rasm Telegram botingizga yuborildi ✅",
            )
            await _notify_admin_auto_done(order, user)
            return order, "Tayyor! Rasm Telegram botingizga yuborildi ✅"
        except ai.AIError as exc:
            log.info("Rasm xizmati #%s qo'lda navbatga o'tdi: %s", order["id"], exc)
            await _notify_admin_manual(order, user, "Avtomatik rasm xizmati mavjud emas — qo'lda bajaring.")
            return order, "Buyurtma qabul qilindi. Admin tez orada siz bilan bog'lanadi."

    if key in TEXT_SERVICES:
        try:
            result = await ai.generate_service_text(
                key,
                order["title"],
                details,
                user.get("first_name") or "",
            )
            await notify.notify_user(
                user["tg_id"],
                f"✅ <b>Buyurtma #{order['id']} tayyor!</b>\n"
                f"🛠 {esc(order['title'])}\n\n"
                f"{ai_html(result)}",
            )
            order, _ = await db.order_action(order["id"], "done", result_text=result)
            await _notify_admin_auto_done(order, user)
            return order, "Tayyor! Natija Telegram botga yuborildi ✅"
        except ai.AIError as exc:
            log.warning("Matn xizmati #%s AI xatosi: %s", order["id"], exc)
            await _notify_admin_manual(order, user)
            return order, "Buyurtma qabul qilindi. Tez orada admin siz bilan bog'lanadi."

    if key == "full":
        text_result = ""
        try:
            text_result = await ai.generate_service_text(
                "full",
                order["title"],
                details,
                user.get("first_name") or "",
            )
            await notify.notify_user(
                user["tg_id"],
                f"🚀 <b>Buyurtma #{order['id']} — matn to'plami tayyor!</b>\n\n{ai_html(text_result)}",
            )
        except ai.AIError as exc:
            log.warning("Full paket matn xatosi #%s: %s", order["id"], exc)

        images_ok = False
        try:
            av_prompt = await ai.build_image_prompt(
                f"YouTube channel profile avatar. {details or 'Modern YouTube studio'}",
                kind="avatar",
                aspect="1:1",
            )
            av_bytes = await ai.generate_image(av_prompt, aspect="1:1", kind="avatar")
            bn_prompt = await ai.build_image_prompt(
                f"YouTube channel banner art. {details or 'Modern YouTube studio'}",
                kind="banner",
                aspect="16:9",
            )
            bn_bytes = await ai.generate_image(bn_prompt, aspect="16:9", kind="banner")
            s1 = await notify.notify_photo(user["tg_id"], av_bytes, caption="🖼 Kanal avatari", filename=f"avatar_{order['id']}.png")
            s2 = await notify.notify_photo(user["tg_id"], bn_bytes, caption="🎨 YouTube banner", filename=f"banner_{order['id']}.png")
            images_ok = s1 and s2
        except ai.AIError as exc:
            log.info("Full paket rasm qismi #%s qo'lda qoldi: %s", order["id"], exc)

        if text_result and images_ok:
            order, _ = await db.order_action(order["id"], "done", result_text=text_result)
            await _notify_admin_auto_done(order, user)
            return order, "Tayyor! Matn va rasmlar Telegram botga yuborildi ✅"

        await _notify_admin_manual(
            order,
            user,
            "Matn qismi avtomatik yuborildi; avatar va banner qismini yuboring." if text_result else "",
        )
        if text_result:
            return order, "Matn to'plami botga yuborildi ✅ Dizayn qismini admin yuboradi."
        return order, "Buyurtma qabul qilindi. Tez orada admin siz bilan bog'lanadi."

    await _notify_admin_manual(order, user)
    return order, "Buyurtma qabul qilindi. Tez orada admin siz bilan bog'lanadi."

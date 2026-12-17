"""Telegram bot (aiogram 3)."""
from __future__ import annotations

import logging

from aiogram import F, Router
from aiogram.enums import ChatAction
from aiogram.filters import Command, CommandStart
from aiogram.types import (
    BufferedInputFile,
    CallbackQuery,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    Message,
    WebAppInfo,
)

from . import ai, catalog, config, db, notify, subscription
from .utils import ai_html, esc, fmt, money

log = logging.getLogger(__name__)

router = Router(name="kanalai")

STATUS_LABELS = {
    "new": "🆕 Yangi",
    "in_progress": "⏳ Jarayonda",
    "done": "✅ Bajarildi",
    "cancelled": "❌ Bekor qilindi",
    "pending": "⏳ Kutilmoqda",
    "approved": "✅ Tasdiqlandi",
    "rejected": "❌ Rad etildi",
}


# ==================== Klaviaturalar ====================

def webapp_url(suffix: str = "") -> str | None:
    if config.WEBAPP_URL.startswith("https://"):
        return config.WEBAPP_URL + suffix
    return None


def main_kb() -> InlineKeyboardMarkup:
    rows: list[list[InlineKeyboardButton]] = []
    url = webapp_url()
    if url:
        rows.append([InlineKeyboardButton(text="🚀 Ilovani ochish", web_app=WebAppInfo(url=url))])
    rows.append([
        InlineKeyboardButton(text="🎨 Xizmatlar", callback_data="menu:services"),
        InlineKeyboardButton(text="🤖 AI chat", callback_data="menu:ai"),
    ])
    rows.append([
        InlineKeyboardButton(text="⭐ Tariflar", callback_data="menu:tariffs"),
        InlineKeyboardButton(text="💰 Balans", callback_data="menu:balance"),
    ])
    rows.append([
        InlineKeyboardButton(text="📦 Buyurtmalarim", callback_data="menu:orders"),
        InlineKeyboardButton(text="📞 Yordam", callback_data="menu:help"),
    ])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def topup_kb() -> InlineKeyboardMarkup | None:
    url = webapp_url("#topup")
    if not url:
        return None
    return InlineKeyboardMarkup(
        inline_keyboard=[[InlineKeyboardButton(text="💳 Balansni to'ldirish", web_app=WebAppInfo(url=url))]]
    )


def tariffs_kb() -> InlineKeyboardMarkup:
    rows = []
    for t in catalog.TARIFFS:
        if t["code"] == "free":
            continue
        rows.append([
            InlineKeyboardButton(
                text=f"⭐ {t['title']} — {money(t['price'])}",
                callback_data=f"tariff:buy:{t['code']}",
            )
        ])
    rows.append([InlineKeyboardButton(text="⬅️ Menyu", callback_data="menu:home")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


# ==================== Matnlar ====================

def start_text(user: dict) -> str:
    name = esc(user.get("first_name") or "do'stim")
    lines = [
        f"👋 Assalomu alaykum, <b>{name}</b>!",
        "",
        "🎬 <b>KanalAI</b> — YouTube kanalingizni 0 dan ochish va rivojlantirish uchun yordamchingiz.",
        "",
    ]

    if user.get("just_created") and user.get("bonus_received"):
        lines.append(f"🎁 <b>Tabriklaymiz!</b> Siz ilk 15 foydalanuvchi orasidasiz — balansingizga <b>{money(config.BONUS_AMOUNT)}</b> qo'shildi!")
    elif user.get("bonus_left", 0) > 0:
        lines.append(
            f"🎁 <b>Ilk 15 foydalanuvchiga {money(config.BONUS_AMOUNT)}!</b>\n"
            f"Qolgan bonus o'rinlari: <b>{user['bonus_left']} ta</b>"
        )
    else:
        lines.append("🎁 Ilk 15 foydalanuvchi bonusi allaqachon tarqatildi.")

    tariff = catalog.TARIFF_MAP.get(user.get("tariff") or "free", catalog.TARIFF_MAP["free"])
    lines += [
        "",
        f"💰 Balans: <b>{money(user['balance'])}</b>",
        f"⭐ Tarif: <b>{tariff['title']}</b>",
    ]
    if user.get("ai_credits"):
        lines.append(f"🎁 Sovg'a AI xabarlar: <b>{user['ai_credits']} ta</b>")

    lines += [
        "",
        "🎨 Xizmatlar: banner, avatar, tavsif, SEO, ssenariy va boshqalar.",
        f"🤖 AI chat: har bir xabar — <b>{money(config.MESSAGE_PRICE)}</b>.",
        "",
        "Menyudan tanlang yoki menga shunchaki savolingizni yozing 👇",
    ]

    if user.get("is_admin") and not config.WEBAPP_URL.startswith("https://"):
        lines += [
            "",
            "⚙️ <i>Admin uchun: WebApp ishlashi uchun .env dagi WEBAPP_URL ga HTTPS manzil yozing.</i>",
        ]
    if user.get("is_admin") and not config.ADMIN_IDS:
        lines += [
            "",
            "👑 <i>Siz botning birinchi foydalanuvchisi sifatida admin bo'ldingiz. ADMIN_IDS ni .env ga yozib mustahkamlang.</i>",
        ]
    return "\n".join(lines)


def services_text(tariff: str) -> str:
    discount = catalog.discount_for(tariff)
    lines = ["🎨 <b>Xizmatlar katalogi</b>", ""]
    for s in catalog.SERVICES:
        final = catalog.price_with_discount(s["price"], tariff)
        price = money(final)
        if discount:
            price = f"<s>{money(s['price'])}</s> <b>{price}</b>"
        lines.append(f"{s['icon']} <b>{s['title']}</b> — {price}\n<i>{s['tag']} • {s['eta']}</i>")
    lines += ["", f"📦 Buyurtma berish uchun ilovani oching."]
    return "\n".join(lines)


def tariffs_text(user: dict) -> str:
    current = user.get("tariff") or "free"
    lines = ["⭐ <b>Tariflar</b>", ""]
    for t in catalog.TARIFFS:
        mark = " — ✅ faol" if t["code"] == current else ""
        price = "Bepul" if t["price"] == 0 else f"{money(t['price'])} / 30 kun"
        lines.append(f"<b>{t['title']}</b> — {price}{mark}")
        for f in t["features"]:
            lines.append(f"  • {f}")
        lines.append("")
    lines.append(f"💰 Balansingiz: <b>{money(user['balance'])}</b>")
    lines.append("Tarifni balansdan xarid qilishingiz mumkin:")
    return "\n".join(lines)


def balance_text(user: dict) -> str:
    tariff = catalog.TARIFF_MAP.get(user.get("tariff") or "free", catalog.TARIFF_MAP["free"])
    lines = [
        "💰 <b>Balans</b>",
        "",
        f"Hisob: <b>{money(user['balance'])}</b>",
        f"Tarif: <b>{tariff['title']}</b>",
    ]
    if user.get("tariff_until"):
        lines.append(f"Amal qiladi: <b>{user['tariff_until'][:10]}</b> gacha")
    lines += [
        f"Sovg'a AI xabarlar: <b>{user.get('ai_credits') or 0} ta</b>",
        "",
        "To'ldirish uchun ilovadagi «Balansni to'ldirish» bo'limidan foydalaning.",
        "So'rov admin tasdiqlagach balansingizga tushadi.",
    ]
    return "\n".join(lines)


def orders_text(orders: list[dict]) -> str:
    if not orders:
        return "📦 Hozircha buyurtmalaringiz yo'q.\n\nIlovadagi «Xizmatlar» bo'limidan buyurtma bering."
    lines = ["📦 <b>Buyurtmalarim</b>", ""]
    for o in orders[:10]:
        status = STATUS_LABELS.get(o["status"], o["status"])
        lines.append(f"<b>#{o['id']}</b> {esc(o['title'])} — {money(o['price'])}\n{status}")
    return "\n".join(lines)


def help_text() -> str:
    lines = [
        "📞 <b>Yordam</b>",
        "",
        "🤖 AI chat — har qanday matn yozing, AI javob beradi.",
        "🎨 Xizmatlar — banner, avatar, tavsif, SEO, ssenariy.",
        "⭐ Tariflar — Pro va Ultra Pro imkoniyatlari.",
        "💳 Balans — to'ldirish va sarflar tarixi.",
        "",
    ]
    if config.SUPPORT_USERNAME:
        lines.append(f"Admin: @{config.SUPPORT_USERNAME}")
    else:
        lines.append("Savollaringizni shu botga yozing — admin javob beradi.")
    lines.append("\nBuyruqlar: /start /ai /balans /tarif /orders /id")
    return "\n".join(lines)


# ==================== Yordamchilar ====================

async def get_user_from(message: Message) -> dict:
    return await db.ensure_user(
        message.from_user.id,
        message.from_user.username,
        message.from_user.first_name,
    )


async def require_admin(cb: CallbackQuery) -> dict | None:
    user = await db.get_user(cb.from_user.id)
    if not user or not user["is_admin"]:
        await cb.answer("⛔ Bu amal faqat admin uchun.", show_alert=True)
        return None
    return user


def ai_footer(user: dict, method: str, amount: int) -> str:
    if method == "credit":
        return f"\n\n———\n🎁 Sovg'a xabarlar qoldi: <b>{user.get('ai_credits') or 0} ta</b>"
    return f"\n\n———\n💳 Balans: <b>{money(user['balance'])}</b> (−{fmt(amount)} so'm)"


# ==================== Buyruqlar ====================

@router.callback_query(F.data == subscription.SUB_CHECK_CALLBACK)
async def cb_check_subscription(cb: CallbackQuery):
    if not await subscription.is_subscribed(cb.bot, cb.from_user.id):
        await cb.answer(
            "❌ Siz hali kanalga obuna bo'lmagansiz.\n"
            "Kanalga obuna bo'lib, «✅ Obuna bo'ldim» tugmasini qayta bosing.",
            show_alert=True,
        )
        return

    user = await db.ensure_user(
        cb.from_user.id, cb.from_user.username, cb.from_user.first_name
    )
    if cb.message:
        try:
            await cb.message.delete()
        except Exception:
            pass
    await cb.bot.send_message(cb.from_user.id, start_text(user), reply_markup=main_kb())
    await cb.answer("✅ Obuna tasdiqlandi!")

    if user.get("just_created"):
        bonus_line = f"\n🎁 Bonus: +{money(config.BONUS_AMOUNT)}" if user.get("bonus_received") else ""
        await notify.notify_admins(
            f"👤 <b>Yangi foydalanuvchi</b>\n\n"
            f"{esc(user.get('first_name'))} (@{esc(user.get('username') or '—')})\n"
            f"🆔 <code>{user['tg_id']}</code>{bonus_line}\n"
            f"👥 Jami: {await db.count_users()} ta"
        )


@router.message(CommandStart())
async def cmd_start(message: Message):
    user = await get_user_from(message)
    await message.answer(start_text(user), reply_markup=main_kb())

    if user.get("just_created"):
        bonus_line = f"\n🎁 Bonus: +{money(config.BONUS_AMOUNT)}" if user.get("bonus_received") else ""
        await notify.notify_admins(
            f"👤 <b>Yangi foydalanuvchi</b>\n\n"
            f"{esc(user.get('first_name'))} (@{esc(user.get('username') or '—')})\n"
            f"🆔 <code>{user['tg_id']}</code>{bonus_line}\n"
            f"👥 Jami: {await db.count_users()} ta"
        )


@router.message(Command("help", "yordam"))
async def cmd_help(message: Message):
    await message.answer(help_text(), reply_markup=main_kb())


@router.message(Command("id"))
async def cmd_id(message: Message):
    await message.answer(
        f"🆔 Sizning Telegram ID: <code>{message.from_user.id}</code>\n"
        f"👤 @{esc(message.from_user.username or '—')}"
    )


@router.message(Command("ai"))
async def cmd_ai(message: Message):
    user = await get_user_from(message)
    credits = user.get("ai_credits") or 0
    await message.answer(
        "🤖 <b>AI chat</b>\n\n"
        "Menga shunchaki savolingizni yozing — kanal nomi, tavsif, banner matni, "
        "video g'oyalar, ssenariy yoki SEO bo'yicha yordam beraman.\n\n"
        f"💵 Har bir xabar: <b>{money(config.MESSAGE_PRICE)}</b>\n"
        f"🎁 Sovg'a xabarlar: <b>{credits} ta</b>\n"
        f"💰 Balans: <b>{money(user['balance'])}</b>\n\n"
        "Misol: <i>«Fitnes haqida YouTube kanal ochmoqchiman, nom va tavsif taklif qil»</i>",
        reply_markup=topup_kb(),
    )


@router.message(Command("balans", "balance"))
async def cmd_balance(message: Message):
    user = await get_user_from(message)
    await message.answer(balance_text(user), reply_markup=topup_kb() or main_kb())


@router.message(Command("tarif", "tariffs"))
async def cmd_tariffs(message: Message):
    user = await get_user_from(message)
    await message.answer(tariffs_text(user), reply_markup=tariffs_kb())


@router.message(Command("orders", "buyurtmalar"))
async def cmd_orders(message: Message):
    user = await get_user_from(message)
    orders = await db.list_orders(user["id"])
    await message.answer(orders_text(orders), reply_markup=main_kb())


# ==================== Admin buyruqlari ====================

@router.message(Command("admin"))
async def cmd_admin(message: Message):
    user = await get_user_from(message)
    if not user["is_admin"]:
        await message.answer("⛔ Bu buyruq faqat admin uchun.")
        return

    stats = await db.admin_stats()
    pending = await db.pending_topups(5)
    lines = [
        "👑 <b>Admin panel</b>",
        "",
        f"👥 Foydalanuvchilar: <b>{stats['users']}</b>",
        f"💰 Jami balans: <b>{money(stats['balance'])}</b>",
        f"📦 Buyurtmalar: <b>{stats['orders']}</b> (yangi: {stats['new_orders']})",
        f"✅ Bajarilgan: <b>{stats['done_orders']}</b>",
        f"💳 Kutilayotgan to'lovlar: <b>{stats['pending_topups']}</b>",
        f"🤖 AI xabarlar: <b>{stats['ai_messages']}</b>",
        f"📈 Tushum: <b>{money(stats['revenue'])}</b>",
    ]
    if pending:
        lines += ["", "<b>Oxirgi to'lov so'rovlari:</b>"]
        for t in pending:
            lines.append(
                f"#{t['id']} — {esc(t['first_name'])} — {money(t['amount'])} ({esc(t['method'])})"
            )
    lines += [
        "",
        "Buyruqlar:",
        "/credit &lt;tg_id&gt; &lt;summa&gt; — balans qo'shish",
        "/orders — oxirgi buyurtmalar",
        "/id — o'z ID ingiz",
    ]
    await message.answer("\n".join(lines))


@router.message(Command("credit"))
async def cmd_credit(message: Message):
    admin = await get_user_from(message)
    if not admin["is_admin"]:
        await message.answer("⛔ Bu buyruq faqat admin uchun.")
        return

    parts = (message.text or "").split()
    if len(parts) != 3:
        await message.answer("Foydalanish: <code>/credit 123456789 20000</code>")
        return
    try:
        tg_id, amount = int(parts[1]), int(parts[2])
    except ValueError:
        await message.answer("❌ ID va summa raqam bo'lishi kerak.")
        return
    if amount == 0 or abs(amount) > 10_000_000:
        await message.answer("❌ Summa noto'g'ri.")
        return

    target = await db.get_user(tg_id)
    if not target:
        await message.answer("❌ Bunday foydalanuvchi topilmadi. U avval botga /start yuborishi kerak.")
        return

    new_balance = await db.change_balance(
        target["id"], amount, "admin", f"Admin {message.from_user.id} tomonidan"
    )
    if new_balance is None:
        await message.answer("❌ Balans manfiy bo'lib qoladi, amal bekor qilindi.")
        return

    await message.answer(
        f"✅ <b>{esc(target.get('first_name'))}</b> balansiga {money(amount)} qo'shildi.\n"
        f"Yangi balans: <b>{money(new_balance)}</b>"
    )
    try:
        await message.bot.send_message(
            tg_id,
            f"💰 Balansingiz {money(amount)} ga o'zgardi.\nYangi balans: <b>{money(new_balance)}</b>",
        )
    except Exception:
        pass


@router.message(Command("orders_admin"))
async def cmd_admin_orders(message: Message):
    user = await get_user_from(message)
    if not user["is_admin"]:
        return
    orders = await db.recent_orders(10)
    if not orders:
        await message.answer("Buyurtmalar yo'q.")
        return
    lines = ["🗂 <b>Oxirgi buyurtmalar</b>", ""]
    for o in orders:
        lines.append(
            f"#{o['id']} {esc(o['title'])} — {money(o['price'])} — "
            f"{STATUS_LABELS.get(o['status'], o['status'])}\n"
            f"👤 {esc(o['first_name'])} (@{esc(o['username'] or '—')})"
        )
    await message.answer("\n".join(lines))


# ==================== Menyu callbacklari ====================

@router.callback_query(F.data == "menu:home")
async def cb_home(cb: CallbackQuery):
    user = await db.get_user(cb.from_user.id)
    if not user:
        await cb.answer("Botni qayta ishga tushiring: /start", show_alert=True)
        return
    await cb.message.answer(start_text(user), reply_markup=main_kb())
    await cb.answer()


@router.callback_query(F.data == "menu:services")
async def cb_services(cb: CallbackQuery):
    user = await db.get_user(cb.from_user.id)
    if not user:
        await cb.answer("/start yuboring", show_alert=True)
        return
    url = webapp_url("#services")
    kb = None
    if url:
        kb = InlineKeyboardMarkup(
            inline_keyboard=[[InlineKeyboardButton(text="🎨 Ilovada buyurtma berish", web_app=WebAppInfo(url=url))]]
        )
    await cb.message.answer(services_text(user.get("tariff") or "free"), reply_markup=kb)
    await cb.answer()


@router.callback_query(F.data == "menu:ai")
async def cb_ai(cb: CallbackQuery):
    user = await db.get_user(cb.from_user.id)
    if not user:
        await cb.answer("/start yuboring", show_alert=True)
        return
    await cb.message.answer(
        "🤖 AI chat tayyor!\n\n"
        "Shu chatga savolingizni yozing — javob beraman.\n"
        f"💵 Har bir xabar: <b>{money(config.MESSAGE_PRICE)}</b>\n"
        f"🎁 Sovg'a xabarlar: <b>{user.get('ai_credits') or 0} ta</b>\n"
        f"💰 Balans: <b>{money(user['balance'])}</b>",
        reply_markup=topup_kb(),
    )
    await cb.answer()


@router.callback_query(F.data == "menu:tariffs")
async def cb_tariffs(cb: CallbackQuery):
    user = await db.get_user(cb.from_user.id)
    if not user:
        await cb.answer("/start yuboring", show_alert=True)
        return
    await cb.message.answer(tariffs_text(user), reply_markup=tariffs_kb())
    await cb.answer()


@router.callback_query(F.data == "menu:balance")
async def cb_balance(cb: CallbackQuery):
    user = await db.get_user(cb.from_user.id)
    if not user:
        await cb.answer("/start yuboring", show_alert=True)
        return
    await cb.message.answer(balance_text(user), reply_markup=topup_kb() or main_kb())
    await cb.answer()


@router.callback_query(F.data == "menu:orders")
async def cb_orders(cb: CallbackQuery):
    user = await db.get_user(cb.from_user.id)
    if not user:
        await cb.answer("/start yuboring", show_alert=True)
        return
    await cb.message.answer(orders_text(await db.list_orders(user["id"])), reply_markup=main_kb())
    await cb.answer()


@router.callback_query(F.data == "menu:help")
async def cb_help(cb: CallbackQuery):
    await cb.message.answer(help_text(), reply_markup=main_kb())
    await cb.answer()


@router.callback_query(F.data.startswith("tariff:buy:"))
async def cb_buy_tariff(cb: CallbackQuery):
    code = cb.data.split(":")[2]
    try:
        user, tariff = await db.buy_tariff(cb.from_user.id, code)
    except db.NotEnoughBalance as exc:
        await cb.answer(
            f"❌ Balans yetarli emas. Kerak: {fmt(exc.need)} so'm, mavjud: {fmt(exc.balance)} so'm.",
            show_alert=True,
        )
        return
    except db.InvalidState as exc:
        await cb.answer(str(exc), show_alert=True)
        return
    except db.NotFound:
        await cb.answer("Tarif topilmadi", show_alert=True)
        return

    await cb.message.answer(
        f"🎉 <b>{tariff['title']}</b> tarifi faollashtirildi!\n\n"
        f"📅 Muddat: 30 kun\n"
        f"🎁 Sovg'a AI xabarlar: +{tariff['ai_credits']} ta\n"
        f"💸 Chegirma: {tariff['discount']}%\n"
        f"💰 Balans: <b>{money(user['balance'])}</b>",
        reply_markup=main_kb(),
    )
    await cb.answer("Tarif faollashtirildi ✅")


# ==================== Admin callbacklari ====================

@router.callback_query(F.data.startswith("topup:ok:"))
async def cb_topup_ok(cb: CallbackQuery):
    if not await require_admin(cb):
        return
    topup_id = int(cb.data.split(":")[2])
    try:
        topup, user = await db.decide_topup(topup_id, True)
    except (db.NotFound, db.InvalidState) as exc:
        await cb.answer(str(exc), show_alert=True)
        return

    if cb.message:
        await cb.message.edit_text(
            (cb.message.html_text or "") + f"\n\n✅ <b>Tasdiqlandi</b> — {money(topup['amount'])}"
        )
    await cb.bot.send_message(
        user["tg_id"],
        f"✅ To'lovingiz tasdiqlandi!\n\n"
        f"💰 +{money(topup['amount'])} ({topup['method']})\n"
        f"💳 Yangi balans: <b>{money(user['balance'])}</b>\n\n"
        f"Endi xizmatlarga buyurtma berishingiz yoki AI chatdan foydalanishingiz mumkin.",
        reply_markup=main_kb(),
    )
    await cb.answer("Tasdiqlandi ✅")


@router.callback_query(F.data.startswith("topup:no:"))
async def cb_topup_no(cb: CallbackQuery):
    if not await require_admin(cb):
        return
    topup_id = int(cb.data.split(":")[2])
    try:
        topup, user = await db.decide_topup(topup_id, False)
    except (db.NotFound, db.InvalidState) as exc:
        await cb.answer(str(exc), show_alert=True)
        return

    if cb.message:
        await cb.message.edit_text(
            (cb.message.html_text or "") + f"\n\n❌ <b>Rad etildi</b> — {money(topup['amount'])}"
        )
    await cb.bot.send_message(
        user["tg_id"],
        f"❌ Afsuski, {money(topup['amount'])} miqdoridagi to'lov so'rovi rad etildi.\n"
        f"Savol bo'lsa admin bilan bog'laning.",
    )
    await cb.answer("Rad etildi")


@router.callback_query(F.data.startswith("order:done:"))
async def cb_order_done(cb: CallbackQuery):
    if not await require_admin(cb):
        return
    order_id = int(cb.data.split(":")[2])
    try:
        order, user = await db.order_action(order_id, "done")
    except (db.NotFound, db.InvalidState) as exc:
        await cb.answer(str(exc), show_alert=True)
        return

    if cb.message:
        await cb.message.edit_text((cb.message.html_text or "") + "\n\n✅ <b>Bajarildi</b>")
    await cb.bot.send_message(
        user["tg_id"],
        f"✅ <b>Buyurtma #{order_id} bajarildi!</b>\n\n"
        f"🛠 {esc(order['title'])}\n"
        f"Savol bo'lsa shu chatga yozing.",
        reply_markup=main_kb(),
    )
    await cb.answer("Bajarildi ✅")


@router.callback_query(F.data.startswith("order:cancel:"))
async def cb_order_cancel(cb: CallbackQuery):
    if not await require_admin(cb):
        return
    order_id = int(cb.data.split(":")[2])
    try:
        order, user = await db.order_action(order_id, "cancel")
    except (db.NotFound, db.InvalidState) as exc:
        await cb.answer(str(exc), show_alert=True)
        return

    if cb.message:
        await cb.message.edit_text(
            (cb.message.html_text or "") + "\n\n❌ <b>Bekor qilindi, pul qaytarildi</b>"
        )
    await cb.bot.send_message(
        user["tg_id"],
        f"❌ <b>Buyurtma #{order_id} bekor qilindi.</b>\n\n"
        f"🛠 {esc(order['title'])}\n"
        f"💰 {money(order['price'])} balansingizga qaytarildi.\n"
        f"💳 Yangi balans: <b>{money(user['balance'])}</b>",
        reply_markup=main_kb(),
    )
    await cb.answer("Bekor qilindi, pul qaytarildi")


# ==================== AI chat (oddiy matn) ====================

@router.message(F.text, ~F.text.startswith("/"))
async def handle_ai(message: Message):
    user = await get_user_from(message)
    text = (message.text or "").strip()

    try:
        method, amount = await db.charge_ai(user["tg_id"])
    except db.NotEnoughBalance as exc:
        await message.answer(
            "❌ <b>Balans yetarli emas.</b>\n\n"
            f"AI xabar narxi: <b>{money(config.MESSAGE_PRICE)}</b>\n"
            f"Balansingiz: <b>{money(exc.balance)}</b>\n\n"
            "Ilovadagi «Balansni to'ldirish» bo'limidan so'rov yuboring.",
            reply_markup=topup_kb() or main_kb(),
        )
        return

    is_img, aspect = ai.detect_image_request(text)
    if is_img:
        kind = (
            "avatar" if any(k in text.lower() for k in ("avatar", "avatarka", "logo"))
            else "banner" if "banner" in text.lower()
            else "thumb" if any(k in text.lower() for k in ("muqova", "thumbnail", "oblojka"))
            else "general"
        )
        try:
            await message.bot.send_chat_action(message.chat.id, ChatAction.UPLOAD_PHOTO)
            prompt = await ai.build_image_prompt(text, kind=kind, aspect=aspect)
            img_bytes = await ai.generate_image(prompt, aspect=aspect, kind=kind)
            await db.log_ai(user["id"], "user", text, 0)
            await db.log_ai(user["id"], "assistant", f"[Rasm yaratildi: {kind}]", amount)
            updated = await db.get_user(user["tg_id"]) or user
            await message.answer_photo(
                BufferedInputFile(img_bytes, filename=f"kanalai_{kind}.png"),
                caption="🎨 <b>Rasm tayyor!</b>" + ai_footer(updated, method, amount),
            )
            return
        except ai.ImageUnavailableError as exc:
            await db.refund_ai(user["id"], method, amount)
            log.warning("Chat rasm xizmati mavjud emas: %s", exc)
            await message.answer(
                "⚠️ <b>Rasm yaratish hozircha faol emas</b> (rasm API limiti tugagan yoki ulanmagan).\n"
                "To'lov balansingizga qaytarildi ✅"
            )
            return
        except ai.AIError as exc:
            await db.refund_ai(user["id"], method, amount)
            log.warning("Chat rasm xatosi: %s", exc)
            await message.answer("⚠️ Rasm yaratishda xatolik yuz berdi. To'lov qaytarildi.")
            return

    try:
        await message.bot.send_chat_action(message.chat.id, ChatAction.TYPING)
        history = await db.ai_history(user["id"], 10)
        answer = await ai.ask_ai(history, text, user.get("first_name") or "")
    except ai.AIError:
        await db.refund_ai(user["id"], method, amount)
        await message.answer("⚠️ AI xizmatida xatolik yuz berdi. To'lov qaytarildi. Qayta urinib ko'ring.")
        return

    await db.log_ai(user["id"], "user", text, 0)
    await db.log_ai(user["id"], "assistant", answer, amount)

    updated = await db.get_user(user["tg_id"]) or user
    await message.answer(
        ai_html(answer) + ai_footer(updated, method, amount),
        reply_markup=None,
    )

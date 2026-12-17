"""Telegram bot va Dispatcher sozlamalari (polling va webhook uchun umumiy)."""
from __future__ import annotations

from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.types import BotCommand, MenuButtonWebApp, Update, WebAppInfo

from . import config
from .bot import router
from .subscription import SubscriptionMiddleware

BOT_COMMANDS = [
    BotCommand(command="start", description="Bosh menyu"),
    BotCommand(command="ai", description="AI chat haqida"),
    BotCommand(command="balans", description="Balansim"),
    BotCommand(command="tarif", description="Tariflar"),
    BotCommand(command="orders", description="Buyurtmalarim"),
    BotCommand(command="help", description="Yordam"),
    BotCommand(command="id", description="Telegram ID"),
]

dp = Dispatcher()
dp.include_router(router)

_sub_mw = SubscriptionMiddleware()
dp.message.outer_middleware(_sub_mw)
dp.callback_query.outer_middleware(_sub_mw)


def create_bot() -> Bot:
    return Bot(
        token=config.BOT_TOKEN,
        default=DefaultBotProperties(parse_mode=ParseMode.HTML),
    )


async def configure_bot_ui(
    bot: Bot,
    base_url: str = "",
    *,
    set_webhook: bool = False,
    webhook_secret: str = "",
) -> str | None:
    """Bot buyruqlari, menyu tugmasi va ixtiyoriy ravishda webhook ni sozlaydi."""
    await bot.set_my_commands(BOT_COMMANDS)

    clean_url = (base_url or config.WEBAPP_URL).strip().rstrip("/")
    if clean_url.startswith("https://"):
        await bot.set_chat_menu_button(
            menu_button=MenuButtonWebApp(
                text="Ilova",
                web_app=WebAppInfo(url=clean_url),
            )
        )

    if set_webhook:
        if not clean_url.startswith("https://"):
            raise ValueError("Webhook uchun HTTPS manzil kerak")
        webhook_url = f"{clean_url}/api/telegram/webhook"
        await bot.set_webhook(
            url=webhook_url,
            secret_token=webhook_secret or None,
            allowed_updates=dp.resolve_used_update_types(),
            drop_pending_updates=False,
        )
        return webhook_url
    return None


async def process_webhook_update(payload: dict) -> None:
    """Telegram webhook orqali kelgan bitta yangilanishni qayta ishlaydi."""
    update = Update.model_validate(payload)
    bot = create_bot()
    try:
        await dp.feed_update(bot, update)
    finally:
        await bot.session.close()

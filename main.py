"""KanalAI — bot + WebApp ni bitta jarayonda ishga tushirish.

Ishga tushirish:
    python main.py
"""
from __future__ import annotations

import asyncio
import contextlib
import logging
import sys

import uvicorn
from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.types import BotCommand, MenuButtonWebApp, WebAppInfo

from app import config, db
from app.api import app
from app.bot import router

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)-7s | %(name)s | %(message)s",
)
log = logging.getLogger("kanalai")


async def _watch_webapp_url(bot: Bot) -> None:
    """Tunnel manzili `.env` da o'zgarsa, WEBAPP_URL va bot menyusini yangilaydi."""
    while True:
        await asyncio.sleep(3)
        try:
            if not config.reload_webapp_url():
                continue
            log.info("WebApp URL yangilandi: %s", config.WEBAPP_URL)
            await bot.set_chat_menu_button(
                menu_button=MenuButtonWebApp(
                    text="Ilova",
                    web_app=WebAppInfo(url=config.WEBAPP_URL),
                )
            )
            log.info("Bot menyusidagi 'Ilova' tugmasi yangilandi.")
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            log.warning("WebApp URL kuzatuvida xatolik: %s", exc)


async def main() -> None:
    if not config.BOT_TOKEN or ":" not in config.BOT_TOKEN:
        log.error("BOT_TOKEN .env faylda ko'rsatilmagan!")
        sys.exit(1)

    await db.init_db()

    bot = Bot(
        token=config.BOT_TOKEN,
        default=DefaultBotProperties(parse_mode=ParseMode.HTML),
    )

    try:
        me = await bot.get_me()
    except Exception as exc:
        log.error("Bot tokenini tekshiring: %s", exc)
        sys.exit(1)

    log.info("Bot: @%s (%s)", me.username, me.id)
    log.info("WebApp: %s", config.WEBAPP_URL or "sozlanmagan (faqat bot menyusi)")
    log.info(
        "AI: %s",
        f"ulangan ({config.AI_MODEL})" if config.AI_API_KEY else "demo-shablon rejimi",
    )
    if not config.ADMIN_IDS:
        log.warning("ADMIN_IDS bo'sh — birinchi /start bosgan foydalanuvchi admin bo'ladi.")

    dp = Dispatcher()
    dp.include_router(router)

    with contextlib.suppress(Exception):
        await bot.set_my_commands([
            BotCommand(command="start", description="Bosh menyu"),
            BotCommand(command="ai", description="AI chat haqida"),
            BotCommand(command="balans", description="Balansim"),
            BotCommand(command="tarif", description="Tariflar"),
            BotCommand(command="orders", description="Buyurtmalarim"),
            BotCommand(command="help", description="Yordam"),
            BotCommand(command="id", description="Telegram ID"),
        ])

    if config.WEBAPP_URL.startswith("https://"):
        with contextlib.suppress(Exception):
            await bot.set_chat_menu_button(
                menu_button=MenuButtonWebApp(
                    text="Ilova",
                    web_app=WebAppInfo(url=config.WEBAPP_URL),
                )
            )

    server = uvicorn.Server(
        uvicorn.Config(
            app,
            host=config.HOST,
            port=config.PORT,
            log_level="info",
            access_log=False,
        )
    )

    poll_task = asyncio.create_task(
        dp.start_polling(
            bot,
            allowed_updates=dp.resolve_used_update_types(),
            handle_signals=False,
        )
    )
    watch_task = asyncio.create_task(_watch_webapp_url(bot))

    log.info("Server: http://%s:%s", config.HOST, config.PORT)
    try:
        await server.serve()
    finally:
        watch_task.cancel()
        poll_task.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await poll_task
        with contextlib.suppress(asyncio.CancelledError):
            await watch_task
        await bot.session.close()
        log.info("To'xtatildi.")


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except (KeyboardInterrupt, SystemExit):
        pass

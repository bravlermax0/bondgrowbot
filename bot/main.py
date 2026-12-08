import asyncio
import logging
import sys

from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.types import BotCommand

from .config import settings
from .db import init_db
from .handlers import BanMiddleware, router

logger = logging.getLogger("bondglow")


def setup_logging() -> None:
    logging.basicConfig(
        level=getattr(logging, settings.log_level.upper(), logging.INFO),
        format="%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
        stream=sys.stdout,
    )
    logging.getLogger("aiogram.event").setLevel(logging.WARNING)


def setup_error_handlers(dp: Dispatcher) -> None:
    @dp.error()
    async def on_error(event):
        logger.exception(
            "Необработанная ошибка при обработке апдейта: %s", event.exception
        )
        return True


async def main() -> None:
    setup_logging()
    logger.info("Запуск BondGlow бота...")

    await init_db()
    logger.info("База данных готова: %s", settings.database_url.split("@")[-1])

    bot = Bot(
        token=settings.bot_token,
        default=DefaultBotProperties(parse_mode=ParseMode.HTML),
    )
    dp = Dispatcher(storage=MemoryStorage())
    dp.include_router(router)

    ban_middleware = BanMiddleware()
    dp.message.middleware(ban_middleware)
    dp.callback_query.middleware(ban_middleware)

    setup_error_handlers(dp)

    await bot.set_my_commands(
        [
            BotCommand(command="start", description="Главное меню / Main menu"),
            BotCommand(command="exit", description="Выйти из чата / Leave chat"),
        ]
    )

    await bot.delete_webhook(drop_pending_updates=True)
    logger.info("Бот запущен (long polling). Для остановки нажмите Ctrl+C")

    try:
        await dp.start_polling(bot)
    finally:
        await bot.session.close()
        logger.info("Бот остановлен")


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except (KeyboardInterrupt, SystemExit):
        pass

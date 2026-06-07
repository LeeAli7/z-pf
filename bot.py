import asyncio
import logging

from aiogram import Bot, Dispatcher
from aiogram.fsm.storage.memory import MemoryStorage

from config import BOT_TOKEN, get_encryption_key, ensure_workspaces_dir
from database.engine import init_db
from middlewares.db import DbSessionMiddleware
from handlers.common import router as common_router
from handlers.providers import router as providers_router
from handlers.vibe import router as vibe_router
from handlers.multimodal import router as multimodal_router
from handlers.chat import router as chat_router
from handlers.group_chat import router as group_chat_router
from webapp_integration import setup_webapp
from services.crypto import init_crypto

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger(__name__)


async def main():
    ensure_workspaces_dir()
    init_crypto(get_encryption_key())

    from services.vibe import cleanup_orphans
    cleanup_orphans()

    await init_db()
    logger.info("База данных инициализирована")

    bot = Bot(token=BOT_TOKEN)
    bot_info = await bot.get_me()
    logger.info("Bot username: @%s", bot_info.username)

    dp = Dispatcher(storage=MemoryStorage())
    dp.workflow_data["bot_username"] = f"@{bot_info.username}"

    dp.message.middleware(DbSessionMiddleware())
    dp.callback_query.middleware(DbSessionMiddleware())

    dp.include_router(common_router)
    dp.include_router(providers_router)
    dp.include_router(vibe_router)
    dp.include_router(multimodal_router)
    dp.include_router(chat_router)
    dp.include_router(group_chat_router)

    setup_webapp(dp)

    logger.info("Запуск бота...")

    try:
        await dp.start_polling(bot, allowed_updates=["message", "callback_query"])
    finally:
        logger.info("Бот остановлен")


if __name__ == "__main__":
    asyncio.run(main())

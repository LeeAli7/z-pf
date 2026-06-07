import os
from aiogram import Router
from aiogram.filters import Command
from aiogram.types import WebAppInfo, InlineKeyboardMarkup, InlineKeyboardButton, Message

WEBAPP_URL = os.getenv("WEBAPP_URL", "https://your-mini-app.vercel.app")

router = Router()


@router.message(Command("app"))
async def cmd_app(message: Message):
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(
            text="🚀 Открыть Mini App",
            web_app=WebAppInfo(url=WEBAPP_URL),
        )],
    ])
    await message.answer("Нажмите для открытия Mini App:", reply_markup=keyboard)


def setup_webapp(dp):
    dp.include_router(router)
    import logging
    logger = logging.getLogger(__name__)
    logger.info("WebApp integration connected (url=%s)", WEBAPP_URL)

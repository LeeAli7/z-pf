import sys, os, asyncio, logging

os.chdir(r"C:\z-isxod")
sys.path.insert(0, r"C:\z-isxod")
sys.stdout.reconfigure(line_buffering=True)
sys.stderr.reconfigure(line_buffering=True)

logging.basicConfig(level=logging.DEBUG, stream=sys.stdout,
                    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s")

async def test():
    from config import BOT_TOKEN
    print(f"Token: {BOT_TOKEN[:10]}...")
    
    from aiogram import Bot
    bot = Bot(token=BOT_TOKEN)
    
    print("Calling get_me...")
    me = await bot.get_me()
    print(f"Bot username: @{me.username}")
    
    print("SUCCESS - bot can connect to Telegram")
    
    from aiogram import Dispatcher
    from aiogram.fsm.storage.memory import MemoryStorage
    dp = Dispatcher(storage=MemoryStorage())
    
    @dp.message()
    async def echo(msg):
        await msg.answer(f"You said: {msg.text}")
    
    print("Starting polling...")
    await dp.start_polling(bot, allowed_updates=["message"])

try:
    asyncio.run(test())
except Exception as e:
    import traceback
    traceback.print_exc()

import asyncio
import threading
import os
import telegram_bot
import discord_bot
import twitch_bot  # твой twitch бот
from dotenv import load_dotenv
from utils import setup_logger  # импорт твоего логгера

load_dotenv()

DISCORD_TOKEN = os.getenv("DISCORD_TOKEN")

logger = setup_logger("MainApp")

async def run_discord():
    logger.info("[DISCORD] Запуск Discord бота...")
    await discord_bot.bot.start(DISCORD_TOKEN)

def run_discord_thread():
    # Новый event loop в отдельном потоке
    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)
    loop.run_until_complete(run_discord())

def run_twitch():
    logger.info("[TWITCH] Запуск Twitch IRC бота...")
    bot = twitch_bot.TwitchBot()
    bot.start()  # blocking call, запуск в отдельном потоке

def main():
    logger.info("Старт основного приложения...")

    # Запускаем Discord в отдельном потоке с отдельным event loop
    discord_thread = threading.Thread(target=run_discord_thread, daemon=True)
    discord_thread.start()
    logger.info("[MAIN] Discord бот запущен в отдельном потоке")

    # Запускаем Twitch бота в отдельном потоке
    twitch_thread = threading.Thread(target=run_twitch, daemon=True)
    twitch_thread.start()
    logger.info("[MAIN] Twitch бот запущен в отдельном потоке")

    # Telegram запускаем в основном потоке (требуется)
    logger.info("[TELEGRAM] Запуск Telegram бота в основном потоке")
    app_telegram = telegram_bot.create_bot()
    app_telegram.run_polling()

if __name__ == "__main__":
    main()

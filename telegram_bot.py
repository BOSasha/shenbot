import os
import asyncio
import aiohttp
import urllib.parse
import random
from datetime import datetime
from telegram import Update, Bot
from telegram.constants import ParseMode
from telegram.ext import Application, CommandHandler, ContextTypes
from apscheduler.schedulers.asyncio import AsyncIOScheduler
from dotenv import load_dotenv
from utils import setup_logger

logger = setup_logger("TelegramBot")

load_dotenv()
# --- Настройки ---
TWITCH_CLIENT_ID = os.getenv("TWITCH_CLIENT_ID")
TWITCH_CLIENT_SECRET = os.getenv("TWITCH_CLIENT_SECRET")
TWITCH_CHANNEL = "shenfrush"

BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN")
CHAT_ID = -1002371542183
MESSAGE_THREAD_ID = 3

CHECK_INTERVAL_SECONDS = 30  # добавил для планировщика

# --- Глобальные переменные ---
twitch_access_token = None
is_streaming = False
last_message_id = None

last_title = None
last_game_name = None
last_viewer_count = None


# --- Twitch token получение ---
async def get_twitch_token():
    global twitch_access_token
    logger.info("Получение Twitch токена...")
    url = "https://id.twitch.tv/oauth2/token"
    params = {
        "client_id": TWITCH_CLIENT_ID,
        "client_secret": TWITCH_CLIENT_SECRET,
        "grant_type": "client_credentials"
    }
    async with aiohttp.ClientSession() as session:
        async with session.post(url, params=params) as resp:
            data = await resp.json()
            twitch_access_token = data.get("access_token")
            logger.info("Twitch токен получен.")


# --- Проверка статуса стрима и отправка уведомления ---
async def check_stream_status(bot: Bot, force_notify_if_off=False):
    global is_streaming, twitch_access_token, last_message_id
    global last_title, last_game_name, last_viewer_count

    logger.info("Проверка статуса стрима...")

    if not twitch_access_token:
        await get_twitch_token()

    url = f"https://api.twitch.tv/helix/streams?user_login={TWITCH_CHANNEL}"
    headers = {
        'Client-ID': TWITCH_CLIENT_ID,
        'Authorization': f'Bearer {twitch_access_token}'
    }

    try:
        async with aiohttp.ClientSession() as session:
            async with session.get(url, headers=headers) as response:
                data = await response.json()

                if 'data' in data and data['data']:
                    stream_info = data['data'][0]
                    viewer_count = stream_info.get('viewer_count', 0)
                    title = stream_info.get('title', 'Без названия')
                    game_name = "Не указана"

                    game_id = stream_info.get("game_id")
                    if game_id:
                        async with session.get(
                            f"https://api.twitch.tv/helix/games?id={game_id}", headers=headers
                        ) as game_resp:
                            game_data = await game_resp.json()
                            if game_data.get("data"):
                                game_name = game_data["data"][0]["name"]

                    stream_url = f"https://www.twitch.tv/{TWITCH_CHANNEL}"
                    text = (
                        "🎮 <b>Стрим начался!</b>\n\n"
                        f"👾 <b>Игра:</b> {game_name}\n"
                        f"👥 <b>Зрителей:</b> {viewer_count}\n"
                        f"📄 <b>Название:</b> {title}\n\n"
                        f"💥 <a href='{stream_url}'>Перейти на стрим</a>"
                    )

                    if not is_streaming:
                        is_streaming = True
                        sent = await bot.send_message(
                            chat_id=CHAT_ID,
                            text=text,
                            parse_mode=ParseMode.HTML,
                            disable_web_page_preview=False,
                            message_thread_id=MESSAGE_THREAD_ID
                        )
                        last_message_id = sent.message_id
                        last_title = title
                        last_game_name = game_name
                        last_viewer_count = viewer_count
                        logger.info(f"Стрим начался: {title} — {game_name}, зрителей: {viewer_count}")
                    else:
                        if title != last_title or game_name != last_game_name or viewer_count != last_viewer_count:
                            if last_message_id:
                                await bot.edit_message_text(
                                    chat_id=CHAT_ID,
                                    message_id=last_message_id,
                                    text=text,
                                    parse_mode=ParseMode.HTML,
                                    disable_web_page_preview=False
                                )
                            last_title = title
                            last_game_name = game_name
                            last_viewer_count = viewer_count
                            logger.info(f"Обновление стрима: {title} — {game_name}, зрителей: {viewer_count}")
                else:
                    if is_streaming:
                        is_streaming = False
                        if last_message_id:
                            await bot.edit_message_text(
                                chat_id=CHAT_ID,
                                message_id=last_message_id,
                                text="❌ Стрим завершён.",
                                parse_mode=ParseMode.HTML
                            )
                        last_message_id = None
                        last_title = None
                        last_game_name = None
                        last_viewer_count = None
                        logger.info("Стрим завершён.")
                    if force_notify_if_off:
                        await bot.send_message(
                            chat_id=CHAT_ID,
                            text="❌ Стрим сейчас не идёт.",
                            message_thread_id=MESSAGE_THREAD_ID
                        )
                        logger.info("Стрим не идёт, отправлено уведомление.")
    except Exception as e:
        logger.exception(f"Ошибка при проверке стрима: {e}")


# --- Команды ---
async def debug_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    logger.info(f"/debug от {user.id} ({user.first_name})")
    chat = update.effective_chat
    await update.message.reply_text(
        f"✅ Debug info:\n"
        f"User: {user.id} ({user.first_name})\n"
        f"Chat: {chat.id} ({chat.title if chat.title else chat.type})"
    )


async def help_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    logger.info(f"/help от {user.id} ({user.first_name})")
    commands = [
        "/stat <ник> - Статистика игрока DDNet",
        "/map <ник> - Узнать, на какой карте сейчас игрок DDNet",
        "/choose вариант1 вариант2 ... - Выбрать случайный вариант",
        "/roll - Кинуть кубик (1-100)",
        "/coin - Орёл или решка",
        "/8ball - Магический шар"
    ]
    help_text = "📜 <b>Доступные команды:</b>\n" + "\n".join(commands)
    await update.message.reply_text(help_text, parse_mode=ParseMode.HTML)


async def choose_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    logger.info(f"/choose от {user.id} ({user.first_name}) с args: {context.args}")
    if len(context.args) < 2:
        await update.message.reply_text("❌ Использование: /choose вариант1 вариант2 ...")
        return
    choice = random.choice(context.args)
    await update.message.reply_text(f"Я выбираю: <b>{choice}</b>", parse_mode=ParseMode.HTML)


async def roll_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    logger.info(f"/roll от {user.id} ({user.first_name})")
    number = random.randint(1, 100)
    await update.message.reply_text(f"🎲 Выпало число: <b>{number}</b>", parse_mode=ParseMode.HTML)


async def coin_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    logger.info(f"/coin от {user.id} ({user.first_name})")
    side = random.choice(["Орёл", "Решка"])
    await update.message.reply_text(f"🪙 Выпало: <b>{side}</b>", parse_mode=ParseMode.HTML)


async def ball8_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    logger.info(f"/8ball от {user.id} ({user.first_name})")
    answers = [
        "Да", "Нет", "Возможно", "Спроси позже", "Определённо", "Не сегодня",
        "Сомневаюсь", "Скоро узнаешь", "Определенно да", "Определенно нет"
    ]
    answer = random.choice(answers)
    await update.message.reply_text(f"🎱 {answer}")


async def map_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    logger.info(f"/map от {user.id} ({user.first_name}) с args: {context.args}")
    nickname = context.args[0] if context.args else "ShenFRusH"
    try:
        async with aiohttp.ClientSession() as session:
            async with session.get('https://master1.ddnet.tw/ddnet/15/servers.json', timeout=5) as resp:
                servers_data = await resp.json()

            player_info = None
            for server in servers_data.get('servers', []):
                clients = server.get('info', {}).get('clients', [])
                for client in clients:
                    if client.get('name') == nickname:
                        player_info = {
                            'serverName': server.get('info', {}).get('name'),
                            'mapName': server.get('info', {}).get('map', {}).get('name'),
                            'ip': server.get('addresses', [None])[0],
                            'gameType': server.get('info', {}).get('game_type')
                        }
                        break
                if player_info:
                    break

            if not player_info:
                await update.message.reply_text(f"Игрок {nickname} не найден на серверах.")
                return

            map_url = f"https://ddnet.org/maps/?json={player_info['mapName']}"
            async with session.get(map_url, timeout=5) as map_resp:
                map_data = await map_resp.json()

            ip_clean = player_info['ip'].replace("tw-0.6+udp://", "") if player_info['ip'] else "—"
            stars = '★' * map_data.get('difficulty', 0)

            msg = (
                f"Карта: {map_data.get('name', '—')}.\n"
                f"Поинты: {map_data.get('points', '—')}.\n"
                f"Тип: {map_data.get('type', '—')}.\n"
                f"Сложность: {stars}.\n"
                f"IP: {ip_clean}.\n"
                f"Сервер: {player_info['serverName']}"
            )

            await update.message.reply_text(msg)

    except Exception as e:
        logger.exception(f"Ошибка в /map: {e}")
        await update.message.reply_text(f"Ошибка при получении информации: {e}")


FLAGS = {
    "RUS": "🇷🇺",
    "GER": "🇩🇪",
    "POL": "🇵🇱",
    "USA": "🇺🇸",
    "KOR": "🇰🇷",
    "BRA": "🇧🇷",
    "CHN": "🇨🇳",
    "JPN": "🇯🇵",
    "FRA": "🇫🇷",
    "ESP": "🇪🇸",
    "UKR": "🇺🇦",
    "CAN": "🇨🇦",
    "ITA": "🇮🇹",
    "GBR": "🇬🇧",
}


async def stat_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    logger.info(f"/stat от {user.id} ({user.first_name}) с args: {context.args}")
    if not context.args:
        await update.message.reply_text("❌ Укажи имя игрока: /stat <имя>")
        return

    player_name = " ".join(context.args).strip()
    player_name_encoded = urllib.parse.quote(player_name)
    url = f"https://ddnet.org/players/?json2={player_name_encoded}"
    headers = {
        'User-Agent': 'Mozilla/5.0',
        'Referer': 'https://ddnet.org/players/',
        'Accept': 'application/json',
    }

    try:
        async with aiohttp.ClientSession() as session:
            async with session.get(url, headers=headers) as resp:
                if resp.status != 200:
                    await update.message.reply_text(
                        f"❌ Нет данных для <b>{player_name}</b>.",
                        parse_mode=ParseMode.HTML
                    )
                    return

                data = await resp.json(content_type=None)
                if not data:
                    await update.message.reply_text(
                        f"❌ Нет данных для <b>{player_name}</b>.",
                        parse_mode=ParseMode.HTML
                    )
                    return

                favorite_partners = data.get('favorite_partners', [])
                teammate_text = "Любимый тиммейт: "
                if favorite_partners:
                    teammate = favorite_partners[0].get('name', '—')
                    teammate_country = favorite_partners[0].get('country', '')
                    flag = FLAGS.get(teammate_country.upper(), "")
                    teammate_text += f"{flag} <b>{teammate}</b>"
                else:
                    teammate_text += "—"

                best_map = data.get('best_map', {})
                best_map_name = best_map.get('map', {}).get('name', '—')
                best_map_points = best_map.get('points', 0)

                best_ddnet = data.get('best_ddnet', {})
                best_ddnet_map = best_ddnet.get('map', {}).get('name', '—')
                best_ddnet_points = best_ddnet.get('points', 0)

                map_best_points = data.get('map_best_points', 0)
                team_best_points = data.get('team_best_points', 0)

                medals = data.get('medals', {})
                medals_text = (
                    f"🥇 {medals.get('gold', 0)} | "
                    f"🥈 {medals.get('silver', 0)} | "
                    f"🥉 {medals.get('bronze', 0)}"
                )

                kd = data.get('kd', 0)
                stars = data.get('stars', 0)
                place = data.get('place', '—')
                place_ladder = data.get('place_ladder', '—')

                country_code = data.get('country', '').upper()
                country_flag = FLAGS.get(country_code, "")

                text = (
                    f"{country_flag} <b>{player_name}</b>\n"
                    f"⭐ Звёзды: {stars} | 🥇 Место: {place}\n"
                    f"💥 KD: {kd}\n"
                    f"🎯 Лучший карта: {best_map_name} ({best_map_points} поинтов)\n"
                    f"🎮 Лучший DDNet: {best_ddnet_map} ({best_ddnet_points} поинтов)\n"
                    f"{teammate_text}\n"
                    f"🏆 Медали: {medals_text}\n"
                    f"🥇 Карта: {map_best_points} | Команда: {team_best_points}"
                )

                await update.message.reply_text(text, parse_mode=ParseMode.HTML)

    except Exception as e:
        logger.exception(f"Ошибка в /stat: {e}")
        await update.message.reply_text(f"Ошибка при получении данных: {e}")


# --- Основная функция запуска бота ---
async def main():
    logger.info("Запуск Telegram-бота...")
    application = Application.builder().token(BOT_TOKEN).build()

    application.add_handler(CommandHandler("debug", debug_command))
    application.add_handler(CommandHandler("help", help_command))
    application.add_handler(CommandHandler("choose", choose_command))
    application.add_handler(CommandHandler("roll", roll_command))
    application.add_handler(CommandHandler("coin", coin_command))
    application.add_handler(CommandHandler("8ball", ball8_command))
    application.add_handler(CommandHandler("map", map_command))
    application.add_handler(CommandHandler("stat", stat_command))

    bot = application.bot

    scheduler = AsyncIOScheduler()
    scheduler.add_job(check_stream_status, "interval", seconds=CHECK_INTERVAL_SECONDS, args=[bot])
    scheduler.start()

    await application.run_polling()


if __name__ == "__main__":
    asyncio.run(main())

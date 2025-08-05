import irc.bot
import irc.connection
import requests
import ssl
from utils import setup_logger  # импорт твоей функции логгера

NICKNAME = "botfrush"
CHANNEL = "#shenfrush"
TOKEN = "oauth:kr3dj6lhcol3sjzrpny87jp4hnpr4b"

logger = setup_logger("TwitchBot")

def ssl_wrap_socket(sock, server_hostname=None):
    context = ssl.create_default_context()
    return context.wrap_socket(sock, server_hostname=server_hostname)

def load_banned_words(filepath="banwords.txt"):
    try:
        with open(filepath, "r", encoding="utf-8") as f:
            banned = [line.strip().lower() for line in f if line.strip()]
            logger.info(f"Загружено {len(banned)} запрещённых слов.")
            return banned
    except Exception as e:
        logger.error(f"Не удалось загрузить banwords.txt: {e}")
        return []

class TwitchBot(irc.bot.SingleServerIRCBot):
    def __init__(self):
        server = 'irc.chat.twitch.tv'
        port = 6697
        factory = irc.connection.Factory(wrapper=lambda sock: ssl_wrap_socket(sock, server_hostname=server))
        super().__init__([(server, port, TOKEN)], NICKNAME, NICKNAME, connect_factory=factory)
        self.connection.add_global_handler("USERNOTICE", self.on_usernotice)
        self.banned_words = load_banned_words()

    def ban_user(self, connection, username, reason="Запрещённые слова"):
        logger.info(f"Баним пользователя {username} за: {reason}")
        connection.privmsg(CHANNEL, f"/ban {username} {reason}")

    def on_welcome(self, connection, event):
        logger.info(f"Подключился к {CHANNEL}")
        connection.cap('REQ', ':twitch.tv/tags')
        connection.cap('REQ', ':twitch.tv/commands')
        connection.cap('REQ', ':twitch.tv/membership')
        connection.join(CHANNEL)

    def on_pubmsg(self, connection, event):
        user = event.source.nick
        message = event.arguments[0].strip()
        logger.info(f"Сообщение от {user}: {message}")

        tags = event.tags if isinstance(event.tags, dict) else {}
        user_type = tags.get('user-type', '')
        badges_raw = tags.get('badges', '')
        badge_dict = dict(badge.split('/') for badge in badges_raw.split(',') if '/' in badge)

        is_mod = user_type == 'mod' or 'moderator' in badge_dict
        is_broadcaster = 'broadcaster' in badge_dict

        if not is_mod and not is_broadcaster:
            for word in self.banned_words:
                if word in message.lower():
                    self.ban_user(connection, user, reason="Запрещённые слова в чате")
                    return

        parts = message.split()
        if not parts:
            return

        cmd = parts[0].lower()

        if cmd in ("!links", "!ссылки"):
            logger.info(f"Отправка соцсетей по команде {cmd}")
            connection.privmsg(CHANNEL,
                "🌐 Наши соцсети: Discord: https://discord.gg/z8uNTmdN5P | Youtube: https://www.youtube.com/@ShenFRusH | Telegram: https://t.me/+9QoN3eqJrbRhNjM6 ♥"
            )

        elif cmd == "!reloadbanwords" and is_broadcaster:
            logger.info("Обновление списка запрещённых слов по команде !reloadbanwords")
            self.banned_words = load_banned_words()
            connection.privmsg(CHANNEL, "🔁 Список banwords обновлён.")

        elif cmd == "!птс":
            player = parts[1] if len(parts) > 1 else "ShenFRusH"
            try:
                logger.info(f"Запрос статистики !птс для игрока {player}")
                url = f"https://ddstats.tw/player/json?player={player}"
                resp = requests.get(url, timeout=5)
                resp.raise_for_status()
                data = resp.json()

                profile = data.get("profile", {})
                general = data.get("general_activity", {})
                name = profile.get("name", player)
                points = profile.get("points", 0)
                total_seconds = general.get("total_seconds_played", 0)
                hours = round(total_seconds / 3600, 1)

                connection.privmsg(CHANNEL, f"{name}: {points} птс, {hours} часов")
            except Exception as e:
                logger.error(f"Ошибка при выполнении !птс: {e}")
                connection.privmsg(CHANNEL, f"{user}: Ошибка при получении данных")

        elif cmd == "!мап":
            nickname = parts[1] if len(parts) > 1 else "ShenFRusH"
            try:
                logger.info(f"Запрос карты !мап для игрока {nickname}")
                servers_resp = requests.get('https://master1.ddnet.tw/ddnet/15/servers.json', timeout=5)
                servers_resp.raise_for_status()
                servers_data = servers_resp.json()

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
                    logger.info(f"Игрок {nickname} не найден на серверах")
                    connection.privmsg(CHANNEL, f"{user}: Игрок {nickname} не найден на серверах.")
                    return

                map_url = f"https://ddnet.org/maps/?json={player_info['mapName']}"
                map_resp = requests.get(map_url, timeout=5)
                map_resp.raise_for_status()
                map_data = map_resp.json()

                ip_clean = player_info['ip'].replace("tw-0.6+udp://", "") if player_info['ip'] else "—"
                stars = '★' * map_data.get('difficulty', 0)
                msg = (f"Карта: {map_data.get('name', '—')}. Поинты: {map_data.get('points', '—')}. "
                       f"Тип: {map_data.get('type', '—')}. Сложность: {stars}. IP: {ip_clean}. "
                       f"Сервер: {player_info['serverName']}")

                connection.privmsg(CHANNEL, msg)

            except Exception as e:
                logger.error(f"Ошибка при выполнении !мап: {e}")
                connection.privmsg(CHANNEL, f"{user}: Ошибка при получении данных")

    def on_usernotice(self, connection, event):
        tags = event.tags
        msg_id = tags.get('msg-id')
        user = tags.get('display-name', 'Кто-то')

        if msg_id == 'raid':
            raider = tags.get('msg-param-displayName', user)
            viewers = tags.get('msg-param-viewerCount', 'много')
            msg = (
                f"🎉 Спасибо за рейд, {raider} и добро пожаловать {viewers} зрителям! "
                "Подписывайтесь на Discord, Youtube и Telegram — все ссылки по команде !links / !ссылки ♥ Всех обнял!"
            )
            logger.info(f"Рейд от {raider} с {viewers} зрителями")
            connection.privmsg(CHANNEL, msg)

        elif msg_id == 'sub':
            msg = f"{user} вступил в элиту сабов! Добро пожаловать и огромное спасибо за сабку! 🙏"
            logger.info(f"Новый саб: {user}")
            connection.privmsg(CHANNEL, msg)

        elif msg_id == 'resub':
            months = tags.get('msg-param-cumulative-months', '?')
            msg = f"{user} уже {months} месяцев с нами! Спасибо за поддержку ❤️"
            logger.info(f"Ресаб {user}: {months} месяцев")
            connection.privmsg(CHANNEL, msg)

        elif msg_id == 'subgift':
            recipient = tags.get('msg-param-recipient-display-name', 'друг')
            gifter = user
            msg = f"{gifter} подарил сабку {recipient}! Спасибо за поддержку ❤️"
            logger.info(f"Саб подарен от {gifter} к {recipient}")
            connection.privmsg(CHANNEL, msg)

if __name__ == "__main__":
    bot = TwitchBot()
    bot.start()
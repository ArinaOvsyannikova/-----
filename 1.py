import os
import json
import asyncio
from datetime import datetime, timedelta
from collections import defaultdict
from dotenv import load_dotenv
from telethon import TelegramClient
from telethon.tl.types import Message
import pytz


# Загружаем настройки из файла .env
load_dotenv()

API_ID = os.getenv("API_ID")
API_HASH = os.getenv("API_HASH")
PHONE = os.getenv("PHONE")

# Проверяем, что все необходимые переменные заданы
if not all([API_ID, API_HASH, PHONE]):
    print("Ошибка: отсутствуют API_ID, API_HASH или PHONE в файле .env")
    print("Создайте файл .env со следующим содержимым:")
    print("API_ID=123456")
    print("API_HASH=ваш_hash_из_my.telegram.org")
    print("PHONE=+998901234567")
    exit(1)

# Устанавливаем часовой пояс
TIMEZONE = os.getenv("TIMEZONE", "Asia/Tashkent")
try:
    tz = pytz.timezone(TIMEZONE)
except pytz.UnknownTimeZoneError:
    print(f"Неизвестный часовой пояс: {TIMEZONE}. Используется UTC.")
    tz = pytz.UTC


async def main():
    # Создаём клиент Telegram
    client = TelegramClient('session_thread_analyzer', int(API_ID), API_HASH)

    print("Авторизация в Telegram...")
    await client.start(phone=PHONE)
    print("Авторизация успешна.")
    # Загружаем список диалогов, чтобы убедиться, что сессия активна
    await client.get_dialogs(limit=1)

    # Запрашиваем у пользователя группу для анализа
    group_input = input("Введите username (например, @mygroup) или ID группы (например, -1001234567890): ").strip()
    if not group_input:
        print("Ошибка: ввод не может быть пустым.")
        return

    # Получаем объект группы
    try:
        group = await client.get_entity(group_input)
    except ValueError as e:
        print(f"Не удалось найти группу: {e}")
        return
    except Exception as e:
        print(f"Ошибка при получении группы: {e}")
        return

    # Определяем период анализа — последние 7 дней
    now = datetime.now(tz)
    seven_days_ago = now - timedelta(days=7)
    print(f"\nАнализ сообщений с {seven_days_ago.strftime('%Y-%m-%d')} по {now.strftime('%Y-%m-%d')} (часовой пояс: {TIMEZONE})...")

    # Словарь для хранения сообщений по датам
    messages_by_day = defaultdict(list)
    message_count = 0

    # Проходим по всем сообщениям в группе, начиная с самых новых
    async for message in client.iter_messages(group, offset_date=now):
        # Пропускаем сообщения без даты
        if not hasattr(message, 'date') or message.date is None:
            continue

        # Преобразуем дату сообщения в нужный часовой пояс
        msg_datetime = message.date.astimezone(tz)
        # Останавливаемся, когда вышли за пределы 7 дней
        if msg_datetime < seven_days_ago:
            break

        # Пропускаем служебные сообщения
        if not isinstance(message, Message) or message.sender_id is None:
            continue

        # Группируем сообщения по дате
        date_key = msg_datetime.strftime('%Y-%m-%d')
        messages_by_day[date_key].append(message)
        message_count += 1

    print(f"Загружено {message_count} сообщений.")

    # Формируем отчёт по дням
    report_days = []

    for date_str in sorted(messages_by_day.keys()):
        day_messages = messages_by_day[date_str]
        thread_dict = {}

        # Группируем сообщения по цепочкам (темам)
        for msg in day_messages:
            # Определяем ID корневого сообщения цепочки
            if msg.reply_to and msg.reply_to.reply_to_msg_id:
                root_id = msg.reply_to.reply_to_msg_id
            else:
                root_id = msg.id

            # Инициализируем запись для новой цепочки
            if root_id not in thread_dict:
                thread_dict[root_id] = {
                    "root_message": msg if msg.id == root_id else None,
                    "messages": [],
                    "user_ids": set()
                }

            # Добавляем сообщение в цепочку
            thread_dict[root_id]["messages"].append(msg)
            thread_dict[root_id]["user_ids"].add(msg.sender_id)

            # Если это корневое сообщение — сохраняем его
            if msg.id == root_id:
                thread_dict[root_id]["root_message"] = msg

        # Формируем список тем для текущего дня
        threads = []
        for root_id, data in thread_dict.items():
            root_msg = data["root_message"]
            if root_msg and root_msg.message and root_msg.message.strip():
                topic_text = root_msg.message.strip()
                if len(topic_text) > 60:
                    topic_text = topic_text[:60].rstrip() + "…"
            else:
                topic_text = f"Thread #{root_id}"

            threads.append({
                "topic": topic_text,
                "messages": len(data["messages"]),
                "users": len(data["user_ids"])
            })

        # Сортируем темы по количеству сообщений (по убыванию)
        threads.sort(key=lambda x: x["messages"], reverse=True)

        report_days.append({
            "date": date_str,
            "threads": threads
        })

    # Сохраняем итоговый отчёт в JSON-файл
    final_report = {
        "timezone": TIMEZONE,
        "days": report_days
    }

    with open("report.json", "w", encoding="utf-8") as f:
        json.dump(final_report, f, ensure_ascii=False, indent=2)

    print("\nАнализ завершён!")
    print("Отчёт сохранён в файл: report.json")
    print("\nПример структуры:")
    report_preview = json.dumps(final_report, ensure_ascii=False, indent=2)
    print(report_preview[:500] + "..." if len(report_preview) > 500 else report_preview)


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print("\nПроцесс прерван пользователем.")
    except Exception as e:
        print(f"\nКритическая ошибка: {e}")
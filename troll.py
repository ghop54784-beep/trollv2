import asyncio
import sys

# Python 3.13+ совместимость
if sys.version_info >= (3, 13):
    try:
        asyncio.get_event_loop()
    except RuntimeError:
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)

# ────────────────────────────────────────────────────────────────
from pyrogram import Client, filters
from pyrogram.errors import FloodWait
from pyrogram.types import Message
import json
import os
from datetime import datetime
from flask import Flask
import threading

# Патч get_peer_type
import pyrogram.utils
def patched_get_peer_type(peer_id: int) -> str:
    if peer_id < 0:
        if peer_id <= -1000000000000:
            return "channel"
        if peer_id <= -1000:
            return "chat"
    return "user" if peer_id > 0 else "unknown"
pyrogram.utils.get_peer_type = patched_get_peer_type

# ────────────────────────────────────────────────────────────────
# Конфиг
# ────────────────────────────────────────────────────────────────
API_ID = 38739967
API_HASH = "6818f9aee35a092c2bc9f89de6d3d0ad"
SESSION_NAME = "troll"
TEMPLATES_FILE = "templates.json"

app = Client(SESSION_NAME, api_id=API_ID, api_hash=API_HASH)
templates: dict[str, str] = {}
current_troll_task: asyncio.Task | None = None
troll_lock = asyncio.Lock()

app_flask = Flask(__name__)

@app_flask.route('/')
def home():
    return "Userbot активен :)"

# ────────────────────────────────────────────────────────────────
# Улучшенный запуск Flask (решает "Port 5000 is in use")
# ────────────────────────────────────────────────────────────────
def run_flask():
    port = 8080
    while port < 8100:
        try:
            print(f"Flask запускается на порту {port}")
            app_flask.run(host='0.0.0.0', port=port, debug=False, use_reloader=False)
            return
        except OSError as e:
            if "address already in use" in str(e).lower() or "port" in str(e).lower():
                print(f"⚠️ Порт {port} занят → пробуем {port + 1}")
                port += 1
            else:
                raise
    print("❌ Не удалось найти свободный порт для Flask")

# ────────────────────────────────────────────────────────────────
# Утилиты
# ────────────────────────────────────────────────────────────────
def load_templates():
    global templates
    if os.path.exists(TEMPLATES_FILE):
        try:
            with open(TEMPLATES_FILE, "r", encoding="utf-8") as f:
                templates = json.load(f)
        except Exception as e:
            print(f"Ошибка загрузки templates.json → {e}")
            templates = {}
    else:
        templates = {}

def save_templates():
    try:
        with open(TEMPLATES_FILE, "w", encoding="utf-8") as f:
            json.dump(templates, f, ensure_ascii=False, indent=2)
    except Exception as e:
        print(f"Не удалось сохранить шаблоны: {e}")

async def silent_delete(msg: Message | None):
    if not msg: return
    try: await msg.delete()
    except: pass

async def silent_send_delete(client: Client, chat_id: int, text: str, sleep: float = 0.12):
    try:
        m = await client.send_message(chat_id, text)
        await asyncio.sleep(sleep)
        await m.delete()
    except: pass

# ────────────────────────────────────────────────────────────────
# Команды (без изменений)
# ────────────────────────────────────────────────────────────────
@app.on_message(filters.command("add", prefixes="."))
async def cmd_add(client: Client, message: Message):
    if len(message.command) < 3:
        await silent_send_delete(client, message.chat.id, "❌ `.add номер текст`")
        await silent_delete(message)
        return
    num = message.command[1]
    text = " ".join(message.command[2:]).strip()
    if not text:
        await silent_send_delete(client, message.chat.id, "❌ Пустой текст")
        await silent_delete(message)
        return
    templates[num] = text
    save_templates()
    await silent_send_delete(client, message.chat.id,
                             f"✅ Шаблон {num} сохранён ({len(text.split())} слов)")
    await silent_delete(message)

@app.on_message(filters.command("troll", prefixes="."))
async def cmd_troll(client: Client, message: Message):
    global current_troll_task
    if len(message.command) < 3:
        await silent_delete(message)
        return
    num = message.command[1]
    try:
        speed = max(0.05, float(message.command[2]))
    except:
        await silent_delete(message)
        return
    if num not in templates:
        await silent_delete(message)
        return
    words = templates[num].split()
    if not words:
        await silent_delete(message)
        return

    async with troll_lock:
        if current_troll_task and not current_troll_task.done():
            await silent_send_delete(client, message.chat.id, "⚠️ Уже запущено")
            await silent_delete(message)
            return
        await silent_delete(message)
        await silent_send_delete(client, message.chat.id, "🚀", 0.08)
        print(f"[TROLL START] chat={message.chat.id} template={num} speed={speed}s")
        current_troll_task = asyncio.create_task(
            troll_worker(client, message.chat.id, words, speed)
        )

async def troll_worker(client: Client, chat_id: int, words: list[str], speed: float):
    global current_troll_task
    try:
        for word in words:
            if current_troll_task.cancelled():
                return
            for attempt in range(3):
                try:
                    await client.send_message(chat_id, word)
                    break
                except FloodWait as e:
                    await asyncio.sleep(e.value + 2)
                except Exception as e:
                    print(f"Ошибка отправки '{word}' (попытка {attempt+1}): {e}")
                    if attempt == 2: raise
                    await asyncio.sleep(1 + attempt)
            await asyncio.sleep(speed + 0.03 + (hash(word) % 80)/1000)
    except asyncio.CancelledError:
        print(f"[TROLL] Отменён в чате {chat_id}")
    except Exception as e:
        print(f"[TROLL CRASH] {e}")
    finally:
        current_troll_task = None
        print(f"[TROLL END] чат {chat_id}")

@app.on_message(filters.command("stop", prefixes="."))
async def cmd_stop(client: Client, message: Message):
    global current_troll_task
    await silent_delete(message)
    async with troll_lock:
        if not current_troll_task or current_troll_task.done():
            return
        current_troll_task.cancel()
        current_troll_task = None
    await silent_send_delete(client, message.chat.id, "🛑", 0.05)
    print(f"[TROLL STOP] чат {message.chat.id}")

@app.on_message(filters.command("templates", prefixes="."))
async def cmd_list(client: Client, message: Message):
    if not templates:
        await silent_send_delete(client, message.chat.id, "📭 Шаблонов нет")
        await silent_delete(message)
        return
    lines = ["📋 Шаблоны:"]
    for k in sorted(templates):
        txt = templates[k]
        preview = txt[:45] + "…" if len(txt) > 45 else txt
        lines.append(f" {k} → {preview} ({len(txt.split())} слов)")
    await silent_send_delete(client, message.chat.id, "\n".join(lines), 0.18)
    await silent_delete(message)

# ────────────────────────────────────────────────────────────────
# Запуск
# ────────────────────────────────────────────────────────────────
async def keep_alive():
    while True:
        print(f"[{datetime.now():%Y-%m-%d %H:%M:%S}] Userbot жив")
        await asyncio.sleep(300)

async def main():
    asyncio.create_task(keep_alive())
    await app.start()
    print("✅ Клиент Pyrogram запущен (idle заменён на Event.wait)")
    await asyncio.Event().wait()   # ← современный способ вместо .idle()

if __name__ == "__main__":
    load_templates()
    print("Userbot запущен (Python 3.14 совместимый режим)")
    print("Команды:")
    print(" .add <номер> <текст> → сохранить шаблон")
    print(" .troll <номер> <скорость> → запустить")
    print(" .stop → остановить")
    print(" .templates → список")

    flask_thread = threading.Thread(target=run_flask, daemon=True)
    flask_thread.start()

    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print("\nОстановка Userbot...")
    except Exception as e:
        print(f"Критическая ошибка: {e}")

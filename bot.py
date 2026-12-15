import asyncio
import json
import os
import time

from telethon import TelegramClient, events

CONFIG_FILE = "config.json"
MIN_GAP = 20  # minimum seconds between two sends (keeps your account safe)


def save_config(cfg):
    with open(CONFIG_FILE, "w", encoding="utf-8") as f:
        json.dump(cfg, f, ensure_ascii=False)


def load_config():
    if os.path.exists(CONFIG_FILE):
        with open(CONFIG_FILE, encoding="utf-8") as f:
            return json.load(f)
    print("First run. Enter your details (asked only once).")
    cfg = {
        "api_id": int(input("api_id: ").strip()),
        "api_hash": input("api_hash: ").strip(),
        "bot_token": input("bot token: ").strip(),
        "my_id": int(input("your numeric id: ").strip()),
        "message": input("message to send: ").strip(),
    }
    save_config(cfg)
    return cfg


async def main():
    cfg = load_config()
    user = TelegramClient("user_session", cfg["api_id"], cfg["api_hash"])
    bot = TelegramClient("bot_session", cfg["api_id"], cfg["api_hash"])
    state = {"last_send": 0.0}

    def is_owner(event):
        return event.sender_id == cfg["my_id"]

    @bot.on(events.NewMessage(pattern=r"^/start"))
    async def start(event):
        if not is_owner(event):
            return
        await event.reply(
            "Send me an @username and I will send your message to them.\n"
            "To change the message: /set your new message\n"
            "To see the current message: /show"
        )

    @bot.on(events.NewMessage(pattern=r"(?s)^/set\s+(.+)"))
    async def set_message(event):
        if not is_owner(event):
            return
        cfg["message"] = event.pattern_match.group(1).strip()
        save_config(cfg)
        await event.reply("Message updated.")

    @bot.on(events.NewMessage(pattern=r"^/show"))
    async def show_message(event):
        if not is_owner(event):
            return
        await event.reply("Current message:\n\n" + cfg["message"])

    @bot.on(events.NewMessage(pattern=r"^@\w{3,}$"))
    async def send_to_target(event):
        if not is_owner(event):
            return
        wait = MIN_GAP - (time.time() - state["last_send"])
        if wait > 0:
            await event.reply(f"Wait {int(wait) + 1} seconds and send again.")
            return
        target = event.raw_text.strip()
        try:
            await user.send_message(target, cfg["message"])
            state["last_send"] = time.time()
            await event.reply("Sent to " + target)
        except Exception as e:
            await event.reply("Failed: " + str(e))

    await user.start()
    await bot.start(bot_token=cfg["bot_token"])
    print("Bot is running. Do not close this window.")
    await bot.run_until_disconnected()


asyncio.run(main())

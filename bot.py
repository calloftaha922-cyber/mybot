import asyncio
import json
import os
import re
import time

from telethon import TelegramClient, events
from telethon.errors import FloodWaitError, PeerFloodError

CONFIG_FILE = "config.json"
MIN_GAP = 1 # seconds between two sends (keeps your account safe)
MAX_BATCH = 100  # max usernames in one list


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
    state = {"last_send": 0.0, "busy": False}

    def is_owner(event):
        return event.sender_id == cfg["my_id"]

    @bot.on(events.NewMessage(pattern=r"^/start"))
    async def start(event):
        if not is_owner(event):
            return
        await event.reply(
            "Send me one or more @usernames (separated by space or new line) "
            "and I will send your message to them one by one.\n"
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

    @bot.on(events.NewMessage(pattern=r"(?s)^\s*@\w{3,}[\s,@\w]*$"))
    async def send_many(event):
        if not is_owner(event):
            return
        if state["busy"]:
            await event.reply("Still sending the previous list. Please wait.")
            return
        targets = list(dict.fromkeys(re.findall(r"@\w{3,}", event.raw_text)))
        if len(targets) > MAX_BATCH:
            await event.reply(f"Too many. Max {MAX_BATCH} usernames at once.")
            return
        state["busy"] = True
        ok, failed = [], []
        try:
            total = len(targets) * MIN_GAP
            await event.reply(
                f"Sending to {len(targets)} user(s), one by one. "
                f"About {total} seconds."
            )
            for t in targets:
                wait = MIN_GAP - (time.time() - state["last_send"])
                if wait > 0:
                    await asyncio.sleep(wait)
                try:
                    await user.send_message(t, cfg["message"])
                    ok.append(t)
                except (FloodWaitError, PeerFloodError):
                    failed.append(f"{t} (Telegram limit, stopped)")
                    await event.reply(
                        "Telegram is limiting your account. Stopped. "
                        "Wait a few hours before sending again."
                    )
                    break
                except Exception as e:
                    failed.append(f"{t} ({e})")
                state["last_send"] = time.time()
        finally:
            state["busy"] = False
        report = f"Done.\nSent: {len(ok)}\nFailed: {len(failed)}"
        if failed:
            report += "\n\n" + "\n".join(failed)
        await event.reply(report)

    await user.start()
    await bot.start(bot_token=cfg["bot_token"])
    print("Bot is running. Do not close this window.")
    await bot.run_until_disconnected()


if __name__ == "__main__":
    asyncio.run(main())

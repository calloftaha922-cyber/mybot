import asyncio
import json
import os
import re
import time

from telethon import TelegramClient, events
from telethon.errors import FloodWaitError, PeerFloodError

CONFIG_FILE = "config.json"
MIN_GAP = 1  # seconds between two sends FROM THE SAME account
MAX_BATCH = 50  # max usernames in one message

LINE_RE = re.compile(r"^\s*(?:([^\s@/]+)\s+)?((?:@\w{3,}[\s,]*)+)$")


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
    accounts = cfg.get("accounts", {"1": "user_session"})
    keys = {k.lower(): k for k in accounts}
    default = next(iter(accounts))
    clients = {
        k: TelegramClient(v, cfg["api_id"], cfg["api_hash"])
        for k, v in accounts.items()
    }
    last_send = {k: 0.0 for k in accounts}
    bot = TelegramClient("bot_session", cfg["api_id"], cfg["api_hash"])
    state = {"busy": False}

    def is_owner(event):
        return event.sender_id == cfg["my_id"]

    def is_allowed(event):
        return is_owner(event) or event.sender_id in cfg.get("allowed_ids", [])

    @bot.on(events.NewMessage(pattern=r"^/start"))
    async def start(event):
        if not is_allowed(event):
            return
        await event.reply(
            "Send: account-name @username @username2 (one account per line).\n"
            "Without an account name, the first account is used.\n"
            "/accounts shows the account names.\n"
            "To change the message: /set your new message\n"
            "To see the current message: /show"
        )

    @bot.on(events.NewMessage(pattern=r"^/accounts"))
    async def show_accounts(event):
        if not is_allowed(event):
            return
        await event.reply("Accounts: " + ", ".join(accounts) + "\nDefault: " + default)

    @bot.on(events.NewMessage(pattern=r"(?s)^/set\s+(.+)"))
    async def set_message(event):
        if not is_owner(event):
            return
        cfg["message"] = event.pattern_match.group(1).strip()
        save_config(cfg)
        await event.reply("Message updated.")

    @bot.on(events.NewMessage(pattern=r"^/show"))
    async def show_message(event):
        if not is_allowed(event):
            return
        await event.reply("Current message:\n\n" + cfg["message"])

    @bot.on(events.NewMessage(pattern=r"(?s)^\s*(?:[^\s@/]+\s+)?@\w{3,}"))
    async def send_many(event):
        if not is_allowed(event):
            return
        if state["busy"]:
            await event.reply("Still sending the previous list. Please wait.")
            return
        jobs = []
        for line in event.raw_text.splitlines():
            if not line.strip():
                continue
            m = LINE_RE.match(line)
            if not m:
                await event.reply("I did not understand this line:\n" + line)
                return
            if m.group(1):
                key = keys.get(m.group(1).lower())
                if key is None:
                    await event.reply(
                        "Unknown account: " + m.group(1)
                        + "\nAvailable: " + ", ".join(accounts)
                    )
                    return
            else:
                key = default
            for t in re.findall(r"@\w{3,}", m.group(2)):
                jobs.append((key, t))
        jobs = list(dict.fromkeys(jobs))
        if len(jobs) > MAX_BATCH:
            await event.reply(f"Too many. Max {MAX_BATCH} usernames at once.")
            return
        state["busy"] = True
        ok, failed = [], []
        blocked = set()
        try:
            await event.reply(f"Sending {len(jobs)} message(s), one by one.")
            for key, t in jobs:
                if key in blocked:
                    failed.append(f"{t} (account {key} is limited)")
                    continue
                wait = MIN_GAP - (time.time() - last_send[key])
                if wait > 0:
                    await asyncio.sleep(wait)
                try:
                    await clients[key].send_message(t, cfg["message"])
                    ok.append(f"{t} ({key})")
                except (FloodWaitError, PeerFloodError):
                    blocked.add(key)
                    failed.append(f"{t} (Telegram limit on account {key})")
                    await event.reply(
                        f"Telegram is limiting account {key}. Skipping it. "
                        "Wait a few hours before using it again."
                    )
                except Exception as e:
                    failed.append(f"{t} ({e})")
                last_send[key] = time.time()
        finally:
            state["busy"] = False
        report = f"Done.\nSent: {len(ok)}\nFailed: {len(failed)}"
        if failed:
            report += "\n\n" + "\n".join(failed)
        await event.reply(report)

    for k, c in clients.items():
        await c.start()
        me = await c.get_me()
        print(f"Account {k}: logged in as {me.first_name}")
    await bot.start(bot_token=cfg["bot_token"])
    print("Bot is running. Do not close this window.")
    await bot.run_until_disconnected()


if __name__ == "__main__":
    asyncio.run(main())

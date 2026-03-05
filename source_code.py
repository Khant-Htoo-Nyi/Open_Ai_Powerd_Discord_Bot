import os
import json
import time
import discord
from discord.ext import commands
from openai import OpenAI
from dotenv import load_dotenv
from pathlib import Path
from collections import defaultdict

# =========================================================
# LOAD ENV
# =========================================================

env_path = Path(__file__).parent / ".env"
load_dotenv(dotenv_path=env_path)

DISCORD_TOKEN = os.getenv("DISCORD_TOKEN")
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY")

client = OpenAI(api_key=OPENAI_API_KEY)

# =========================================================
# PATHS
# =========================================================

BASE_PATH = os.path.dirname(os.path.abspath(__file__))

MEMORY_PATH = os.path.join(BASE_PATH, "memory.json")
HISTORY_PATH = os.path.join(BASE_PATH, "history.json")

# =========================================================
# FILE SETUP
# =========================================================

def ensure_file(path, default):
    if not os.path.exists(path):
        with open(path, "w") as f:
            json.dump(default, f, indent=2)

ensure_file(MEMORY_PATH, {})
ensure_file(HISTORY_PATH, {})

def load_json(path):
    with open(path, "r") as f:
        return json.load(f)

def save_json(path, data):
    with open(path, "w") as f:
        json.dump(data, f, indent=2)

memory = load_json(MEMORY_PATH)
history = load_json(HISTORY_PATH)

# =========================================================
# DISCORD SETUP
# =========================================================

intents = discord.Intents.default()
intents.message_content = True

bot = commands.Bot(
    command_prefix=commands.when_mentioned_or("!"),
    intents=intents
)

# =========================================================
# RATE LIMIT
# =========================================================

cooldowns = defaultdict(float)
COOLDOWN_SECONDS = 4

# =========================================================
# HISTORY LIMIT
# =========================================================

MAX_HISTORY_CHARS = 4000

# =========================================================
# SYSTEM PROMPT
# =========================================================

SYSTEM_PROMPT = """
You are Nova, a helpful Discord AI assistant.

You may store long-term memory about the user if you think it will be useful
in future conversations.

If you decide something should be remembered, append it at the end of your
response using this format:

MEMORY: {"key":"value"}

Only include MEMORY if something should actually be saved.
Do not mention MEMORY to the user.
"""

# =========================================================
# READY
# =========================================================

@bot.event
async def on_ready():
    print(f"[OK] Logged in as {bot.user}")

# =========================================================
# MAIN MESSAGE EVENT
# =========================================================

@bot.event
async def on_message(message):

    if message.author.bot:
        return

    if bot.user in message.mentions:

        user_id = str(message.author.id)

        # cooldown
        if time.time() - cooldowns[user_id] < COOLDOWN_SECONDS:
            await message.channel.send("Slow down 🙂")
            return

        cooldowns[user_id] = time.time()

        question = message.content.replace(f"<@{bot.user.id}>", "").strip()

        if question == "":
            return

        user_history = history.get(user_id, "")

        # summarize history if too large
        if len(user_history) > MAX_HISTORY_CHARS:

            summary = client.chat.completions.create(
                model="gpt-5-mini",
                messages=[
                    {"role": "system", "content": "Summarize this conversation."},
                    {"role": "user", "content": user_history}
                ]
            )

            user_history = summary.choices[0].message.content
            history[user_id] = user_history
            save_json(HISTORY_PATH, history)

        user_memory = memory.get(user_id, {})

        messages = [
            {"role": "system", "content": SYSTEM_PROMPT},
            {
                "role": "system",
                "content": f"Known memory about user: {json.dumps(user_memory)}"
            },
            {
                "role": "user",
                "content": user_history + "\nUser: " + question
            }
        ]

        try:

            async with message.channel.typing():

                response = client.chat.completions.create(
                    model="gpt-5-mini",
                    messages=messages
                )

                answer = response.choices[0].message.content.strip()

        except Exception as e:
            await message.channel.send(f"AI error: {e}")
            return

        # =====================================================
        # MEMORY EXTRACTION
        # =====================================================

        if "MEMORY:" in answer:

            text, mem = answer.split("MEMORY:", 1)
            answer = text.strip()

            try:
                new_memory = json.loads(mem.strip())

                memory.setdefault(user_id, {})
                memory[user_id].update(new_memory)

                save_json(MEMORY_PATH, memory)

                print("Saved memory:", new_memory)

            except:
                pass

        # =====================================================
        # UPDATE HISTORY
        # =====================================================

        history[user_id] = user_history + f"\nUser: {question}\nBot: {answer}"

        save_json(HISTORY_PATH, history)

        await message.channel.send(answer)

    await bot.process_commands(message)

# =========================================================
# RUN BOT
# =========================================================

bot.run(DISCORD_TOKEN)
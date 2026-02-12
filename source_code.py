import os
import json
import discord
from discord.ext import commands
from openai import OpenAI
from dotenv import load_dotenv
from pathlib import Path

# =========================================================
# LOAD .env FILE 
# =========================================================
env_path = Path(__file__).parent / ".env"
load_dotenv(dotenv_path=env_path)

# =========================================================
# PATHS (store memory/history in same folder)
# =========================================================
BASE_PATH = os.path.dirname(os.path.abspath(__file__))
MEMORY_PATH = os.path.join(BASE_PATH, "memory.json")
HISTORY_PATH = os.path.join(BASE_PATH, "history.json")

# =========================================================
# TOKENS
# =========================================================
DISCORD_TOKEN = os.getenv("DISCORD_TOKEN")
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY")

# =========================================================
# OPENAI CLIENT
# =========================================================
client = OpenAI(api_key=OPENAI_API_KEY)

# =========================================================
# FILE INITIALIZATION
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
# DISCORD BOT SETUP
# =========================================================
intents = discord.Intents.default()
intents.message_content = True

bot = commands.Bot(
    command_prefix=commands.when_mentioned_or("!"),
    intents=intents
)

@bot.event
async def on_ready():
    print(f"[OK] Logged in as {bot.user}")

# =========================================================
# AI CHAT COMMAND
# =========================================================
@bot.command()
async def ask(ctx, *, question):
    user_id = str(ctx.author.id)
    user_history = history.get(user_id, "")

    messages = [
        {"role": "system", "content": "You are a helpful Discord assistant."},
        {"role": "user", "content": user_history + "\nUser: " + question}
    ]

    try:
        response = client.chat.completions.create(
            model="gpt-5-mini",
            messages=messages
        )
        answer = response.choices[0].message.content.strip()
    except Exception as e:
        await ctx.send(f"❌ AI error: {e}")
        return

    history[user_id] = user_history + f"\nUser: {question}\nBot: {answer}"
    save_json(HISTORY_PATH, history)

    await ctx.send(answer)

# =========================================================
# MEMORY COMMANDS
# =========================================================
@bot.command()
async def remember(ctx, key, *, value):
    user_id = str(ctx.author.id)
    memory.setdefault(user_id, {})
    memory[user_id][key] = value
    save_json(MEMORY_PATH, memory)
    await ctx.send(f"🧠 Remembered `{key}` = `{value}`")

@bot.command()
async def recall(ctx, key):
    user_id = str(ctx.author.id)
    value = memory.get(user_id, {}).get(key)

    if value is None:
        await ctx.send("❓ I don't remember that.")
    else:
        await ctx.send(f"🧠 `{key}` = `{value}`")

# =========================================================
# RUN BOT
# =========================================================
bot.run(DISCORD_TOKEN)

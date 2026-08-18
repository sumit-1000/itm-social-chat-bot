import os
import asyncio
from collections import deque

from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import (
    Application,
    CommandHandler,
    MessageHandler,
    CallbackQueryHandler,
    ContextTypes,
    filters,
)

TOKEN = os.getenv("BOT_TOKEN")

users = {}
waiting = deque()
blocked = {}
reports = []
pairs = {}


def menu():
    return InlineKeyboardMarkup([
        [InlineKeyboardButton("🔀 Find Random", callback_data="find")],
        [
            InlineKeyboardButton("⏭️ Next", callback_data="next"),
            InlineKeyboardButton("🚪 Leave", callback_data="leave"),
        ],
        [
            InlineKeyboardButton("🚫 Block", callback_data="block"),
            InlineKeyboardButton("⚠️ Report", callback_data="report"),
        ],
    ])


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    uid = update.effective_user.id

    if uid not in users:
        users[uid] = {
            "name": update.effective_user.first_name or "User",
            "age": None,
            "country": None,
        }

    await update.message.reply_text(
        "👋 Welcome to ITM Social Chat!\n\n"
        "This is a random community chat bot.\n"
        "Your Telegram ID/username won't be shown to the matched user.\n\n"
        "Tap Find Random to start.",
        reply_markup=menu(),
    )


def remove_from_queue(uid):
    try:
        while uid in waiting:
            waiting.remove(uid)
    except ValueError:
        pass


def can_match(a, b):
    return b not in blocked.get(a, set()) and a not in blocked.get(b, set())


async def find_match(uid, context):
    if uid in pairs:
        await context.bot.send_message(
            uid,
            "You're already connected. Use ⏭️ Next or 🚪 Leave first.",
            reply_markup=menu(),
        )
        return

    remove_from_queue(uid)

    candidate = None

    for other in list(waiting):
        if other != uid and other not in pairs and can_match(uid, other):
            candidate = other
            break

    if candidate is None:
        waiting.append(uid)
        await context.bot.send_message(
            uid,
            "🔎 Looking for someone...\n\n"
            "You'll be connected automatically when another user is available.",
            reply_markup=menu(),
        )
        return

    remove_from_queue(candidate)

    pairs[uid] = candidate
    pairs[candidate] = uid

    await context.bot.send_message(
        uid,
        "🎉 You are connected!\n\n"
        "Say hi 👋\n"
        "Use ⏭️ Next to find another person.",
        reply_markup=menu(),
    )

    await context.bot.send_message(
        candidate,
        "🎉 You are connected!\n\n"
        "Say hi 👋\n"
        "Use ⏭️ Next to find another person.",
        reply_markup=menu(),
    )


async def find_button(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()

    uid = query.from_user.id
    await find_match(uid, context)


async def leave_chat(uid, context):
    partner = pairs.pop(uid, None)

    if partner is not None:
        pairs.pop(partner, None)

        await context.bot.send_message(
            partner,
            "🚪 The other person left the chat.",
            reply_markup=menu(),
        )

    remove_from_queue(uid)


async def next_button(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()

    uid = query.from_user.id

    await leave_chat(uid, context)

    await context.bot.send_message(
        uid,
        "⏭️ Searching for a new person...",
        reply_markup=menu(),
    )

    await find_match(uid, context)


async def leave_button(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()

    uid = query.from_user.id
    await leave_chat(uid, context)

    await context.bot.send_message(
        uid,
        "🚪 Chat ended.",
        reply_markup=menu(),
    )


async def block_button(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()

    uid = query.from_user.id
    partner = pairs.get(uid)

    if partner is None:
        await query.message.reply_text("You're not currently chatting with anyone.")
        return

    blocked.setdefault(uid, set()).add(partner)

    await leave_chat(uid, context)

    await context.bot.send_message(
        uid,
        "🚫 User blocked. You won't be matched with them again.",
        reply_markup=menu(),
    )


async def report_button(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()

    uid = query.from_user.id
    partner = pairs.get(uid)

    if partner is None:
        await query.message.reply_text("You're not currently chatting with anyone.")
        return

    reports.append({
        "reporter": uid,
        "reported": partner,
    })

    await query.message.reply_text(
        "⚠️ Report submitted. You can leave or find another person.",
        reply_markup=menu(),
    )


async def forward_message(update: Update, context: ContextTypes.DEFAULT_TYPE):
    uid = update.effective_user.id
    partner = pairs.get(uid)

    if partner is None:
        await update.message.reply_text(
            "You're not connected to anyone.\nTap 🔀 Find Random.",
            reply_markup=menu(),
        )
        return

    try:
        await update.message.copy(chat_id=partner)
    except Exception:
        await update.message.reply_text(
            "Couldn't send that message. Try again."
        )


async def main():
    if not TOKEN:
        raise RuntimeError("BOT_TOKEN environment variable is missing.")

    app = Application.builder().token(TOKEN).build()

    app.add_handler(CommandHandler("start", start))

    app.add_handler(
        CallbackQueryHandler(find_button, pattern="^find$")
    )
    app.add_handler(
        CallbackQueryHandler(next_button, pattern="^next$")
    )
    app.add_handler(
        CallbackQueryHandler(leave_button, pattern="^leave$")
    )
    app.add_handler(
        CallbackQueryHandler(block_button, pattern="^block$")
    )
    app.add_handler(
        CallbackQueryHandler(report_button, pattern="^report$")
    )

    app.add_handler(
        MessageHandler(
            filters.ALL & ~filters.COMMAND,
            forward_message,
        )
    )

    print("Bot is running...")
    await app.run_polling()


if __name__ == "__main__":
    asyncio.run(main())

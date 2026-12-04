import os
import json
import logging
from datetime import datetime, timedelta, timezone

from fastapi import FastAPI, Request, HTTPException
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup, LabeledPrice
from telegram.ext import (
    Application, CommandHandler, CallbackQueryHandler,
    PreCheckoutQueryHandler, MessageHandler, ContextTypes, filters
)

logging.basicConfig(level=logging.INFO)

TOKEN = os.environ["BOT_TOKEN"]
ADMIN_ID = int(os.environ["ADMIN_ID"])
GROUP_ID = int(os.environ["PRIVATE_GROUP_ID"])
CHANNEL_ID = int(os.environ["PRIVATE_CHANNEL_ID"])
SECRET = os.environ["WEBHOOK_SECRET"]
WEBHOOK_URL = os.environ["WEBHOOK_URL"].rstrip("/")

PRODUCTS = json.loads(os.getenv("PRODUCTS_JSON", "[]"))

bot = Application.builder().token(TOKEN).build()
app = FastAPI()


def keyboard():
    buttons = []
    for p in PRODUCTS:
        buttons.append([
            InlineKeyboardButton(
                f'💎 {p["title"]} — {p["stars"]} ⭐',
                callback_data=f'buy:{p["id"]}'
            )
        ])
    buttons.append([
        InlineKeyboardButton("👤 My Membership", callback_data="mine")
    ])
    return InlineKeyboardMarkup(buttons)


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "👑 Welcome to Premium Store!\n\n"
        "আপনার পছন্দের সদস্যপদ নির্বাচন করুন:",
        reply_markup=keyboard()
    )


async def buy(update: Update, context: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query
    await q.answer()

    if q.data == "mine":
        await q.message.reply_text(
            "আপনার সদস্যপদের তথ্য জানতে Admin Support-এ যোগাযোগ করুন।"
        )
        return

    product_id = q.data.split(":", 1)[1]
    p = next((x for x in PRODUCTS if x["id"] == product_id), None)

    if not p:
        await q.message.reply_text("প্যাকেজ পাওয়া যাচ্ছে না।")
        return

    await context.bot.send_invoice(
        chat_id=q.from_user.id,
        title=p["title"],
        description=p["description"],
        payload=f'{p["id"]}:{q.from_user.id}',
        provider_token="",
        currency="XTR",
        prices=[LabeledPrice(p["title"], int(p["stars"]))]
    )


async def checkout(update: Update, context: ContextTypes.DEFAULT_TYPE):
    q = update.pre_checkout_query
    try:
        product_id, user_id = q.invoice_payload.split(":")
        valid = int(user_id) == q.from_user.id
        valid = valid and any(p["id"] == product_id for p in PRODUCTS)
    except Exception:
        valid = False

    await q.answer(ok=valid)


async def payment(update: Update, context: ContextTypes.DEFAULT_TYPE):
    pay = update.message.successful_payment
    product_id, user_id = pay.invoice_payload.split(":")
    p = next((x for x in PRODUCTS if x["id"] == product_id), None)

    if not p or int(user_id) != update.effective_user.id:
        await update.message.reply_text("পেমেন্ট যাচাই করতে Admin-এর সাহায্য নিন।")
        return

    expires = datetime.now(timezone.utc) + timedelta(days=int(p["days"]))

    group = await context.bot.create_chat_invite_link(
        GROUP_ID, member_limit=1, expire_date=expires
    )
    channel = await context.bot.create_chat_invite_link(
        CHANNEL_ID, member_limit=1, expire_date=expires
    )

    await update.message.reply_text(
        "✅ পেমেন্ট সফল হয়েছে!\n"
        f"প্যাকেজ: {p['title']}\n"
        f"মেয়াদ শেষ: {expires.date()}\n\n"
        f"👥 গ্রুপ: {group.invite_link}\n"
        f"📢 চ্যানেল: {channel.invite_link}"
    )


async def paysupport(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "পেমেন্ট সহায়তার জন্য Admin-এর সঙ্গে যোগাযোগ করুন।"
    )


async def admin(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.effective_user.id == ADMIN_ID:
        await update.message.reply_text("👑 Premium Store Admin Panel")


bot.add_handler(CommandHandler("start", start))
bot.add_handler(CommandHandler("paysupport", paysupport))
bot.add_handler(CommandHandler("admin", admin))
bot.add_handler(CallbackQueryHandler(buy))
bot.add_handler(PreCheckoutQueryHandler(checkout))
bot.add_handler(MessageHandler(filters.SUCCESSFUL_PAYMENT, payment))


@app.on_event("startup")
async def startup():
    await bot.initialize()
    await bot.start()
    await bot.bot.set_webhook(
        f"{WEBHOOK_URL}/telegram",
        secret_token=SECRET
    )


@app.on_event("shutdown")
async def shutdown():
    await bot.stop()
    await bot.shutdown()


@app.post("/telegram")
async def telegram(request: Request):
    if request.headers.get("X-Telegram-Bot-Api-Secret-Token") != SECRET:
        raise HTTPException(status_code=403)

    data = await request.json()
    await bot.process_update(Update.de_json(data, bot.bot))
    return {"ok": True}


@app.get("/")
async def home():
    return {"status": "Premium Store is running"}

import os
import telebot
from google import genai

BOT_TOKEN = os.environ.get("BOT_TOKEN", "").strip()
GEMINI_API_KEY = os.environ.get("GEMINI_API_KEY", "").strip()

bot = telebot.TeleBot(BOT_TOKEN)
ai_client = genai.Client(api_key=GEMINI_API_KEY)
BOT_USERNAME = bot.get_me().username

@bot.message_handler(func=lambda message: True)
def handle_message(message):
    text = message.text or ""
    if not text:
        return

    is_private = (message.chat.type == 'private')
    is_mentioned = f"@{BOT_USERNAME}" in text
    is_replied = (message.reply_to_message is not None and 
                  message.reply_to_message.from_user.username == BOT_USERNAME)

    if is_private or is_mentioned or is_replied:
        question = text.replace(f"@{BOT_USERNAME}", "").strip()
        if not question:
            bot.reply_to(message, "Gọi gì đấy, hỏi đi!")
            return

        bot.send_chat_action(message.chat.id, 'typing')
        try:
            response = ai_client.models.generate_content(
                model="gemini-3.5-flash-lite",
                contents=question
            )
            bot.reply_to(message, response.text)
        except Exception as e:
            bot.reply_to(message, f"Não đang lag xíu, thử lại sau nha! (Lỗi: {e})")

print(f"Bot @{BOT_USERNAME} đang chạy...")
bot.infinity_polling()

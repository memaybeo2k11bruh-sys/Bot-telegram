bot = telebot.TeleBot(BOT_TOKEN)
bot.remove_webhook() # Thêm dòng này để ngắt sạch kết nối cũ
import os
import json
import telebot
from collections import defaultdict, deque
from google import genai

BOT_TOKEN = os.environ.get("BOT_TOKEN", "").strip()
GEMINI_API_KEY = os.environ.get("GEMINI_API_KEY", "").strip()

bot = telebot.TeleBot(BOT_TOKEN)
ai_client = genai.Client(api_key=GEMINI_API_KEY)
BOT_USERNAME = bot.get_me().username

# Lưu tối đa 40 tin nhắn gần nhất cho mỗi nhóm/người dùng
chat_memory = defaultdict(lambda: deque(maxlen=40))

# Tính năng 1: Nạp lịch sử chat cũ bằng cách gửi file .txt hoặc .json kèm caption /nap
@bot.message_handler(content_types=['document'])
def handle_history_file(message):
    caption = (message.caption or "").strip()
    if not caption.startswith("/nap"):
        return

    file_name = message.document.file_name or ""
    if not (file_name.endswith(".txt") or file_name.endswith(".json")):
        bot.reply_to(message, "Chỉ nhận file .txt hoặc .json xuất từ Telegram thôi nha!")
        return

    try:
        file_info = bot.get_file(message.document.file_id)
        downloaded = bot.download_file(file_info.file_path).decode("utf-8", errors="ignore")
        chat_id = message.chat.id
        count = 0

        if file_name.endswith(".json"):
            data = json.loads(downloaded)
            messages = data.get("messages", [])
            # Lấy 35 tin nhắn cuối cùng trong file JSON của Telegram
            for msg in messages[-35:]:
                if msg.get("type") == "message" and msg.get("text"):
                    sender = msg.get("from", "Thành viên")
                    text_content = msg["text"]
                    if isinstance(text_content, list):
                        text_content = "".join(
                            part if isinstance(part, str) else part.get("text", "")
                            for part in text_content
                        )
                    if text_content.strip():
                        chat_memory[chat_id].append(f"{sender}: {text_content.strip()}")
                        count += 1
        else:
            # Nếu là file .txt thì lấy 35 dòng cuối
            lines = [line.strip() for line in downloaded.splitlines() if line.strip()]
            for line in lines[-35:]:
                chat_memory[chat_id].append(line)
                count += 1

        bot.reply_to(message, f"Đã nạp xong {count} tin nhắn cũ vào não! Giờ hỏi gì về chuyện cũ cũng biết hết.")
    except Exception as e:
        bot.reply_to(message, f"Lỗi đọc file lịch sử rồi: {e}")

# Tính năng 2: Ghi nhớ hội thoại tự động và trả lời khi được gọi
@bot.message_handler(func=lambda message: True)
def handle_message(message):
    text = message.text or ""
    if not text:
        return

    chat_id = message.chat.id
    sender_name = message.from_user.first_name or "Thành viên"

    # Lệnh xóa trí nhớ nếu muốn làm mới
    if text.strip() == "/reset":
        chat_memory[chat_id].clear()
        bot.reply_to(message, "Đã reset sạch bộ nhớ của đoạn chat này!")
        return

    # Ghi nhận mọi tin nhắn trong nhóm vào bộ nhớ ngữ cảnh
    chat_memory[chat_id].append(f"{sender_name}: {text}")

    is_private = (message.chat.type == 'private')
    is_mentioned = f"@{BOT_USERNAME}" in text
    is_replied = (message.reply_to_message is not None and 
                  message.reply_to_message.from_user.username == BOT_USERNAME)

    if is_private or is_mentioned or is_replied:
        question = text.replace(f"@{BOT_USERNAME}", "").strip()
        if not question:
            bot.reply_to(message, "Gọi gì đấy, hỏi đi!")
            return

        bot.send_chat_action(chat_id, 'typing')

        # Ghép lịch sử trò chuyện làm ngữ cảnh gửi cho AI
        history_context = "\n".join(chat_memory[chat_id])
        prompt = (
            f"Bạn là trợ lý AI thông minh, nói chuyện tự nhiên, thân thiện trong nhóm chat Telegram.\n"
            f"Dưới đây là lịch sử các tin nhắn gần đây (bao gồm cả dữ liệu cũ đã nạp):\n"
            f"--- BẮT ĐẦU LỊCH SỬ ---\n{history_context}\n--- KẾT THÚC LỊCH SỬ ---\n\n"
            f"Dựa vào ngữ cảnh trên nếu có liên quan, hãy trả lời ngắn gọn, đúng trọng tâm tin nhắn mới nhất của {sender_name}: {question}"
        )

        try:
            response = ai_client.models.generate_content(
                model="gemini-3.5-flash-lite",
                contents=prompt
            )
            bot_reply = response.text
            chat_memory[chat_id].append(f"Bot ({BOT_USERNAME}): {bot_reply}")
            bot.reply_to(message, bot_reply)
        except Exception as e:
            bot.reply_to(message, f"Não đang lag xíu, thử lại sau nha! (Lỗi: {e})")

print(f"Bot @{BOT_USERNAME} (bản có trí nhớ) đang chạy...")
bot.infinity_polling()

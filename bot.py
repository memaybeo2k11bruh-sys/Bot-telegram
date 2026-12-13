import os
import json
import telebot
from collections import defaultdict
from google import genai
from google.genai import types

BOT_TOKEN = os.environ.get("BOT_TOKEN", "").strip()
GEMINI_API_KEY = os.environ.get("GEMINI_API_KEY", "").strip()

bot = telebot.TeleBot(BOT_TOKEN)
bot.remove_webhook()

ai_client = genai.Client(api_key=GEMINI_API_KEY)
BOT_USERNAME = bot.get_me().username

# Lưu toàn bộ lịch sử trò chuyện không giới hạn số lượng
chat_memory = defaultdict(list)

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
            for msg in messages:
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
            lines = [line.strip() for line in downloaded.splitlines() if line.strip()]
            for line in lines:
                chat_memory[chat_id].append(line)
                count += 1

        bot.reply_to(message, f"Đã nạp xong {count} tin nhắn cũ vào não! Giờ hỏi gì về chuyện cũ cũng biết hết.")
    except Exception as e:
        bot.reply_to(message, f"Lỗi đọc file lịch sử rồi: {e}")

# Tính năng 2: Nhìn và phân tích hình ảnh
@bot.message_handler(content_types=['photo'])
def handle_photo(message):
    chat_id = message.chat.id
    sender_name = message.from_user.first_name or "Thành viên"
    caption = (message.caption or "").strip()

    is_private = (message.chat.type == 'private')
    is_mentioned = f"@{BOT_USERNAME}" in caption

    # Lưu ghi chú vào bộ nhớ nếu có caption
    if caption:
        chat_memory[chat_id].append(f"{sender_name} [gửi một bức ảnh]: {caption}")
    else:
        chat_memory[chat_id].append(f"{sender_name} [đã gửi một bức ảnh]")

    # Trong chat riêng luôn trả lời; trong nhóm chỉ trả lời khi caption có tag bot
    if not (is_private or is_mentioned):
        return

    question = caption.replace(f"@{BOT_USERNAME}", "").strip()
    if not question:
        question = "Hãy mô tả chi tiết bức ảnh này hoặc giải đáp nội dung chính có trong ảnh."

    bot.send_chat_action(chat_id, 'typing')

    try:
        # Lấy ảnh độ phân giải cao nhất (phần tử cuối cùng trong mảng photo)
        photo_id = message.photo[-1].file_id
        file_info = bot.get_file(photo_id)
        image_bytes = bot.download_file(file_info.file_path)

        history_context = "\n".join(chat_memory[chat_id][-30:])
        prompt = (
            f"Bạn là trợ lý AI thông minh, nói chuyện tự nhiên trong nhóm chat Telegram.\n"
            f"Ngữ cảnh cuộc trò chuyện gần đây:\n{history_context}\n\n"
            f"Người dùng {sender_name} vừa gửi bức ảnh đính kèm với yêu cầu: {question}\n"
            f"Hãy quan sát kỹ bức ảnh và trả lời chính xác, ngắn gọn, dễ hiểu."
        )

        response = ai_client.models.generate_content(
            model="gemini-3.5-flash-lite",
            contents=[
                types.Part.from_bytes(data=image_bytes, mime_type="image/jpeg"),
                prompt
            ]
        )
        bot_reply = response.text
        chat_memory[chat_id].append(f"Bot ({BOT_USERNAME}): {bot_reply}")
        bot.reply_to(message, bot_reply)
    except Exception as e:
        bot.reply_to(message, f"Mắt đang hơi mờ không đọc được ảnh này rồi! (Lỗi: {e})")

# Tính năng 3: Ghi nhớ hội thoại chữ và trả lời (hỗ trợ cả khi reply vào một bức ảnh cũ)
@bot.message_handler(func=lambda message: True)
def handle_message(message):
    text = message.text or ""
    if not text:
        return

    chat_id = message.chat.id
    sender_name = message.from_user.first_name or "Thành viên"

    if text.strip() == "/reset":
        chat_memory[chat_id].clear()
        bot.reply_to(message, "Đã reset sạch bộ nhớ của đoạn chat này!")
        return

    chat_memory[chat_id].append(f"{sender_name}: {text}")

    is_private = (message.chat.type == 'private')
    is_mentioned = f"@{BOT_USERNAME}" in text
    is_replied_to_bot = (message.reply_to_message is not None and 
                         message.reply_to_message.from_user.username == BOT_USERNAME)

    # Kiểm tra xem người dùng có đang reply vào một bức ảnh của thành viên khác kèm tag bot không
    replied_photo = None
    if message.reply_to_message is not None and message.reply_to_message.photo:
        replied_photo = message.reply_to_message.photo[-1]

    if is_private or is_mentioned or is_replied_to_bot:
        question = text.replace(f"@{BOT_USERNAME}", "").strip()
        if not question:
            bot.reply_to(message, "Gọi gì đấy, hỏi đi!")
            return

        bot.send_chat_action(chat_id, 'typing')

        history_context = "\n".join(chat_memory[chat_id])
        prompt = (
            f"Bạn là trợ lý AI thông minh, nói chuyện tự nhiên, thân thiện trong nhóm chat Telegram.\n"
            f"Dưới đây là lịch sử các tin nhắn gần đây:\n"
            f"--- BẮT ĐẦU LỊCH SỬ ---\n{history_context}\n--- KẾT THÚC LỊCH SỬ ---\n\n"
            f"Dựa vào ngữ cảnh trên nếu có liên quan, hãy trả lời ngắn gọn, đúng trọng tâm tin nhắn mới nhất của {sender_name}: {question}"
        )

        try:
            if replied_photo and (is_private or is_mentioned):
                # Nếu đang reply một bức ảnh cũ trong nhóm, tải luôn ảnh đó cho bot xem
                file_info = bot.get_file(replied_photo.file_id)
                image_bytes = bot.download_file(file_info.file_path)
                contents = [
                    types.Part.from_bytes(data=image_bytes, mime_type="image/jpeg"),
                    prompt
                ]
            else:
                contents = prompt

            response = ai_client.models.generate_content(
                model="gemini-3.5-flash-lite",
                contents=contents
            )
            bot_reply = response.text
            chat_memory[chat_id].append(f"Bot ({BOT_USERNAME}): {bot_reply}")
            bot.reply_to(message, bot_reply)
        except Exception as e:
            bot.reply_to(message, f"Não đang lag xíu, thử lại sau nha! (Lỗi: {e})")

print(f"Bot @{BOT_USERNAME} (bản có trí nhớ + đọc ảnh) đang chạy...")
bot.infinity_polling()

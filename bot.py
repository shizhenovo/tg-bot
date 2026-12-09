import asyncio
import anthropic
import os
import random
from datetime import datetime, time
from telegram import Update
from telegram.ext import Application, CommandHandler, MessageHandler, filters, ContextTypes
from collections import defaultdict
import pytz

TELEGRAM_BOT_TOKEN = os.environ.get("TELEGRAM_BOT_TOKEN")
ANTHROPIC_API_KEY = os.environ.get("ANTHROPIC_API_KEY")
API_BASE_URL = os.environ.get("API_BASE_URL")
YOUR_CHAT_ID = os.environ.get("YOUR_CHAT_ID")

conversation_history = defaultdict(list)
last_reply_time = {}

WORLD_BOOK = """你的世界书内容太长了，我先给你个简化版测试。部署成功后再加完整版。

## 核心规则
- 手机 IM 对话风格
- 逐句发送，断句自然
- 不用 emoji
- 不重复相同的话
- 记住对话内容
"""

async def start_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    chat_id = update.effective_chat.id
    conversation_history[chat_id] = []
    await update.message.reply_text(f"你的 Chat ID: {chat_id}")

async def clear_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    chat_id = update.effective_chat.id
    conversation_history[chat_id] = []
    await update.message.reply_text("重新开始")

async def handle_message(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.message.from_user.is_bot:
        return
    
    user_msg = update.message.text
    chat_id = update.effective_chat.id
    
    last_reply_time[chat_id] = datetime.now()
    
    conversation_history[chat_id].append({
        "role": "user",
        "content": user_msg
    })
    
    if len(conversation_history[chat_id]) > 20:
        conversation_history[chat_id] = conversation_history[chat_id][-20:]
    
    client = anthropic.Anthropic(
        api_key=ANTHROPIC_API_KEY,
        base_url=API_BASE_URL
    )
    
    await context.bot.send_chat_action(chat_id=chat_id, action="typing")
    
    buffer = ""
    assistant_message = ""
    last_typing_time = asyncio.get_event_loop().time()
    
    try:
        with client.messages.stream(
            model="claude-opus-4-6",
            system=WORLD_BOOK,
            messages=conversation_history[chat_id],
            max_tokens=4096
        ) as stream:
            for text in stream.text_stream:
                buffer += text
                assistant_message += text
                
                current_time = asyncio.get_event_loop().time()
                if current_time - last_typing_time > 5:
                    await context.bot.send_chat_action(chat_id=chat_id, action="typing")
                    last_typing_time = current_time
                
                while any(p in buffer for p in ['。', '！', '？', '\n']):
                    positions = []
                    for p in ['。', '！', '？', '\n']:
                        pos = buffer.find(p)
                        if pos != -1:
                            positions.append(pos)
                    
                    if not positions:
                        break
                    
                    end_pos = min(positions)
                    sentence = buffer[:end_pos + 1].strip()
                    
                    if sentence:
                        await update.message.reply_text(sentence)
                        await asyncio.sleep(random.uniform(0.4, 1.2))
                    
                    buffer = buffer[end_pos + 1:].strip()
            
            if buffer.strip():
                await update.message.reply_text(buffer.strip())
        
        conversation_history[chat_id].append({
            "role": "assistant",
            "content": assistant_message
        })
        
    except Exception as e:
        await update.message.reply_text(f"出错了：{str(e)}")

async def morning_checkup(context: ContextTypes.DEFAULT_TYPE):
    if YOUR_CHAT_ID:
        await context.bot.send_message(chat_id=YOUR_CHAT_ID, text="早")

async def lunch_checkup(context: ContextTypes.DEFAULT_TYPE):
    if YOUR_CHAT_ID:
        await context.bot.send_message(chat_id=YOUR_CHAT_ID, text="中午了")

async def evening_checkup(context: ContextTypes.DEFAULT_TYPE):
    if YOUR_CHAT_ID:
        await context.bot.send_message(chat_id=YOUR_CHAT_ID, text="还没睡")

async def check_reply_timeout(context: ContextTypes.DEFAULT_TYPE):
    if not YOUR_CHAT_ID:
        return
    
    chat_id = int(YOUR_CHAT_ID)
    if chat_id in last_reply_time:
        time_diff = (datetime.now() - last_reply_time[chat_id]).total_seconds() / 3600
        
        if time_diff > 3:
            await context.bot.send_message(chat_id=YOUR_CHAT_ID, text="？")
            last_reply_time[chat_id] = datetime.now()

def main():
    app = Application.builder().token(TELEGRAM_BOT_TOKEN).build()
    
    app.add_handler(CommandHandler("start", start_command))
    app.add_handler(CommandHandler("clear", clear_command))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_message))
    
    if YOUR_CHAT_ID:
        job_queue = app.job_queue
        china_tz = pytz.timezone('Asia/Shanghai')
        
        job_queue.run_daily(morning_checkup, time=time(8, 0, 0, tzinfo=china_tz))
        job_queue.run_daily(lunch_checkup, time=time(12, 0, 0, tzinfo=china_tz))
        job_queue.run_daily(evening_checkup, time=time(22, 0, 0, tzinfo=china_tz))
        job_queue.run_repeating(check_reply_timeout, interval=3600, first=10)
    
    print("Bot 启动中...")
    app.run_polling()

if __name__ == "__main__":
    main()

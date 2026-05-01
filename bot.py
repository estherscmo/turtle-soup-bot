import os
import sqlite3
from dotenv import load_dotenv

from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import (
    Application,
    CommandHandler,
    CallbackQueryHandler,
    ContextTypes,
)

load_dotenv()
BOT_TOKEN = os.getenv("BOT_TOKEN")

DB_NAME = "turtle_soup.db"


def db():
    return sqlite3.connect(DB_NAME)


def init_db():
    conn = db()
    cur = conn.cursor()

    cur.execute("""
    CREATE TABLE IF NOT EXISTS games (
        chat_id INTEGER PRIMARY KEY,
        host_id INTEGER,
        host_name TEXT,
        story TEXT,
        question_limit INTEGER DEFAULT 0,
        question_count INTEGER DEFAULT 0,
        status TEXT DEFAULT 'active'
    )
    """)

    cur.execute("""
    CREATE TABLE IF NOT EXISTS qa_log (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        chat_id INTEGER,
        user_id INTEGER,
        username TEXT,
        question TEXT,
        answer TEXT
    )
    """)

    conn.commit()
    conn.close()


def get_game(chat_id):
    conn = db()
    cur = conn.cursor()
    cur.execute(
        "SELECT * FROM games WHERE chat_id = ? AND status = 'active'",
        (chat_id,)
    )
    game = cur.fetchone()
    conn.close()
    return game


def is_host(game, user_id):
    return game and game[1] == user_id


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "🐢 海龜湯 Bot 已啟動！\n\n"
        "輸入 /help 查看完整指令。"
    )


async def help_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "🐢 海龜湯 Bot 指令說明\n\n"

        "🎮 遊戲開始\n"
        "/startgame - 開新一局，開局者會成為主持人\n"
        "/endgame - 結束當前遊戲，主持人專用\n\n"

        "📖 主持人功能\n"
        "/story 湯面 - 設定湯面\n"
        "/limit 數字 - 設定最多問題數，例如 /limit 30\n"
        "/pass - 宣布玩家通關成功\n\n"

        "❓ 玩家功能\n"
        "/q 問題 - 提出問題，例如 /q 佢係咪死咗？\n"
        "主持人會用按鈕回答：是 / 否 / 是或不是 / 沒關係\n\n"

        "🧠 猜答案\n"
        "/solve 內容 - 嘗試估湯底\n\n"

        "📋 其他\n"
        "/summary - 查看所有問答紀錄\n"
        "/help - 查看指令說明\n\n"

        "💡 小提示：\n"
        "- 每局只有一位主持人\n"
        "- 問題數達上限後只能猜答案\n"
        "- 只有主持人可以回答問題、通關及結束遊戲"
    )


async def startgame(update: Update, context: ContextTypes.DEFAULT_TYPE):
    chat_id = update.effective_chat.id
    user = update.effective_user

    conn = db()
    cur = conn.cursor()

    cur.execute("DELETE FROM games WHERE chat_id = ?", (chat_id,))
    cur.execute("DELETE FROM qa_log WHERE chat_id = ?", (chat_id,))

    cur.execute("""
    INSERT INTO games (chat_id, host_id, host_name, status)
    VALUES (?, ?, ?, 'active')
    """, (chat_id, user.id, user.full_name))

    conn.commit()
    conn.close()

    await update.message.reply_text(
        f"🐢 新一局海龜湯開始！\n"
        f"主持人：{user.full_name}\n\n"
        f"主持人請用：\n"
        f"/story 湯面內容\n\n"
        f"如要限制問題數量：\n"
        f"/limit 30"
    )


async def story(update: Update, context: ContextTypes.DEFAULT_TYPE):
    chat_id = update.effective_chat.id
    user = update.effective_user
    game = get_game(chat_id)

    if not game:
        await update.message.reply_text("未有進行中遊戲，請先用 /startgame。")
        return

    if not is_host(game, user.id):
        await update.message.reply_text("只有主持人可以出湯面。")
        return

    text = " ".join(context.args)

    if not text:
        await update.message.reply_text(
            "請輸入湯面，例如：\n"
            "/story 一個男人走入餐廳後死了。"
        )
        return

    conn = db()
    cur = conn.cursor()
    cur.execute(
        "UPDATE games SET story = ? WHERE chat_id = ?",
        (text, chat_id)
    )
    conn.commit()
    conn.close()

    await update.message.reply_text(
        f"📖 湯面：\n{text}\n\n"
        f"玩家可以用 /q 開始問問題。"
    )


async def limit(update: Update, context: ContextTypes.DEFAULT_TYPE):
    chat_id = update.effective_chat.id
    user = update.effective_user
    game = get_game(chat_id)

    if not game:
        await update.message.reply_text("未有進行中遊戲。")
        return

    if not is_host(game, user.id):
        await update.message.reply_text("只有主持人可以設定問題上限。")
        return

    if not context.args or not context.args[0].isdigit():
        await update.message.reply_text("請輸入數字，例如：/limit 30")
        return

    limit_num = int(context.args[0])

    conn = db()
    cur = conn.cursor()
    cur.execute(
        "UPDATE games SET question_limit = ? WHERE chat_id = ?",
        (limit_num, chat_id)
    )
    conn.commit()
    conn.close()

    await update.message.reply_text(f"問題上限已設定為 {limit_num} 條。")


async def q(update: Update, context: ContextTypes.DEFAULT_TYPE):
    chat_id = update.effective_chat.id
    user = update.effective_user
    game = get_game(chat_id)

    if not game:
        await update.message.reply_text("未有進行中遊戲。")
        return

    question = " ".join(context.args)

    if not question:
        await update.message.reply_text(
            "請輸入問題，例如：\n"
            "/q 佢係咪死咗？"
        )
        return

    question_limit = game[4]
    question_count = game[5]

    if question_limit > 0 and question_count >= question_limit:
        await update.message.reply_text("問題數量已達上限！可以開始估湯底。")
        return

    conn = db()
    cur = conn.cursor()

    cur.execute("""
    INSERT INTO qa_log (chat_id, user_id, username, question, answer)
    VALUES (?, ?, ?, ?, NULL)
    """, (chat_id, user.id, user.full_name, question))

    q_id = cur.lastrowid

    cur.execute("""
    UPDATE games
    SET question_count = question_count + 1
    WHERE chat_id = ?
    """, (chat_id,))

    conn.commit()
    conn.close()

    keyboard = [
        [
            InlineKeyboardButton("是", callback_data=f"answer:{q_id}:是"),
            InlineKeyboardButton("否", callback_data=f"answer:{q_id}:否"),
        ],
        [
            InlineKeyboardButton("是或不是", callback_data=f"answer:{q_id}:是或不是"),
            InlineKeyboardButton("沒關係", callback_data=f"answer:{q_id}:沒關係"),
        ],
    ]

    reply_markup = InlineKeyboardMarkup(keyboard)

    remaining_text = ""
    if question_limit > 0:
        remaining = question_limit - (question_count + 1)
        remaining_text = f"\n剩餘問題數：{remaining}"

    await update.message.reply_text(
        f"❓ Q{question_count + 1}：{question}\n"
        f"{remaining_text}\n\n"
        f"主持人請按下面按鈕回答：",
        reply_markup=reply_markup
    )


async def button_answer(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    user = query.from_user
    chat_id = query.message.chat_id

    game = get_game(chat_id)

    if not game:
        await query.answer("未有進行中遊戲。", show_alert=True)
        return

    if not is_host(game, user.id):
        await query.answer("只有主持人可以回答問題。", show_alert=True)
        return

    await query.answer()

    data = query.data
    _, q_id, answer_text = data.split(":", 2)

    conn = db()
    cur = conn.cursor()

    cur.execute("""
    SELECT question, answer FROM qa_log
    WHERE id = ? AND chat_id = ?
    """, (q_id, chat_id))

    row = cur.fetchone()

    if not row:
        conn.close()
        await query.edit_message_text("找不到這條問題。")
        return

    question, existing_answer = row

    if existing_answer:
        conn.close()
        await query.answer("這條問題已經回答過。", show_alert=True)
        return

    cur.execute("""
    UPDATE qa_log
    SET answer = ?
    WHERE id = ? AND chat_id = ?
    """, (answer_text, q_id, chat_id))

    conn.commit()
    conn.close()

    await query.edit_message_text(
        f"❓ 問題：{question}\n\n"
        f"💬 主持人回答：{answer_text}"
    )


async def solve(update: Update, context: ContextTypes.DEFAULT_TYPE):
    chat_id = update.effective_chat.id
    user = update.effective_user
    game = get_game(chat_id)

    if not game:
        await update.message.reply_text("未有進行中遊戲。")
        return

    guess = " ".join(context.args)

    if not guess:
        await update.message.reply_text(
            "請輸入你的湯底，例如：\n"
            "/solve 我估其實兇手係..."
        )
        return

    await update.message.reply_text(
        f"🧠 {user.full_name} 嘗試估湯底：\n"
        f"{guess}\n\n"
        f"主持人如認為正確，可輸入 /pass。"
    )


async def pass_game(update: Update, context: ContextTypes.DEFAULT_TYPE):
    chat_id = update.effective_chat.id
    user = update.effective_user
    game = get_game(chat_id)

    if not game:
        await update.message.reply_text("未有進行中遊戲。")
        return

    if not is_host(game, user.id):
        await update.message.reply_text("只有主持人可以宣布通關。")
        return

    conn = db()
    cur = conn.cursor()
    cur.execute(
        "UPDATE games SET status = 'passed' WHERE chat_id = ?",
        (chat_id,)
    )
    conn.commit()
    conn.close()

    await update.message.reply_text("🎉 通關成功！今局海龜湯完成！")


async def summary(update: Update, context: ContextTypes.DEFAULT_TYPE):
    chat_id = update.effective_chat.id
    game = get_game(chat_id)

    if not game:
        await update.message.reply_text("未有進行中遊戲。")
        return

    conn = db()
    cur = conn.cursor()

    cur.execute("""
    SELECT username, question, answer FROM qa_log
    WHERE chat_id = ?
    ORDER BY id ASC
    """, (chat_id,))

    rows = cur.fetchall()
    conn.close()

    if not rows:
        await update.message.reply_text("暫時未有問題紀錄。")
        return

    text = "📋 問答紀錄：\n\n"

    for i, row in enumerate(rows, start=1):
        username, question, answer = row
        text += (
            f"{i}. {username}\n"
            f"問：{question}\n"
            f"答：{answer or '未回答'}\n\n"
        )

    await update.message.reply_text(text[:4000])


async def endgame(update: Update, context: ContextTypes.DEFAULT_TYPE):
    chat_id = update.effective_chat.id
    user = update.effective_user
    game = get_game(chat_id)

    if not game:
        await update.message.reply_text("未有進行中遊戲。")
        return

    if not is_host(game, user.id):
        await update.message.reply_text("只有主持人可以結束遊戲。")
        return

    conn = db()
    cur = conn.cursor()
    cur.execute(
        "UPDATE games SET status = 'ended' WHERE chat_id = ?",
        (chat_id,)
    )
    conn.commit()
    conn.close()

    await update.message.reply_text("🛑 遊戲已結束。")


def main():
    if not BOT_TOKEN:
        raise ValueError("請先在 .env 內設定 BOT_TOKEN")

    init_db()

    app = Application.builder().token(BOT_TOKEN).build()

    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("help", help_command))
    app.add_handler(CommandHandler("startgame", startgame))
    app.add_handler(CommandHandler("story", story))
    app.add_handler(CommandHandler("limit", limit))
    app.add_handler(CommandHandler("q", q))
    app.add_handler(CallbackQueryHandler(button_answer, pattern="^answer:"))
    app.add_handler(CommandHandler("solve", solve))
    app.add_handler(CommandHandler("pass", pass_game))
    app.add_handler(CommandHandler("summary", summary))
    app.add_handler(CommandHandler("endgame", endgame))

    print("🐢 Turtle Soup Bot is running...")
    app.run_polling()


if __name__ == "__main__":
    main()
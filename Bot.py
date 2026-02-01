import telebot
from telebot import types
import random
import sqlite3
from datetime import datetime

# ────────────────────────────────────────────────
#   НАСТРОЙКИ
# ────────────────────────────────────────────────

TOKEN = "8357896919:AAH4CQcCMrVKYRd38MZPVrlKyfjvR9oceQs"
bot = telebot.TeleBot(TOKEN)

ADMIN_USERNAME = "BaH9l228"
ADMIN_ID = None

def is_admin(message_or_call):
    global ADMIN_ID
    if hasattr(message_or_call, 'from_user'):
        user = message_or_call.from_user
    else:
        user = message_or_call

    uid = user.id
    username = user.username or ""

    if username.lower() == ADMIN_USERNAME.lower():
        if ADMIN_ID is None:
            ADMIN_ID = uid
        return True

    return uid == ADMIN_ID

DB_FILE = "cookie_shop.db"
GOLD_PER_RUB = 1.538

# ────────────────────────────────────────────────
#   БАЗА ДАННЫХ
# ────────────────────────────────────────────────

def get_db_connection():
    conn = sqlite3.connect(DB_FILE, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    conn = get_db_connection()
    c = conn.cursor()

    c.execute('''
    CREATE TABLE IF NOT EXISTS users (
        user_id INTEGER PRIMARY KEY,
        balance INTEGER DEFAULT 0,
        total_deposited_rub REAL DEFAULT 0.0,
        total_withdrawn_gold INTEGER DEFAULT 0,
        registered_at TEXT
    )''')

    c.execute('''
    CREATE TABLE IF NOT EXISTS transactions (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER,
        type TEXT,              -- deposit / withdraw / admin_add
        amount_rub REAL DEFAULT 0,
        amount_gold INTEGER,
        status TEXT,            -- pending / confirmed / rejected / canceled
        created_at TEXT,
        message_id INTEGER,     -- forwarded message id для pending
        photo_file_id TEXT,
        FOREIGN KEY (user_id) REFERENCES users(user_id)
    )''')

    conn.commit()
    conn.close()


init_db()  # создаём таблицы при запуске, если их нет


def get_user(uid: int) -> dict:
    conn = get_db_connection()
    c = conn.cursor()
    c.execute("SELECT * FROM users WHERE user_id = ?", (uid,))
    row = c.fetchone()

    if row is None:
        now = datetime.now().strftime("%Y-%m-%d %H:%M")
        c.execute("""
            INSERT INTO users (user_id, registered_at)
            VALUES (?, ?)
        """, (uid, now))
        conn.commit()
        conn.close()
        return {
            'user_id': uid,
            'balance': 0,
            'total_deposited_rub': 0.0,
            'total_withdrawn_gold': 0,
            'registered_at': now
        }

    conn.close()
    return dict(row)



def update_balance(uid: int, delta: int):
    conn = get_db_connection()
    c = conn.cursor()
    c.execute("UPDATE users SET balance = balance + ? WHERE user_id = ?", (delta, uid))
    conn.commit()
    conn.close()


def add_transaction(uid: int, t_type: str, gold: int, rub: float = 0.0, msg_id: int = None, photo_id: str = None):
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    conn = get_db_connection()
    c = conn.cursor()
    c.execute("""
        INSERT INTO transactions (user_id, type, amount_rub, amount_gold, status, created_at, message_id, photo_file_id)
        VALUES (?, ?, ?, ?, 'pending', ?, ?, ?)
    """, (uid, t_type, rub, gold, now, msg_id, photo_id))
    conn.commit()
    conn.close()


def update_transaction_status(msg_id: int, new_status: str):
    conn = get_db_connection()
    c = conn.cursor()
    c.execute("UPDATE transactions SET status = ? WHERE message_id = ?", (new_status, msg_id))
    conn.commit()
    conn.close()


def get_pending_deposits():
    conn = get_db_connection()
    c = conn.cursor()
    c.execute("""
        SELECT * FROM transactions
        WHERE type = 'deposit' AND status = 'pending'
        ORDER BY created_at ASC
    """)
    rows = c.fetchall()
    conn.close()
    return [dict(r) for r in rows]


def get_pending_withdraws():
    conn = get_db_connection()
    c = conn.cursor()
    c.execute("""
        SELECT * FROM transactions
        WHERE type = 'withdraw' AND status = 'pending'
        ORDER BY created_at ASC
    """)
    rows = c.fetchall()
    conn.close()
    return [dict(r) for r in rows]


# ────────────────────────────────────────────────
#   КЛАВИАТУРЫ
# ────────────────────────────────────────────────

def main_menu():
    markup = types.ReplyKeyboardMarkup(resize_keyboard=True, row_width=2)
    markup.add("🍪 Купить голду", "⚡ Вывод")
    markup.add("🆔 Профиль", "📚 Поддержка")
    markup.add("🧮 Калькулятор", "ℹ️ Информация")
    return markup


def back_markup():
    markup = types.ReplyKeyboardMarkup(resize_keyboard=True, row_width=1)
    markup.add("↩️ Назад")
    return markup


def profile_markup():
    markup = types.ReplyKeyboardMarkup(resize_keyboard=True, row_width=2)
    markup.add("🎟 Промокод", "↩️ Назад")
    return markup


def rating_markup():
    markup = types.ReplyKeyboardMarkup(resize_keyboard=True, row_width=5, one_time_keyboard=True)
    markup.add("1", "2", "3", "4", "5")
    return markup


def admin_menu():
    markup = types.ReplyKeyboardMarkup(resize_keyboard=True, row_width=2)
    markup.add("💰 Зачислить голду", "📥 Проверить пополнения")
    markup.add("📤 Проверить выводы", "↩️ Назад")
    return markup


def confirm_decline_markup(msg_id, prefix="dep_"):
    markup = types.InlineKeyboardMarkup(row_width=2)
    markup.add(
        types.InlineKeyboardButton("✅ Подтвердить", callback_data=f"{prefix}confirm_{msg_id}"),
        types.InlineKeyboardButton("❌ Отклонить",   callback_data=f"{prefix}decline_{msg_id}")
    )
    return markup

# ────────────────────────────────────────────────
#   ОБРАБОТЧИКИ
# ────────────────────────────────────────────────

@bot.message_handler(commands=['start'])
def start(message):
    get_user(message.from_user.id)
    bot.send_message(
        message.chat.id,
        "🍪 Добро пожаловать в **CookieShop**!\nБаланс: 0 G\n\nВыбери действие 👇",
        reply_markup=main_menu(),
        parse_mode='Markdown'
    )


@bot.message_handler(regexp=r"^(🍪 Купить голду)$")
def buy_gold_start(message):
    bot.send_message(
        message.chat.id,
        "🍪 **Купить голду**\n\n"
        "Введите сумму пополнения в рублях (₽):\n"
        "Минимально 100 ₽",
        reply_markup=back_markup(),
        parse_mode='Markdown'
    )
    bot.register_next_step_handler(message, process_deposit_rub_amount)


def process_deposit_rub_amount(message):
    if message.text == "↩️ Назад":
        bot.send_message(message.chat.id, "↩️ Назад", reply_markup=main_menu())
        return

    try:
        rub = float(message.text.strip().replace(',', '.'))
        if rub < 100:
            msg = bot.reply_to(message, "Минимальная сумма — 100 ₽", reply_markup=back_markup())
            bot.register_next_step_handler(msg, process_deposit_rub_amount)
            return
    except:
        msg = bot.reply_to(message, "Введите корректную сумму (число)", reply_markup=back_markup())
        bot.register_next_step_handler(msg, process_deposit_rub_amount)
        return

    gold = round(rub * GOLD_PER_RUB)

    text = (
        "<b>💳 Инструкция по оплате:</b>\n"
        "Отправьте деньги по любым реквизитам\n\n"
        "🟢 Сбербанк: <code>2202208072784409</code>\n"
        "⚫️ Т-Банк: <code>2200702070265637</code>\n"
        "🔵 ВТБ банк: <code>2200241445823622</code>\n\n"
        "Получатель: Михаил Васильевич Ч.\n\n"
        f"<b>Сумма к оплате:</b> {rub:.2f} RUB\n"
        f"<b>Получаете:</b> {gold} G\n\n"
        "После оплаты отправьте сюда скриншот чека.\n\n"
        "⏳ Зачисление после проверки администратором.\n"
        "Если что-то пойдёт не так — пишите @BaH9l228"
    )

    bot.send_message(
        message.chat.id,
        text,
        parse_mode='HTML',
        reply_markup=back_markup()
    )

    user = get_user(message.from_user.id)
    # Добавляем транзакцию в базу
    add_transaction(
        uid=message.from_user.id,
        t_type='deposit',
        gold=gold,
        rub=rub
    )
    # Здесь message_id и photo_file_id добавятся позже, когда придёт фото


@bot.message_handler(regexp=r"^(⚡ Вывод)$")
def withdraw_start(message):
    user = get_user(message.from_user.id)
    gold = user['balance']

    text = (
        f"⚡ **Вывод голды**\n\n"
        f"Баланс: **{gold} G**\n\n"
        "Сколько голды хотите вывести? Введите число:"
    )
    bot.send_message(
        message.chat.id,
        text,
        reply_markup=back_markup(),
        parse_mode='Markdown'
    )
    bot.register_next_step_handler(message, process_withdraw_amount)


def process_withdraw_amount(message):
    if message.text == "↩️ Назад":
        bot.send_message(message.chat.id, "↩️ Назад", reply_markup=main_menu())
        return

    user = get_user(message.from_user.id)

    try:
        amount = int(message.text.strip())
        if amount < 50:
            msg = bot.reply_to(message, "Минимально 50 G", reply_markup=back_markup())
            bot.register_next_step_handler(msg, process_withdraw_amount)
            return
        if amount > user['balance']:
            msg = bot.reply_to(message, f"На балансе только {user['balance']} G", reply_markup=back_markup())
            bot.register_next_step_handler(msg, process_withdraw_amount)
            return
    except:
        msg = bot.reply_to(message, "Нужно целое число", reply_markup=back_markup())
        bot.register_next_step_handler(msg, process_withdraw_amount)
        return

    base_price = amount * 1.25
    extra = random.uniform(0.01, 0.99)
    display_price = round(base_price + extra, 2)

    text = (
        f"🏆 **Отлично!** Для вывода **{amount} G** купите и выставите USP \"Ghosts\" за **{display_price:.2f} 🍪**\n"
        f"(чтобы пришло ровно {amount} G).\n\n"
        "🖼 Нажмите «Только мои запросы», сделайте скриншот и отправьте сюда."
    )
    bot.send_message(message.chat.id, text, reply_markup=back_markup(), parse_mode='Markdown')

    # Добавляем транзакцию в базу (пока без message_id и photo)
    add_transaction(
        uid=message.from_user.id,
        t_type='withdraw',
        gold=amount
    )


@bot.message_handler(content_types=['photo'])
def handle_photo(message):
    uid = message.from_user.id
    user = get_user(uid)

    forwarded = bot.forward_message(ADMIN_ID, message.chat.id, message.message_id)
    photo_id = message.photo[-1].file_id

    conn = get_db_connection()
    c = conn.cursor()

    # Проверяем, есть ли ожидающая транзакция deposit или withdraw у этого пользователя
    c.execute("""
        SELECT id, type FROM transactions 
        WHERE user_id = ? AND status = 'pending' 
        ORDER BY created_at DESC LIMIT 1
    """, (uid,))
    last_pending = c.fetchone()

    if last_pending:
        trans_id, t_type = last_pending

        # Обновляем транзакцию: добавляем message_id и photo_file_id
        c.execute("""
            UPDATE transactions 
            SET message_id = ?, photo_file_id = ?
            WHERE id = ?
        """, (forwarded.message_id, photo_id, trans_id))
        conn.commit()

        markup = confirm_decline_markup(forwarded.message_id, prefix="dep_" if t_type == 'deposit' else "wd_")

        if t_type == 'deposit':
            c.execute("SELECT amount_rub, amount_gold FROM transactions WHERE id = ?", (trans_id,))
            rub, gold = c.fetchone()
            text = f"Пополнение | {uid} | {gold} G ≈ {rub:.2f} ₽"
            bot.send_message(ADMIN_ID, text + "\nСкриншот платежа:", reply_markup=markup)
            bot.send_message(message.chat.id, "✅ Скриншот отправлен на проверку.\nОжидайте решения (обычно до 30–60 минут).\n\n@BaH9l228", reply_markup=main_menu(), parse_mode='Markdown')

        elif t_type == 'withdraw':
            c.execute("SELECT amount_gold FROM transactions WHERE id = ?", (trans_id,))
            gold = c.fetchone()[0]
            text = f"Вывод | {uid} | {gold} G"
            bot.send_message(ADMIN_ID, text + "\nСкриншот заявки:", reply_markup=markup)
            bot.send_message(message.chat.id, "✅ Заявка на вывод принята.\nОбрабатывается администрацией.\n⏳ До 24 часов.", reply_markup=main_menu(), parse_mode='Markdown')

    else:
        bot.send_message(ADMIN_ID, f"Неизвестный скрин от {uid}")
        bot.send_message(message.chat.id, "Скрин отправлен администрации.", reply_markup=main_menu())

    conn.close()


# ─── Подтверждение / отклонение ──────────────────────────────

@bot.callback_query_handler(func=lambda call: call.data.startswith(('dep_', 'wd_')))
def handle_confirm_decline(call):
    if not is_admin(call.from_user):
        bot.answer_callback_query(call.id, "Нет доступа", show_alert=True)
        return

    prefix, action, msg_id_str = call.data.split('_')
    msg_id = int(msg_id_str)
    t_type = 'deposit' if prefix == 'dep' else 'withdraw'

    conn = get_db_connection()
    c = conn.cursor()
    c.execute("SELECT user_id, amount_gold, amount_rub FROM transactions WHERE message_id = ? AND type = ? AND status = 'pending'", (msg_id, t_type))
    row = c.fetchone()

    if not row:
        bot.answer_callback_query(call.id, "Уже обработано или не найдено", show_alert=True)
        conn.close()
        return

    uid, gold, rub = row

    if action == 'confirm':
        if t_type == 'deposit':
            update_balance(uid, gold)
            if rub:
                c.execute("UPDATE users SET total_deposited_rub = total_deposited_rub + ? WHERE user_id = ?", (rub, uid))
        else:  # withdraw
            update_balance(uid, -gold)
            c.execute("UPDATE users SET total_withdrawn_gold = total_withdrawn_gold + ? WHERE user_id = ?", (gold, uid))

        c.execute("UPDATE transactions SET status = 'confirmed' WHERE message_id = ?", (msg_id,))
        conn.commit()

        bot.send_message(uid, f"🎉 {'Платёж одобрен!' if t_type == 'deposit' else 'Вывод подтверждён!'}\n\nБаланс: {get_user(uid)['balance']} G", parse_mode='HTML', reply_markup=main_menu())

        bot.edit_message_text(
            f"{'Пополнение' if t_type == 'deposit' else 'Вывод'} подтверждён: {gold} G → {uid}",
            call.message.chat.id, call.message.message_id
        )

    else:  # decline
        c.execute("UPDATE transactions SET status = 'rejected' WHERE message_id = ?", (msg_id,))
        conn.commit()

        bot.send_message(uid, f"❌ {'Платёж' if t_type == 'deposit' else 'Заявка на вывод'} отклонена. Пишите @BaH9l228", reply_markup=main_menu())

        bot.edit_message_text(
            f"{'Пополнение' if t_type == 'deposit' else 'Вывод'} отклонён → {uid}",
            call.message.chat.id, call.message.message_id
        )

    conn.close()
    bot.answer_callback_query(call.id)


# ─── Админ проверка заявок ────────────────────────────────

@bot.message_handler(regexp=r"^(📥 Проверить пополнения)$")
def admin_check_deposits(message):
    if not is_admin(message):
        return

    pending = get_pending_deposits()

    if not pending:
        bot.send_message(message.chat.id, "Нет ожидающих пополнений.", reply_markup=admin_menu())
        return

    bot.send_message(
        message.chat.id,
        f"Ожидающие пополнения: **{len(pending)} шт.**",
        parse_mode='Markdown',
        reply_markup=admin_menu()
    )

    for dep in pending:
        caption = f"Пополнение от {dep['user_id']}\n{dep['amount_gold']} G ≈ {dep['amount_rub']:.2f} ₽\nID: {dep['message_id']}"
        markup = confirm_decline_markup(dep['message_id'], prefix="dep_")

        if dep['photo_file_id']:
            bot.send_photo(message.chat.id, dep['photo_file_id'], caption=caption, reply_markup=markup)
        else:
            bot.send_message(message.chat.id, caption + "\n(фото отсутствует)", reply_markup=markup)


@bot.message_handler(regexp=r"^(📤 Проверить выводы)$")
def admin_check_withdraws(message):
    if not is_admin(message):
        return

    pending = get_pending_withdraws()

    if not pending:
        bot.send_message(message.chat.id, "Нет ожидающих выводов.", reply_markup=admin_menu())
        return

    bot.send_message(
        message.chat.id,
        f"Ожидающие выводы: **{len(pending)} шт.**",
        parse_mode='Markdown',
        reply_markup=admin_menu()
    )

    for wd in pending:
        caption = f"Вывод от {wd['user_id']}\n{wd['amount_gold']} G\nID: {wd['message_id']}"
        markup = confirm_decline_markup(wd['message_id'], prefix="wd_")

        if wd['photo_file_id']:
            bot.send_photo(message.chat.id, wd['photo_file_id'], caption=caption, reply_markup=markup)
        else:
            bot.send_message(message.chat.id, caption + "\n(фото отсутствует)", reply_markup=markup)


# ─── Остальные обработчики (Профиль, Калькулятор, Поддержка и т.д.) ─────

@bot.message_handler(regexp=r"^(🆔 Профиль)$")
def profile(message):
    user = get_user(message.from_user.id)
    text = (
        f"🆔 **Профиль**\n\n"
        f"ID: `{user['user_id']}`\n"
        f"Баланс: **{user['balance']} G**\n"
        f"Зарегистрирован: {user['registered_at']}\n\n"
        f"💰 Всего пополнено: **{user['total_deposited_rub']:.2f} ₽**\n"
        f"📤 Всего выведено: **{user['total_withdrawn_gold']} G**"
    )
    bot.send_message(message.chat.id, text, reply_markup=profile_markup(), parse_mode='Markdown')


@bot.message_handler(regexp=r"^(🧮 Калькулятор)$")
def calculator_start(message):
    text = (
        "🧮 **Калькулятор голды**\n\n"
        f"Курс: **1 ₽ = {GOLD_PER_RUB} G**\n"
        f"Обратный: **1 G ≈ {1 / GOLD_PER_RUB:.2f} ₽**   (1000 G ≈ 650 ₽)\n\n"
        "1 — Рубли → Голда\n"
        "2 — Голда → Рубли\n\n"
        "Введите 1 или 2:"
    )
    bot.send_message(message.chat.id, text, reply_markup=back_markup(), parse_mode='Markdown')
    bot.register_next_step_handler(message, calculator_choice)


def calculator_choice(message):
    if message.text == "↩️ Назад":
        bot.send_message(message.chat.id, "↩️ Назад", reply_markup=main_menu())
        return
    if message.text not in ["1", "2"]:
        msg = bot.reply_to(message, "Выберите 1 или 2", reply_markup=back_markup())
        bot.register_next_step_handler(msg, calculator_choice)
        return

    choice = message.text
    prompt = "Сумма в рублях:" if choice == "1" else "Количество голды:"
    bot.send_message(message.chat.id, prompt, reply_markup=back_markup())
    bot.register_next_step_handler(message, lambda m: calculator_calculate(m, choice))


def calculator_calculate(message, choice):
    if message.text == "↩️ Назад":
        bot.send_message(message.chat.id, "↩️ Назад", reply_markup=main_menu())
        return

    try:
        value = float(message.text.strip().replace(',', '.'))
        if value <= 0:
            raise ValueError
    except:
        msg = bot.reply_to(message, "Введите положительное число", reply_markup=back_markup())
        bot.register_next_step_handler(msg, lambda m: calculator_calculate(m, choice))
        return

    if choice == "1":
        gold = round(value * GOLD_PER_RUB, 1)
        result = f"{value:.2f} ₽ → **{gold} G**"
    else:
        rub = round(value / GOLD_PER_RUB, 2)
        result = f"{value} G → **{rub} ₽**"

    bot.send_message(
        message.chat.id,
        f"Результат: {result}\n\nЕщё раз?",
        reply_markup=back_markup(),
        parse_mode='Markdown'
    )
    bot.register_next_step_handler(message, calculator_start)


@bot.message_handler(regexp=r"^(📚 Поддержка)$")
def support(message):
    bot.send_message(
        message.chat.id,
        "📚 **Поддержка**\n\nПри любых вопросах и проблемах пишите:\n@BaH9l228",
        reply_markup=back_markup(),
        parse_mode='Markdown'
    )


@bot.message_handler(regexp=r"^(ℹ️ Информация)$")
def info(message):
    text = (
        "🍪 **CookieShop** — надёжный магазин игровой голды\n\n"
        "✨ Предлагаем:\n"
        "• Быструю доставку\n"
        "• Хороший курс\n"
        "• Безопасность\n"
        "• Поддержку 24/7"
    )
    bot.send_message(message.chat.id, text, reply_markup=back_markup(), parse_mode='Markdown')


@bot.message_handler(regexp=r"^(🎟 Промокод)$")
def promo_code_handler(message):
    bot.send_message(
        message.chat.id,
        "🎟 Введите промокод:\n\n(система промокодов пока в разработке)",
        reply_markup=back_markup()
    )


# ─── Админ функционал ────────────────────────────────────────

@bot.message_handler(regexp=r"^(💰 Зачислить голду)$")
def admin_add_gold(message):
    if not is_admin(message):
        return
    bot.send_message(
        message.chat.id,
        "ID пользователя и сумма через пробел\nПример: 123456789 500",
        reply_markup=back_markup()
    )


@bot.message_handler(func=lambda m: is_admin(m) and ' ' in m.text and m.text.split()[0].isdigit())
def process_admin_add_gold(message):
    if not is_admin(message):
        return
    try:
        uid_str, amount_str = message.text.split(maxsplit=1)
        target_uid = int(uid_str)
        amount = int(amount_str)
        if amount <= 0:
            raise ValueError
    except:
        bot.reply_to(message, "Формат: ID сумма", reply_markup=admin_menu())
        return

    update_balance(target_uid, amount)

    conn = get_db_connection()
    c = conn.cursor()
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    c.execute("""
        INSERT INTO transactions (user_id, type, amount_gold, status, created_at)
        VALUES (?, 'admin_add', ?, 'confirmed', ?)
    """, (target_uid, amount, now))
    conn.commit()
    conn.close()

    bot.send_message(message.chat.id, f"+{amount} G зачислено {target_uid}", reply_markup=admin_menu())

    try:
        bot.send_message(target_uid, f"💰 +{amount} G от админа!", reply_markup=main_menu())
    except:
        pass


@bot.message_handler(commands=['admin'])
def admin_panel(message):
    if not is_admin(message):
        return
    bot.send_message(message.chat.id, "🛠 Админ-панель", reply_markup=admin_menu())


@bot.message_handler(regexp=r"^↩️ Назад$")
def go_back(message):
    bot.send_message(message.chat.id, "↩️ Главное меню", reply_markup=main_menu())


@bot.message_handler(func=lambda m: True)
def catch_all(message):
    bot.send_message(message.chat.id, "Выберите действие из меню", reply_markup=main_menu())


if __name__ == '__main__':
    print("CookieShop бот запущен...")
    bot.infinity_polling(timeout=10, long_polling_timeout=5)
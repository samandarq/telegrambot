import asyncio
import logging
import sqlite3
import pandas as pd
from datetime import datetime, timedelta
from apscheduler.schedulers.asyncio import AsyncIOScheduler

from aiogram import Bot, Dispatcher, types, F
from aiogram.filters import CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import (
    ReplyKeyboardMarkup, KeyboardButton, 
    InlineKeyboardMarkup, InlineKeyboardButton,
    ReplyKeyboardRemove
)

# --- SOZLAMALAR ---
TOKEN = "8491748880:AAF5GEzFGt2bq4krlZQXNwN53l7QxoVG8YA"
ADMIN_GROUP_ID = -1003542863529 

logging.basicConfig(level=logging.INFO)
bot = Bot(token=TOKEN)
dp = Dispatcher()

# --- MATNLAR VA KATEGORIYALAR ---
TEXTS = {
    'uz': {
        'start': "Assalomu alaykum! Tilni tanlang:",
        'hosp': "Muassasa nomini kiriting (Viloyat, tuman va shifoxona nomi):",
        'name': "Ism va Familiyangizni kiriting:",
        'phone_req': "Telefon raqamingizni yuborasizmi?",
        'phone_btn': "Raqamni yuborish 📱",
        'loc_req': "Shifoxonaning aniq lokatsiyasini yuboring:",
        'loc_btn': "Lokatsiyani yuborish 📍",
        'cat_req': "Xizmat kategoriyalarini tanlang (bir nechta tanlash mumkin):",
        'done_btn': "Tayyor ✅",
        'final': "✅ Arizangiz yuborildi va ko'rib chiqilmoqda. ID: ",
        'status_accept': "✅ Arizangiz qabul qilindi.",
        'status_reject': "❌ Arizangiz rad etildi."
    },
    'ru': {
        'start': "Здравствуйте! Выберите язык:",
        'hosp': "Введите название учреждения (Область, район и название больницы):",
        'name': "Введите ваше Имя и Фамилию:",
        'phone_req': "Отправите свой номер телефона?",
        'phone_btn': "Отправить номер 📱",
        'loc_req': "Отправьте точную локацию больницы:",
        'loc_btn': "Отправить локацию 📍",
        'cat_req': "Выберите категории услуг (можно выбрать несколько):",
        'done_btn': "Готово ✅",
        'final': "✅ Ваша заявка отправлена и рассматривается. ID: ",
        'status_accept': "✅ Ваша заявка принята.",
        'status_reject': "❌ Ваша заявка отклонена."
    }
}

CATEGORIES = {
    'uz': ["🌐 Tarmoq", "💻 Kompyuter", "🖨 Printer", "📸 Kamera"],
    'ru': ["🌐 Сеть", "💻 Компьютер", "🖨 Принтер", "📸 Камера"]
}

# --- MA'LUMOTLAR BAZASI ---
def init_db():
    conn = sqlite3.connect("it_service.db")
    cursor = conn.cursor()
    cursor.execute('''CREATE TABLE IF NOT EXISTS orders (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER,
        lang TEXT,
        hospital TEXT,
        client_name TEXT,
        phone TEXT,
        latitude REAL,
        longitude REAL,
        category TEXT,
        status TEXT DEFAULT 'Kutilmoqda',
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )''')
    conn.commit()
    conn.close()

# --- FSM ---
class OrderState(StatesGroup):
    lang = State()
    hospital = State()
    name = State()
    phone = State()
    location = State()
    category = State()

# --- MULTI-SELECT KEYBOARD FUNKSIYASI ---
def get_categories_kb(lang, selected_cats):
    buttons = []
    for cat in CATEGORIES[lang]:
        # Agar xizmat tanlangan bo'lsa yanida ✅ belgisi chiqadi
        text = f"✅ {cat}" if cat in selected_cats else cat
        buttons.append([InlineKeyboardButton(text=text, callback_data=f"toggle_{cat}")])
    
    # "Tayyor" tugmasi faqat kamida bitta xizmat tanlansa ko'rinadi
    if selected_cats:
        buttons.append([InlineKeyboardButton(text=TEXTS[lang]['done_btn'], callback_data="finish_selection")])
    
    return InlineKeyboardMarkup(inline_keyboard=buttons)

# --- EXCEL HISOBOT FUNKSIYASI ---
async def send_weekly_report():
    try:
        conn = sqlite3.connect("it_service.db")
        query = "SELECT id, hospital, client_name, phone, category, status, created_at FROM orders"
        df = pd.read_sql_query(query, conn)
        conn.close()

        if df.empty:
            await bot.send_message(ADMIN_GROUP_ID, "📊 Bu hafta hech qanday ariza kelib tushmadi.")
            return

        df.columns = ['ID', 'Muassasa', 'Xodim', 'Telefon', 'IT Xizmat turi', 'Status', 'Sana va Soat']
        file_path = f"Haftalik_Hisobot_{datetime.now().strftime('%Y_%m_%d')}.xlsx"
        
        with pd.ExcelWriter(file_path, engine='openpyxl') as writer:
            df.to_excel(writer, index=False, sheet_name='Arizalar')
        
        document = types.FSInputFile(file_path)
        arizalar_soni = len(df)
        caption = (f"📅 **Haftalik IT-Service Hisoboti**\n\n📈 Jami arizalar soni: {arizalar_soni} ta\n"
                   f"🕒 Sana: {datetime.now().strftime('%d-%m-%Y %H:%M')}")
        
        await bot.send_document(ADMIN_GROUP_ID, document, caption=caption, parse_mode="Markdown")
    except Exception as e:
        logging.error(f"Hisobot yuborishda xatolik: {e}")

# --- HANDLERLAR ---
@dp.message(CommandStart())
async def cmd_start(message: types.Message, state: FSMContext):
    kb = ReplyKeyboardMarkup(keyboard=[
        [KeyboardButton(text="O'zbek tili 🇺🇿"), KeyboardButton(text="Русский язык 🇷🇺")]
    ], resize_keyboard=True)
    await message.answer("Assalomu alaykum! / Здравствуйте!", reply_markup=kb)
    await state.set_state(OrderState.lang)

@dp.message(OrderState.lang)
async def set_lang(message: types.Message, state: FSMContext):
    lang = 'uz' if "O'zbek" in message.text else 'ru'
    await state.update_data(lang=lang)
    await message.answer(TEXTS[lang]['hosp'], reply_markup=ReplyKeyboardRemove())
    await state.set_state(OrderState.hospital)

@dp.message(OrderState.hospital)
async def set_hosp(message: types.Message, state: FSMContext):
    await state.update_data(hospital=message.text)
    data = await state.get_data()
    await message.answer(TEXTS[data['lang']]['name'])
    await state.set_state(OrderState.name)

@dp.message(OrderState.name)
async def set_name(message: types.Message, state: FSMContext):
    await state.update_data(name=message.text)
    data = await state.get_data()
    kb = ReplyKeyboardMarkup(keyboard=[
        [KeyboardButton(text=TEXTS[data['lang']]['phone_btn'], request_contact=True)]
    ], resize_keyboard=True)
    await message.answer(TEXTS[data['lang']]['phone_req'], reply_markup=kb)
    await state.set_state(OrderState.phone)

@dp.message(OrderState.phone, F.contact)
async def set_phone(message: types.Message, state: FSMContext):
    await state.update_data(phone=message.contact.phone_number)
    data = await state.get_data()
    kb = ReplyKeyboardMarkup(keyboard=[
        [KeyboardButton(text=TEXTS[data['lang']]['loc_btn'], request_location=True)]
    ], resize_keyboard=True)
    await message.answer(TEXTS[data['lang']]['loc_req'], reply_markup=kb)
    await state.set_state(OrderState.location)

@dp.message(OrderState.location, F.location)
async def set_location(message: types.Message, state: FSMContext):
    await state.update_data(lat=message.location.latitude, lon=message.location.longitude, selected_cats=[])
    data = await state.get_data()
    
    # Inline keyboard orqali kategoriyalarni ko'rsatamiz
    await message.answer(TEXTS[data['lang']]['cat_req'], 
                         reply_markup=get_categories_kb(data['lang'], []), 
                         reply_markup_remove=True) # Reply tugmalarni olib tashlaymiz
    await state.set_state(OrderState.category)

# --- MULTI-SELECT LOGIC ---
@dp.callback_query(F.data.startswith("toggle_"), OrderState.category)
async def toggle_category(callback: types.CallbackQuery, state: FSMContext):
    cat_to_toggle = callback.data.replace("toggle_", "")
    data = await state.get_data()
    selected = data.get('selected_cats', [])
    
    if cat_to_toggle in selected:
        selected.remove(cat_to_toggle) # Adashib tanlagan bo'lsa olib tashlash
    else:
        selected.append(cat_to_toggle)
        
    await state.update_data(selected_cats=selected)
    
    # Tugmalarni yangilash
    await callback.message.edit_reply_markup(reply_markup=get_categories_kb(data['lang'], selected))
    await callback.answer()

@dp.callback_query(F.data == "finish_selection", OrderState.category)
async def finish_selection(callback: types.CallbackQuery, state: FSMContext):
    data = await state.get_data()
    selected_str = ", ".join(data['selected_cats'])
    
    conn = sqlite3.connect("it_service.db")
    cursor = conn.cursor()
    cursor.execute('''INSERT INTO orders (user_id, lang, hospital, client_name, phone, latitude, longitude, category) 
                      VALUES (?, ?, ?, ?, ?, ?, ?, ?)''', 
                   (callback.from_user.id, data['lang'], data['hospital'], data['name'], data['phone'], data['lat'], data['lon'], selected_str))
    order_id = cursor.lastrowid
    conn.commit()
    conn.close()

    report = (
        f"🆕 **YANGI ARIZA #{order_id}**\n"
        f"🏥 Muassasa: {data['hospital']}\n"
        f"👤 Xodim: {data['name']}\n"
        f"📞 Tel: {data['phone']}\n"
        f"🛠 Hizmatlar: {selected_str}\n"
        f"📍 Manzil: [Xaritada ko'rish](http://maps.google.com/maps?q={data['lat']},{data['lon']})"
    )
    
    kb_admin = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="✅ Qabul", callback_data=f"ok_{order_id}_{callback.from_user.id}"),
         InlineKeyboardButton(text="❌ Rad etish", callback_data=f"no_{order_id}_{callback.from_user.id}")]
    ])
    
    await bot.send_message(ADMIN_GROUP_ID, report, reply_markup=kb_admin, parse_mode="Markdown")
    await callback.message.edit_text(f"{TEXTS[data['lang']]['final']}{order_id}")
    await state.clear()

# --- ADMIN ACTION HANDLER ---
@dp.callback_query(F.data.startswith("ok_") | F.data.startswith("no_"))
async def admin_action(callback: types.CallbackQuery):
    action, oid, uid = callback.data.split("_")
    
    conn = sqlite3.connect("it_service.db")
    cursor = conn.cursor()
    cursor.execute("SELECT lang, latitude, longitude FROM orders WHERE id=?", (oid,))
    row = cursor.fetchone()
    
    if not row:
        await callback.answer("Xatolik: Ariza topilmadi!")
        conn.close()
        return

    lang, lat, lon = row
    status_val = "🟢 Qabul qilindi" if action == "ok" else "🔴 Rad etildi"
    
    cursor.execute("UPDATE orders SET status=? WHERE id=?", (status_val, oid))
    conn.commit()
    conn.close()

    msg = TEXTS[lang]['status_accept'] if action == "ok" else TEXTS[lang]['status_reject']
    try:
        await bot.send_message(uid, msg)
    except:
        pass

    original_text = callback.message.text
    if "🏁 Status:" in original_text:
        original_text = original_text.split("🏁 Status:")[0].strip()

    new_text = (
        f"{original_text}\n\n"
        f"🏁 Status: {status_val}\n"
        f"👤 Admin: @{callback.from_user.username if callback.from_user.username else callback.from_user.full_name}"
    )
    
    # Xarita linkini to'g'irlash
    final_text = new_text.replace("Xaritada ko'rish", f"[Xaritada ko'rish](http://maps.google.com/maps?q={lat},{lon})")

    await callback.message.edit_text(text=final_text, parse_mode="Markdown")
    await callback.answer(f"Status: {status_val}")

# --- ISHGA TUSHIRISH ---
async def main():
    init_db()
    scheduler = AsyncIOScheduler()
    scheduler.add_job(send_weekly_report, 'cron', day_of_week='fri', hour=18, minute=0)
    scheduler.start()
    
    print("Bot ishga tushdi...")
    await dp.start_polling(bot)

if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print("Bot to'xtatildi.")
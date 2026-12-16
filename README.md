# KanalAI — Telegram bot + WebApp

YouTube kanali ochish va rivojlantirish uchun Telegram bot va unga ulangan WebApp.
Bot: **[@YoutubeKanaluzbot](https://t.me/YoutubeKanaluzbot)**

---

## 1. Nima qila oladi?

**WebApp (Telegram ichida ochiladi)**

- 🎨 **Xizmatlar katalogi** — kanal nomi, avatar, banner, tavsif, SEO, muqova, ssenariy, audit va "0 dan ochish" paketi.
- 🤖 **AI chat** — kanal nomi, tavsif, banner matni, video g'oyalar, ssenariy, SEO teglar. Har bir xabar — **400 so'm** (Pro/Ultra Pro da sovg'a xabarlar bor).
- 💳 **Balans** — to'ldirish so'rovi, xarajatlar tarixi, buyurtmalar holati.
- ⭐ **Tariflar** — Free, Pro (30 000 so'm), Ultra Pro (35 000 so'm).
- 👤 **Profil** — buyurtmalar, to'lovlar tarixi, admin bilan bog'lanish.
- 🎁 **Ilk 15 foydalanuvchiga 20 000 so'm bonus** avtomatik beriladi.

**Telegram bot**

- `/start` — menyu va "🚀 Ilovani ochish" WebApp tugmasi.
- Chatdagi doimiy **"Ilova"** menyu tugmasi — WebApp ni bir bosishda ochadi (`WEBAPP_URL` HTTPS bo'lsa avtomatik o'rnatiladi).
- Oddiy matn yozilsa — AI chat (400 so'm/xabar).
- `/ai`, `/balans`, `/tarif`, `/orders`, `/help`, `/id`.
- To'lov va buyurtmalar bo'yicha adminlarga **inline tugmali xabarnomalar** (tasdiqlash / rad etish / bajarildi / bekor qilish + pulni qaytarish).
- Admin buyruqlari: `/admin`, `/credit <tg_id> <summa>`, `/orders_admin`.

---

## 2. Narxlar

### Xizmatlar

| Xizmat | Narxi | Turi |
|---|---|---|
| Kanal nomi va @username | 2 000 so'm | Oson |
| Profil rasmi (avatar) | 4 000 so'm | Dizayn |
| YouTube banner | 4 000 so'm | Dizayn |
| Kanal tavsifi | 4 000 so'm | Oson |
| SEO: teglar va kalit so'zlar | 6 000 so'm | O'rta |
| Video muqovasi (thumbnail) | 8 000 so'm | Dizayn |
| Video ssenariy | 10 000 so'm | O'rta |
| Kanal auditi | 12 000 so'm | Premium |
| Kanalni 0 dan ochish | 16 000 so'm | Premium |

Pro tarifida barcha xizmatlarga **10%**, Ultra Pro da **20%** chegirma avtomatik qo'llanadi.

### Tariflar (30 kun)

| Tarif | Narxi | Imkoniyatlar |
|---|---|---|
| **Free** | 0 so'm | AI 400 so'm/xabar, xizmatlar asosiy narxda, standart navbat (24 soat), asosiy shablonlar |
| **Pro** | 30 000 so'm | 100 ta sovg'a AI xabar, xizmatlarga 10% chegirma, tezkor navbat (6 soat), premium shablonlar, audit checklist |
| **Ultra Pro** | 35 000 so'm | 500 ta sovg'a AI xabar, xizmatlarga 20% chegirma, VIP navbat (1 soat), shaxsiy menejer, barcha shablonlar, yangi funksiyalarga erta kirish |

> Tarif balansdan xarid qilinadi. Sovg'a AI xabarlar tugagach yana 400 so'm/xabar yechiladi.
> Tarif muddati tugasa Free ga qaytadi, ishlatilmagan sovg'a xabarlar saqlanadi.

---

## 3. Loyiha tuzilishi

```
youtube-bot/
├── main.py              # Bot (polling) + FastAPI ni bitta jarayonda ishga tushiradi
├── app/
│   ├── config.py        # .env sozlamalari va narxlar
│   ├── catalog.py       # xizmatlar va tariflar
│   ├── db.py            # SQLite (aiosqlite): userlar, buyurtmalar, to'lovlar, AI tarixi
│   ├── ai.py            # OpenAI-mos API + kalit bo'lmaganda demo-shablon
│   ├── api.py           # WebApp REST API, initData tekshiruvi, statik fayllar
│   ├── bot.py           # aiogram 3 handlerlari
│   ├── notify.py        # adminlarga xabar
│   └── utils.py         # formatlash
├── webapp/
│   ├── index.html
│   ├── styles.css       # dark/light, mobil-first dizayn
│   └── app.js           # SPA logikasi
├── data/                # SQLite baza (avtomatik yaratiladi, gitga tushmaydi)
├── .env                 # maxfiy sozlamalar (chmod 600!)
├── .env.example
├── requirements.txt
├── run.sh               # ishga tushirish
├── dev.sh               # lokal test (DEV_MODE=1, alohida baza)
├── tunnel.sh            # vaqtinchalik HTTPS manzil (localhost.run) ishga tushirish
├── tunnel_agent.py      # tunnel + WEBAPP_URL ni avtomatik yangilash
└── deploy/kanalai.service
```

---

## 4. Ishga tushirish

```bash
cd /home/flex/youtube-bot
chmod 600 .env
./run.sh
```

`run.sh` birinchi marta `.venv` yaratadi va kutubxonalarni o'rnatadi, keyin `main.py` ni ishga tushiradi.
Server: `http://0.0.0.0:8080` (port `.env` dagi `PORT` bilan o'zgartiriladi).

### `.env` sozlamalari

```env
BOT_TOKEN=...                # @BotFather dan olingan token
BOT_USERNAME=YoutubeKanaluzbot
WEBAPP_URL=https://...       # HTTPS manzil (WebApp tugmasi uchun)
HOST=0.0.0.0
PORT=8080
ADMIN_IDS=                   # vergul bilan: 123456789,987654321
SUPPORT_USERNAME=            # masalan: kanalai_admin (WebApp "Yordam" tugmasi)
AI_API_KEY=                  # Google Gemini API kaliti (yoki OpenAI/OpenRouter)
AI_BASE_URL=https://generativelanguage.googleapis.com/v1beta/openai
AI_MODEL=gemini-3.1-flash-lite
AI_FALLBACK_MODEL=gemini-3.1-flash-lite-preview
DEV_MODE=0                   # productionda 0 bo'lishi SHART
```

**Admin haqida:** `ADMIN_IDS` bo'sh bo'lsa, botga birinchi `/start` yozgan foydalanuvchi avtomatik admin bo'ladi.
Keyin botda `/id` yozib o'z Telegram ID ingizni bilib, `ADMIN_IDS` ga yozib qo'ying va serverni qayta ishga tushiring.

---

## 5. WebApp uchun HTTPS manzil

Telegram WebApp faqat **HTTPS** manzilda ochiladi. `WEBAPP_URL` bo'sh bo'lsa bot menyusi ishlaydi, lekin "Ilovani ochish" tugmasi chiqmaydi.

### Doimiy variant (tavsiya)

Domen va server bo'lsa, Caddy yoki Nginx orqali 8080-portni HTTPS bilan oching:

```caddyfile
kanalai.example.uz {
    reverse_proxy 127.0.0.1:8080
}
```

Keyin `.env` ga:

```env
WEBAPP_URL=https://kanalai.example.uz
```

### Vaqtinchalik tunnel (test/demo uchun)

```bash
./run.sh          # 1-terminal: bot + WebApp server
./tunnel.sh       # 2-terminal (yoki fonda): HTTPS tunnel
```

`./tunnel.sh` chiqargan `https://....lhr.life` manzilini **avtomatik** `.env` dagi `WEBAPP_URL` ga yozadi. Server har 3 soniyada `.env` ni tekshiradi va manzil o'zgarsa bot menyusidagi "Ilova" tugmasini yangilaydi — qo'lda nusxalash yoki qayta ishga tushirish shart emas.
Tunnel uzilsa skript 3 soniyadan so'ng qayta ulanadi; yangi manzil yana avtomatik yoziladi (eski havolalar ishlamay qoladi, botdagi yangi "Ilova" tugmasidan foydalaniladi).
Doimiy ish uchun Cloudflare named tunnel, VPS yoki hostingdagi HTTPS domen ishlatilsin.

> Hozirgi `.env` da demo uchun vaqtinchalik `localhost.run` manzili turibdi. Uni doimiy domeningizga almashtiring.

---

## 6. AI ni ulash

Hozir **Google Gemini** ulangan (OpenAI-mos endpoint orqali):

```env
AI_API_KEY=...                                         # Gemini API kaliti (AI Studio)
AI_BASE_URL=https://generativelanguage.googleapis.com/v1beta/openai
AI_MODEL=gemini-3.1-flash-lite
AI_FALLBACK_MODEL=gemini-3.1-flash-lite-preview        # asosiy model band bo'lsa ishlatiladi
```

OpenAI misoli:

```env
AI_API_KEY=sk-...
AI_BASE_URL=https://api.openai.com/v1
AI_MODEL=gpt-4o-mini
AI_FALLBACK_MODEL=
```

OpenRouter misoli:

```env
AI_API_KEY=sk-or-v1-...
AI_BASE_URL=https://openrouter.ai/api/v1
AI_MODEL=openai/gpt-4o-mini
AI_FALLBACK_MODEL=
```

Kalit bo'lmasa AI **demo-shablon rejimida** ishlaydi: kanal nomi variantlari, tavsif, banner matni, teglar, video g'oyalar va ssenariy strukturasi bo'yicha tayyor javob beradi (javob oxirida demo ekani ko'rsatiladi).
Asosiy model vaqtincha javob bermasa (429/503 yoki timeout), `AI_FALLBACK_MODEL` sinaladi. Ikkalasi ham ishlamasa, xabar uchun yechilgan pul avtomatik qaytariladi.

---

## 7. To'lovlar qanday ishlaydi?

- **Tarif xaridi** — bevosita balansdan.
- **Xizmat buyurtmasi** — balansdan yechiladi. Admin buyurtmani "Bajarildi" deb belgilaydi yoki bekor qilsa pul balansga qaytadi.
- **Balansni to'ldirish** — foydalanuvchi WebApp da summa va usulni (Click / Payme / Naqd) tanlab so'rov yuboradi. Admin Telegramda "✅ To'landi" yoki "❌ Rad etish" tugmasini bosadi. Tasdiqlansa balans avtomatik oshadi.

> Click/Payme merchant API integratsiyasi yo'q — u merchant kalitlari va shartnoma talab qiladi. Hozirgi oqim admin tasdig'iga asoslangan. Merchant kalitlaringiz bo'lsa, `api.py` dagi `/api/topup` ni to'lov tizimi webhookiga almashtirish mumkin.

---

## 8. Admin uchun qo'llanma

- Yangi buyurtma / to'lov so'rovi / yangi foydalanuvchi haqida xabar keladi.
- Xabardagi tugmalar:
  - Buyurtma: **✅ Bajarildi** / **❌ Bekor (pul qaytarish)**
  - To'lov: **✅ To'landi** / **❌ Rad etish**
- `/admin` — statistika (userlar, balanslar, buyurtmalar, tushum, kutilayotgan to'lovlar).
- `/credit 123456789 20000` — foydalanuvchi balansiga qo'lda pul qo'shish (manfiy summa ham mumkin, balans 0 dan pastga tushmaydi).
- `/orders_admin` — oxirgi 10 buyurtma.
- `/id` — o'z Telegram ID ingiz.

---

## 9. Xavfsizlik

- **Tokenni almashtiring!** Bot tokeni ochiq chatda yuborilgan. @BotFather → `/mybots` → bot → *API Token* → *Revoke current token*. Yangi tokenni `.env` ga yozing va serverni qayta ishga tushiring.
- `.env` `chmod 600`, `.gitignore` ga kiritilgan.
- WebApp har bir so'rovda Telegram `initData` ni HMAC-SHA256 bilan tekshiradi, `auth_date` 2 kundan eski bo'lsa rad etadi.
- `DEV_MODE=1` faqat lokal test uchun; productionda `0` bo'lsin (aks holda `X-Dev-User` sarlavhasi orqali boshqa user nomidan kirish mumkin).
- `X-Dev-User` / `?dev=1` faqat `localhost` da ishlaydi.
- Barcha SQL so'rovlar parametrlangan, frontendda foydalanuvchi matni HTML-escape qilinadi.

---

## 10. Doimiy serverda ishga tushirish (systemd)

`deploy/kanalai.service` ni tahrirlab (yo'llarni tekshirib) nusxalang:

```bash
sudo cp deploy/kanalai.service /etc/systemd/system/kanalai.service
sudo systemctl daemon-reload
sudo systemctl enable --now kanalai
sudo journalctl -u kanalai -f
```

HTTPS uchun oldiga Caddy/Nginx qo'yiladi (5-bo'lim).

---

## 11. API (qisqacha)

Barcha `/api/*` (health dan tashqari) `X-Init-Data` sarlavhasini talab qiladi.

| Metod | Yo'l | Vazifa |
|---|---|---|
| GET | `/api/health` | Holat, bot username |
| GET | `/api/bootstrap` | User, katalog (chegirma bilan), tariflar, sozlamalar |
| GET | `/api/me` | User ma'lumoti |
| GET/POST | `/api/orders` | Buyurtmalar ro'yxati / yangi buyurtma |
| GET | `/api/transactions` | Tranzaksiyalar |
| GET | `/api/ai/history` | AI suhbat tarixi |
| POST | `/api/ai` | AI xabar (400 so'm yoki sovg'a xabar) |
| POST | `/api/tariffs/buy` | Tarif sotib olish |
| POST | `/api/topup` | Balans to'ldirish so'rovi |

---

## 12. Lokal test

```bash
./dev.sh
# Brauzerda: http://localhost:8080/?dev=1
```

`dev.sh` `DEV_MODE=1` va alohida `data/dev.db` bilan ishga tushiradi — asosiy bazaga tegmaydi.
Brauzerdagi `?dev=1` test foydalanuvchi sifatida kiradi (initData bo'lmaganda).

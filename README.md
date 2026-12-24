<p align="center">
  <img src="assets/icon.png" alt="YuklaPro" width="128">
</p>

<h1 align="center">YuklaPro</h1>

<p align="center">
  <b>O'zbekcha</b> · <a href="README.ru.md">Русский</a>
</p>

YouTube Music'dan artistning barcha qo'shiqlarini topib, tanlab yoki hammasini bitta tugma bilan MP3 (320 kbps,
ID3v2.3 teg + muqova) qilib yuklaydigan Windows ilovasi. Mashina magnitolalari uchun moslangan (xohlasangiz
hammasi bitta `Artist.zip` ga yig'iladi, kirill→lotin). Shuningdek: YouTube video/audio, TikTok, Instagram,
Pinterest va boshqa saytlardan yuklash va musiqa pleeri.

## Asosiy imkoniyatlar

- **Musiqa** — bosh sahifada O'zbekiston / Qozog'iston / Rossiya top qo'shiqlari, qidiruv (lotin yoki kirill:
  "Bojalar" / "Божалар"), artist sahifasi (qo'shiqlar, albomlar, singllar, kliplar — dublikatsiz).
- **Musiqa pleeri** — pastdagi panel: qo'shiqni kompyuterga yuklamasdan onlayn tinglash (oqim faqat xotirada,
  diskka yozilmaydi), yoqsa shu yerdagi "Yuklab olish" bilan yuklash. Uzilsa o'zi tiklanadi, internet uzilsa
  kutadi, qo'shiq ochilmasa xabar berib keyingisiga o'tadi, keyingi qo'shiq oldindan tayyorlanadi. "Havoladan
  yuklash"dagi video va audiolar ham tinglanadi. Klaviaturadagi media tugmalari (▶︎⏸, ⏭, ⏮) va soat yonidagi
  belgining menyusi orqali boshqariladi. Oxirgi qo'shiq eslab qolinadi.
- **Havoladan yuklash** — Instagram, TikTok, Pinterest, VK, Odnoklassniki, Facebook, X, Snapchat, SoundCloud,
  YouTube playlist va yt-dlp qo'llaydigan boshqa saytlar (bir nechta havola birdan). Video, audio va rasm.
- **Yuklashlar** — navbat, progress, ⏸/▶, "Hammasini to'xtatish/davom ettirish/bekor qilish", xatolar va
  qayta urinish, tarix, saralash.
- **Navbat yo'qolmaydi** — `%APPDATA%\YuklaPro\queue.json` ga yoziladi: dastur yopilsa, majburan o'chirilsa yoki
  kompyuter o'chsa, keyingi ochilishda qolgan joyidan davom etadi. Chala fayllar `%LOCALAPPDATA%\YuklaPro\partial`.
- **Internet uzilsa** — "Internet kutilmoqda", aloqa qaytgach o'zi davom etadi (uyqudan uyg'onganda darhol).
- **Ovozni tenglash** — barcha audio bir xil balandlikda (EBU R128, -14 LUFS, true peak -1 dB).
- **Bildirishnoma** — partiya tugaganda Windows bildirishnomasi; hammasi yuklangach kompyuterni uxlatish/o'chirish.
- **Fonda ishlash** — oyna yopilsa dastur soat yonida ishlashda davom etadi (musiqa va yuklashlar to'xtamaydi,
  xotira tejaladi); sozlamada o'chirsa bo'ladi. Mini-pleer: ekran burchagida doim ustida turadigan kichik oyna.
- **Ko'rinish** — tungi va kunduzgi mavzu, o'lchamlar oynaga moslashadi, yon panel yig'iladi.
- **Muammo haqida xabar** — dastur ichidan matn yuborish (xohlasangiz `error.log`, rasm va aloqa bilan); internet
  bo'lmasa keyin yuboriladi. "Nima yangi" oynasi yangilanishdan keyin o'zgarishlarni ko'rsatadi.
- **Yangilanish** — dastur o'zini yangilaydi (faqat o'zgargan fayllar yuklanadi), yt-dlp har 24 soatda jim
  tekshiriladi va yangilanadi.

## Sozlamalar

Papka, til (o'zbek/rus), mavzu (tungi/kunduzgi), MP3 sifati, parallel yuklashlar soni, tezlik chegarasi, fayl
bor bo'lsa nima qilish, "Ochilganda davom ettirish", "Ovozni tenglash", "Bildirishnoma", "Windows bilan birga
ishga tushish", fonda ishlash, kirill→lotin, standart holatlar (ZIP, tartib raqami) va:

- **YouTube hisobi** — "Kirish" bosilsa o'z brauzeringiz (Chrome, Edge, Firefox, Brave, Opera, Yandex, Vivaldi)
  ochiladi, bir marta kirasiz — yuklovchi va musiqa pleeri shu hisobdan foydalanadi. Qo'shimcha: cookies.txt
  fayli yoki brauzer kukilari.
- **Xatolar jurnali** — muammo bo'lsa `error.log` ni bir tugma bilan topib, yuborish mumkin.
- **Tozalash** — kesh, tashlab ketilgan chala yuklashlar, eski yangilanish fayllari va `%TEMP%`
  qoldiqlari: papkasi, hajmi va o'chirish tugmasi (yuklangan fayllar, sozlamalar, tarix, hisob o'chmaydi).
- yt-dlp ni qo'lda yangilash, dastur yangilanishini tekshirish.

Fayllar: `Musiqa\YuklaPro\<Artist>\Artist - Qo'shiq.mp3` yoki `Musiqa\YuklaPro\<Artist>.zip`.
Sozlamalar, tarix va jurnal: `%APPDATA%\YuklaPro\`.

## O'rnatish

Relizlar: https://github.com/amanbayoff/YuklaPro/releases (yopiq repo — faqat ruxsati borlar ko'radi).

- `YuklaPro-Setup-<versiya>.exe` — o'rnatuvchi (tavsiya etiladi): tez ochiladi.
- `YuklaPro-Portable.exe` — ko'chma bitta fayl, o'rnatish shart emas, lekin har ochilishda butun dasturni
  `%TEMP%` ga ochadi, shuning uchun sekinroq.

O'rnatilgan dastur keyingi versiyalarni o'zi topadi va faqat o'zgargan qismini yuklaydi.

## YouTube ishlamay qolsa

YouTube tez-tez o'zgaradi. Yuklash "Sign in to confirm", "nsig", "HTTP 403" yoki "Requested format is not
available" xatosini bersa, yuqorida "Yangilash" taklifi chiqadi; yangi yt-dlp `%APPDATA%\YuklaPro\ytdlp\` ga
tushadi va "Qayta ishga tushirish" dan keyin ishlaydi. Qo'lda: Sozlamalar → "Hozir yangilash".

Ko'p yuklashda YouTube "HTTP 429" desa, ilova bir vaqtdagi yuklashlarni kamaytiradi, kutadi va 3 martagacha
qayta urinadi. "Bot emasligingizni tasdiqlang" yoki "kirish kerak" desa — Sozlamalar → "YouTube hisobi" orqali
kiring.

## .exe yig'ish (Windows 10/11)

1. [Python 3.11+](https://www.python.org/downloads/) o'rnating ("Add python.exe to PATH" ni belgilang).
2. `build.bat` ni ishga tushiring: kutubxonalar, ffmpeg (`tools\fetch_ffmpeg.ps1`, "shared" yig'ma) va `deno.exe`
   ni `bin\` ga yuklaydi va PyInstaller bilan yig'adi (5–10 daqiqa, internet kerak). Natija:
   - `dist\YuklaPro-Setup-<versiya>.exe` — o'rnatuvchi ([Inno Setup 6](https://jrsoftware.org/isdl.php);
     bo'lmasa `build.bat` `winget` bilan o'rnatadi; skript: `installer.iss`);
   - `dist\YuklaPro-Portable.exe` — ko'chma fayl;
   - `dist\YuklaPro\` — o'rnatuvchi ichiga kiradigan papka.

Tekshirish: `YuklaPro.exe --selftest` — yonida `selftest.txt` paydo bo'ladi (yt-dlp, ffmpeg, MP3 kodlash,
onlayn pleer), oxirida `NATIJA: OK`.

Toza kompyuterda: [Git](https://git-scm.com/download/win) va Python o'rnating,
`git clone https://github.com/amanbayoff/YuklaPro.git`, `cd YuklaPro`, `build.bat`.

## Yangi versiyani chiqarish

1. `app\paths.py` (APP_VERSION) va `installer.iss` (AppVersion) da versiyani oshiring.
2. `CHANGELOG.md` va `CHANGELOG.ru.md` ga yangi versiya bo'limini yozing — GitHub Release tavsifi (`CHANGELOG.md`) va "Nima yangi"
   oynasi shulardan olinadi.
3. `main` ga push qiling. GitHub Actions "Release" o'zi ishga tushadi: Windows serverda yig'adi, selftest qiladi
   va `v<versiya>` relizini yaratadi (Setup, Portable, eski versiyalar uchun yangilanish patch'lari, `update.json`,
   `SHA256SUMS.txt`). Qo'lda: Actions → "Release" → "Run workflow".

## Dasturchilar uchun

```
python -m venv .venv && .venv\Scripts\activate
pip install -r requirements.txt pytest
python main.py
python -m pytest tests -q          # mantiq, navbat, ⏸/▶, internet, tenglash, onlayn pleer
python tests\smoke_ui.py shots     # interfeys (soxta ma'lumot bilan) + skrinshotlar
python tests\real\rt_kill.py       # haqiqiy jarayon sinovlari (tests\real\README.md)
```

Tuzilma:
- `app/` — mantiq: `ytm.py` (YouTube Music), `downloader.py` (navbat, MP3, teglar, ZIP), `media.py` (video va
  havolalar), `queue_store.py`, `selfupdate.py` (dastur yangilanishi), `updater.py` (yt-dlp), `browser_login.py`
  (YouTube'ga kirish), `stream.py` (onlayn oqim), `cleanup.py`, `errors.py`, `i18n.py` (o'zbek/rus matnlar)...
- `ui/` — PySide6 interfeys: `main_window.py`, `player.py` (pastki pleer), `stream_audio.py` (uning
  dvigateli), `mediakeys.py`, `settings_page.py`, `downloads_page.py`...
- `tools/` — yig'ish va reliz skriptlari.
- `tests/` — sinovlar. Versiyalar tarixi: `CHANGELOG.md`.

Eslatma: faqat o'zingiz huquqiga ega bo'lgan yoki shaxsiy foydalanishga ruxsat etilgan kontentni yuklang.

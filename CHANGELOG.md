# O'zgarishlar tarixi

Har versiya uchun foydalanuvchiga tushunarli tilda yoziladi. GitHub Release tavsifi shu fayldan avtomatik olinadi
(`tools/release_notes.py`): yangi versiya chiqqanda ham, bu fayl o'zgarganda (eski relizlar ham yangilanadi).
Format: `## <versiya> — <sana>`, ostida `### Yangi`, `### Tuzatildi`, `### O'zgardi` va qisqa bandlar.

## 2.0.0 — 2026-12-24

### Yangi
- **Butunlay yangi ko'rinish.** Hamma sahifa va oynalar qaytadan bezaldi: tungi va kunduzgi mavzu, ixcham
  ro'yxatlar, bir ekranga ko'proq qo'shiq sig'adi, kichik oynada ham hamma tugma qo'l ostida.
- **Qo'shiqni yuklab olmasdan tinglash tezlashdi.** Pleer endi brauzersiz ishlaydi: qo'shiq tez ochiladi, xotira
  ancha kam sarflanadi, kompyuterga hech narsa saqlanmaydi.
- **Pleerda "Yuklab olish" tugmasi.** Eshitib ko'rib, yoqsa bir bosishda MP3 qilib oling.
- **Trendlar har davlatniki.** O'zbekiston, Qozog'iston va Rossiya endi o'zining haqiqiy ro'yxatini ko'rsatadi (20 tagacha
  qo'shiq). Yonidagi 🔄 tugmasi ro'yxatni darhol yangilaydi.

### Yaxshilandi
- **Dastur ancha kichraydi:** o'rnatuvchi va o'rnatilgan hajm qariyb ikki baravar kam.
- **Ko'p qo'shiq yuklash tezroq:** bittasi MP3 ga aylanayotganda keyingisi allaqachon yuklanadi.
- **Havolalar tahlili** boshqa sahifalarni deyarli kutdirmaydi, tahlil qilingan YouTube videosi yuklashda ikkinchi marta
  tekshirilmaydi.

### Tuzatildi
- **O'chirilgan qo'shiq "yuklab olindi" bo'lib qolardi va qayta yuklanmasdi.** Endi "avval yuklangan, fayl yo'q" deb
  ko'rinadi va odatdagidek yuklanadi. Fayl joyida bo'lsa, dastur "Qayta yuklansinmi?" deb so'raydi.
- Pleerda vaqt chizig'ini bosish qo'shiqni siljitmasdi.
- ZIP yasalmay qolsa (masalan diskda joy tugasa), xabar chiqmasdi. Endi xabar chiqadi, "Qayta urinish" qo'shiqlarni qayta
  yuklamay faqat ZIP yasaydi.
- Nomi bir xil chiqqan turli qo'shiqlar va videolar bir-birining o'rnini bosib ketardi (dastur qayta ochilgandan keyin ham).
- Artistlar va albomlar qatoridagi ‹ › tugmalari ishlamasdi. Endi qatorni sichqoncha g'ildiragi bilan ham surish mumkin.
- Artist sahifasida ba'zi albomlar bosilganda bo'sh yoki chala ochilardi.
- Instagram kabi saytlar akkaunt so'raganda dastur YouTube hisobiga kirishni taklif qilardi.
- To'xtatilgan qo'shiqni davom ettirganda boshqa yuklash tugashini kutib qolardi.
- "Hammasi yuklangach o'chirish" hisobi paytida yangi yuklash qo'shilsa ham kompyuter o'chib qolardi.
- Yosh cheklovi, diskda joy tugashi va VPN orqali ulanishda noto'g'ri xabarlar chiqardi.
- Sozlama, tarix yoki navbat fayli buzilsa, dastur ochilmay qolishi mumkin edi.
- Uzoq ishlaganda xotira asta-sekin ko'payib borardi, shuningdek yana ko'plab mayda xatolar.

### O'zgardi
- **"YouTube" va "Brauzer" bo'limlari olib tashlandi** (ular bilan birga xatcho'plar, brauzer tarixi, kichik oynadagi video va
  reklama sozlamalari). YouTube videolarini "Havoladan yuklash" orqali yuklab olasiz. Sozlamalardagi
  "YouTube'ga kirish" avvalgidek ishlaydi.
- Trendlarda "Ko'proq ko'rsatish" tugmasi olib tashlandi.

## 1.8.0 — 2026-12-08

### Yangi
- **"Brauzer" bo'limi.** Dastur ichida oddiy brauzer: istalgan saytni oching yoki yuqoridagi satrdan qidiring.
  Kirishlar YouTube bo'limi bilan umumiy. Saytdan yuklangan oddiy fayllar (pdf, zip, rasm...) yuklash papkasiga
  tushadi va "Yuklashlar" bo'limida ko'rinadi. Reklama bloklash bu yerda ham ishlaydi.
- **Yorliqlar.** "+" tugmasi bilan yangi yorliq ochiladi (20 tagacha), yangi oynada ochiladigan havolalar ham
  yangi yorliqda. Uzoq vaqt ochilmagan yorliqlar xotirani tejash uchun uxlatiladi va tanlanganda uyg'onadi.
- **Xatcho'plar.** ☆ tugmasi sahifani xatcho'plarga qo'shadi. Yangi yorliqda xatcho'plar plitka ko'rinishida
  chiqadi: bosing - ochiladi, plitkalarni surish va o'chirish mumkin.
- **Kichik oynada video (PiP).** YouTube videosi o'ynayotganda manzil satri yonidagi tugma videoni kichik, doim
  boshqa oynalar ustida turadigan oynaga chiqaradi. "Sahifaga qaytish" bosilsa, video sahifada o'sha joydan davom etadi.
- **Sozlamalar → Brauzer**: brauzer bosh sahifasi, qidiruv tizimi (Google, Yandex, DuckDuckGo), kukilar, kesh va
  tarixni tozalash.

### Yaxshilandi
- **"Yuklab olish" tugmasi** faqat yuklab olsa bo'ladigan video bor sahifada faol bo'ladi.
- **Tezlik chegarasi** o'zgartirilsa, ishlayotgan yuklashlarga ham darhol qo'llanadi.
- **Sarlavha tugmalari**: YouTube va Brauzer bo'limlarida faqat "Yig'ish", boshqa bo'limlarda (pleerda qo'shiq
  bo'lsa) uning o'rnida "Mini-pleer" tugmasi.
- **Mini-pleer kamroq resurs oladi**: u ochilganda brauzer sahifalari uxlatiladi, musiqa esa o'ynayveradi.
- **Internet uzilsa** sahifa o'rnida tushunarli xabar va "Qayta urinish" tugmasi chiqadi; internet qaytishi bilan
  sahifa o'zi qayta ochiladi. Sahifa ishdan chiqsa ham shunday xabar ko'rsatiladi.

### Tuzatildi
- **Musiqa pleeri YouTube xatosida cheksiz qayta yuklanardi.** Endi bitta qo'shiqqa 3 marta urinadi, bo'lmasa
  keyingi qo'shiqqa o'tadi.
- Kamdan-kam chiqadigan "object already deleted" xatosi (error.log'da) tuzatildi.
- **YouTube bo'limi internet uzilib qaytgandan keyin qotib qolardi.** Endi o'zi tiklanadi.

### O'zgardi
- **"YouTube Music" bo'limi olib tashlandi.** Bosh sahifadagi trenddagi qo'shiqlar va pleer avvalgidek ishlaydi.

## 1.7.0 — 2026-12-08

### Yangi
- **Mini-pleer.** Musiqa o'ynayotganda oyna sarlavhasidagi tugma dasturni kichik oynaga aylantiradi: u ekranning
  o'ng pastida boshqa oynalar ustida turadi. Unda qo'shiq nomi, ijrochi va ⏮ ⏯ ⏭ ⏹ tugmalari bor; oynani
  sichqoncha bilan surish mumkin, ikki marta bossangiz yoki "To'liq oynani ochish" tugmasini bossangiz to'liq oyna qaytadi.
- **YouTube Music pastki pleerda.** YouTube Music bo'limida o'ynayotgan qo'shiq pastki pleerda ko'rinadi: nomi,
  ijrochisi, muqovasi va vaqti. Pauza, oldingi/keyingi qo'shiq, siljitish va ovozni shu yerdan boshqarish mumkin.
- **Bir vaqtda faqat bitta ovoz.** YouTube, YouTube Music yoki dastur pleerida biror narsa o'ynay boshlasa,
  qolganlari pauza qilinadi. Pauza qilingani o'zidan davom etib ketmaydi. Bosh sahifadagi video oldindan
  ko'rishlari musiqani to'xtatmaydi.
- **"Ko'proq ko'rsatish"**: Bosh sahifada "Trenddagi qo'shiqlar" ostida tugma - har bosganda yana 20 ta yangi
  qo'shiq qo'shiladi, takrorlanmaydi va ro'yxat tugab qolmaydi.
- **Yon panel belgilari.** ☰ bilan yon panel yig'ilganda endi butunlay yashirinmaydi - faqat belgilardan iborat
  tor ustun qoladi (sichqonchani olib borsangiz bo'lim nomi chiqadi). Holat eslab qolinadi.

### Tuzatildi
- **YouTube yoki YouTube Music'da Google hisobiga kirishga urinilganda dastur yopilib qolardi.** Endi dastur
  yiqilmaydi: Sozlamalar ochiladi, kirishni u yerdagi "YouTube'ga kirish" tugmasi orqali qilasiz.
- **Sozlamalarda "YouTube'ga kirish" va "Chiqish" tugmalari birga ko'rinardi.** Endi hisobga kirilgan bo'lsa
  faqat "Chiqish", kirilmagan bo'lsa faqat "YouTube'ga kirish" ko'rsatiladi.
- Fon rejimida YouTube Music uxlatilganda pastki pleer "o'ynayapti" holatida qotib qolmaydi.

### O'zgardi
- **Moslashuvchan oyna.** Oyna kichraytirilsa yoki kattalashtirilsa, hamma narsa o'lchamga moslashadi -
  sahifani pastga aylantirish shart emas, kichik ekranlarda ham hamma tugmalar ko'rinadi.
- **Sozlamalar yorliqlarga bo'lindi** (6 ta bo'lim) - kerakli sozlamani topish osonroq.

## 1.6.2 — 2026-12-08

### Yangi
- **"Nima yangi" oynasi.** Dastur yangilangandan keyin birinchi ochilishda shu versiyada nima o'zgargani
  ko'rsatiladi (bir necha versiya o'tkazib yuborilgan bo'lsa - hammasi). Keyin ham Sozlamalar → "Nima yangi"
  orqali ochish mumkin. Rus tilida ham bor.
- **"Dastur haqida" oynasi**: versiya, muallif va Telegram, Instagram, TikTok sahifalari. Chap yuqoridagi
  YuklaPro belgisini yoki Sozlamalardagi tugmani bosing.
- **YouTube Music bo'limi**: music.youtube.com dastur ichida. Qo'shiq ochilgan bo'lsa "Yuklab olish" tugmasi
  o'sha qo'shiqni yuklaydi. Yuqoridagi qidiruv shu bo'limda YouTube Music'da qidiradi.
- **Yon panelni yashirish**: yuqori chapdagi ☰ tugmasi bilan. Ochish uchun oynaning chap chetidan o'ngga
  suring, yopish uchun panelni chapga suring (sichqoncha, sensorli ekran yoki touchpad). Holat eslab qolinadi.
- **Yuklanish belgisi**: ichki brauzerda sahifa ochilayotganda foiz bilan aylanuvchi belgi va ingichka chiziq,
  bo'limlarda "Yuklanmoqda…" yonida va pleerda muqova ustida.
- **Butun ekranda video** paytida brauzerning manzil va "Yuklab olish" paneli yashirinadi. Sichqonchani ekran
  yuqorisiga olib borsangiz chiqadi va ~2 soniyadan keyin yana yashirinadi.
- **"Muammo haqida xabar"ga rasm** (3 tagacha: fayldan yoki dastur oynasining rasmi) va ixtiyoriy telefon raqami
  yoki e-pochta qo'shish mumkin - javob kerak bo'lsa bog'lanamiz.

### Tuzatildi
- **Pleerda "Nimadir xato ketdi"** chiqib qolsa, endi boshqa manbaga darhol o'tiladi, qayta urinishlar oralig'i
  uzaytirildi, oxirgi urinish reklama bloklovchisiz qilinadi. YouTube hisobiga kirilmagan bo'lsa, xato yonida
  kirish maslahati ko'rsatiladi.
- **Yangilanish "fayl band" deb qo'llanmay qolishi** (WinError 32): endi dasturning boshqa jarayonlari yopilishi
  kutiladi (1 daqiqagacha). Baribir bo'lmasa, yuqorida "Qayta urinish" tugmasi chiqadi - yuklab olingan
  yangilanish qayta yuklanmaydi.
- Xatolar jurnalida (error.log) har qatorda dastur versiyasi va har ochilishda ajratuvchi qator - xabar
  yuborganingizda muammoni tezroq topish uchun.

## 1.6.1 — 2026-12-07

### Tuzatildi
- **"Muammo haqida xabar" endi haqiqatan yuboriladi.** 1.6.0 da yuborilgan xabarlar kompyuterda saqlanib turgan
  edi - yangilangandan keyin ular ham o'zi yuboriladi (dastur ochilgandan taxminan 20 soniya o'tib).

## 1.6.0 — 2026-12-07

### Yangi
- **"Muammo haqida xabar" tugmasi** (yuqorida va tray menyusida). Nima ishlamay qolganini yozib yuborishingiz
  yoki "error.log bilan yuborish" tugmasi bilan xatolar jurnalini ham qo'shishingiz mumkin. "Ism" maydoni
  kompyuter nomi bilan to'ldirilgan bo'ladi, uni o'z ismingizga almashtirish mumkin. Jurnaldagi shaxsiy
  ma'lumotlar (foydalanuvchi nomi, kukilar, tokenlar, e-pochta) yuborishdan oldin olib tashlanadi. Internet
  bo'lmasa xabar saqlanadi va keyin o'zi yuboriladi. Xabarlar keyingi yangilanishlarda tuzatish uchun ishlatiladi.
- **Dastur fonda ishlaydi.** Oynani yopsangiz, dastur soat yonidagi belgiga o'tadi: musiqa o'ynashda, yuklashlar
  davom etadi. Belgini bossangiz oyna qaytadi. Fonda dastur kam xotira ishlatadi: YouTube bo'limi uxlatiladi,
  rasmlar xotiradan bo'shatiladi, ustuvorlik pasaytiriladi; musiqa bir daqiqadan ko'p pauzada tursa, pleer ham
  bo'shatiladi (▶ bosilsa o'sha joydan davom etadi). Windows bilan birga ishga tushganda faqat belgi chiqadi.
- **"Dasturdan chiqish" tugmasi** (yuqori o'ngda ⏻ va tray menyusida): dasturni to'liq yopadi, fonda hech narsa
  qolmaydi. Yuklashlar ketayotgan bo'lsa so'raydi; navbat saqlanadi va keyingi ochilishda davom etadi.
- Fonda ishlashni **Sozlamalar → "Yopganda fonda ishlash"** orqali o'chirish mumkin. Shunda oynani yopish
  dasturni avvalgidek to'liq yopadi.
- **Top 100**: Bosh sahifada har bir davlat uchun 100 tagacha qo'shiq. Chartning o'zi qisqa bo'lsa, ommabop
  "Top 100" playlistlari bilan to'ldiriladi.
- **Trenddagi qo'shiqlar**: hozir trendda bo'lgan va yangi chiqqan qo'shiqlar, har bir davlat uchun 40 tagacha.

### O'zgardi
- Dastur fonda ishlayotganda uni qayta ochsangiz, ikkinchi nusxa ishga tushmaydi, mavjud oyna ochiladi.

## 1.5.1 — 2026-12-07

### Tuzatildi
- **Musiqa YouTube bo'limiga o'tganda to'xtab qolmaydi.** Fonda o'ynab turadi va faqat YouTube'da video ovoz bilan
  o'ynay boshlaganda pauza bo'ladi. Videoni yopsangiz, pauza qilsangiz yoki bo'limdan chiqsangiz, musiqa o'zi
  davom etadi (o'zingiz pauza qilgan musiqa o'zi yoqilmaydi). YouTube bo'limida turib ▶ bosish ham ishlaydi -
  bunda video to'xtaydi.
- **Musiqa pleeri uzilmaydi.** Qo'shiq music.youtube.com orqali ijro etiladi (ishlamasa youtube.com orqali).
  O'yin qotib qolsa yoki xato chiqsa, qo'shiq o'sha joyidan qayta ochiladi ("Qayta ulanmoqda…"); internet
  uzilsa "Internet kutilmoqda…" chiqadi va internet qaytgach o'zi davom etadi. Baribir ochilmasa - keyingi
  qo'shiqqa o'tiladi. Keyingi qo'shiq oldindan tayyorlanadi - qo'shiqlar orasida pauza yo'q.

### Yangi
- **Ichki brauzerda o'z hisobingiz.** "Sozlamalar → YouTube hisobi" orqali kirsangiz, YouTube bo'limi va musiqa
  pleeri ham shu hisob bilan ochiladi (obunalar, tavsiyalar, Premium). Brauzerdagi "Kirish" bosilsa, Google
  kirish sahifasi o'rniga shu sozlama ochiladi (Google ichki brauzerda kirishga ruxsat bermaydi). Hisobdan
  chiqsangiz, brauzerdan ham chiqiladi.
- **Reklamani bloklash** (standart yoqiq, Sozlamalarda o'chirsa bo'ladi): sahifadagi reklamalar yashiriladi,
  video reklama ovozsiz o'tkazib yuboriladi. YouTube o'zgarsa vaqtincha ishlamay qolishi mumkin.
- **SponsorBlock**: videolardagi homiylik reklamasi, "obuna bo'ling" qismlari va kliplardagi musiqasiz joylar
  o'tkazib yuboriladi - ham YouTube bo'limida, ham musiqa pleerida. Qaysi qismlar o'tkazilishi Sozlamalarda
  tanlanadi.
- **Klaviaturadagi media tugmalari** (▶︎⏸, ⏭, ⏮) musiqani boshqaradi - dastur kichraytirilgan bo'lsa ham.
- **Tray menyusi**: soat yonidagi YuklaPro belgisini o'ng tugma bilan bossangiz - qo'shiq nomi, ijro/pauza,
  keyingi/oldingi qo'shiq.
- **Oxirgi qo'shiq eslab qolinadi**: dastur qayta ochilganda pleerda turadi, ▶ bosilsa o'sha joyidan davom etadi.
- **"Sozlamalar → Xatolar jurnali"**: muammo bo'lsa, jurnal faylini bir tugma bilan topib, yuborish mumkin.

## 1.5.0 — 2026-12-07

### O'zgardi
- **"YouTube" bo'limi endi dastur ichidagi brauzer.** Ichida haqiqiy youtube.com ochiladi: qidiruv, tavsiyalar,
  video ko'rish (butun ekran ham) - hammasi Chrome'dagidek ishlaydi, "Не удалось воспроизвести медиа" xatosi yo'q.
  Tepada: orqaga/oldinga, yangilash, bosh sahifa, manzil satri (TikTok, Instagram havolasini ham ochish mumkin)
  va **"Yuklab olish"** tugmasi - ochiq turgan videoni tanlangan formatda (MP4 sifati, MP3, M4A) navbatga qo'shadi.
  "Boshqa formatlar va pleylist…" - "Havoladan yuklash" sahifasida batafsil.
- **Musiqa pleeri ham brauzer orqali ishlaydi** (pastdagi panel o'zgarmadi): qo'shiq ko'rinmaydigan YouTube
  sahifasida ijro etiladi, ▶/⏸, oldingi/keyingi, vaqt chizig'i va ovoz ishlaydi. Reklama chiqsa "Reklama…" deb
  yoziladi va o'tkazib yuborish mumkin bo'lishi bilan o'tkaziladi.
- Video va musiqa bir vaqtda eshitilmaydi: biri boshlansa, ikkinchisi to'xtaydi. YouTube bo'limidan chiqilganda
  video to'xtaydi.
- Brauzer faqat YouTube bo'limi yoki musiqa birinchi ochilganda ishga tushadi - dastur ochilishi sekinlashmaydi.
  Brauzer keshi "Sozlamalar → Tozalash" da ko'rinadi (YouTube'ga kirish o'chmaydi).
- Dastur hajmi kattalashdi (ichida brauzer dvigateli bor), eski video pleer va "Oqim ochilmasa" sozlamasi olib
  tashlandi.

## 1.4.5 — 2026-12-07

### O'zgardi
- **Video va musiqa endi keshga yuklanmasdan, darhol oqim orqali ochiladi.** Avval Windows'da oqim ochilmay
  qolar va dastur butun videoni keshga yuklab, keyin ko'rsatardi (uzoq kutish). Endi dastur ichidagi oqim
  serveri videoni bo'lak-bo'lak uzatadi: ko'rish bir necha soniyada boshlanadi, oldinga-orqaga o'tkazish ishlaydi.
- **Oqim baribir ochilmasa** "Keshga yuklab ko'rsatilsinmi?" deb so'raladi ("Eslab qolish" belgisi bilan).
  Sozlamalar → "Oqim ochilmasa": so'rash (standart), so'ramasdan keshga yuklash yoki faqat xatoni ko'rsatish.
  Oqim nega ochilmagani error.log ga yoziladi.

## 1.4.4 — 2026-12-07

### Yangi
- **Sozlamalar → Tozalash**: dastur yig'ib qoldirgan keraksiz fayllarni o'chirish. Har biri uchun qaysi papkada
  turgani (bosilsa papka ochiladi), qancha joy egallagani va "O'chirish" tugmasi; pastda jami hajm va
  "Hammasini tozalash". Tozalanadi: kesh (muqovalar, oldindan ko'rish, vaqtinchalik ish fayllari), tashlab ketilgan
  chala yuklashlar, eski yangilanish fayllari, portable versiya kutilmaganda yopilganda %TEMP% da qolgan
  ~400 MB lik papkalar. Yuklangan musiqa va videolar, sozlamalar, tarix, YouTube'ga kirish va navbatdagi
  chala yuklashlar o'chirilmaydi.

### Tuzatildi
- **Video fonda o'zi o'ynab qolardi**: video hali yuklanayotganda orqaga qaytilsa yoki boshqa sahifaga o'tilsa,
  yuklash tugagach u ko'rinmaydigan joyda o'ynab ketardi (ovozi eshitilardi, lekin pleer ko'rinmasdi). Endi video
  faqat tayyorlab qo'yiladi; sahifaga qaytib ▶ bosilsa davom etadi. Pastdagi pleerda musiqa yoqilganda ham shunday.

## 1.4.3 — 2026-12-07

### Tuzatildi
- **Dastur ichidan yangilanish o'rnatilmasdi**: "Qayta ishga tushirish"dan keyin dastur eski versiyada qolardi
  (ishlab turgan dastur o'z fayllaridan birini band qilib turgani uchun). Endi fayllar dastur to'liq yopilgach
  almashtiriladi, xato bo'lsa eski versiya buzilmasdan qoladi.
  1.4.2 va undan eski versiyalardan bu safar to'liq o'rnatuvchi yuklanadi (~130 MB), keyingi yangilanishlar yana kichik.
- Til yoki mavzu almashtirilgach qo'shiq tayyorlanib bo'lganda yuz beradigan ichki xato.

## 1.4.2 — 2026-12-07

### Yangi
- **Yuklashlarda hajm, tezlik va qolgan vaqt**: har bir fayl qatorida "12.3 / 27.5 MB · 2.4 MB/s · 0:07 qoldi",
  tayyor fayllarda hajmi; partiya kartasida umumiy hajm, tezlik va taxminiy qolgan vaqt. Qo'shiq, video, audio va
  rasm - hammasida ishlaydi.
- **Saralash** (Navbat va Tarix): avval yangilari, avval eskilari, hajmi kattasi yoki kichigi avval, nomi bo'yicha.
  Tanlov eslab qolinadi. Tarixda "Hajmi" ustuni qo'shildi.

### Tuzatildi
- Tugagan fayllar qatorida keraksiz ⏸ tugmasi qayta paydo bo'lib qolardi.

## 1.4.1 — 2026-12-07

### Tuzatildi
- Qo'shiqni tinglash yoki videoni ochishda bir necha soniya **"Не удалось воспроизвести: media" / "Не удалось
  открыть видео"** yozuvi chiqib, keyin o'zi ishlab ketardi. Endi bu vaqtda "Tayyorlanmoqda…" ko'rinadi, xato
  faqat haqiqatan ochib bo'lmasa chiqadi.

### O'zgardi
- **O'z oyna ramkasi**: Windows'ning oddiy sarlavha chizig'i o'rniga dastur uslubidagi yig'ish / yoyish / yopish
  tugmalari. Oynani yuqori bo'sh joydan sudrash, ikki marta bosib yoyish, chetlaridan o'lchamini o'zgartirish va
  ekran chetiga yopishtirish (Snap) ishlaydi; Windows 11 da burchaklar yumaloq.

## 1.4.0 — 2026-12-07

### O'zgardi
- **Dastur nomi endi YuklaPro** va yangi ikonka. Sozlamalar, navbat, tarix va yuklangan fayllar joyida qoladi
  (eski papkalar avtomatik ko'chiriladi). Bu yangilanish bir marta to'liq o'rnatuvchi bilan keladi (~130 MB),
  keyingilari yana kichik bo'ladi.

### Yangi
- **"YouTube'ga kirish"** (Sozlamalar → YouTube hisobi): yopiq, yosh cheklovli yoki faqat obunachilar uchun
  videolarni yuklash uchun. Tugma bosilganda kompyuteringizdagi brauzer ochiladi:
  - **Firefox**: unda YouTube'ga kirgan bo'lsangiz, hech narsa qilish shart emas — kukilar darhol olinadi.
  - **Chrome, Edge, Brave, Opera, Yandex**: brauzer YuklaPro uchun alohida oynada ochiladi, unda bir marta Google
    hisobingizga kirasiz — dastur kukilarni o'zi oladi va oynani yopadi.
  cookies.txt faylini qo'lda tayyorlash endi shart emas (xohlasangiz, "Qo'shimcha" bo'limida qoldi).
- Yopiq video yuklanmasa, yuqoridagi panelda **"YouTube'ga kirish"** tugmasi chiqadi.

### Ma'lum cheklovlar
- Google ba'zan boshqariladigan brauzer oynasida kirishni rad etishi mumkin. Shunda Firefox'ni tanlang yoki
  cookies.txt faylidan foydalaning.

## 1.3.1 — 2026-12-07

### Tuzatildi
- Dastur endi **kukilarni (cookies.txt) behuda so'ramaydi**. Avval YouTube "bot emasligingizni tasdiqlang" desa yoki
  boshqa xato bo'lsa ham "kukilarni tanlang" deb chiqardi — endi bunday hollarda "biroz kutib qayta urinib ko'ring
  yoki yt-dlp ni yangilang" deyiladi.
- Kukilar faqat haqiqatan kerak bo'lganda so'raladi: video yopiq, yosh cheklovli yoki faqat kanal obunachilari
  uchun bo'lsa. Shunda yuqorida "Kukilarni ulash" tugmasi chiqadi va to'g'ridan-to'g'ri kerakli sozlamaga olib boradi.

## 1.3.0 — 2026-12-07

### Yangi
- **Dastur o'zini yangilaydi** (Sozlamalar → "Dastur yangilanishi"): yangi versiya bor-yo'qligini tekshiradi
  (avtomatik, kuniga bir marta yoki "Yangilanishni tekshirish" tugmasi). Butun dastur emas, **faqat o'zgargan
  fayllar** yuklanadi — odatda bir necha MB. Yangilanish dastur qayta ishga tushirilganda (yoki yopilganda)
  o'rnatiladi; navbat va chala yuklashlar saqlanadi.
- Agar kichik yangilanish mos kelmasa (bir necha versiya o'tkazib yuborilgan, fayllar buzilgan yoki dastur
  administrator huquqi bilan o'rnatilgan), to'liq o'rnatuvchi o'zi yuklanadi va jim o'rnatiladi.
  Ko'chma (Portable) versiya yangi `.exe` ni to'liq yuklaydi.

### Ma'lum cheklovlar
- Kichik (faqat o'zgargan fayllar) yangilanish 1.3.0 dan keyingi versiyalardan boshlab ishlaydi. 1.2.0 va undan
  eskisidan 1.3.0 ga o'tish uchun o'rnatuvchini bir marta qo'lda yuklab oling.

## 1.2.0 — 2026-12-07

### Yangi
- **Tezlik chegarasi** (Sozlamalar): yuklash paytida internet boshqa ishlarga ham yetishi uchun — 512 KB/s dan
  10 MB/s gacha yoki cheklovsiz. Tezlik bir vaqtda ketayotgan yuklashlar orasida teng bo'linadi.
- **Fayl allaqachon bo'lsa** (Sozlamalar): o'tkazib yuborish, ustiga yozish yoki yangi nom bilan saqlash
  (`(2)`, `(3)`...). "Standart" avvalgidek: musiqa o'tkazib yuboriladi, video yangi nom bilan saqlanadi.
- **Hammasi yuklangach** (Sozlamalar): kompyuterni uxlatish yoki o'chirish. Navbat tugagach 60 soniya ogohlantirish
  chiqadi ("Hozir" / "Bekor qilish"). Tanlov bir martalik — dastur qayta ochilganda o'chadi. To'xtatilgan (⏸)
  yuklashlar bo'lsa ishlamaydi.

### Ma'lum cheklovlar
- Kompyuterni uxlatish/o'chirish Windows'da qo'lda hali sinalmagan — birinchi marta ishlatishdan oldin ochiq
  ishlaringizni saqlang.

## 1.1.2 — 2026-12-07

### Yangi
- **"Yuklashlar" sahifasida yuklash papkasi** ko'rinadi va **"Papkani o'zgartirish…"** tugmasi bor (Sozlamalardagi
  papka bilan bir xil, biri o'zgarsa ikkinchisi ham yangilanadi).

### O'zgardi
- Relizlar endi GitHub'ning o'zida yig'iladi va tekshiriladi (selftest).

## 1.1.1 — 1.1.0 bilan birga (1.1.0 alohida chiqmagan)

### Yangi (1.1.0)
- **Navbat yo'qolmaydi:** dastur yopilsa, majburan o'chirilsa yoki kompyuter o'chsa, yuklashlar qolgan joyidan
  davom etadi.
- **⏸/▶** har bir yuklash uchun, "Hammasini to'xtatish / davom ettirish".
- **"Internet kutilmoqda":** aloqa uzilsa xato bermaydi, qaytgach o'zi davom etadi (uyqu rejimidan keyin ham).
- **Ovozni tenglash:** barcha audio bir xil balandlikda (-14 LUFS), bitreyt, teg va muqova saqlanadi.
- **Windows bildirishnomasi:** partiya tugaganda ("Bojalar: 12 ta tayyor").
- **Windows bilan birga ishga tushish** (ixtiyoriy).
- yt-dlp har 24 soatda jim yangilanadi, YouTube o'zgarsa "Yangilash" taklif qilinadi.

### Tuzatildi (1.1.1)
- Brave/Chrome/Edge kukilari Windows'da shifrlangan va o'qilmaydi — endi **cookies.txt fayli** tanlanadi,
  "Tekshirish" tugmasi va tushunarli xato xabari bor.

### Ma'lum cheklovlar
- Brave/Chrome/Edge'ni "Brauzer cookie'lari" da tanlash ishlamaydi — cookies.txt yoki Firefox ishlating.
- Faqat o'zingiz huquqiga ega bo'lgan yoki shaxsiy foydalanishga ruxsat etilgan kontentni yuklang.

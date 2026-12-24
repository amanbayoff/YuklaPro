# MusicYukla 1.1.0 — ish rejasi va holati

## Qayta boshlash bo'yicha ko'rsatma

Shu faylni va `git log --oneline -20` ni o'qi. `git status` da chala o'zgarish bo'lsa, tekshir
(testlar o'tadimi, band tugaganmi) va birinchi bajarilmagan (`[ ]` yoki `[~]`) banddan davom et.
Xotiraga tayanma: haqiqiy holat — shu fayl va git.

Belgilar: `[ ]` boshlanmagan, `[~]` jarayonda, `[x]` tugagan (testlar o'tgan, commit qilingan).

Qoidalar:
- Interfeys faqat o'zbek va rus tilida (`app\i18n.py`). Dizayn hozirgi uslubda, qorong'i va yorug' mavzuda.
- Har funksiyaga test. Har banddan keyin `python -m pytest tests` va `tests\smoke_ui.py`.
- Testlar o'tmagan kodni commit qilma. Ikki marta tuzalmasa: shu yerga "TO'XTADI: sabab" yoz va to'xta.
- Muhit: git `C:\Program Files\Git\cmd` da (PATH ga qo'shish kerak bo'lishi mumkin), Python venv `.venv`,
  yig'ish `build.bat`, to'liq tekshiruv skripti scratchpad'dagi `verify_build.ps1` (yo'qolgan bo'lsa — qayta yoz:
  build.bat -> `--selftest` (papka + portable) -> installerni `/VERYSILENT /CURRENTUSER /DIR=...` bilan o'rnatish ->
  o'rnatilgan selftest -> `unins000.exe /VERYSILENT`).

## Bandlar

- [x] 0. Saqlash tizimi: git (winget bilan o'rnatildi), .gitignore, "asos" commit, shu fayl.
- [x] 1. Navbatni saqlash (queue.json, atomik), ochilishda avtomatik davom (sozlama), chala fayllar
      `%LOCALAPPDATA%\MusicYukla\partial`, .part dan davom, eskirgan havola, MP3 qadamini alohida qayta bajarish,
      7 kundan eski chala fayllarni tozalash.
- [x] 2. ⏸/▶ har elementda, "Hammasini to'xtatish/davom ettirish", "Bekor qilish"; to'xtatishda .part qoladi,
      bekor qilishda o'chadi; to'xtatilgan holat queue.json da; YouTube cheklovi kutishida ham ⏸ ishlaydi.
- [x] 3. Internet uzilishi va uyqu: "Internet kutilmoqda" (15–30 s tekshiruv), urinishlar sarflanmaydi,
      haqiqiy xato avvalgidek "xato".
- [x] 4. yt-dlp'dan keyin qayta ishga tushirish: navbat saqlanadi, chalalar to'xtatiladi, keyin davom etadi.
- [x] 5. Windows bilan birga ishga tushish (HKCU Run, standart o'chiq, kichraytirilgan, uninstall'da o'chadi).
- [x] 6. Ovozni tenglash: loudnorm ikki o'tishli (-14 LUFS, TP -1 dB), faqat audio, bitrate/teg/muqova saqlanadi;
      sekinlashish va 3 qo'shiqda LUFS oldin -> keyin o'lchovi.
- [x] 7. Bildirishnoma: partiya tugaganda, oyna orqada bo'lsa Windows bildirishnomasi; bosilsa "Yuklashlar";
      oldinda bo'lsa ichki xabar; sozlamada o'chiriladi.
- [x] 8. Haqiqiy sinovlar: majburiy yopish (.part baytlari), internet uzilishi, ⏸/▶ + qayta ochish,
      qayta ishga tushirish, YouTube 10 qo'shiq yopib-ochish.
- [x] 9. Yakun: 1.1.0, README, to'liq tsikl (1.0 ustidan o'rnatish, sozlama/tarix saqlanishi), ochilish vaqti, hisobot.

- [x] 10. Kukilar: Brave/Chrome/Edge kukilari o'qilmaydi (App-Bound Encryption, "Failed to decrypt with DPAPI") ->
      "cookies.txt fayli" varianti, "Tekshirish" tugmasi, aniq xato xabari.

## Izohlar

### 0
Git kompyuterda yo'q edi: `winget install Git.Git` bilan o'rnatildi (2.56.1). Asos commit: f8c56fc.

### 1
Navbat `app\queue_store.py` (atomik yozish, fonda 0.3 s oraliq), `DownloadManager` qayta qurildi: har elementda
uid, o'z to'xtatish signali va sababi (pause/cancel/shutdown); yopilishda bekor qilinmaydi, "kutmoqda" bo'lib saqlanadi.
.part dan davom va "faqat konvertatsiya qayta" `tests\test_queue.py` da haqiqiy yt-dlp+ffmpeg+Range server bilan isbotlangan.
### 2
Yuklashlar sahifasida har qatorda ⏸/▶, alohida qatorda "Hammasini to'xtatish/davom ettirish/bekor qilish (tasdiq bilan)".
To'xtatilganlar queue.json da `pause`, qayta ochilganda o'zi boshlanmaydi; cheklov kutishida ⏸ 1 s ichida ishlaydi.
Yo'l-yo'lakay: uzun statistika (ZIP yo'li) kartani kengaytirib yuborardi - endi qatorga o'raladi.
### 3
`errors.is_network` tarmoqni haqiqiy xatodan ajratadi (HTTP kodi, "video unavailable" va h.k. hech qachon tarmoq emas).
"Internet kutilmoqda" (ST_NET): 15-30 s da host porti tekshiriladi, urinish sarflanmaydi, ⏸ ishlaydi; uyg'onish -
WM_POWERBROADCAST -> manager.wake(). Lokal server to'xtatib-qayta yoqilgan haqiqiy test: Range bilan davom etdi.
Uyquni o'zi haqiqiy sinalmadi (faqat wake() chaqiruvi testda).
### 4
`main.perform_restart`: avval `manager.shutdown()` (ishlayotganlar "kutmoqda" bo'lib saqlanadi, .part qoladi), keyin
`--resume` bilan yangi jarayon; u avtomatik davom o'chiq bo'lsa ham davom ettiradi, ⏸ qilinganlar to'xtatilgan qoladi.
Yangi jarayon ochilmasa `manager.reopen()` - yuklashlar shu jarayonda davom etadi.
### 5
`app\autostart.py` (HKCU Run, administratorsiz; `MUSICYUKLA_RUN_KEY` bilan testlar sinov kalitini ishlatadi), sozlama
standart o'chiq, ochilishda yo'l moslanadi. `--minimized` haqiqiy oynada IsIconic=True bilan tekshirildi.
installer.iss: `[Registry] ValueType: none; Flags: uninsdeletevalue` - uninstall'da o'chishi 9-bandda tekshiriladi.
Navbat davom etishi "Ochilganda davom ettirish" sozlamasiga bo'ysunadi (standart yoqilgan).
### 6
`encode_audio`: o'lchov `ebur128` (loudnorm o'lchovidan ~5x tez); kuchaytirish true peak'ni -1 dB dan oshirmasa
`volume` (loudnorm linear bilan bir xil), aks holda loudnorm o'z o'lchovi bilan. MP3/M4A/OPUS/FLAC/WAV, teglar va
muqova mutagen orqali; video'ga qo'llanmaydi; Opus `-vbr constrained` (bitreyt tanlanganida). Haqiqiy YouTube:
| qo'shiq | LUFS oldin -> keyin | TP keyin | konvertatsiya: oddiy -> tenglash bilan |
| Einaudi - Nuvole Bianche (tinch, 6 daq) | -22.2 -> -13.5 | -0.9 dB | 3.4 -> 16.4 s (dinamik loudnorm) |
| Bojalar - Boyvachcha | -10.2 -> -14.0 | -2.8 dB | 1.75 -> 2.48 s |
| Skrillex - Bangarang (baland) | -4.7 -> -14.0 | -3.6 dB | 2.12 -> 2.98 s |
Odatiy qo'shiqda +0.7-0.9 s (~10 s li yuklashga ~7%); tinch/cho'qqili yozuvlarda +13 s. Hammasi 320 kbps.
### 7
`ui\notifier.py` (QSystemTrayIcon.showMessage = Windows bildirishnomasi; bosish -> oyna oldinga + "Yuklashlar").
Faqat partiya to'liq tugaganda (to'xtatilganlari bo'lsa chiqmaydi), faqat joriy oyna; oyna oldinda -> ichki xabar.
Haqiqiy platformada tepsi mavjud va showMessage xatosiz; ekrandagi ko'rinishi va bosish qo'lda tekshirilmagan.
### 8
Skriptlar `tests\real\` da. Hammasi haqiqiy `main.py` jarayoni bilan (dev rejim, yig'ilgan .exe emas):
- Majburiy o'ldirish: .part 524 715 da o'ldirildi -> qayta ochilganda Range 524715- , 2-seansda 927 699 bayt (+8 KB tekshiruv), fayl 1 452 414.
- Internet: server o'chirildi -> ~32 s da "Internet kutilmoqda", 20 s xato bo'lmadi -> server qaytgach 12 s da Range 421669- bilan davom.
- ⏸/▶: ⏸ (30%) -> yopish -> qayta ochishda 12 s to'xtatilgan qoldi (serverga 0 so'rov) -> ▶ -> Range 619681- bilan tugadi.
- Qayta ishga tushirish: TOPILGAN XATO - yuklash ketayotganda "Chiqasizmi?" modal oynasi restartni to'sib qo'yardi; olib tashlandi.
  Keyin: eski jarayon ~1 s da chiqdi, 2 element wait + .part, yangi jarayon (auto_resume o'chiq) ikkalasini Range bilan davom ettirdi.
- YouTube 10 qo'shiq: 3 tasidan keyin yopildi (7 wait), qayta ochilgach 10/10, 320 kbps, muqova, -14±1 LUFS, takrorsiz.
### 9
1.1.0: paths.py va installer.iss, README yangilandi. `verify_build.ps1`: yig'ish, selftest (papka + portable, GPU
dekodlash d3d11va), toza o'rnatish, oyna 525-657 ms, o'chirish toza. `upgrade_test.ps1`: 1.0.0 o'rnatildi -> 1.0.0
kodining o'zi yozgan sozlamalar (192 kbps, yorug', ru, papka, 80) + 3 ta tarix -> 1.1.0 ustidan o'rnatildi
(ro'yxatda 1.1.0) -> sozlamalar va tarix saqlandi (tarix fayli xeshi o'zgarmadi) -> autostart yoqilgach 1.1.0 Run
yozuvini o'zi yaratdi -> uninstall: papka, ro'yxat va Run yozuvi o'chdi, foydalanuvchi ma'lumotlari qoldi.
TOPILGAN XATO: BOM li settings.json (Notepad) jimgina standartga qaytarilardi -> utf-8-sig (sozlama, tarix, navbat).
Ochilish (o'rnatilgan, C:, navbatma-navbat 8 tadan): 1.0.0 mediana 456.5 ms, 1.1.0 mediana 462 ms - sekinlashmadi.

## YAKUNIY HISOBOT

| Band | Holat | Izoh |
|---|---|---|
| 0 Saqlash tizimi | qilindi | git winget bilan o'rnatildi; har band alohida commit |
| 1 Navbatni saqlash | qilindi | queue.json atomik; .part dan davom; faqat konvertatsiya qayta; 7 kunlik tozalash |
| 2 ⏸/▶ | qilindi | har qatorda, "Hammasini ..." tugmalari; cheklov va internet kutishida ham ishlaydi |
| 3 Internet/uyqu | qilindi (uyqu qisman) | uyg'onish WM_POWERBROADCAST orqali; haqiqiy uyqu sinalmadi |
| 4 Qayta ishga tushirish | qilindi | haqiqiy sinovda modal tasdiq xatosi topildi va tuzatildi |
| 5 Autostart | qilindi | HKCU Run, --minimized, uninstall o'chiradi |
| 6 Ovozni tenglash | qilindi | -14 LUFS; odatiy qo'shiqda +0.7-0.9 s, tinch yozuvda +13 s |
| 7 Bildirishnoma | qilindi (qisman tekshirildi) | ekranda ko'rinishi va bosish qo'lda tekshirilmagan |
| 8 Haqiqiy sinovlar | qilindi | 5 ta stsenariy, hammasi haqiqiy jarayon bilan (dev rejim) |
| 9 Yakun | qilindi | dist\MusicYukla-Setup-1.1.0.exe |

Haqiqiy sinaldi: majburiy o'ldirish (baytlar), lokal server uzilishi, ⏸ -> yopish -> ochish -> ▶, qayta ishga
tushirish (yangi jarayon), YouTube 10 qo'shiq yopib-ochish, 3 qo'shiqda LUFS, yig'ma selftest, 1.0 ustidan o'rnatish,
autostart yozuvi va uninstall, ochilish vaqti, --minimized (IsIconic).
Faqat testda: haqiqiy uyqu rejimi (wake() chaqiruvi), haqiqiy internet (Wi-Fi) uzilishi (lokal server bilan sinaldi),
YouTube 429/"Sign in" cheklovi (sun'iy xatolar bilan), bildirishnomaning ekranda ko'rinishi va bosilishi.
8-band sinovlari yig'ilgan .exe da emas, `python main.py` da (o'sha kod) o'tkazildi.

Qo'lda tekshirish uchun: README va yakuniy javobdagi 10 qadam.
### 10
Sabab: bu kompyuterda Brave yopiq bo'lsa ham `Failed to decrypt with DPAPI` (App-Bound Encryption) - Brave tanlansa har
yuklash xato berardi. `app\cookies.py`: "cookies.txt fayli" varianti (har oqimga nusxa), "Tekshirish" (YouTube kukilari
soni va hisobga kirilganmi), Chromium tanlanganda ogohlantirish, aniq xato xabari. Haqiqiy: Brave -> "encrypted",
cookies.txt bilan YouTube yuklash OK. Versiya 1.1.1.

### GitHub
Yopiq repo: https://github.com/amanbayoff/MusicYukla (private), `main` tarmog'i. Har commitdan keyin `git push`.

### 11 [x]
"Yuklashlar" sahifasida yuklash papkasi ko'rsatiladi va "Papkani o'zgartirish…" tugmasi bor (sozlamalardagi bilan
bir xil `download_dir`; ikkala sahifa bir-birini yangilaydi). smoke_ui ga 6 ta tekshiruv. Versiya 1.1.2.
Testlar Linux'da (offscreen): pytest 69 o'tdi/4 skip, smoke_ui 88/88. Windows yig'ish/selftest/reliz hali qilinmagan.

### 12 [x]
`.github/workflows/release.yml`: GitHub Actions (windows-latest) - build.bat, selftest, Release (Setup, Portable,
SHA256SUMS). Ishga tushirish: Actions -> Release -> Run workflow (faqat main'da) yoki `v<versiya>` tegi.
Birinchi ishga tushirish (Run workflow, main): hamma qadam OK, v1.1.2 chiqdi (Setup 129 MB, Portable 175 MB).
`tools/release.ps1` o'chirildi (endi kerak emas).

### 13 [x]
1.2.0, Sozlamalar: "Tezlik chegarasi" (yt-dlp ratelimit, umumiy KB/s parallel soniga bo'linadi), "Fayl allaqachon
bo'lsa" (standart/o'tkazish/ustiga yozish/yangi nom; standart = eski xatti-harakat), "Hammasi yuklangach"
(uxlatish/o'chirish, `app\power.py`; 60 s ogohlantirish + Bekor qilish; bir martalik, saqlanmaydi; ⏸ bo'lsa ishlamaydi).
Release workflow: main ga APP_VERSION o'zgarishi tushsa o'zi reliz qiladi. Testlar (Linux offscreen): pytest 79/4 skip,
smoke_ui 99/99. Haqiqiy uxlatish/o'chirish faqat soxta runner bilan sinalgan (Windows'da qo'lda tekshirilmagan).

### 14 [x]
`CHANGELOG.md` + `tools/release_notes.py`: Release tavsifi changelog'dan (yuklab olish yo'riqnomasi + versiya
bo'limi). `release-notes.yml`: CHANGELOG o'zgarsa mavjud relizlar tavsifi yangilanadi. Test: joriy versiya uchun
CHANGELOG bo'limi bo'lishi shart. pytest 82/4 skip.

### 15 [x]
1.3.0, dastur ichidagi delta yangilanish. `app\selfupdate.py`: `manifest.json` (har fayl SHA256, build.bat yozadi),
relizda `update.json` + `MusicYukla-patch-from-<eski>.zip` (oxirgi 5 relizdan, `tools\make_update.py`). Ilova faqat
o'zgargan fayllarni yuklaydi, xeshni tekshiradi, `%LOCALAPPDATA%\MusicYukla\update\` ga tayyorlaydi; dastur yopilganda
(app.exec() dan keyin, import yo'q) eski fayllar `.old-update` ga qayta nomlanadi, yangilari qo'yiladi, xatoda orqaga
qaytariladi, keyin `os._exit`; `.old-update` keyingi ochilishda o'chadi. Patch mos kelmasa/papkaga yozib bo'lmasa ->
Setup `/SILENT /RELAUNCH`; portable -> yangi Portable.exe. CI: ffmpeg/deno `deps` relizida (o'zgarmas), Python 3.12.10,
PySide6/pyinstaller aniq versiya (aks holda har patch ~100 MB). UI: Sozlamalar bo'limi + yuqori panel (`ui\app_update.py`).
Testlar (Linux offscreen): pytest 94/4 skip, smoke_ui 106/106. Windows'da (ishlab turgan exe/DLL ni qayta nomlash,
jim installer, /RELAUNCH) hali sinalmagan; haqiqiy delta birinchi marta 1.3.0 -> keyingi versiyada ishlaydi.

### 16 [x]
1.3.1, kukilar faqat kerak bo'lganda. yt-dlp har xato oxiriga "Use --cookies..." qo'shardi, `errors.py` esa matnda
"cookies" bo'lsa "akkaunt kerak, cookies.txt tanlang" derdi. Endi bu maslahat olib tashlanadi (`strip_cookie_hint`),
`needs_login()` faqat yopiq/yosh cheklovli/obunachilar uchun/login required. `err_bot` kukilarni tilga olmaydi.
`DownloadManager.login_needed` (partiyada bir marta) + havola/YouTube sahifalari -> yuqori panelda "Kukilarni ulash"
(sessiyada bir marta, kukilar ulangan bo'lsa yo'q) -> Sozlamalar, kukilar ro'yxati ochiladi. pytest 104/4 skip, smoke 111/111.
Bu birinchi delta reliz (1.3.0 -> 1.3.1).

### 17 [x]
1.4.0: nom YuklaPro + yangi ikonka (`assets\icon.ico`: 16-64 px yozuvsiz belgi, 128-256 to'liq; `icon_source.png` asl).
`paths.migrate_legacy()` %APPDATA%/%LOCALAPPDATA%\MusicYukla -> YuklaPro (queue/settings ichidagi yo'llar ham),
eski Run qiymati o'chiriladi, eski `Musiqa\MusicYukla` bo'lsa o'sha papka qoladi. Installer: AppId o'sha, eski
yorliqlar/exe o'chiriladi. `make_update`: exe nomi o'zgargan eski versiyaga patch yo'q -> to'liq installer.
"YouTube'ga kirish" (`app\browser_login.py`, `ui\yt_login.py`): Firefox - asosiy profil cookies.sqlite (+WAL);
Chromium - o'sha brauzer alohida profilda (--user-data-dir, --remote-debugging-port), CDP Storage.getCookies,
LOGIN_INFO/SAPISID chiqqach Browser.close; natija `%APPDATA%\YuklaPro\youtube_cookies.txt`.
smoke 119/119 (pytest 118/4 skip). Haqiqiy brauzerda (Google kirishni rad etmaydimi) Windows'da sinalmagan.

### 18 [x]
1.4.1. Pleer: QMediaPlayer bitta xato uchun `mediaStatusChanged(InvalidMedia)` va `errorOccurred` ikkalasini yuboradi;
birinchisi zaxirani (keshga yuklash) boshlardi, ikkinchisi zaxira ishlayotganda "Не удалось воспроизвести/открыть
видео" yozardi. `_media_failed` + `_fallback_busy` (mini-pleer va video pleer). To'g'ridan-to'g'ri oqim nega Windows'da
ochilmasligi (googlevideo/HLS + Qt FFmpeg) tekshirilmagan - zaxira 3-4 s oladi. O'z ramka: `ui\titlebar.py`
(FramelessWindowHint + Min/Max hint, startSystemMove/Resize, chet tutqichlari, 1 px chegara, Win11 DWM yumaloq
burchak). pytest 119/4 skip, smoke 126/126. Windows'da (Snap, panel orqali yig'ish, yoyilganda vazifalar paneli
yopilmasligi) qo'lda sinalmagan.

### 19 [x]
1.4.2. Yuklashlar: hajm/tezlik/qolgan vaqt. `app\rate.py`: `RateMeter` (silliqlangan tezlik, ETA), `report_bytes`
(progress chaqiriluvchisiga `.bytes(done, total)` biriktiriladi - imzolar o'zgarmadi, soxta yuklovchilar buzilmaydi),
`fmt_size/fmt_speed/fmt_eta` (birliklar i18n'da). yt-dlp hook (audio, video+audio fayllari jamlanadi), rasm yuklovchi
baytlarni uzatadi. `Item.meter` (saqlanmaydi), `Item.size` (tayyor fayl hajmi, queue.json da saqlanadi). Partiya:
noma'lum hajmlar o'rtacha bilan taxmin ("≈", "~"). Saralash: `dl_sort` sozlamasi (new/old/big/small/name), navbat
kartalari va tarix (Hajmi ustuni, fayl hajmi diskdan). Eski bug: tugagan qatorlarda ⏸ qayta ko'rinardi (QTreeWidget
index widgetlarni qayta show qiladi) - endi tugma olib tashlanadi. pytest 124/4 skip, smoke 139/139.

### 20 [x]
1.4.3. Dastur ichidagi delta yangilanish Windows'da hech qachon qo'llanmagan: jarayon o'zi ishlab turganda
`_internal\base_library.zip` ni qayta nomlay olmaydi (WinError 32, foydalanuvchi error.log), orqaga qaytarib eski
versiyani ochardi. Endi `selfupdate.spawn_helper`: PowerShell skripti (`%LOCALAPPDATA%\YuklaPro\update\apply-update.ps1`,
UTF-8 BOM) dastur PID'i yopilishini kutadi, fayllarni almashtiradi (band bo'lsa 20 s qayta urinadi), xatoda orqaga
qaytaradi, natijani error.log ga yozadi va dasturni ochadi. Portable ham shu yo'l bilan. Yordamchi ishga tushmasa -
eski (jarayon ichidagi) urinish. `make_update.MIN_PATCH_FROM = 1.4.3`: eski yangilagichli versiyalarga patch berilmaydi
-> to'liq installer (dastur yopilgach ishlaydi). Windows sinovi: `.github/workflows/windows-tests.yml` (branch push) va
release.yml da yig'ishdan oldin - haqiqiy band fayl, qayta ochish va orqaga qaytarish o'tdi. Pleer: o'chirilgan
vidjetga kechikkan javob (`shiboken6.isValid`). pytest 128/6 skip (Linux), smoke 140/140.
1.4.0/1.4.2 -> 1.4.3 to'liq installer yo'li (/SILENT /RELAUNCH) Windows'da qo'lda sinalmagan.

### 21 [x]
1.4.4. Sozlamalar -> "Tozalash" (`app\cleanup.py`: `scan`/`clean`, `Spot`). Joylar: `cache` (qss_*.png va
cookies nusxalari qoladi; yuklash ketayotganda `work` ham), `partial` (navbatdagi uid'lar qoladi), `update`
(joriydan yangi versiya papkasi qoladi), `temp` (%TEMP%\yp_ff_* va bizning _MEI* - ytmusicapi+yt_dlp_ejs bor,
o'zimizniki emas; Windows'da avval qayta nomlanadi, band bo'lsa tegilmaydi). UI: har qatorda nom, papka havolasi,
hajm, "O'chirish"; jami, "Qayta hisoblash", "Hammasini tozalash"; hisoblash/o'chirish fonda.
pytest 131/6 skip (Linux), smoke 143/143. Windows'da (_MEI qulfi, Explorer havolasi) qo'lda sinalmagan.

### 22 [x]
1.4.4 ga qo'shildi. Video pleer: sahifadan chiqishda `pause()` faqat PlayingState'da ishlardi; `stream_video` yoki
zaxira `fetch_preview` kechikib kelsa `play()` ko'rinmaydigan sahifada chaqirilardi. `VideoPlayer._autoplay`:
`load`/`toggle` da yoqiladi, `pause` da o'chadi; `_got`/`_play_file` faqat yoqiq bo'lsa o'ynaydi. smoke 147/147.

### 23 [x]
1.4.5. Oqim: `app\stream_proxy.py` - 127.0.0.1 dagi ichki server (ThreadingMixIn, token -> asl URL + yt-dlp
http_headers). Fayl: pleer Range'i uzatiladi, asl manbadan 10 MB bo'laklab olinadi (YouTube katta bo'laklarni
sekinlashtiradi), Range'siz manba ham ishlaydi. HLS: ro'yxat qayta yoziladi (segmentlar, ichki ro'yxatlar, URI="").
`stream_video`/`stream_info` endi headers+protocol qaytaradi, pleerlar `stream_proxy.wrap(info)` ni ochadi.
Zaxira (keshga yuklash) sozlamasi `stream_fallback` ask|always|never, savol `widgets.ask_cache` (oynani to'xtatmaydi,
"Eslab qolish"). Oqim xatosi error.log ga. selftest: `_selftest_stream` (HLS kengaytmasiz segmentlar + mp4, sarlavha
talab qiladigan lokal server) - Windows CI'da Qt pleer proxy orqali ijro etishi tekshiriladi.
Haqiqiy YouTube oqimi (googlevideo, Windows) bulutda sinalmagan: tarmoq yopiq.
smoke 157/157, pytest 138/6 skip. Smoke ishlab chiqishda ~40 dan 3 marta "Ko'rish" (file:// klip) joyida osildi; stream_proxy
importi modul boshiga ko'chirilgach 48 ishga tushirishda osilish takrorlanmadi (sababi aniq isbotlanmagan).

### 24 [x]
1.5.0. QtMultimedia pleer YouTube'ni Windows'da ochmadi ("Не удалось воспроизвести медиа", 1.4.5 oqim serveri bilan
ham) -> ichki brauzer (Qt WebEngine). `ui\web.py`: umumiy profil (kukilar `%LOCALAPPDATA%\YuklaPro\web`, kesh
`web-cache` 300 MB, UA'dan "QtWebEngine/" olib tashlangan), `BrowserPage` (YouTube bo'limi: panel, manzil satri,
"Yuklab olish" -> media.analyze -> navbat; butun ekran -> `MainWindow.set_immersive`), `WebAudio` (mini-pleer
dvigateli: yashirin QWebEnginePage, 0.5 s da JS holat - JSON satr, chunki PySide6 runJavaScript obyektni
o'tkazmaydi; reklama/skip, "davom ettirasizmi?" oynasi, tiny sifat, avtoijro boshqa videoga o'tsa - tugagan).
Olib tashlandi: youtube_page.py (grid, WatchPage, VideoPlayer), video_grid.py, stream_proxy.py, yt_search,
stream_video, fetch_preview, stream_info, stream_fallback sozlamasi. Spec: WebEngine (+Quick/Qml/WebChannel/
Positioning DLL, qtwebengine_locales) kiradi, QtMultimedia chiqarildi. selftest: `_selftest_web` (lokal VP9/Opus
video brauzerda ijro). windows-tests.yml: build+selftest+test_web (relizsiz). pytest/smoke: lokal soxta sahifa.
Haqiqiy youtube.com (Google kirishi, reklama, musiqa yashirin sahifada) bulutda sinalmagan.

### 25 [x]
1.5.1. Musiqa+YouTube: `recentlyAudibleChanged` o'rniga `BrowserPage.video_playing` (1 s JS so'rovi: faqat
/watch, /shorts.. dagi ovozli video; o'chishi 2 javob bilan). MainWindow `_music_held`: video boshlansa pleer
pauza, to'xtasa - faqat biz to'xtatgan bo'lsa davom; pleerdagi ▶ (`user_play`) videoni to'xtatadi.
WebAudio: sahifa `setVisible(True)`, manbalar music.youtube.com -> youtube.com (2-urinishdan), nazoratchi
`check()` (o'zi pauza -> play 2 s; qotish 8 s / boshlanmasa 20 s -> o'sha joydan qayta ochish, 3 urinish, keyin
failed -> pleer keyingisiga o'tadi; sahifa ochilmasa 4 s da qayta, 3 daqiqagacha "Internet kutilmoqda"),
`preload()` (ikkinchi sahifa, ovozsiz/pauza, `load` da almashtiriladi), sabablar error.log ga. Profil:
`yp_guard` skripti (ApplicationWorld) - reklama CSS, reklama videosi ovozsiz + oxiriga, skip; SponsorBlock
qismlari `window.__ypSeg` (`app\sponsorblock.py`, sha256 prefiks API, kesh); so'rov filtri (`is_ad_request`).
Kirish: `browser_login.read_netscape` -> `web.set_login_file/sync_login` (fayl o'zgarganda qo'yiladi, marker
web\login_sync.txt; chiqilsa deleteAllCookies), `Page.acceptNavigationRequest` Google kirishini to'xtatadi ->
Sozlamalardagi kirish. `ui\mediakeys.py` (RegisterHotKey + QShortcut; main.py: Chromium
HardwareMediaKeyHandling o'chiq), tray menyu (`Notifier.set_menu`), `last_track` sozlamasi, "Xatolar jurnali".
pytest 144/6 skip, smoke 179/179. Haqiqiy youtube.com/music.youtube.com, reklama, Google kirish, media
tugmalar va tray Windows'da qo'lda tekshirilmagan (bulutda tarmoq yopiq).


### 26 [x]
1.6.0. "Muammo haqida xabar": `app\report.py` (ism/kompyuter/versiya/matn + ixtiyoriy error.log oxiri 200 KB,
sanitizatsiya: foydalanuvchi papkasi, USERNAME, token/cookie/e-pochta; GitHub contents API PUT ->
`amanbayoff/YuklaPro-reports/user-errors/<sana>_<ism>_<pc>_<id>.txt`; token yo'q/tarmoq xatosi -> `reports_outbox`,
ochilishdan 20 s keyin va har muvaffaqiyatli yuborishda yuboriladi; 1 daqiqada 1 ta; 422 "sha" = allaqachon bor).
`ui\report_dialog.py` (yuqori panel tugmasi va tray menyusi). Token: `REPORTS_TOKEN` secret ->
`tools\make_report_token.py` (XOR) -> `app\_report_token.py` (gitignore, spec hiddenimport). CLAUDE.md/AGENTS.md:
sessiya boshida hisobotlarni o'qish tartibi. Reports repo yaratildi (user-errors/, processed/).

### 27 [x]
Fonda ishlash: `run_in_background` (standart yoqiq, Sozlamalar). closeEvent -> `go_background` (hide, tray menyu,
bir martalik bildirishnoma). `ui\background.py`: YouTube `sleep()` (timer to'xtaydi, sahifa Discarded, JS
yuborilmaydi) / `wake()`, ImageLoader.trim + QPixmapCache, gc + EmptyWorkingSet (Linux malloc_trim),
BELOW_NORMAL; 60 s pauzada `MiniPlayer.release()` -> `WebAudio.release()` (sahifalar o'chiriladi, ▶ - o'sha joydan).
"Dasturdan chiqish" (⏻ va tray) - to'liq chiqish. `setQuitOnLastWindowClosed(False)`: chiqish closeEvent'da
(til almashtirishda `_replaced`). `--minimized` + fon -> faqat tray. `ui\single_instance.py`: ikkinchi nusxa
mavjudini ochadi (restartda server yopiladi). selftest: report/background/single_instance importi, token bor-yo'qligi.
Haqiqiy Windows trayi, EmptyWorkingSet natijasi (MB) va Discarded'dan keyingi xotira qo'lda o'lchanmagan.

### 28 [x]
Bosh sahifa: Top 10/50/100 + "Trenddagi" (home_top=0). `YTM.charts(top=100)`: chart qisqa bo'lsa ommabop
playlistlar bilan to'ldiriladi (4 tagacha). `YTM.trending()`: `YTMusic(location=KZ/RU).get_explore()` "trending"
playlisti + new_videos (40 ta); UZ (location qo'llab-quvvatlanmaydi) va xatoda - yil bilan playlist qidiruvi.
Haqiqiy YouTube Music javoblari bulutda sinalmagan (tarmoq yopiq) - soxta API bilan.
pytest 162/6 skip, smoke 203/203.

### 29 [x]
1.6.1: REPORTS_TOKEN secret qo'shildi -> token relizga kiradi (selftest "hisobot tokeni: bor"). 1.6.0 dagi
navbatdagi xabarlar `flush_outbox` bilan yuboriladi. Hisobotlar: hozircha yo'q.

## Hisobotlar
- [x] `2026-12-08_09-46-08_…_bb9d01.txt` (1.6.1, sinov xabari): pleerda "Something went wrong" takrorlanadi ->
      1.6.2 da manba darhol almashtiriladi, 3/8/15 s, oxirgisi adblock'siz, hisobsiz bo'lsa kirish maslahati;
      yangilanish WinError 32 (base_library.zip band) -> boshqa jarayonlarni 60 s kutish, xatoda "Qayta urinish".
      1.4.x dagi eski xatolar - e'tiborsiz (allaqachon tuzatilgan versiyalar).

### 30 [x]
1.6.2: error.log qatorlarida `[versiya]` va ochilishda ajratuvchi; selfupdate `update_failed.txt` belgisi ->
AppUpdate APPLY_FAILED + "Qayta urinish"; "Dastur haqida" (`ui\about_dialog.py`), "Nima yangi" (`ui\whats_new.py`,
`app\changelog.py`, CHANGELOG.ru.md, .spec datas, selftest tekshiradi); hisobotga rasm (3 ta, JPEG <=1 MB) va aloqa;
YouTube Music bo'limi (BrowserPage music=True); butun ekranda brauzer paneli yashirinadi (`_fs_mouse`); `ui\spinner.py`
(brauzer, bo'limlar, pleer); `ui\sidebar.py` (☰, chap chetdan surish, touchpad gorizontal surish - faqat root'gacha
yetib kelgan hodisalar: ilova darajasidagi eventFilter WebEngine bilan segfault berdi).
Vidjet testlari alohida jarayonda (`tests\widgets_162.py`): boshqa test fayllari QCoreApplication yaratadi.
pytest 171/6 skip, smoke 223/223. Qo'lda tekshirilmagan: haqiqiy music.youtube.com, touchpad surish yo'nalishi
(Windows'da), haqiqiy WinError 32 holati.

## UI-2 (foydalanuvchi tasdiqlagan bandlar; 1.7.0 da chiqarildi)
- [x] 31. Moslashuvchan oyna, aylantirishsiz: masshtab (shrift/belgi/karta) oyna o'lchamidan, kartalar ustunlari,
      matn "…" bilan qisqaradi; yon panel/sarlavha/pleer doim ko'rinadi. Faqat uzun qo'shiq ro'yxatlari aylanadi.
      `ui\scale.py` (1280x800=1.0, 0.75..1.8, 0.05 qadam; min oyna 800x550), QSS px masshtabi, MainWindow
      debounce 120 ms -> `apply_scale` (panel, belgilar, pleer, sahifalar). ScrollPage endi aylanmaydi, ro'yxat
      o'zi aylanadi; Sozlamalar - 6 bo'lim (yorliq); Yuklashlar navbati - ro'yxat ichida; `ElideLabel`,
      `CurrentStack`, karusel kartalari kenglikka to'liq. `tests\layout_check.py` + smoke 4 o'lchamda.
- [x] 32. Yon panel yig'ilganda - faqat belgilar (tor ustun, maslahatlar), holat saqlanadi.
      `Sidebar(rail=RAIL_W)`: yig'ilganda 72 px ustun (yashirilmaydi), ustundan o'ngga surish ochadi;
      `MainWindow._sidebar_mode` - matnlar/logotip yashiriladi, QSS `Nav[rail=true]`. sidebar_open saqlanadi.
- [x] 33. YouTube/YouTube Music: Google kirish (navigatsiya, yo'naltirish, popup, window.open) dasturni yiqitmasin,
      to'xtatilib Sozlamalardagi "YouTube'ga kirish" ga o'tilsin.
      Sabab: login_requested navigatsiya qayta chaqiruvi ichida sinxron chiqarilardi (bo'lim almashishi/qayta
      yuklash -> Chromium SIGTRAP) va View.createWindow o'zini qaytarardi. Endi signal QTimer 0 + 2 s debounce;
      yangi oyna - vaqtinchalik Popup sahifa (kirish bo'lsa login, aks holda shu oynada). tests/widgets_ui2.py.
- [x] 34. Sozlamalar: kirilgan bo'lsa faqat "Chiqish", kirilmagan bo'lsa faqat "Kirish".
      `_yt_changed`: btn_yt/cmb_browser faqat kirilmaganda; kukilar manbai qo'lda o'zgarsa ham yangilanadi
      (`_login_source_changed` -> yt.changed). smoke: kirish/chiqish/qayta ochilish.
- [x] 35. Bosh sahifa: Trenddagi qo'shiqlar ostida "Ko'proq ko'rsatish" (+20, dublikatsiz, tugamaydi).
      `YTM.trending_more`: trend playlist (200) -> yangi kliplar -> trend qidiruvlari (playlist, qo'shiq) -> chart
      -> radio (get_watch_playlist, cheksiz). Ro'yxat oxirida tugma qatori (TrackModel.footer), yuklanish/xato.
- [x] 36. Bir vaqtda bitta ovoz manbai (YouTube, YouTube Music, pastki pleer); pauza qilingan o'zi davom etmaydi.
      Sahifadagi har 'play' hodisasi (profil skripti -> konsol xabari -> `Page.media_play`) `_source_started` ga
      keladi: qolgan manbalar pauza; avvalgi "video tugagach musiqani davom ettirish" (`_music_held`) olib tashlandi.
- [x] 37. YouTube Music pastki pleerdan boshqariladi (nom, artist, muqova, vaqt, ⏯, ⏮/⏭, siljitish, ovoz).
      `BrowserPage.music_state` (0.5 s so'rov: mediaSession + ytmusic-player-bar) va `music_cmd`;
      `Player.attach_remote/detach_remote`. Haqiqiy music.youtube.com faqat Windows'da qo'lda tekshiriladi.
- [x] 38. Mini-pleer: sarlavhadagi tugma, kichik doim ustidagi oyna (o'ng pastda), boshqaruv, tiklash, chiqish.
      `ui/mini_player.py` (MiniPlayer: nom/ijrochi, ⏮ ⏯ ⏭ ⏹, to'liq oyna, chiqish; sudraladi, 2x bosish - qaytish).
      `WindowButtons.btn_mini` ijro bo'lsa va YouTube bo'limi emas bo'lsa ko'rinadi; asosiy oyna fon rejimisiz yashiriladi.
- [x] UI-2 tekshiruvi (2-agent): topilgan va tuzatilganlar:
      - YouTube bosh sahifasidagi oldindan ko'rishlar (ytd-video-preview/#inline-preview-player) va youtube.com'da
        /watch|/shorts|/live|/embed dan boshqa sahifalar musiqani to'xtatardi; 'play' xabari endi 250 ms keyin
        tekshiriladi, faqat "ovozsiz/pauza -> ovozli" o'tishida bir marta (ovoz surish xabar yog'dirmaydi).
      - accounts.google.com/ServiceLogin?passive=... (yashirin tekshiruv) kirish deb ushlanmaydi.
      - YouTube Music ajratilmasdi: fon rejimida sahifa uxlasa pastki pleer eskirgan "o'ynayapti" holatida qolardi
        (tray/fon rejimi buzilardi). Endi `BrowserPage.music_gone` (uxlash, yopilish, 4 so'rovda qo'shiq yo'q) ->
        `detach_remote`. So'rov 0.5 s faqat o'ynayotganda, aks holda 1 s.
      - Sozlamalar -> Tozalash: yo'l havolasi ElideLabel'da HTML manbasi qisqartirilib buzilardi -> `set_link`;
        doimiy maslahat (tooltip) saqlanadi.
      - Mini-pleer: asosiy oyna turgan monitorda chiqadi; Alt+F4 bilan yopilsa to'liq oyna qaytadi (dastur
        ko'rinmay qolmaydi); ochilganda brauzer butun ekrandan chiqadi.
      - "Ko'proq ko'rsatish": ro'yxat qayta yuklansa manbalar boshidan (`YTM.reset_more`), bir vaqtdagi oqimlar
        qulf bilan. play_track'dagi ortiqcha qatorlar olib tashlandi.
      pytest 177/6 skip, smoke 272/272.
- [x] Reliz 1.7.0 (foydalanuvchi tasdiqladi): APP_VERSION/installer.iss 1.7.0, CHANGELOG.md + CHANGELOG.ru.md
      (mini-pleer, YouTube Music pastki pleerda, bitta ovoz, "Ko'proq ko'rsatish", yon panel belgilari,
      moslashuvchan oyna, Sozlamalar yorliqlari; kirishda yiqilish va Kirish/Chiqish tugmalari tuzatildi).

## 1.8.0 (foydalanuvchi tasdiqlagan reja; 1-agent bajardi, 2-agent tekshirdi, testlar va commit)
- [x] 1. (R1) Musiqa pleeri: YouTube "Something went wrong" da cheksiz qayta yuklash yo'q - bir qo'shiqqa jami 3
      urinish (qisqa kutish -> boshqa manba -> yangi sahifa + adblock'siz), keyin failed + keyingi qo'shiq; sahifa
      ochilmasa internet tekshiriladi (yo'q - kutish, oraliq uzayadi; bor - urinish). `ui\web.py` WebAudio.
      Test: test_web (chegara/manba/yangi sahifa, yaxshi o'ynash hisobni tiklamaydi, eski urinish bekor, oflayn/onlayn).
- [x] 2. (R2) `run_async`: o'chirilgan vidjetga qayta chaqiruv ("already deleted") yutiladi, o'lik QObject usuli chaqirilmaydi.
      Test: test_180 (o'chirilgan QObject, faqat "already deleted" yutiladi).
- [x] 3. "YouTube Music" bo'limi olib tashlandi (YTMUSIC, pastki pleerning remote boshqaruvi, _MUSIC_JS va h.k.).
      Smoke'dagi YT Music bloki va fake_media'dagi ytm.html o'chirildi; smoke "bo'lim yo'q" ni tekshiradi.
- [x] 4. Mini-pleer ochilganda yengil fon rejimi (`BackgroundMode.enter(light=True)`): sahifalar uxlaydi, pleer bo'shatilmaydi.
      Smoke: sahifalar Discarded, musiqa o'ynaydi, pauzada ham pleer bo'shatilmaydi, qaytganda uyg'onadi.
- [x] 5. Sarlavha: YouTube/Brauzer bo'limida "Yig'ish", boshqalarida (ijro bo'lsa) uning o'rnida "Mini-pleer".
      Smoke: 5 bo'lim bo'yicha qoida + qo'shiq yo'q holat.
- [x] 6. Internet uzilsa sahifa o'rnida o'z xabarimiz + "Qayta urinish", internet qaytsa o'zi ochiladi; "qotgan" SPA.
      2-agent: internet qaytganda to'liq yangilash faqat YouTube sahifalarida (boshqa saytda yozilgan forma o'chmasin).
      Smoke: yopiq port -> xabar, qayta urinish, internet qaytdi -> ochildi, renderer yiqilishi -> qayta ochish.
- [x] 7. "Brauzer" bo'limi (`ui\browser.py`): umumiy profil, qidiruv tizimi, "Yuklab olish", oddiy fayllar
      "Yuklashlar"da, kengroq reklama ro'yxati, Sozlamalar -> Brauzer (kukilar/kesh/tarix, bosh sahifa, qidiruv).
      2-agent: WebEngine yo'q bo'lsa xabar ko'rinadi; boshqa saytlarda ham video "o'ynayapti" aniqlanadi (bitta ovoz
      manbai); bosh sahifa maydonidagi ✕ olib tashlandi (layout). Smoke: lokal HTTP serverdan fayl -> karta + tarix.
- [x] 8. Xatcho'plar (☆, `app\bookmarks.py`, bosh sahifa plitkalari `ui\start_page.py`).
      2-agent: plitka rangi har ochilishda bir xil (crc32). Test: test_180 + smoke (surish, o'chirish, ☆).
- [x] 9. Yorliqlar (+, ×, fondagilari Frozen/Discarded, ko'pi bilan 20; yangi oyna - yangi yorliq).
      Smoke: chegara, uxlash/uyg'onish, yopilgan yorliq va PiP haqiqatan o'chiriladi (shiboken isValid).
- [x] 10. "Yuklab olish" faqat yuklanadigan sahifada (ma'lum saytlar + yt-dlp ekstraktori), aks holda maslahat.
      Test: test_180 (naqshlar, ekstraktor, fon tekshiruvi keshi) + smoke (oddiy sahifada o'chiq).
- [x] 11. Tezlik chegarasi (avvaldan bor edi): endi ishlayotgan yuklashlarga ham darhol qo'llanadi (`rate_tracked`).
      Test: test_180 (tirik opts, xatoda ro'yxatdan chiqadi, yt-dlp HttpFD o'sha lug'atni o'qiydi).
- [x] 12. PiP (`ui\pip.py`): YouTube videosi kichik doim ustida oynada (embed, ruxsat bo'lmasa video sahifasi).
      Smoke: ochish, 16:9, "Qaytish", Alt+F4, yorliq yopilsa PiP ham yopiladi. Haqiqiy YouTube embed - faqat Windows'da qo'lda.
- [x] Reliz 1.8.0 (3-agent): foydalanuvchi kabi sinov (haqiqiy main.py offscreen: barcha bo'limlar, Brauzer,
      yorliqlar, xatcho'plar, fayl yuklash, oflayn/yiqilish xabari va tiklanish, PiP, mini-pleer, mavzu, uz/ru),
      rt_kill/rt_net/rt_pause/rt_restart Linux'da OK (rt_youtube - bulutda YouTube yopiq), selftest OK,
      pytest 195/6 skip, smoke 309/309. APP_VERSION/installer.iss 1.8.0, CHANGELOG.md + CHANGELOG.ru.md.

## 2.0.0 (foydalanuvchi tasdiqlagan reja; 1-agent bajaradi, 2-agent tekshiradi)

- [x] WP1. Trendlar: KZ/RU - rasmiy "Trending 20 ..." playlisti, UZ (va zaxira) - Apple Music reytingi (qo'shiq nomi+ijrochisi
      mos kelsagina), 🔄 tugma, "Ko'proq ko'rsatish" olib tashlandi. O'chirilgan fayllar: "fayl yo'q" belgisi, savolsiz qayta
      yuklash, bitta qo'shiqda "Qayta yuklansinmi?", tarixda belgi, ZIP yo'li tarixda; disk fonda tekshiriladi.
      2-agent: Top (RU) "Top 100 Music Videos"dan; koreyscha kabi nomlar bitta kalitga tushib "yuklangan" bo'lib qolardi.
      Test: test_feedback_bg_trend, test_core, test_queue, smoke 316/316. Apple reytingi bulutda jonli tekshirilmagan (yopiq).
- [x] WP2. Onlayn pleer: `app/stream.py` (yt-dlp havola + xotira + ffmpeg PCM) -> `ui/stream_audio.py` (QAudioSink), diskka
      yozilmaydi; xatoda xabar va keyingi qo'shiq, "Yuklab olish" tugmasi. YouTube/Brauzer bo'limlari va Chromium olib tashlandi.
      2-agent: kukilar nusxasi oqimdan keyin qolib eski hisob ishlatilardi; oflayn kutish urinishlarni sarflardi; uzoq
      yig'ilishdan keyin karta "qotgan" deb qayta ochilardi. Testlar: `tests/test_stream.py`, `widgets_ui2.py`, `test_180.py`.
      Cheklov: m3u8 (kam uchraydi) da surish aniq emas.
- [x] WP3. Yangi dizayn: ranglar bitta joyda (`ui/theme.py` DARK/LIGHT, kontrast testda), sarlavha paneli, ixcham artistlar qatori,
      davlat/top tanlovi ro'yxatda, sozlamalar chapdagi bo'limlar bilan, 960 px dan tor oynada yon panel o'zi yig'iladi.
      2-agent: "bekor qilindi" ikki marta yozilmaydi, qidiruv lupasi masshtablanadi, mavzu almashganda navbat ranglari, havola
      ranglari va Sozlamalardagi tanlov yangilanadi, hisobot oynasida Enter rasm tanlashni emas, yuborishni bosadi.
- [x] WP4-A. Ichki qism: ZIP `.part` orqali, xatoda xabar va qayta urinishda faqat ZIP, yopilib-ochilganda davom; bir xil nomli
      turli qo'shiqlarga "(2)"; yuklash va kodlash joylari alohida (8 qo'shiq 55 s -> 37 s, soxta tarmoqda); tahlil natijasi
      30 daqiqa qayta ishlatiladi; buzuq json `.bad`; yosh cheklovi, disk to'lishi, ruxsat xabarlari; yt-dlp `.new`/`.ok`.
      2-agent: bir vaqtda yasalgan bir nomli ikki ZIP aralashmaydi, bo'sh manifest _internal ni o'chirtirmaydi, nomdagi
      tasodifiy "403" xato xabar bermaydi; har yuklash xatosi error.log ga bitta qator. Test: `tests/test_engine.py`,
      rt_kill/net/pause/restart Linux'da OK (rt_youtube - bulutda YouTube yopiq).
- [x] WP4-B. Interfeys qismi (ui/): o'chirish hisobi yangi yuklashda bekor va standart tugma "Bekor qilish"; vaqt chizig'ini bosish
      va strelka (bitta o'tkazish); til almashganda qo'shiq joyi va yoyilgan oyna saqlanadi; havolalarda Tozalash va belgi;
      eski qidiruv/davlat natijalari qolmaydi; oynalar va signallar xotirada qolmaydi.
      2-agent: chiqishda jarayon darhol tugaydi (fon so'rovlariga 1.5 s, ffmpeg/deno o'chiriladi); hisobot avval diskka
      yoziladi (yuborilayotganda yopilsa yo'qolmaydi); `--minimized` da media tugmalar; strelkadan keyin qo'shiq almashsa
      yangisi surilmaydi. Test: `tests/test_app.py`, smoke 281/281. Media tugmalar haqiqiy Windows'da qo'lda sinalmagan.
- [x] Yakuniy tekshiruv (3-agent topganlari). ‹ › tugmalari (PySide6 enum doim rost) va g'ildirak; bir xil nomli fayl egasi qayta
      ochilgach ham tarixdan bilinadi (`History.owner`, faqat yuklash oqimida so'raladi); boshqa sayt akkaunt so'rasa YouTube taklif
      qilinmaydi; albom ro'yxati to'liq (dublikat filtri qo'shiqni boshqa albomga o'tkazib yuborardi: 94 albomdan 10 tasi bo'sh
      edi); "Standart holatlar" darhol qo'llanadi; matnlar. Vaqtinchalik spike fayllari o'chirildi.
      Test: `test_engine`, `test_resilience`, `test_ui2`, `test_app`, smoke.
- [x] 2.0.0 relizi chiqdi (Release 51583888917): Setup 117 MB, Portable 158 MB, 1.6.0-1.8.0 dan delta 21 MB. Windows'da haqiqiy
      YouTube bilan 22/22, 1.8.0 dan delta va Setup ustidan o'rnatish sinaldi, SHA256 mos.

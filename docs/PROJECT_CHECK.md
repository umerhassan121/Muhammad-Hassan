# FIX MINOR ke baad (28 Dec 2026)

MINOR = chhota masla, kaam rukta nahi. MAJOR = bara masla, kaam ya hisab par asar.

## Pehle / Ab
| # | Masla | Pehle | Ab | Halat | Fayda |
|---|---|---|---|---|---|
| 12a | Package versions pin nahi | sirf minimum | constraints.txt mein 35 versions | DONE (READ-ONLY; is file se nayi install NOT RUN) | server par wahi versions |
| 12b | Pillow ki maloom kamzori (CVE-2026-137940) | 13.0.0 | 13.0.0 (naya version abhi nahi, RAN) | NOT POSSIBLE | app us hisse (ImageMath) ko use nahi karta (READ-ONLY) |
| 13 | General ledger page bhari | 9,373 KB (3,000 entries) | 682 KB | DONE (RAN) | andaza: page jaldi khulta hai |
| 14a | Raste wale pages ki template file nahi | 19 pages crash | 19 khulte hain | DONE (RAN, automatic test; browser mein hath se NOT RUN) | pages kaam karte hain |
| 14b | Khali naam par template crash | 5 jagah | theek | DONE (1 page RAN, baqi READ-ONLY) | adhoore record par page nahi girta |
| 14c | Be-kaar / dohri files | 8 files | hata di | DONE (RAN) | ghalat file edit hone ka khatra kam |
| 14d | Stores transfer wali adhoori files import nahi hotin | - | chheri nahi | OPEN (hatana ya poora karna aap ka faisla) | - |
| 15 | Lists bina tarteeb | 7 pages | 0 | DONE (RAN) | agle page par record dohre/ghayab nahi |
| - | 3 harf ke naam wala password | chalta tha | rukta hai | DONE (RAN) | kamzor password kam |
| - | Customer / rider Urdu, vendor pages ka Roman Urdu | 3 tests fail | pass | DONE (RAN) | ek page ek zaban |
| - | Parallel test mein login-lock fail | kabhi fail | pass | DONE (RAN) | test par bharosa |
| - | Poora test | 2,375 mein 10 fail | 2,383 mein 5 fail | OPEN (neeche) | - |

## Baqi 5 fail tests (RAN)
| Test | Wajah | Halat |
|---|---|---|
| migration 0069 | file ab project mein nahi (table 0141 mein hai) | NOT POSSIBLE (test badle baghair) |
| deploy.yml (rider APK) | .github/workflows/deploy.yml ZIP mein nahi | NOT POSSIBLE: file aap ke paas ho to bhejein |
| shop home tarteeb; menu mein 4 ki jagah 5 button | screen baad mein badli, test purana | OPEN: aap ka faisla |
| vendor.css mein v- ke baghair selector | loading spinner aur mobile input ke rules | OPEN: screen na bigre is liye nahi chhera |

tests/ folder ki pytest files (Django suite se alag): 24 fail, 23 load nahi huin (pytest ko Django ke baghair chalaya). Is step se pehle 25 fail thay. OPEN.

## Kaam ke dauran theek kiya (MINOR list se bahar, pages ke liye zaroori)
- Manual journal entry "Post" karne par error aata tha, aur accounting on ho to store issue ruk sakta tha (MAJOR). DONE (post RAN; store issue READ-ONLY).
- Admin Support Tickets ka address /admin/ ke neeche tha, is liye kabhi nahi khulta tha. Naya address /support-desk/tickets/. DONE (RAN).
- Account Ledger ka running balance date filter aur loan/income khaton mein ghalat hota. DONE (RAN, loan khata).

## Naye mile, theek NAHI kiye (CHANGE REQUEST chahiye)
### A. Manual journal entry General Ledger mein nahi aati (MAJOR, RAN)
- Masla kya hai: hath se likhi entry post hone par ledger ki line nahi banti.
- Misaal (RAN): 5 rupay ki entry post ki, ledger rows 0.
- Hona kya chahiye: post hote hi dono khaton mein line.
- Nuqsan agar chhora: ledger aur account balance alag dikhenge; hisab ghalat samjha ja sakta hai.
- Theek karne ka lafz: CHANGE REQUEST: journal ledger

### B. Production mein kacha maal stock se nahi katta (MAJOR, READ-ONLY)
- Masla kya hai: "consume stock" ka amal bana hi nahi.
- Misaal (READ-ONLY): form bhejne par code kuch nahi karta.
- Hona kya chahiye: istemal hua maal warehouse se kam ho.
- Nuqsan agar chhora: stock asal se zyada dikhega. Production use nahi karte to asar nahi.
- Theek karne ka lafz: CHANGE REQUEST: production stock

Aur (MINOR, RAN): shareholder apne login se reinvestment (DRIP) page nahi khol sakta (portal par wapas bhej deta hai) - nuqsan: admin ko karna parta hai. Kuch report pages 6,000-8,000 database queries karte hain (2-3 second) - nuqsan: data barhne par slow. vendors/pricing-report page bahut bhari (17.8 MB, pichli jaanch) - nuqsan: mobile par ruk sakta hai.

MAJOR abhi bhi khula: pickup order riders ko dikhta hai (FIX MAJOR).
Expert scores wahi 4/10 (SENIOR, ARCHITECT, STRATEGIST nahi mange gaye). System ko "secure" nahi kaha ja sakta; kisi maahir se jaanch karwayein.

# FIX PICKUP, 27 Dec 2026

## Pehle / Ab
| Kya | Pehle | Ab | Halat | Fayda |
|---|---|---|---|---|
| Pickup order utha nahi gaya | kisi ko khabar nahi | 60 min customer, 120 min vendor, 240 min admin; har ek ek dafa | DONE (RAN) | tayyar order bhoola nahi jata |
| Pickup order par "rider nahi mila" alert | ghalat alert | nahi jata | DONE (RAN) | |
| 1,000 pickup orders | - | pehli dafa 4.0s, dobara 2.1s | RAN | |

Poora test (RAN): 2,375 mein se 9 asal fail + 1 jo sirf parallel run mein hota hai (login lock). Pehle 13 + 2.

## Kaise chalta hai
- `python manage.py marketplace_alerts` har minute cron se chalna chahiye. Cron na ho to koi alert nahi jata.
- 48 ghante se purane tayyar orders par kuch nahi jata.
- Customer code vendor ke orders page par dikhta hai; sirf pehchan ke liye, system check nahi karta.
- Bina app wale (guest) customer ko message nahi pohanchta; vendor aur admin ko khabar jati hai.
- Vendor ke mobile app mein code nahi dikhta. Asli phone notification NOT RUN.
- Minute badalne hon to app/utils/marketplace_alert_rules.py (PICKUP_*).

## Naya masla (mila; theek NAHI kiya)
### Rider ko pickup order bhi job ke taur par dikhta hai (MAJOR, RAN)
- Masla kya hai: checkout par "pickup" chuna order "Ready" hote hi riders ki job list mein aata hai.
- Misaal (RAN): 1,000 tayyar pickup orders par rider list mein 20 (list ki hadd) aaye.
- Hona kya chahiye: pickup order kisi rider ko na dikhe, aur customer ko "pickup ke liye tayyar" message jaye.
- Nuqsan: rider order utha le jab ke customer khud lene aaye.
- Theek karne ka lafz: FIX MAJOR

# FIX MAJOR (teesri baar), 27 Dec 2026

## Pehle / Ab
| # | Masla | Pehle | Ab | Halat | Fayda |
|---|---|---|---|---|---|
| 20 | IP block | 1 aadmi ke ghalat password se poore IP ka block | 3 alag accounts (ya 30 ghalti) par | DONE (RAN) | dukan ke baqi log band nahi hote |
| 21 | Dashboard / outstanding report ka udhaar | bill se ghalat | customer balance wala hisab | DONE (RAN) | har page par ek hi raqam |
| 9 | Tests fail | 113 (2,369 mein se) | 13 asal + 2 sirf parallel run mein (2,371) | OPEN | |

## Masla 9 mein theek hue asal bugs (RAN)
- Vendor 'expire' (system ka kaam) khud chala kar order bina wajah cancel kar sakta tha (web aur app API).
- Admin ke rider page par rider ke cash handover ko confirm/reject karne ka button hi nahi tha.
- Vendor offer wala product save ho to offer ka discount pakka database mein likha ja sakta tha.
- Coupon '5.50 off' ki jagah '5.5 off' (mere pichle fix ki ghalti).
- Salesman collection: route badalne ki soorat mein error page (500) ho sakta tha (READ-ONLY).
- Admin sales list ke upar total mein har bill ka sirf ek item ginta tha (200 ka bill 100).
- Tarjuma list mein dohri lines; checkout page ka style apni CSS file mein.

## Aap ko pata hona chahiye (behaviour badla)
- Dashboard aur outstanding report ke udhaar ke number ab pehle se alag ho sakte hain (ab customer ke khate wale hain).
- IP block ab der se lagta hai. Shared internet par block ab bhi mumkin hai, magar kam.
- Server par kuch naya install / migration nahi.

## Baqi fail tests (13)
| Kya | Tests | Level |
|---|---|---|
| Pickup par na aane wale order ki yaad-dihani: code hi nahi | 4 | MAJOR |
| Tarjuma adhoora / vendor pages par Roman Urdu | 3 | MINOR |
| Shop home ki tarteeb aur menu ke 5 button (test 4 kehta hai) | 2 | MINOR |
| vendor.css ke kuch selector | 1 | MINOR |
| 3 harf ka naam (Ali) password mein chal jata hai | 1 | MINOR |
| Purani migration 0069 wala test (file ab nahi) | 1 | MINOR |
| .github/workflows/deploy.yml ZIP mein nahi | 1 | MINOR |
| 2 login-lock tests: akele pass (RAN), parallel run mein fail (sanjha file cache) | +2 | test setup |

# FIX MAJOR (doosri baar), 27 Dec 2026

## Pehle / Ab
| # | Masla | Pehle | Ab | Halat | Fayda |
|---|---|---|---|---|---|
| 16 | Udhaar ka hisab (2+ item wale bill) | 200 ka bill, 50 ada: baqi 100 | 150 | DONE (RAN) | model, lists, ledgers, reports mein paid/discount ek dafa |
| 17 | Salesman daftar ke challan dekhta tha | 200 | 403 | DONE (RAN) | sirf apne challan (/salesman/) |
| 18 | Code on nahi tha | band | audit log, security headers, password expiry, delivery area/pin, Urdu messages on | DONE (RAN) | |
| 19 | 30 second wala order | doosra order gum | sirf same items duplicate (web, wholesale) | DONE (RAN) | |
| 9 | Fail tests | 278 (shuru) / 120 | 113 (2,369 mein se); koi naya fail nahi | OPEN | |

## Masla 9 mein theek hue asal bugs (RAN)
- Wholesale khata page crash (payment bina bill).
- Password change page crash (khali field).
- Coupon badge "20% off" ki jagah "2E+1% off".
- Vendor app "extra areas" list ki shakal mein jate thay (app mein [..] likha aata, save par kharab).
- App login: purani ghaltiyan sahi password ke baad bhi jurti thin (customer, vendor, rider).
- Rider cash confirm mein 'NaN' raqam par ghalat jawab.

## Aap ko pata hona chahiye (behaviour badla)
- Bahut se customer / vendor ka baqi udhaar ab PEHLE SE ZYADA dikh sakta hai (ab sahi). Kisi ko bill bhejne se pehle
  2-3 khaton ka hath se hisab milayein. Database ki koi entry nahi badli; purane bills par chhapi "previous balance" wahi rahegi.
- Staff ka password 90 din se purana ho (Security settings) to naya maange ga.
- Audit log har tabdeeli ka record banata hai (database barhega).
- HSTS band rakha; HTTPS pakka ho to .env mein SECURITY_HSTS_SECONDS=31536000.
- frame_embed on NAHI kiya: yeh hifazat dheeli karta hai; sirf tab chahiye jab app iframe mein dikhani ho.
- App (API) se 30 second mein doosra order ab bhi "abhi place hua" keh kar roka jata hai (saaf message).

## Baqi 113 fail tests
Har ek ko alag chala kar nahi dekha. Dekhe gaye groups mein wajah: English message ki jagah Roman Urdu ki umeed; phone
+92 vs 03; hataye gaye function / purane file path; settings farq (OTP band, IP block, commission %); test ki apni ghalti.
Koi test kamzor ya delete nahi kiya.

## Naye masle (theek NAHI kiye)

### 20. 5 ghalat password se poora IP band (MAJOR, RAN tests mein)
- Masla kya hai: ek IP se 5 ghalat login par us IP ke SAB log 30 minute band.
- Misaal (RAN): ek number par 5 ghalat koshish, phir doosre number ka sahi login bhi 403.
- Hona kya chahiye: sirf us account ko roka jaye, ya IP ki hadd zyada ho.
- Nuqsan: Pakistan mein mobile network par kai log ek IP par hote hain; asli customer band ho sakta hai.
- Theek karne ka lafz: FIX MAJOR (abhi: Security settings mein max_login_attempts barha dein)

### 21. Dashboard ka kul udhaar returns aur discount nahi ghatata (MAJOR, RAN)
- Masla kya hai: reports dashboard aur business health ka formula sirf items - paid hai.
- Misaal (RAN): 200 ka bill, 10 discount, 50 ada: dashboard 150, khata 140.
- Hona kya chahiye: dono jagah ek hi number.
- Nuqsan: kul udhaar asal se zyada nazar aata hai.
- Theek karne ka lafz: FIX MAJOR

### MINOR (READ-ONLY)
- 22 jagah template `|default:x.y.z` likha hai; beech wali cheez khali ho to page crash ho sakta hai.
- Taqreeban 50 template naam maujood nahi (har page khol kar nahi dekha).
- Naam wala password (Ali12345pass) qubool ho jata hai (RAN, test mein).

# FIX MAJOR ke baad (26 Dec 2026)

## Pehle / Ab
| # | Masla | Pehle | Ab | Halat | Fayda |
|---|---|---|---|---|---|
| 4 | Daftar ke report/form page | crash | 200 (1,000 data) | DONE (RAN) | report khulti hai |
| 5 | Admin list screens (Linux) | crash | 200 | DONE (RAN) | product/sale/customer list khulti hai |
| 6 | Dheemi reports | ratios 24-38s, pricing export 19-30s, BI 7-12s | 0.53s, 0.62s, 0.95s | DONE (RAN) | numbers pehle jaise (SAME), intezar khatam |
| 7 | Vendor offer price | 3 tests fail | pass | DONE (RAN) | customer ko offer wali qeemat |
| 8 | Login IP khali | transaction toot-ti thi | login chalta hai | DONE (RAN) | |
| 9 | Tests fail | 278 | 120 (2,362 mein se); koi naya naam fail nahi | OPEN | |
| 10 | Push packages | requirements mein nahi | shamil, install + pip check | DONE (RAN); asli notification NOT RUN | |
| 11 | Google Drive upload | NOT RUN | NOT RUN | NOT POSSIBLE (yahan rclone / Drive account nahi) | |

Masla 9 ke andar asal bugs jo theek hue (RAN):
- Jis product ka stock batch nahi, us par discount do dafa lagta tha (Rs 200, 10%: 162; sahi 180).
- Account lock ka code settings mein laga hi nahi tha. Ab laga hai (kai IP se ghalat password par account waqti lock).
- App ki product list mein area dene par crash (500).
- Vendor product form mein stock 'nan' likhne par crash (500).

Baqi 120 ki har wajah ek ek kar ke nahi dekhi. Jo dekhi un mein aksar test purana hai (English message ki jagah Roman Urdu
ki umeed, purane file path, hataye gaye function, commission % alag). Koi test kamzor ya delete nahi kiya.

## Naye masle (jaanch mein mile; theek NAHI kiye)

### 16. Customer ka baqi udhaar ghalat (MAJOR, RAN)
- Masla kya hai: bill mein 2 ya zyada item hon to ada ki hui raqam aur discount har item par dobara ghatte hain.
- Misaal (RAN): 100 + 100 ka bill, 50 ada. Baqi 150 hona chahiye, system 100 batata hai.
- Hona kya chahiye: paid aur discount ek bill par ek dafa.
- Nuqsan: udhaar kam nazar aata hai, paisa wasool hone se reh sakta hai. Vendor wala hisab bhi isi tarah likha hai (READ-ONLY).
- Theek karne ka lafz: FIX MAJOR

### 17. Salesman doosron ke challan dekh sakta hai (MAJOR, RAN; faisla aap ka)
- Masla kya hai: Salesman role mein "view_sales" ijazat hai, is liye daftar ke challan page khulte hain.
- Misaal (RAN): salesman ne doosre salesman ka challan print page khol liya (200).
- Hona kya chahiye: salesman sirf apne challan dekhe (salesman wale tests yahi kehte hain).
- Nuqsan: ek salesman doosre ke dukandar aur raqam dekh sakta hai.
- Theek karne ka lafz: FIX MAJOR (agar salesman ko daftar ke sales page nahi chahiye)

### 18. Kuch hifazati / madadgar code on hi nahi (MAJOR, READ-ONLY)
- Masla kya hai: app/middleware ki ye files settings mein nahi: audit_log, security_headers, password_expiry,
  request_context, message_i18n, frame_embed.
- Misaal (READ-ONLY): delivery fee ka code request_context par depend karta hai, jo laga nahi.
- Hona kya chahiye: jo chahiye woh on ho.
- Nuqsan: kis ne kya badla, ye record na bane; purana password hamesha chale; delivery fee mein customer ka area/pin na lage.
- Theek karne ka lafz: FIX MAJOR

### 19. 30 second mein doosra order gum (MAJOR, RAN ek surat mein)
- Masla kya hai: customer ka 30 second ke andar koi pending order ho to naya order banta nahi, purana "placed" dikhta hai.
- Misaal (RAN): pending order WEB-3 ke hote naya cart bheja, jawab "Order #WEB-3 placed!".
- Hona kya chahiye: sirf bilkul same cart ko duplicate maana jaye.
- Nuqsan: customer samjhe order ho gaya, maal na aaye.
- Theek karne ka lafz: FIX MAJOR

MINOR (READ-ONLY): code mein taqreeban 50 jagah aise template naam hain jo maujood nahi; har page khol kar nahi dekha.

# FIX BLOCKER ke baad (25 Dec 2026)

## Simple summary
Teeno bohat bare masle theek ho gaye aur chala kar dekhe. Bare (MAJOR) aur chhote masle abhi khule hain.

| # | Masla | Pehle | Ab (RAN) | Halat | Fayda |
|---|---|---|---|---|---|
| 1 | Daftar ka data bahar | anjaan vendor ko sale aur naam dikhte | vendor/rider/customer: koi daftar page nahi, chatbot 403 | DONE (RAN) | data daftar tak |
| 2 | Naya install | crash | saaf environment: install, check, migrate chale | DONE (RAN); Docker build NOT RUN | naye PC par hath se package nahi |
| 3 | Vendor Help/Support/Reports | 3 page error | 3 page khulte hain; report ka jor sahi | DONE (RAN) | vendor madad maang sakta hai |

Nayi ZIP par: 2,357 tests, 278 fail/error (wahi purane), koi naya fail nahi; 6 naye tests pass.
1 ka tareeqa: app/middleware/office_access.py. Jis bahar wale account ko daftar ne role (group) diya ho woh daftar dekh sakta hai.
Had: bina kisi profile aur role wala user pehle ki tarah daftar ka home dekhta hai. ID wale URLs crawl mein nahi the (rok raste ke naam se hai).

Scores wahi 4/10 (SENIOR, ARCHITECT, STRATEGIST ke masle nahi mange gaye). BLOCKER: 3 se 0. MAJOR: 8. MINOR: 4.

---
# Pehli report (fix se pehle)
# Project check (24-25 Dec 2026). Sirf jaanch; aap ke code mein kuch nahi badla

## Simple summary
Project chal raha hai magar ek bohat bara masla hai: anjaan aadmi aap ke daftar ki sale aur customers dekh sakta hai.
1,000 entries par totals sahi aur backup/restore theek. Naye PC par install aur vendor ke 3 page toot-te hain.
Is ke theek hone tak site public na rakhein, ya vendor registration band rakhein.

## Masle (summary)
| # | Level | Masla | Mark | Fix lafz |
|---|---|---|---|---|
| 1 | BLOCKER | Vendor ban kar koi bhi daftar ka dashboard aur chatbot dekh leta hai | RAN | FIX BLOCKER |
| 2 | BLOCKER | requirements.txt se naya install shuru nahi hota | RAN | FIX BLOCKER |
| 3 | BLOCKER | Vendor ke Help, Support, Reports page crash | RAN | FIX BLOCKER |
| 4 | MAJOR | Daftar ke kai report / form page crash | RAN | FIX MAJOR |
| 5 | MAJOR | Linux server par admin ki list screens nahi khultin | RAN | FIX MAJOR |
| 6 | MAJOR | Kuch reports bohat dheemi (37 second tak) | RAN | FIX MAJOR |
| 7 | MAJOR | Vendor offer price lagne ke 3 tests fail | RAN | FIX MAJOR |
| 8 | MAJOR | Login record mein IP khali ho to kaam toot-ta hai | RAN (tests) | FIX MAJOR |
| 9 | MAJOR | 2,351 tests mein se 278 fail/error | RAN | FIX MAJOR |
| 10 | MAJOR | Phone notification wale packages requirements mein nahi | READ-ONLY | FIX MAJOR |
| 11 | MAJOR | Google Drive upload (pichli report se; dobara nahi dekha) | NOT RUN | FIX MAJOR |
| 12 | MINOR | Pillow package mein maloom kamzori; versions pin nahi | RAN | FIX MINOR |
| 13 | MINOR | General ledger page 7 MB | RAN | FIX MINOR |
| 14 | MINOR | Purana / dohra code (Stores module ki files import hi nahi hotin) | RAN | FIX MINOR |
| 15 | MINOR | Kuch lists bina tarteeb ke pages mein bant-ti hain (warning) | RAN | FIX MINOR |

## BLOCKER aur MAJOR ki tafseel

### 1. Daftar ka data bahar walon ko (BLOCKER)
- Masla kya hai: login wala koi bhi banda (vendor, naya anjaan vendor) `/` par poore daftar ka dashboard dekhta hai. `view_dashboard` ijazat (permission) sab ko milti hai.
- Misaal (RAN): naya vendor register kiya, approval nahi di. `/` khola: doosre customer ka naam nazar aaya. Chatbot se "total profit" poocha: poori sale Rs. 1,687,654 bata di.
- Hona kya chahiye: vendor / rider ko sirf apna page; daftar ka dashboard aur chatbot sirf staff ko.
- Nuqsan: aap ka; abhi se jab bhi site online ho; sale, profit, customer ke naam bahar. Bachaw: fix tak vendor registration / site band.
- Theek karne ka lafz: FIX BLOCKER. Baad mein bahar wala apne page par bheja jaye ga.
- Rider login se yahi test NOT RUN.

### 2. Naya install shuru nahi hota (BLOCKER)
- Masla kya hai: `cryptography` package code ko chahiye magar requirements.txt mein nahi.
- Misaal (RAN): saaf environment, `pip install -r requirements.txt`, `manage.py check` -> ModuleNotFoundError: cryptography.
- Saath (READ-ONLY): settings `deploy/setup_install.py` chalane ko kehti hai, woh folder ZIP mein nahi. Dockerfile ka collectstatic bina secret keys ke rukta hai (command RAN; Docker build NOT RUN).
- Hona kya chahiye: README ke steps se software chal jaye.
- Nuqsan: developer / naya customer; har naye PC ya server par. Bachaw: `pip install cryptography` hath se.
- Theek karne ka lafz: FIX BLOCKER.

### 3. Vendor ke page crash (BLOCKER)
- Masla kya hai: `vendor_support.py` mein `unread_count` aur `categories` maujood nahi; reports ka hisaab ghalat likha hai.
- Misaal (RAN): vendor login, `/shop/vendor/help/`, `/shop/vendor/support/`, `/shop/vendor/reports/` -> teeno error.
- Hona kya chahiye: page khulein, ticket bane, report dikhe.
- Nuqsan: vendor; abhi, har dafa; madad maang hi nahi sakta. Bachaw: phone / WhatsApp.
- Theek karne ka lafz: FIX BLOCKER.

### 4. Daftar ke report / form page crash (MAJOR, RAN)
- Masla: ye pages error dete hain: payable aging, receivable aging (dono /reports/ aur /reports/ledger/), sales tax summary, stock aging, whatsapp reminders, deduction toggle, DRIP bulk, admin sales forecast, admin dividend add, service add, range PDF bina tareekh.
- Misaal (RAN): admin login, `/reports/stock-aging/` -> TypeError.
- Hona kya chahiye: report khule.
- Nuqsan: daftar; jab bhi report chahiye; udhaar ki umar (aging) nazar nahi aati. Bachaw: ledger / sales list se hath se.
- Lafz: FIX MAJOR.

### 5. Admin list screens (MAJOR)
- Masla: file ka naam `Button.html` hai, code `admin/button.html` mangta hai. Linux bare-chhote harf ko alag samajhta hai.
- Misaal (RAN, Linux): `/admin/app/product/` -> TemplateDoesNotExist. Sale, Purchase, Vendor, Customer waghera ~30 screens.
- Hona kya chahiye: list khule.
- Nuqsan: admin; Linux server par har dafa. Windows par shayad na ho (andaza, READ-ONLY). Bachaw: apne app pages use karein.
- Lafz: FIX MAJOR.

### 6. Dheemi reports (MAJOR, RAN; performance target nahi diya gaya)
- Misaal (DEBUG off): business ratios 37.1 s, vendors pricing report export 26.8 s, BI 9.8 s, yearly summary 3.8 s.
- Hona kya chahiye: chand second mein. Aap target batayein.
- Nuqsan: malik / accountant; abhi 1,000 entries par; data barhne par aur dheema (andaza). Bachaw: kam kholein.
- Lafz: FIX MAJOR.

### 7. Vendor offer price (MAJOR, RAN)
- Masla: 3 tests mein offer wali qeemat 85 honi thi, 100 aayi.
- Misaal (RAN, automatic test; browser mein hath se NOT RUN): test_store_page_shows_offer_price fail.
- Hona kya chahiye: offer chalu ho to 85 dikhe aur lage.
- Nuqsan: customer aur vendor; offer ke dauran; 15% ka farq is test mein. Bachaw: product ki qeemat hi badal dein.
- Lafz: FIX MAJOR.

### 8. Login IP khali (MAJOR, RAN sirf tests mein)
- Masla: LoginAttempt.ip_address khali ho to database save rad karta hai aur poora transaction toot jata hai.
- Misaal (RAN): test ka login (IP ke baghair) -> TransactionManagementError. Asli browser se NOT RUN.
- Hona kya chahiye: IP na ho to bhi login chale.
- Nuqsan: developer abhi (bohat tests fail); asli users par saabit nahi. Bachaw: zaroorat nahi jab tak IP aati hai.
- Lafz: FIX MAJOR.

### 9. Tests fail (MAJOR, RAN)
- Masla: 2,351 tests: 90 fail, 188 error (pichli baar bhi kul 278). tests/ ki "pure" files: 490 pass, 10 fail, 1 skip. tests/ ki baqi files NOT RUN.
- Misaal: tests_rider_cash 17, tests_salesman_pages 17, tests_rider_onboarding_views 14.
- Hona kya chahiye: sab pass, taake naya toot-na foran pakra jaye. Masla 1 aur 3 jaisi cheezein is shor mein chhup jati hain.
- Nuqsan: developer / aap; har naye badlao par. Bachaw: badle hue module ke tests alag chalana.
- Lafz: FIX MAJOR.

### 10. Phone notification packages (MAJOR, READ-ONLY)
- Masla: pywebpush, firebase_admin, google-auth requirements.txt mein nahi.
- Misaal (NOT RUN): naye install par order aaye to popup khamoshi se nahi jayega.
- Hona kya chahiye: requirements mein hon ya guide mein likha ho.
- Nuqsan: rider / customer / vendor; naye install par. Bachaw: hath se install.
- Lafz: FIX MAJOR.

### 11. Google Drive upload
- Pichli report (22 Dec) ke mutabiq purani log mein upload fail tha. Is baar NOT RUN (internet / rclone nahi).
- Nuqsan: aap; PC kharab ho to backup bahar na mile (andaza). Bachaw: backup file USB par rakhein. Lafz: FIX MAJOR.

## MINOR (masla aur nuqsan)
- 12: Pillow mein maloom kamzori hai. Nuqsan: server / aap ka, kharab tasveer upload par khatra ho sakta hai (andaza).
- 13: Ledger page 7 MB ka hai. Nuqsan: accountant, mobile internet par abhi se dheema (andaza).
- 14: Purana code pada hai. Nuqsan: developer, ghalat file badal sakta hai; users par asar nahi dekha.
- 15: Lists ki tarteeb tay nahi. Nuqsan: staff ko data barhne par ek entry do pages par dikh sakti hai (andaza); sales list par test mein nahi hua.

ZIP mein asli database ya asli data nahi mila.

## Module table (1,000 entries, test machine; target: no target given)
| Module | Entries | List | Search | Report | Totals | Result |
|---|---|---|---|---|---|---|
| Products | 2,000 | 2.53 s | 2.26 s | - | stock 20,000 - 4,000 = 16,000 sahi | RAN |
| Customers | 1,001 | 0.09 s | 0.08 s | aging crash | receivable 700,000 = ledger | FAIL (report) |
| Vendors | 1,001 | 0.08 s | - | aging crash | payable 1,000,000 = ledger | FAIL (report) |
| Purchases | 1,000 | 0.09 s | - | - | 1,000,000 | PASS, RAN |
| Sales | 2,000 | 0.11 s | - | 0.39 s | 700,000 | PASS, RAN |
| Inventory | 2,000 | 1.41 s | - | stock aging crash | - | FAIL (report) |
| Ledger | 10,000 lines | 2.0 s (7 MB) | - | P&L 0.07 s | debit = credit = 2,260,000 | PASS, RAN |
| Vendor profit | 1,000 sales | - | - | khulta hai | hissa 360,000, khareed 200,000, kharch 10,000 sahi | PASS, RAN |
| Sales pagination | - | page 1 aur 2 mein koi bill dobara nahi | - | - | - | PASS, RAN |
| Backup / restore | - | - | - | expenses delete kar ke wapas 1,000 | - | PASS, RAN |

NOT TESTED: edit/delete, 1 nayi entry ka waqt (is baar), shareholders, loans, payroll, riders, wholesale data ke saath,
SMS/WhatsApp/email/Gemini/Drive (bahar ki service), Flutter apps (customer, vendor, rider; SDK nahi), exe (project exe nahi),
Docker build, load test, MySQL, asli server, forms ka POST (sirf chand).
Page khol kar dekhne ka test: bina ID wale URLs GET kiye; delete/logout/backup wale chhore.

## Security (7A)
| # | Cheez | Nateeja | Mark |
|---|---|---|---|
| 1 | Server par ijazat | FAIL (masla 1) | RAN |
| 2 | Password hashing | Django hashing | READ-ONLY |
| 3 | Input validation | poori jaanch nahi | NOT RUN |
| 4 | Injection / XSS | poori jaanch nahi | NOT RUN |
| 5 | CSRF | middleware on; 35 jagah csrf_exempt, har ek nahi dekhi | READ-ONLY |
| 6 | Rate limit | axes 8 koshish / 15 min | READ-ONLY |
| 7 | Safe upload | nahi dekha | NOT RUN |
| 8 | Secrets .env mein | asli key pattern ki sarsari talash mein kuch nahi mila | READ-ONLY |
| 9 | Safe errors | DEBUG default off | READ-ONLY |
| 10 | Logs mein secrets | nahi dekha | NOT RUN |
| 11 | HTTPS | HTTPS=true par sirf 2 HSTS warnings | RAN |
| 12 | Package scan | pillow 13.0.0: CVE-2026-137940 (fix version nahi bataya) | RAN |
| 13 | Backup restore | PASS | RAN |
bandit (high): tarfile aur SHA1/MD5 wale nuqte; tarfile par code mein jaanch maujood hai (READ-ONLY).
System ko mehfooz nahi kaha ja sakta. Asli users / paise se pehle professional review.

## Expert view (BLOCKER khula hai, is liye koi score 5 se upar nahi)
Pichli report: teeno 5/10. Ab 4/10: data bahar jane wala naya masla mila.

### Senior software engineer: 4/10 (RAN)
| Hissa | Baat | Matlab / Nuqsan |
|---|---|---|
| Mazboot 1 | Tests bohat hain (2,351) | Badlao jaanchne ka saman maujood |
| Mazboot 2 | Ledger aur totals sahi | Hisaab par bharosa behtar |
| Mazboot 3 | Backup verify aur safety copy karta hai | Data wapas aata hai |
| Kamzori 1 | Ijazat kuch pages par sirf "login" | Aap ka data bahar; abhi; bachaw: site band |
| Kamzori 2 | 278 tests fail | Naye bug chhup-te hain; har badlao; bachaw: module tests |
| Kamzori 3 | Dohra / purana code | Ghalat file badalne ka khatra; baad mein; andaza |
| Sab se pehle | Masla 1 | pehle theek karo |

### Architect: 4/10 (RAN + READ-ONLY)
| Hissa | Baat | Matlab / Nuqsan |
|---|---|---|
| Mazboot 1 | Ek database, saaf ledger | Hisaab ek jagah |
| Mazboot 2 | Permission matrix maujood | Theek karne ki buniyad hai |
| Mazboot 3 | SQLite aur MySQL dono ka rasta | Barhne ki gunjaish |
| Kamzori 1 | Daftar aur marketplace ek hi login dunya | Ek chook se bahar wala andar (masla 1) |
| Kamzori 2 | Bohat bara ek hi app | Har badlao mehnga; developer; andaza |
| Kamzori 3 | Naya database banne mein ~6 minute | Har test / naya install dheema; developer |
| Abhi tay karein | Vendor/rider/customer ko daftar se bilkul alag rakhna | baad mein mehnga |
| Intezar | Apps alag karna, caching | |
Flutter apps aur deploy workflow (.github) nahi dekhe.

### Software strategist: 4/10 (meri raye, market data nahi)
| Hissa | Baat | Matlab / Nuqsan |
|---|---|---|
| Mazboot 1 | Dukan, marketplace, rider ek saath | Bara faida ho sakta hai |
| Mazboot 2 | Urdu/Roman Urdu user ka khayal | Local user ke liye asaan |
| Mazboot 3 | Backup aur license maujood | Bechne ki tayyari ka hissa |
| Kamzori 1 | Data privacy | Customer ka bharosa; abhi; bachaw: registration band |
| Kamzori 2 | Install mushkil | Support ka bojh; har naya customer |
| Kamzori 3 | Feature bohat, jaanch kam | Shikayatein; launch par; andaza |
| Agla behtar qadam | Naye feature rok kar FIX BLOCKER, phir MAJOR | |

## Nazar mein
| Group | Khule | Score | Lafz |
|---|---|---|---|
| BLOCKER | 3 | - | FIX BLOCKER |
| MAJOR | 8 | - | FIX MAJOR |
| MINOR | 4 | - | FIX MINOR |
| Senior engineer | - | 4/10 | FIX SENIOR |
| Architect | - | 4/10 | FIX ARCHITECT |
| Strategist | - | 4/10 | FIX STRATEGIST |

## Dobara chalane ke liye
Folder ke naam mein 'test' ho (asli data par kabhi nahi):
    pip install -r requirements.txt cryptography
    python manage.py migrate
    python tools/seed_all.py 1000
Test machine aap ka server nahi: asli server par dobara test karein.

"""Rider portal Step 6: rider ke pages English mein likhe jate hain, Urdu yahan se aati hai.

RIDER_DEFAULTS = seedhe labels (browser dictionary; emoji / tail punctuation ke baghair match hota hai)
RIDER_TAG      = {% t %} wale jumle jin mein {} placeholders hon (English aur Urdu mein {} ki ginti barabar)
RIDER_CATALOG  = views ke messages (flash / error), pattern se match hote hain

Naya text: pehle English template mein likhein, phir yahan Urdu jodein. Check:
    python3 scripts/rider_i18n_audit.py            (kaun sa text tarjuma hone se rah gaya)
    python manage.py test app.tests_suite.tests_rider_language
Urdu text mein ' (single quote) na likhein: confirm('...') jaisi JS jagah toot jati hai.
"""

# ---- Part A: Home, order card, menu ----
RIDER_DEFAULTS = [
    ('You are Online', 'آپ آن لائن ہیں'),
    ('You are Offline', 'آپ آف لائن ہیں'),
    ('Tap to go online', 'آن لائن ہونے کے لیے دبائیں'),
    ('Tap to go offline', 'آف لائن ہونے کے لیے دبائیں'),
    ('Documents →', 'دستاویزات ←'),
    ('Upload →', 'اپ لوڈ کریں ←'),
    ('Goals & bonus', 'ٹارگٹس اور بونس'),
    ('Google Maps', 'گوگل میپس'),
    ('Waze', 'ویز'),
    ('Already picked up?', 'آرڈر پہلے ہی اٹھا لیا؟'),
    ('Already handed over?', 'آرڈر پہلے ہی دے دیا؟'),
    ('More actions', 'مزید کام'),
    ('Call store', 'اسٹور کو کال کریں'),
    ('Call customer', 'گاہک کو کال کریں'),
    ('Store map', 'اسٹور کا نقشہ'),
    ('Customer map', 'گاہک کا نقشہ'),
    ('(ask the store)', '(اسٹور سے پوچھیں)'),
    ('(ask the customer)', '(گاہک سے پوچھیں)'),
    ('Work', 'کام'),
    ('Main', 'مرکزی'),
    # ---- Part B: Earnings, payout, goals ----
    ('including peak bonus', 'پیک بونس سمیت'),
    # ---- Part C: Shifts, Demand ----
    ('Book your work hours', 'اپنے کام کے اوقات بک کریں'),
]

RIDER_TAG = [
    ('You are holding Rs. {} in cash — over the limit (Rs. {}). Please deposit it with the admin now.',
     'آپ کے پاس Rs. {} کیش ہے، جو حد (Rs. {}) سے زیادہ ہے۔ براہ کرم ابھی ایڈمن کے پاس جمع کرائیں۔'),
    ('Cash Rs. {} / Rs. {} — please deposit it soon.',
     'کیش Rs. {} / Rs. {} — براہ کرم جلد جمع کرائیں۔'),
    ('Peak hour: {} until {} — orders you accept now pay <b>+Rs. {}</b> extra',
     'پیک آور: {} ({} تک) — ابھی قبول کیے گئے آرڈرز پر <b>+Rs. {}</b> اضافی ملیں گے'),
    ('Batch route — {} orders together', 'بیچ روٹ — {} آرڈرز اکٹھے'),
    ('includes +Rs. {} peak bonus', 'اس میں +Rs. {} پیک بونس شامل ہے'),
    ('Cash on Delivery — collect Rs. {} from the customer', 'کیش آن ڈیلیوری — گاہک سے Rs. {} وصول کریں'),
    ('Reported: <b>{}</b> ({}). The store was told. Wait for them, or give the order back.',
     'رپورٹ کیا: <b>{}</b> ({})۔ اسٹور کو بتا دیا گیا ہے۔ ان کا انتظار کریں، یا آرڈر واپس کر دیں۔'),
    ('Wait {} more minute(s) for the customer, then you can return the order.',
     'گاہک کے لیے {} منٹ مزید انتظار کریں، پھر آپ آرڈر واپس کر سکتے ہیں۔'),
    ('Take this order back to the store?', 'یہ آرڈر اسٹور کو واپس لے جائیں؟'),
    ('Give this order back? Another rider will get it.', 'یہ آرڈر واپس کریں؟ کسی اور رائیڈر کو مل جائے گا۔'),
    # ---- Part B ----
    ('Request of <b>Rs. {}</b> ({}) is waiting for the admin.', '<b>Rs. {}</b> کی درخواست ({}) ایڈمن کے انتظار میں ہے۔'),
    ('Amount (max Rs. {})', 'رقم (زیادہ سے زیادہ Rs. {})'),
    ('ref {}', 'ریفرنس {}'),
    ('The minimum request is Rs. {}.', 'کم از کم درخواست Rs. {} ہے۔'),
    ('Bonus received Rs. {}', 'بونس مل گیا Rs. {}'),
    ('Bonus Rs. {}', 'بونس Rs. {}'),
    ('{} / {} deliveries — {} more', '{} / {} ڈیلیوریز — {} باقی'),
    ('{} / {} deliveries — completed', '{} / {} ڈیلیوریز — مکمل'),
    # ---- Part C ----
    ("To book a shift, your <a href='{}'>documents</a> must be approved first.",
     "شفٹ بک کرنے کے لیے پہلے آپ کی <a href='{}'>دستاویزات</a> منظور ہونا ضروری ہے۔"),
    ('You can cancel up to {} hours before the shift starts.', 'آپ شفٹ شروع ہونے سے {} گھنٹے پہلے تک منسوخ کر سکتے ہیں۔'),
    ('Cancel this shift?', 'یہ شفٹ منسوخ کریں؟'),
    ('Today ({})', 'آج ({})'),
    ("Today's hours ({})", 'آج کے اوقات ({})'),
    ('Best shift: {}:00 – {}:00 (~{} orders/hour)', 'بہترین شفٹ: {}:00 – {}:00 (تقریباً {} آرڈر فی گھنٹہ)'),
    ('{}:00 — {} orders/hour', '{}:00 — {} آرڈر فی گھنٹہ'),
    ('~{} orders/hour', 'تقریباً {} آرڈر فی گھنٹہ'),
    # ---- Part D: Issues, Help chat ----
    ('Issue #{}', 'مسئلہ #{}'),
    ("Customer's photo", 'گاہک کی تصویر'),
    ('Your photo', 'آپ کی تصویر'),
    ('Could not send.', 'بھیجا نہیں جا سکا۔'),
    ('Network error. Please try again.', 'نیٹ ورک کا مسئلہ ہے۔ دوبارہ کوشش کریں۔'),
    # ---- Part E: Login, Register, Password ----
    ('Delivery Partner App', 'ڈیلیوری پارٹنر ایپ'),
    ('Welcome back', 'خوش آمدید'),
    ('Sign in to start receiving delivery orders.', 'ڈیلیوری آرڈرز وصول کرنے کے لیے سائن ان کریں۔'),
    ('Rider Login - {}', 'رائیڈر لاگ ان - {}'),
    ('Register as a Rider - {}', 'رائیڈر کے طور پر رجسٹر کریں - {}'),
    ('Rider password - {}', 'رائیڈر پاس ورڈ - {}'),
    ('New password - {}', 'نیا پاس ورڈ - {}'),
]

RIDER_CATALOG = [
    # ---- Part F1: views ke seedhe messages (rider ko dikhne wale) ----
    # ℹ️ wala emoji \w hai, isliye key mein shamil rehta hai
    ('ℹ️ You have no active orders to navigate.', 'نیویگیٹ کرنے کے لیے آپ کا کوئی فعال آرڈر نہیں۔'),
    ('ℹ️ These orders have no map location. Use the Google Maps buttons.', 'ان آرڈرز کی میپ لوکیشن نہیں ہے۔ گوگل میپس کے بٹن استعمال کریں۔'),
    ('Shift booked: {} {}–{}', 'شفٹ بک ہو گئی: {} {}–{}'),
    ('Too many attempts. Please try again later.', 'بہت زیادہ کوششیں ہو گئیں۔ براہ کرم کچھ دیر بعد دوبارہ کوشش کریں۔'),
    ('Request for Rs. {} sent. You will be notified when it is paid.', 'Rs. {} کی درخواست بھیج دی گئی۔ ادائیگی ہونے پر آپ کو اطلاع مل جائے گی۔'),
    ('Request cancelled.', 'درخواست منسوخ کر دی گئی۔'),
    ('You are online. New order offers will appear.', 'آپ آن لائن ہیں۔ نئے آرڈر کی آفرز یہاں نظر آئیں گی۔'),
    ('You are offline. You will not get new offers.', 'آپ آف لائن ہیں۔ آپ کو نئی آفرز نہیں ملیں گی۔'),
    ('Test sent in {} seconds to {} phone(s). CLOSE the app now and wait.', 'ٹیسٹ {} سیکنڈ میں {} فون پر بھیجا جائے گا۔ ایپ ابھی بند کر دیں اور انتظار کریں۔'),
    ('Server Firebase key is missing or invalid (secret FIREBASE_SERVICE_ACCOUNT_BASE64).', 'سرور کی Firebase کلید موجود نہیں یا غلط ہے (secret FIREBASE_SERVICE_ACCOUNT_BASE64)۔'),
    ('This phone is not registered for push. Install the NEW rider APK, open it, log in and tap Allow on the notification question.', 'یہ فون پُش نوٹیفکیشن کے لیے رجسٹر نہیں ہے۔ نئی رائیڈر APK انسٹال کریں، کھولیں، لاگ ان کریں اور نوٹیفکیشن کے سوال پر Allow دبائیں۔'),
    ('Push notifications are turned OFF in the shop settings (shop_push_enabled).', 'شاپ سیٹنگز میں پُش نوٹیفکیشن بند ہیں (shop_push_enabled)۔'),
    ('Registration complete. Log in and upload your documents (CPR, licence, vehicle, photo) for approval.', 'رجسٹریشن مکمل۔ لاگ ان کریں اور منظوری کے لیے اپنی دستاویزات (CPR، لائسنس، گاڑی، تصویر) اپ لوڈ کریں۔'),
    ('Order #{}: store knows you have arrived.', 'آرڈر #{}: اسٹور کو معلوم ہو گیا ہے کہ آپ پہنچ گئے ہیں۔'),
    ('Order #{}: customer was told you have arrived.', 'آرڈر #{}: گاہک کو بتا دیا گیا ہے کہ آپ پہنچ گئے ہیں۔'),
    ('This order is no longer waiting for pickup.', 'یہ آرڈر اب اٹھانے کے انتظار میں نہیں ہے۔'),
    ('This order is no longer active.', 'یہ آرڈر اب فعال نہیں ہے۔'),
    ('Order #{}: the store was told. You can wait, or tap "Can\'t take this order" to give it back.', 'آرڈر #{}: اسٹور کو بتا دیا گیا ہے۔ آپ انتظار کر سکتے ہیں، یا واپس کرنے کے لیے "Can\'t take this order" دبائیں۔'),
    ('Order #{} given back. It goes to other riders now.', 'آرڈر #{} واپس کر دیا گیا۔ اب یہ دوسرے رائیڈرز کے پاس جائے گا۔'),
    ('You can only give the order back before you pick it up.', 'آپ آرڈر صرف اٹھانے سے پہلے واپس کر سکتے ہیں۔'),
    ('Order #{}: problem reported. The customer was notified. Wait for them, or return the order to the store after the waiting time.', 'آرڈر #{}: مسئلہ رپورٹ ہو گیا۔ گاہک کو اطلاع دے دی گئی ہے۔ ان کا انتظار کریں، یا انتظار کا وقت ختم ہونے کے بعد آرڈر اسٹور کو واپس کر دیں۔'),
    ('Order #{} returned to the store. Thank you.', 'آرڈر #{} اسٹور کو واپس کر دیا گیا۔ شکریہ۔'),
    ('Thanks! We told your rider you are ready.', 'شکریہ! ہم نے آپ کے رائیڈر کو بتا دیا ہے کہ آپ تیار ہیں۔'),
    ('SOS is currently unavailable. Call {} if you are in danger.', 'SOS ابھی دستیاب نہیں ہے۔ خطرے میں ہوں تو {} پر کال کریں۔'),
    ('SOS sent. The admin has been alerted. If you are in danger, call {} now.', 'SOS بھیج دیا گیا۔ ایڈمن کو خبردار کر دیا گیا ہے۔ خطرے میں ہوں تو ابھی {} پر کال کریں۔'),
    ('Your SOS is already open - the admin was alerted. Call {} if you need help now.', 'آپ کا SOS پہلے سے کھلا ہے - ایڈمن کو خبردار کیا جا چکا ہے۔ مدد چاہیے تو ابھی {} پر کال کریں۔'),
]

# Rollback

1. Pehle backup lein.
2. Purana folder delete na karein; wahi wapas jane ka raasta hai.
3. Is step mein code, database aur migrations nahi badle. Sirf nayi files judi hain:
   tools/make_release_zip.py, tests/test_release_zip.py, .dockerignore, .env.example,
   README.md, PROGRESS.md, MANIFEST.txt, docs/ROLLBACK.md, docs/DEPENDENCIES.md.
   Inhein hata dein to pehle jaisa ho jata hai.

## FIX 2 (ledger)
Pehle backup. app/ledger/posting.py purani ZIP wali file se badal dein. Koi migration nahi.
Jo khate aur entries ban chuki hon woh database mein rehti hain.

## FIX 1
Dono badli files pichli ZIP (step03) se wapas rakh dein. Data par koi asar nahi.

## FIX 2 (ticket)
Dono files pichli ZIP (step04) se wapas rakh dein.

## Profit Step 1
Pehle backup. `python manage.py migrate app 0152` (purchase record mit jayega), phir step05 wali ZIP ki files. Purchase se bara hua stock khud wapas nahi hota.

## Profit Step 2
Pehle backup. `python manage.py migrate app 0153` (kharch record mit jayega), phir step06 wali ZIP ki files.

## Profit Step 3
Sirf parhne wali report. step07 wali ZIP ki files wapas rakh dein; data par asar nahi.

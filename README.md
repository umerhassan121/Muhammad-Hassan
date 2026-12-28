# Project (MH)

## Chalane ke liye
    pip install -r requirements.txt
    (.env.example ko .env naam se copy karein aur values bharein)
    Kam se kam ye do lazmi hain. Har ek ke liye alag random value is command se banayein:
        python -c "import secrets; print(secrets.token_urlsafe(50))"
    .env mein likhein:  DJANGO_SECRET_KEY=...   aur   DJANGO_SALT_KEY=...
    Pehle se chalti site ki keys kabhi na badlein (purana encrypted data na khulega).
    python manage.py migrate
    python manage.py runserver

## Share karne ke liye ZIP
    python tools/make_release_zip.py ../project.zip
Folder ko hath se ZIP na karein, warna secret files saath chali jayengi.

## License key
`license_private.key` project folder se bahar, apni mehfooz jagah rakhein. License banate waqt:

    python make_license.py issue --key "D:\secure\license_private.key" --customer "Naam" --machine ID --days 365

## Scheduled alerts
Cron mein har minute: `* * * * * cd /path/to/project && python manage.py marketplace_alerts`
(late order, pickup yaad-dihani, document expiry, shift aur cash alerts).

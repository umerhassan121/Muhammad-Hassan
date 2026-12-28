# Dependencies

Versions is test machine ke hain (READ-ONLY metadata). Is fix mein koi naya package nahi.

| Package | Version | Licence |
|---|---|---|
| Django | 5.2.20 | BSD-3-Clause |
| python-dotenv | 1.2.4 | BSD-3-Clause |
| django-axes | 9.1.1 | MIT |
| django-import-export | 4.4.8 | BSD License |
| django-dbbackup | 5.4.5 | BSD-3-Clause |
| django-pwa | 2.0.1 | MIT License |
| cloudinary | 1.49.0 | MIT License |
| django-cloudinary-storage | 0.3.0 | MIT |
| reportlab | 5.1.3 | BSD License |
| openpyxl | 3.1.5 | MIT License |
| Pillow | 13.0.0 | MIT-CMU |
| python-barcode | 0.16.1 | MIT License |
| qrcode | 8.3.1 | BSD-3-Clause |
| num2words | 0.5.14 | GNU Library or Lesser General Public License (LGPL) |
| requests | 2.34.2 | Apache Software License |
| tzdata | 2026.6 | Apache-2.0 |
| waitress | 3.0.2 | Zope Public License |
| whitenoise | 6.12.0 | MIT |
| argon2-cffi | 25.1.0 | MIT |
| redis | 8.2.1 | MIT |

## FIX BLOCKER
| Package | Version | Licence |
|---|---|---|
| cryptography | 51.0.1 (requirements: >=42) | Apache-2.0 OR BSD-3-Clause |

## FIX MAJOR
| Package | Version (install hua) | License | Kyun |
|---|---|---|---|
| pywebpush>=2.0 | 2.5.0 | MPL-2.0 | browser notification |
| firebase-admin>=6.5 | 7.8.0 | Apache 2.0 | app notification |
| google-auth>=2.29 | 2.63.7 | Apache 2.0 | firebase login |

## FIX MINOR
Koi naya package nahi. Test wali versions constraints.txt mein hain (upar ki table purani ho to constraints.txt sahi hai).
Install: pip install -r requirements.txt -c constraints.txt   (is tarah nayi install NOT RUN)
pywebpush, firebase-admin, google-auth test machine par install nahi, is liye pin nahi.
Pillow 13.0.0: CVE-2026-137940 (ImageMath); naya version abhi nahi. App ImageMath use nahi karta (READ-ONLY).

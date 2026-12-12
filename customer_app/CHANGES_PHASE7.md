# Phase 7 - Orders, account, login/register

## Kya badla (sirf shakal)
- **Login / Register / OTP / Forgot** (`AuthScaffold`, ek hi jagah se sab): bara title ab Fraunces 26 (narangi), logo aur form pehle jaisa.
- **Orders tab**: "Your orders" heading Fraunces.
- **Order detail**: "Order progress", "Items (n)", "Choose delivery address" headings Fraunces.
- **Account tab**: customer ka naam Fraunces 20.
- **Coupons**: "My coupons" heading Fraunces.
- Cards (`AppCard`), chips, inputs aur buttons pehle se theme ke mutabiq (Phase 1-2).

## Nahi badla
- Login, OTP, password, delete-account, wallet ka logic.
- Account ka narangi gradient header, settings ki list (pehle se icon wali saaf list).

## Test
cd customer_app && flutter pub get && flutter analyze && flutter test
Phir phone par: login, register, OTP, orders list, order detail, account.

# Release checklist - 1.0.0+18

## Push se pehle (computer par, customer_app folder)
- [ ] flutter pub get
- [ ] flutter analyze
- [ ] flutter test
- [ ] GitHub mein KEYSTORE_BASE64 (signing key) lagi hai
- [ ] GUEST_RELEASE_CHECKLIST.md ke section 1 (Django tests) aur 2-3 (Variables, WhatsApp templates)

## 3 phones: chhota (360 dp), darmiyana, bara (ek purana Android)
Har phone par:
- [ ] Purani app ke UPAR install (uninstall na karein): login aur cart baqi rahen
- [ ] Guest order (OTP samait)
- [ ] Login order, aur logout
- [ ] Cart: quantity badalna, hataana, doosre store ka item
- [ ] Tracking aur rider map
- [ ] Notification (app band ho tab bhi)
- [ ] Use my location
- [ ] Urdu: Home, Cart, Checkout, Orders; app band karke kholne par Urdu rahe
- [ ] Bara font size: koi peeli-kali patti nahi
- [ ] Internet band karke: offline patti aur retry

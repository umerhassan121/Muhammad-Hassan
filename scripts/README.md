# scripts/
Project ke runtime code (app/, templates/, P1/) se alag, one-off aur helper files yahan hain.
Inme se koi file Django import nahi karta, isliye move karne se site par koi asar nahi.

- patches/          purane patch/fix scripts (dobara chalane ki zaroorat nahi)
- utilities/        export, backup-finding, legacy helpers
- backup_tools/     db_backup_manager.py (app/backup_service.py alag, wahi use hota hai)
- checks_and_tests/ security check, module diagnostics, 2FA test

Chalane ke liye project root se: python scripts/checks_and_tests/check_security.py

---

# Salesman Route + Order + Challan: istemal ka tareeqa

Salesman apne route ki dukanon par ja kar mobile se order likhta hai. Order pehle **Pending** rehta hai, admin
approve karta hai, warehouse challan banata hai, challan print ho kar maal ke sath jata hai.

Flow: Route -> Aaj ka Route -> dukan par order (ya 'Order nahi') -> Pending -> Approve/Reject -> challan dispatch
-> challan print -> invoice -> payment -> khata.

## 1) Admin: setup (ek baar)

1. **Salesman user banayein.** Users mein naya user banayein aur use **Salesman** group/role dein. Is role mein
   `take_salesman_orders` pehle se hai. (Agar permission matrix badli hui hai to role ki permissions mein
   *Take Salesman Orders* tick karein.)
2. **Route banayein.** Menu se `/routes/` kholein -> *New Route*:
   - Route ka naam (jaise "Saddar Route").
   - Salesman chunein (sirf Salesman group ke active users dikhte hain).
   - Din chunein (jaise Mon + Thu). "Aaj ka Route" inhi dinon par nazar aata hai.
3. **Dukanen add karein.** Route kholein -> wholesale dukan chunein -> Add. Upar/neeche se tarteeb badlein
   (pehli dukan pehle dikhegi).
   - Sirf **wholesale** customer route mein aa sakta hai (retail par error aata hai).
   - Ek dukan sirf **ek active route** mein ho sakti hai. Doosre active route mein hogi to saaf error milega;
     pehle wahan se hata dein ya wo route inactive kar dein.
4. Route banane ki permission (`manage_salesman_routes`) sirf Owner/admin ke paas hai. Salesman ko ye na dein.

## 2) Salesman: roz ka kaam (mobile par)

1. Phone par login karein, `/salesman/` kholein. **Aaj ka Route** dikhega: dukanen tarteeb se, upar progress
   (jaise 3/8 hui), aur **Agli dukan** numaya.
   - Aaj kai route hon to chunne ka option aata hai. Route na ho to "Aaj koi route nahi".
2. Dukan par jayen aur card kholein: mobile, credit limit, bachi limit, outstanding dikhte hain.
3. **Order likhein:** product search karein, qty likhein (wholesale rate khud lagta hai, live total dikhta hai),
   cart mein daalein. Credit limit paar hone par warning aati hai. **Bhejein** dabayein.
   - Rate server khud lagata hai. Salesman rate badal nahi sakta.
   - Credit ya stock se zyada order nahi banta.
4. Order bhejne ke baad "Order admin ki manzoori ke liye bheja gaya" page aata hai, wahan **Agli dukan** ka button hai.
5. Dukan par order na mile to **Order nahi mila** dabayein (chahein to note likhein). Order ban chuka ho to ye
   nahi chalta.
6. Din ke aakhir mein summary: kul dukanen, order wali, order nahi wali, baqi, aur kul order raqam.
7. **Mere Orders** mein har order ka status (Pending / Confirmed / Rejected wajah ke sath). Salesman sirf apne orders
   dekh sakta hai.
8. **Meri Deliveries** mein un orders ke dispatch ho chuke challan dikhte hain; wahan se challan print kar sakta hai.

Salesman route se bahar ki dukan par order nahi bana sakta (404 aata hai).

## 3) Admin: order approve / reject

1. **Orders** (`/orders/sale/`) mein filter lagayein: Source = Salesman, ya Salesman / Route ka naam. Pending salesman
   orders alag nazar aate hain.
2. Order kholein: salesman aur route ka naam dikhta hai. **Approve** (status Confirmed) ya **Reject** (wajah likhein,
   reserved stock wapas aa jata hai).
3. Approve par stock aur credit dobara check hote hain. Salesman ko notification milti hai ("Order #X manzoor / reject",
   wajah ke sath).
4. Dukan ka portal login na ho to bhi approve/reject theek chalta hai (sirf salesman ko khabar jati hai).

## 4) Warehouse: challan aur dispatch

1. Confirmed order par **Create Challan** dabayein, gari (vehicle) chunein, qty likhein.
2. Gari rawana hote waqt **Dispatch** dabayein (ya challan banate waqt "dispatch now").
3. Challan detail par **Print Challan (maal ke sath)** dabayein. Print par dukan ka naam/address/phone, gari no, driver,
   items, receiver dastkhat, aur salesman + route ka naam hota hai.
   - **2 copy (Dukan + Gari)** ka option: "Dukan ki copy" aur "Gari/Driver ki copy".
4. Partial delivery: ek order ke 2 challan (alag gari) ho sakte hain; har challan par apni qty aur baqi qty aati hai.
5. Phir challan se invoice, payment, aur customer ka khata, jaisa pehle se chalta hai.

## 5) Report

**Reports -> Salesman Performance** mein salesman ke orders (Pending/Approved/Rejected), unke invoices ki raqam (ek
invoice sirf ek baar), dukanon ki taadad, aur route ki visit (kul dukanen, visit hui, order wali, visit %) dikhte hain.
Date range lagane par visit bhi usi range mein ginay jate hain. Salesman target ka achievement bhi isi hisaab se aata hai.

## 6) Jaanch (developer)

Project folder (jahan `manage.py` hai) se:

    sh scripts/salesman_check.sh

Ye `manage.py check`, migration check, pure tests, salesman tests, wholesale/retail regression, phir poora suite chalata
hai; koi step fail ho to ruk jata hai.

## 7) Dhyan rakhein

- Pehle se maujood **Salesman role** (POS wala) ki default permissions mein `manage_orders` aur `view_sales` hain, aur
  approve/reject/challan-create `manage_orders` par chalte hain. Agar aap chahte hain ke route-salesman order approve
  na kar sake, to us user se `manage_orders` hata dein (ya sirf `take_salesman_orders` wala alag role banayein).
- `PERMISSION_MATRIX_MODE` 'enforce' (default) rakhein; 'warn' / 'off' par permission check dheela ho jata hai.

## 8) Abhi shamil nahi (baad ke liye)

- Salesman se dukan par payment wasooli (CustomerPayment) aur rasid.
- GPS check-in aur map par route optimisation; visit ka status sirf manual hai.
- Kam credit wale chhote orders ka auto-approve (abhi har order admin approve karta hai).
- Salesman commission.
- Route ki tarteeb dukan ke location se khud-bakhud banana.
- Ek dukan ek se zyada active route / salesman mein (abhi sirf ek).
- Retail customer route mein (abhi sirf wholesale).

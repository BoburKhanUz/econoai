# ADR-026: Boshqaruv paneli — faollik ko‘rinishi va administrator harakatlari jurnali

**Holat:** Qabul qilingan (backend `app/api/admin.py`, jadval `admin_audit_log` — migratsiya 0012; web —
`components/admin/`).

**Sana:** 2026-12-27

## Kontekst
- Boshqaruv panelida faqat foydalanuvchilar ro‘yxati, tizim holati va til modellari bor edi. Administrator
  platforma qanday ishlatilayotganini, qaysi fon vazifasi xato berganini va kim hisoblarni o‘zgartirganini
  ko‘ra olmasdi.
- Panel platforma infratuzilmasi, uchinchi modul emas.
- Foydalanuvchi ma’lumoti maxfiy (ADR-009): administratorga savol, fayl va javob matni kerak emas.
- Yangi dependency yo‘q.

## Qaror
1. **Faqat sonlar.** `GET /api/admin/overview` va `GET /api/admin/usage` jadvallardagi yozuvlar sonini va
   vaqtlarini qaytaradi: foydalanuvchilar, seanslar, savollar, tahlillar, hujjatlar, fayllar, tadqiqotlar,
   saqlangan ishlar. Matn, fayl nomi yoki natija qaytarilmaydi. 14 kunlik faollik kunlari `Asia/Tashkent`
   bo‘yicha guruhlanadi (vaqt mintaqasi javobda ko‘rsatiladi).
2. **Vazifalar.** `GET /api/admin/jobs?status=` oxirgi 50 ta (`limit` ≤ 200) vazifani beradi: turi, holati,
   urinishlar, xato (500 belgigacha) va egasining emaili (hujjat yoki tadqiqot orqali). `payload` qaytarilmaydi.
3. **Harakatlar jurnali.** Yangi `admin_audit_log` jadvali: `user_created`, `role_changed`, `deactivated`,
   `activated`, `password_reset`. Yozuv amal bilan bitta tranzaksiyada saqlanadi. Administrator va maqsad
   hisobi `ON DELETE SET NULL` bilan bog‘langan, email nusxasi saqlanadi — hisob o‘chirilsa ham tarix qoladi.
   `detail` da faqat eski/yangi rol va «vaqtinchalik parol berildi» belgisi; parol yoki xesh hech qachon
   yozilmaydi (test bilan tekshiriladi). O‘zgarmagan qiymat (masalan, rolni o‘sha rolga qo‘yish) yozilmaydi.
4. **Hammasi `admin_user` orqasida** (`tests/unit/test_route_auth.py`).

## Oqibatlar
- Administrator xatolarni (`failed` vazifa, AI javobi xatosi) birinchi sahifada ko‘radi.
- Jurnal hozircha faqat web/API dagi hisob amallarini yozadi. CLI (`app.cli create-user`, `set-role`) jurnalga
  yozmaydi — u serverga to‘g‘ridan-to‘g‘ri kira oladigan shaxs uchun.
- Jurnal tozalanmaydi; 10–30 foydalanuvchida hajm kichik. Ko‘paysa, saqlash muddati alohida qaror bilan.

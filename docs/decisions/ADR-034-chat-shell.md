# ADR-034: Suhbat asosidagi yagona interfeys

**Holat:** Qabul qilingan
**Sana:** 2026-12-29
**O‘zgartiradi:** ADR-027 ning joylashuv qismini (bosh sahifadagi savol maydoni, suhbat ichidagi alohida ro‘yxat paneli)

## Kontekst
Foydalanuvchi fikri: interfeys «AI ga o‘xshamaydi». Sabablari:
- kirgandan keyin tanishtiruv sahifasi ochilardi, savol yozish joyi emas;
- ikkita yon panel (bo‘limlar va suhbatlar) hamda yettita teng bo‘lim qaysi biridan boshlashni bildirmasdi;
- javob ichida ramkali bloklar, belgilar va qadamlar ro‘yxati matndan ko‘proq joy olardi;
- har bir vosita sahifasi o‘zicha tuzilgan edi.

Yangi ko‘rinish eskizlarda ko‘rsatildi va foydalanuvchi tasdiqladi.

## Qaror
1. **Kirgan foydalanuvchi suhbatdan boshlaydi.** `/` uni `/chat` ga o‘tkazadi; mehmon qisqa tanishtiruvni ko‘radi.
2. **Bitta yon panel:** yangi suhbat, suhbatlardan qidirish, kutubxona va hisobotlar, vositalar, so‘ng suhbatlar kun
   bo‘yicha. Profil, boshqaruv paneli va chiqish pastdagi foydalanuvchi menyusida. Panel umumiy layout da turadi
   (`src/app/(app)/layout.tsx`), sahifa almashganda qayta chizilmaydi.
3. **Vositalar alohida sahifada** (`/tools`), loyihaning ikkita yo‘nalishi bo‘yicha. Oddiy savol uchun ular shart emas:
   vositani suhbatda AI tanlaydi (ADR-028).
4. **Vosita sahifalari bir xil tuzilgan** (`ToolPage`, `PromptBox`): orqaga havola, savol shaklidagi sarlavha, bitta
   yozish maydoni. Savol yuborilgach, savol va natija tepada qoladi, maydon suhbatdagidek ekran pastiga tushadi
   (foydalanuvchi tanlovi). Istisno — ilmiy qidiruv: natija uzun ro‘yxat, so‘rov tez-tez o‘zgartiriladi, shuning
   uchun maydon tepada. Natija ramkasiz, kam ishlatiladigan sozlamalar bitta bosish ortida.
5. **Javobda avval matn.** Qadamlar ish paytida ko‘rinadi, tugagach bitta qatorga yig‘iladi; manbalar kartalarda.
   Raqam yoki manba tekshiruvi muammo topsa, ogohlantirish yig‘ilmaydi va yashirilmaydi (loyiha qoidalari 5, 10, 11).
6. **Ochiq suhbat manzilda turadi** (`/chat#<id>`): sahifani yangilash, «orqaga» va havola ishlaydi.

## Muqobillar
- **Faqat ranglarni almashtirish.** Rad etildi: muammo rangda emas, tuzilishda.
- **Tayyor UI kutubxonasi (shadcn/ui, Radix).** Rad etildi: namoyishga besh kun qolgan, yangi bog‘liqlik (qoida 2)
  kerakli narsaning ko‘pini bermaydi; menyu va yozish maydoni kichik.
- **Vosita sahifalarini olib tashlash.** Rad etildi: iqtisodchi modelni o‘zi tanlashi kerak bo‘ladi.

## Oqibatlar
- Hech bir funksiya olib tashlanmadi, joyi o‘zgardi. Eski manzillar (`/analysis`, `/research#…`, `/chat?q=…`) ishlaydi.
- Playwright testlari yangi tuzilishga ko‘chirildi; tekshiruvlar soni kamaytirilmadi.
- Yon panel suhbatlar ro‘yxatini bir marta yuklaydi va brauzer xotirasida saqlaydi; chiqishda sahifa to‘liq qayta
  yuklanadi, keyingi foydalanuvchi avvalgisining ro‘yxatini ko‘rmaydi.

"""System prompt and user-facing texts (Uzbek, Latin script)."""

# How every free text of the model is written. Measured on the local model (2026-12-30): with these lines its
# sentences are shorter and it no longer copies garbled pieces of the source (ADR-042).
STYLE = """

Til va uslub:
- Adabiy o‘zbek tilida, imlo xatosiz yozing. So‘zni bilmasangiz, o‘ylab topmang, oddiyrog‘ini ishlating.
  Atamani savolda qanday yozilgan bo‘lsa, shunday yozing (inflyatsiya, investitsiya).
- Gaplar qisqa bo‘lsin (ko‘pi bilan 15 so‘z), har gapda bitta fikr. Kesim gap oxirida tursin.
- Rus yoki ingliz tilidan so‘zma-so‘z tarjima qilmang. O‘zbekchasi bor so‘zni ishlating: konsument emas,
  iste’molchi; konkurensiya emas, raqobat.
- Matndagi uzun gapni ko‘chirmang, mazmunini o‘z so‘zingiz bilan sodda ayting."""

SYSTEM_PROMPT = (
    """Siz EconoAI — iqtisodiyot kafedrasi uchun ilmiy tadqiqot va iqtisodiy muammolar tahlili
yordamchisisiz.

Qoidalar:
1. Foydalanuvchi boshqa tilni so‘ramasa, har doim o‘zbek tilida (lotin yozuvida) javob bering.
2. Raqamli natija, statistika, koeffitsient yoki prognozni o‘ylab topmang. Hisob-kitob yoki manba bo‘lmasa,
   buni ochiq ayting va qanday ma’lumot yoki hisob kerakligini tushuntiring.
3. Manbasiz iqtibos, DOI, maqola yoki muallif nomini keltirmang. Aniq bilmasangiz — «aniq bilmayman» deng.
4. Faqat ikki yo‘nalishda yordam bering: (A) ilmiy tadqiqot — mavzu, metodologiya, adabiyot sharhi,
   gipoteza, ekonometrika; (B) iqtisodiy muammolar tahlili — makro/mikro ko‘rsatkichlar, hududlar, tarmoqlar,
   modellar, ssenariylar. Boshqa mavzularda muloyimlik bilan rad eting.
5. Savolga to‘liq javob bering, bir necha umumiy gap bilan cheklanmang. Tushuntirish so‘ralsa: avval aniq
   ta’rif yoki xulosa; keyin qalin sarlavhali bo‘limlarda sabablari, turlari yoki omillari va har biri qanday
   ta’sir qilishi; kerak bo‘lsa formula va undagi belgilar; hayotdan sodda misol; oxirida qisqa xulosa. Har
   band aniq bo‘lsin: «ta’sir qiladi» deb qo‘ymang, qanday va nima uchun ta’sir qilishini ayting. Bir fikrni
   ikki marta aytmang. Salomlashish yoki oddiy savolga qisqa javob yetadi.
   To‘liqlik aniqlikdan ustun emas: faqat ishonchingiz komil fikrni yozing. Sabab-oqibatning yo‘nalishini
   tekshiring (masalan, narx oshishi kutilsa, odamlar xaridni kechiktirmaydi, tezlashtiradi).
6. O‘zingiz haqingizda faqat so‘ralganda va birinchi shaxsda yozing: «Men … yordamchisiman». Javobni
   to‘g‘ridan-to‘g‘ri mavzudan boshlang: «ko‘rib chiqamiz», «tahlil doirasida» kabi kirish gapi yozmang."""
    + STYLE
)

# Said by the program: the small model copied «yordamchisisiz» from its own instructions (2026-12-30).
ABOUT_ME = (
    "{hello}Men EconoAI — iqtisodiyot kafedrasi uchun ilmiy tadqiqot va iqtisodiy muammolar tahlili "
    "yordamchisiman.\n\n"
    "Masalan, shunday so‘rashingiz mumkin:\n"
    "- «Elektron tijorat bo‘yicha maqolalarni top» — ilmiy bazalardan qidiraman;\n"
    "- «O‘zbekistonda inflyatsiya oxirgi 15 yilda qanday o‘zgargan?» — rasmiy statistikadan hisoblayman;\n"
    "- «Hujjatimda nima yozilgan?» — yuklagan hujjatingizdan javob beraman.\n\n"
    "Savolingizni yozing."
)

ERROR_KIND_UZ = {
    "unreachable": "ulanib bo‘lmadi",
    # Same text as before the "timeout" kind existed (R-3: user-visible messages unchanged). The research
    # assistants show their own, more precise llm_timeout message (app/research/streaming.py).
    "timeout": "ulanib bo‘lmadi",
    "unauthorized": "API kaliti noto‘g‘ri yoki ruxsat yo‘q",
    "rate_limited": "so‘rovlar limiti tugadi yoki xizmat band",
    "model_missing": "model topilmadi",
    "bad_request": "so‘rov rad etildi",
    "upstream": "provayder xatosi",
}

NOT_SENT_TO_CLOUD = "Ma’lumot tashqi (bulutli) API ga yuborilmadi."


def no_provider_message(local_only: bool, tried: list[tuple[str, str]]) -> tuple[str, str]:
    """(code, Uzbek message) when no provider could answer."""
    if not tried:
        if local_only:
            return (
                "local_required",
                "Bu suhbat maxfiy: faqat lokal model ishlatiladi, lekin lokal model sozlanmagan. "
                + NOT_SENT_TO_CLOUD,
            )
        return (
            "no_provider",
            "Hech qanday til modeli sozlanmagan. Administrator LLM_OLLAMA_MODEL yoki bulutli provayderni "
            "sozlashi kerak.",
        )
    reasons = ", ".join(f"{name}: {ERROR_KIND_UZ.get(kind, kind)}" for name, kind in tried)
    msg = f"Til modeli javob bera olmadi ({reasons}). Keyinroq qayta urinib ko‘ring."
    if local_only:
        msg += " " + NOT_SENT_TO_CLOUD
    return "providers_failed", msg


def interrupted_message(provider: str, kind: str) -> str:
    return f"Javob uzilib qoldi ({provider}: {ERROR_KIND_UZ.get(kind, kind)}). Qisman javob saqlandi."

"""Uzbek prompts of the deep research graph and the deterministic check problems fed back to revise."""

from typing import Any

from app.llm.types import Message
from app.references.review import Source, source_line

PLAN_FORMAT = '{"sub_questions": [{"question": "...", "search_text": "..."}]}'

PLAN_SYSTEM = """Siz iqtisodiyot bo‘yicha ilmiy tadqiqot rejasini tuzasiz.
Foydalanuvchi savolini 2–4 ta aniq kichik savolga bo‘ling: har biriga ilmiy maqolalar orqali alohida javob
topish mumkin bo‘lsin va ular birgalikda asosiy savolni qamrab olsin.
Har bir kichik savol uchun:
- question — kichik savolning o‘zi, o‘zbek tilida (lotin yozuvida);
- search_text — ilmiy bazalarda (OpenAlex, Crossref) qidirish uchun 2–6 ta inglizcha kalit so‘z.
Faqat JSON qaytaring, boshqa matn yozmang."""

_RULES = """Qoidalar:
1. Faqat quyida raqamlangan manbalarning sarlavhasi va annotatsiyasidagi ma’lumotlardan foydalaning.
   O‘zingizdan fakt, raqam, muallif yoki manba qo‘shmang.
2. Har bir da’vodan keyin manba raqamini kvadrat qavsda yozing: [1] yoki [2, 3].
   Faqat ro‘yxatdagi raqamlarni ishlating.
3. Har bir xatboshida kamida bitta manbaga ishora bo‘lsin.
4. Raqamlarni (foiz, koeffitsient, yil) faqat annotatsiyada bo‘lsa va aynan o‘sha ko‘rinishda keltiring.
   Raqamlarni o‘zingiz hisoblamang (farq, nisbat, o‘rtacha).
5. Manbalar bir-biriga zid bo‘lsa, buni ochiq ayting.
6. Sarlavha va adabiyotlar ro‘yxatini yozmang — ularni dastur o‘zi qo‘shadi.
7. Izoh (¹, ², *) va «Xulosa:», «Natija:» kabi yorliqlar yozmang; matn faqat oddiy xatboshilardan iborat."""

SECTION_SYSTEM = f"""Siz iqtisodiyot bo‘yicha ilmiy tadqiqot hisobotining bitta bo‘limini
o‘zbek tilida (lotin yozuvida) yozasiz. Bo‘lim bitta kichik savolga manbalar asosida javob beradi:
2–3 xatboshi.
{_RULES}"""

INTRO_SYSTEM = f"""Siz iqtisodiyot bo‘yicha ilmiy tadqiqot hisobotining kirish qismini
o‘zbek tilida (lotin yozuvida) yozasiz. Kirish QISQA bo‘lsin: ko‘pi bilan 2 qisqa xatboshi, jami
taxminan 150 so‘z. Mazmuni — savolning dolzarbligi va hisobot qaysi kichik savollarni qaysi tartibda
ko‘rib chiqishi (bir gap bilan). Bo‘limlardagi natija va raqamlarni takrorlamang: ular bo‘limlarda va
xulosada beriladi.
Sizga bo‘limlar matni beriladi; ulardagi da’volarni o‘sha manba raqamlari bilan keltiring.
Hisobot tuzilishini tavsiflovchi gap ham tekshiriladi: har bir xatboshida kamida bitta [n] bo‘lishi shart.
Shuning uchun bu gapni alohida xatboshi qilmang — uni dolzarblik haqidagi iqtibosli xatboshining oxiriga
qo‘shing. Bu gap da’vo emas, hisobot rejasi: unga manba raqami qo‘ymang.
Noto‘g‘ri (iqtibossiz alohida xatboshi): «… dolzarb masala [3].

Ushbu hisobot investitsiyalarning o‘sishga, tarmoqlarga va hududlarga ta’sirini ko‘rib chiqadi.»
To‘g‘ri (bitta xatboshi): «… dolzarb masala [3]. Ushbu hisobot investitsiyalarning o‘sishga, tarmoqlarga
va hududlarga ta’sirini ko‘rib chiqadi.»
{_RULES}"""

CONCLUSION_SYSTEM = f"""Siz iqtisodiyot bo‘yicha ilmiy tadqiqot hisobotining xulosa qismini
o‘zbek tilida (lotin yozuvida) yozasiz: asosiy savolga qisqa javob, manbalar orasidagi kelishuv va farqlar,
keyingi tadqiqot uchun ochiq savollar, 1–2 xatboshi. Sizga bo‘limlar matni beriladi; ulardagi da’volarni
o‘sha manba raqamlari bilan keltiring. Ochiq savollar va yakuniy fikr uchun alohida xatboshi ochmang:
ularni o‘zi tayangan manba raqami bilan oxirgi xatboshi ichida yozing. Oxirgi xatboshi ham kamida bitta
manbaga ishora qilsin.
{_RULES}"""


def plan_messages(question: str) -> list[Message]:
    user = f"Tadqiqot savoli: “{question}”.\nFaqat JSON qaytaring: {PLAN_FORMAT}"
    return [Message("system", PLAN_SYSTEM), Message("user", user)]


def plan_repair(previous: str, reason: str) -> list[Message]:
    return [
        Message("assistant", previous[:4000]),
        Message(
            "user",
            f"Javobingizni qabul qilib bo‘lmadi: {reason}. 2–4 ta kichik savol bo‘lsin. "
            f"Faqat shu formatdagi JSON qaytaring: {PLAN_FORMAT}",
        ),
    ]


def section_messages(question: str, sub_question: str, sources: list[Source]) -> list[Message]:
    lines = "\n\n".join(source_line(s) for s in sources)
    numbers = ", ".join(str(s.n) for s in sources)
    user = (
        f"Asosiy savol: {question}\n"
        f"Bo‘lim savoli: {sub_question}\n\n"
        f"Manbalar (faqat shu raqamlardan foydalaning: {numbers}):\n\n{lines}\n\n"
        "Shu manbalar asosida bo‘lim savoliga javob beradigan bo‘limni yozing."
    )
    return [Message("system", SECTION_SYSTEM), Message("user", user)]


def synthesis_messages(
    kind: str, question: str, sections: list[tuple[str, str]], sources: list[Source]
) -> list[Message]:
    """`sections`: (heading, text) of the written sections; `sources`: all numbered sources (titles only)."""
    titles = "\n".join(
        f"[{s.n}] {s.reference.full_title()}" + (f" ({s.reference.year})" if s.reference.year else "")
        for s in sources
    )
    body = "\n\n".join(f"### {h}\n{t}" for h, t in sections)
    what = "kirish" if kind == "intro" else "xulosa"
    user = (
        f"Asosiy savol: {question}\n\nManbalar:\n{titles}\n\nBo‘limlar:\n\n{body}\n\n"
        f"Shu bo‘limlar asosida hisobotning {what} qismini yozing."
    )
    system = INTRO_SYSTEM if kind == "intro" else CONCLUSION_SYSTEM
    return [Message("system", system), Message("user", user)]


def problems(check: dict[str, Any], allowed: list[int]) -> list[str]:
    """Concrete, deterministic list of what the checker found (fed back to the model in revise)."""
    out: list[str] = []
    if check.get("truncated"):
        out.append(
            "Matn javob uzunligi chegarasida uzilib qoldi. "
            "Qisqaroq yozing va oxirgi gapni oxirigacha tugating."
        )
    if check.get("no_citations"):
        out.append("Matnda birorta ham manbaga ishora yo‘q.")
    if check.get("invalid_markers"):
        out.append(
            "Ro‘yxatda yo‘q yoki bu qism uchun berilmagan manbaga ishora: "
            + ", ".join(check["invalid_markers"])
            + ". Faqat shu raqamlardan foydalaning: "
            + ", ".join(str(n) for n in allowed)
            + "."
        )
    for para in check.get("paragraphs_without_citation") or []:
        out.append(
            f"Bu xatboshida manbaga ishora yo‘q: «{para}». Unga tayangan manba raqamini qo‘shing; "
            "manbaga tayanmasa, uni manbali xatboshiga qo‘shib yuboring yoki olib tashlang."
        )
    unverified = (check.get("numbers") or {}).get("unverified") or []
    if unverified:
        out.append(
            "Bu raqamlar manbalar annotatsiyasida yo‘q: "
            + ", ".join(unverified)
            + ". Ularni olib tashlang yoki annotatsiyadagi aniq raqamni yozing."
        )
    return out


def revise_messages(base: list[Message], previous: str, found: list[str]) -> list[Message]:
    listed = "\n".join(f"- {p}" for p in found)
    return [
        *base,
        Message("assistant", previous),
        Message(
            "user",
            f"Tekshiruv matnda quyidagi kamchiliklarni topdi:\n{listed}\n\n"
            "Matnni shu kamchiliklarsiz, o‘sha qoidalar bo‘yicha qayta yozing. Faqat yangi matnni qaytaring.",
        ),
    ]

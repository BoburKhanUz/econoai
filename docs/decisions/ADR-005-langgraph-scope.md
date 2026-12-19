# ADR-005: LangGraph faqat real workflow ehtiyoji bo‘lganda

**Holat:** Qabul qilingan (foydalanuvchi qarori, 2026-12-19)

**Qaror:**
- Chat + vosita chaqirish — o‘z tool-calling siklimiz (LangGraph siz).
- Literature review / deep research (reja → qidiruv → o‘qish → yozish → tekshiruv, sikllar va holat bilan) — LangGraph,
  open_deep_research moslashtirilgan holda. Faqat `research/` modulida.
- Hisobot — oddiy ketma-ket funksiyalar.

**Qayta ko‘rib chiqish:** spike da open_deep_research moslashuvi juda murakkab chiqsa — oddiy pipeline bilan almashtiriladi.

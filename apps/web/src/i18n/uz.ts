// All user-facing UI text lives here (CLAUDE.md rule 9: Uzbek, Latin script).
export const uz = {
  appName: "EconoAI",
  tagline: "Iqtisodiy tadqiqotlar va tahlil uchun AI platforma",
  status: {
    title: "Tizim holati",
    refresh: "Yangilash",
    loading: "Tekshirilmoqda…",
    unreachable: "Backend bilan aloqa yo‘q",
    version: "Versiya",
    components: {
      api: "API",
      database: "Ma’lumotlar bazasi",
      pgvector: "Vektor qidiruv (pgvector)",
      worker: "Fon vazifalari (worker)",
    },
    states: {
      ok: "Ishlayapti",
      error: "Xato",
      not_running: "Ishlamayapti",
      unknown: "Noma’lum",
    },
    lastSeen: (s: number) => `${s} soniya oldin`,
  },
  workerCheck: {
    title: "Worker tekshiruvi",
    run: "Tekshirish",
    queued: "Navbatda…",
    running: "Bajarilmoqda…",
    succeeded: "Worker vazifani bajardi",
    failed: "Vazifa bajarilmadi",
    timeout: "Worker 15 soniya ichida javob bermadi",
  },
  footer: "0-bosqich: platforma skeleti. Funksiyalar keyingi bosqichlarda qo‘shiladi.",
} as const;

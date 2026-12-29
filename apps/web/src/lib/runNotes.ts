// Notes of a computed result, written by the backend (services/api/app/analysis/*.py). A line that only says how
// something was calculated can wait behind «Jadval»; every other line, also one unknown here, is a caveat and stays
// next to the result.
const METHOD = [
  /^Modellar oxirgi \d+ ta kuzatuvda/,
  /^Ishonch oralig‘i: \d+%\.$/,
  /^Ishonch oralig‘i \d+% asimptotik/,
  /^Yakuniy model qoldiqlari Ljung–Box testi bilan tekshirildi \(lag \d+\)\.$/,
  /^ARIMA farqlash tartibi d birlik ildiz testlari bilan tanlandi/,
  /^KPSS p-qiymati statsmodels jadvalidan/,
  /^Standart xatolar geteroskedastiklikka chidamli/,
  /^Standart xatolar obyektlar .*bo‘yicha klasterlangan/,
  /^Vaqt effektlari barcha modellarga kiritildi/,
  /^Hausman testi klassik shaklda/,
  /^Model: /,
  /^Lag soni /,
  /^Darajadagi VAR lag soni /,
  /^H0: qatorda birlik ildiz bor/,
  /^VAR\(\d+\): /,
  /^Koeffitsientlar t-test bilan baholangan/,
  /^Ortogonallashtirilgan impuls javoblari/,
  /^Prognoz xatosi dispersiyasining dekompozitsiyasi/,
  /^Kritik qiymatlar — /,
  /^Kointegratsiya vektori birinchi ustun/,
  /^Engle–Granger ikki bosqichli testi/,
];

export function splitNotes(notes: string[]): { caveats: string[]; method: string[] } {
  const method = notes.filter((n) => METHOD.some((re) => re.test(n)));
  return { caveats: notes.filter((n) => !method.includes(n)), method };
}

/** Lines of the cleaning report that say something may be wrong with the table (datasets/parsing.py). */
export const reportWarnings = (report: string[]) =>
  report.filter((r) => /o‘qilmadi va bo‘sh deb olindi|aynan takrori|keng formatda/.test(r));

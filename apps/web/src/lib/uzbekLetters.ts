// The local model types a straight apostrophe for letters of the Uzbek alphabet («bo'lsa», «ta'sir»). This writes them
// as the orthography has them, for display only: the checks still read the original text. The same rule as
// services/api/app/reports/plain_math.py `uzbek_letters`, so the report and the screen agree.

const O_G = /(?<=[oOgG])['`ʼʻ’](?=\p{L})/gu;
const TUTUQ = /(?<=\p{L})['`ʼ](?=\p{L})/gu;

export function uzbekLetters(text: string): string {
  return text.replace(O_G, "‘").replace(TUTUQ, "’");
}

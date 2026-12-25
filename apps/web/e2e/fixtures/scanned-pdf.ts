// Builds an image-only ("scanned") one-page PDF for the OCR e2e test (ADR-020): no text layer, only a picture of
// text. The text is our own (no third-party content). The browser renders it to a JPEG and the JPEG is wrapped in a
// minimal PDF (DCTDecode image XObject), so no binary fixture is committed and no extra dependency is needed.
// Same text as the OCR check of docs/audit/logs/2026-12-24-regress-911c445/new_features_probe.py.
//
// Write the file for a manual look (e.g. `pdftotext` must print nothing, `pdfimages -list` one image):
//   cd apps/web && node --experimental-transform-types --no-warnings=ExperimentalWarning e2e/fixtures/scanned-pdf.ts /tmp/skan.pdf
import type { Browser } from "@playwright/test";

/** Rendered lines (Uzbek Latin and English). The test looks for these words in the OCR excerpts. */
export const SCANNED_LINES = [
  "Hududiy investitsiyalar va iqtisodiy o‘sish",
  "Samarqand viloyatida asosiy kapitalga investitsiyalar",
  "2024 yilda sezilarli darajada oshdi.",
  "Investitsiyalar sanoat va qishloq xo‘jaligiga yo‘naltirildi.",
  "Region investment and economic growth.",
];

/** A4 at 150 dpi. */
const WIDTH = 1240;
const HEIGHT = 1754;
const A4_PT: [number, number] = [595.28, 841.89];

const html = (lines: string[]) => `<!doctype html><html><head><meta charset="utf-8"><style>
  html, body { margin: 0; background: #fff; }
  body { padding: 120px 110px; font: 30px/1.8 "DejaVu Sans", "Liberation Sans", Arial, sans-serif; color: #000; }
  p { margin: 0; }
</style></head><body>${lines.map((l) => `<p>${l}</p>`).join("")}</body></html>`;

/** Minimal PDF 1.4 with one page that only draws the given baseline JPEG over the whole A4 page. */
export function jpegToPdf(jpeg: Buffer, width: number, height: number): Buffer {
  const [pw, ph] = A4_PT;
  const content = Buffer.from(`q ${pw} 0 0 ${ph} 0 0 cm /Im0 Do Q\n`, "latin1");
  const objects: Buffer[] = [
    Buffer.from("<< /Type /Catalog /Pages 2 0 R >>", "latin1"),
    Buffer.from("<< /Type /Pages /Kids [3 0 R] /Count 1 >>", "latin1"),
    Buffer.from(`<< /Type /Page /Parent 2 0 R /MediaBox [0 0 ${pw} ${ph}] /Resources << /XObject << /Im0 4 0 R >> >> /Contents 5 0 R >>`, "latin1"),
    Buffer.concat([
      Buffer.from(
        `<< /Type /XObject /Subtype /Image /Width ${width} /Height ${height} /ColorSpace /DeviceRGB /BitsPerComponent 8 /Filter /DCTDecode /Length ${jpeg.length} >>\nstream\n`,
        "latin1",
      ),
      jpeg,
      Buffer.from("\nendstream", "latin1"),
    ]),
    Buffer.concat([Buffer.from(`<< /Length ${content.length} >>\nstream\n`, "latin1"), content, Buffer.from("endstream", "latin1")]),
  ];
  const parts: Buffer[] = [Buffer.from("%PDF-1.4\n%\xe2\xe3\xcf\xd3\n", "latin1")];
  const offsets: number[] = [];
  let size = parts[0].length;
  objects.forEach((body, i) => {
    offsets.push(size);
    const obj = Buffer.concat([Buffer.from(`${i + 1} 0 obj\n`, "latin1"), body, Buffer.from("\nendobj\n", "latin1")]);
    parts.push(obj);
    size += obj.length;
  });
  const xref = [`xref\n0 ${objects.length + 1}\n`, "0000000000 65535 f \n", ...offsets.map((o) => `${String(o).padStart(10, "0")} 00000 n \n`)].join("");
  parts.push(Buffer.from(`${xref}trailer\n<< /Size ${objects.length + 1} /Root 1 0 R >>\nstartxref\n${size}\n%%EOF\n`, "latin1"));
  return Buffer.concat(parts);
}

/** Renders SCANNED_LINES in a fresh browser context (no app, no network) and returns the image-only PDF. */
export async function scannedPdf(browser: Browser, lines: string[] = SCANNED_LINES): Promise<Buffer> {
  const context = await browser.newContext({ viewport: { width: WIDTH, height: HEIGHT }, deviceScaleFactor: 1 });
  try {
    const page = await context.newPage();
    await page.setContent(html(lines));
    await page.evaluate(() => document.fonts.ready);
    const jpeg = await page.screenshot({ type: "jpeg", quality: 95 });
    return jpegToPdf(jpeg, WIDTH, HEIGHT);
  } finally {
    await context.close();
  }
}

// CLI: write the PDF to the given path (see the header).
if (process.argv[1] && /scanned-pdf\.ts$/.test(process.argv[1]) && process.argv[2]) {
  const out = process.argv[2];
  void (async () => {
    const { chromium } = await import("@playwright/test");
    const { writeFileSync } = await import("node:fs");
    const browser = await chromium.launch(process.env.E2E_CHROMIUM_EXECUTABLE ? { executablePath: process.env.E2E_CHROMIUM_EXECUTABLE } : {});
    try {
      writeFileSync(out, await scannedPdf(browser));
      console.log(`written ${out}`);
    } finally {
      await browser.close();
    }
  })();
}

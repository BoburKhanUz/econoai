"""Text of a PDF, page by page, in a separate process (ADR-032).

A PDF from the internet is untrusted: PDFium is native code, so it runs outside the API process with a limit
on memory, processor time and wall time. Run as `python -m app.connectors.pdf_text` (PDF on stdin, JSON out).
Only the text layer is read, no OCR: the user is waiting. A scan gives no text and the abstract is used.
"""

import asyncio
import json
import re
import sys

MAX_PAGES, MAX_CHARS = 80, 250_000
MEMORY, CPU_SECONDS, WALL_SECONDS = 1024**3, 15, 20.0
_CONTROL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f\ufffe\uffff\ud800-\udfff]")


class PdfTextError(Exception):
    pass


def read_pages(data: bytes) -> list[str]:
    import pypdfium2 as pdfium

    pdf = pdfium.PdfDocument(data)
    pages, size = [], 0
    for i in range(min(len(pdf), MAX_PAGES)):
        text = _CONTROL.sub(" ", pdf[i].get_textpage().get_text_range())
        pages.append(text)
        size += len(text)
        if size > MAX_CHARS:
            break
    return pages


async def extract(data: bytes) -> list[str]:
    proc = await asyncio.create_subprocess_exec(
        sys.executable,
        "-m",
        "app.connectors.pdf_text",
        stdin=asyncio.subprocess.PIPE,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.DEVNULL,
    )
    try:
        out, _ = await asyncio.wait_for(proc.communicate(data), WALL_SECONDS)
    except TimeoutError as e:
        raise PdfTextError("timeout") from e
    finally:
        if proc.returncode is None:
            proc.kill()
            await proc.wait()
    if proc.returncode != 0:
        raise PdfTextError(f"exit {proc.returncode}")
    return json.loads(out)


def main() -> None:
    import resource

    resource.setrlimit(resource.RLIMIT_AS, (MEMORY, MEMORY))
    resource.setrlimit(resource.RLIMIT_CPU, (CPU_SECONDS, CPU_SECONDS))
    json.dump(read_pages(sys.stdin.buffer.read()), sys.stdout)


if __name__ == "__main__":
    main()

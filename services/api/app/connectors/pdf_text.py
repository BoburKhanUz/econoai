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
# A whole issue of a journal in one file (ADR-048): a real one has 2375 pages and 7 million characters.
ISSUE_PAGES, ISSUE_CHARS = 4000, 15_000_000
ISSUE_CPU_SECONDS, ISSUE_WALL_SECONDS = 60, 90.0
_CONTROL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f\ufffe\uffff\ud800-\udfff]")


class PdfTextError(Exception):
    pass


def read_pages(data: bytes, max_pages: int = MAX_PAGES, max_chars: int = MAX_CHARS) -> list[str]:
    import pypdfium2 as pdfium

    pdf = pdfium.PdfDocument(data)
    pages, size = [], 0
    for i in range(min(len(pdf), max_pages)):
        page = pdf[i]
        text = _CONTROL.sub(" ", page.get_textpage().get_text_range())
        page.close()  # a whole issue would not fit in the memory limit
        pages.append(text)
        size += len(text)
        if size > max_chars:
            break
    return pages


async def extract(data: bytes, issue: bool = False) -> list[str]:
    proc = await asyncio.create_subprocess_exec(
        sys.executable,
        "-m",
        "app.connectors.pdf_text",
        *(["issue"] if issue else []),
        stdin=asyncio.subprocess.PIPE,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.DEVNULL,
    )
    try:
        out, _ = await asyncio.wait_for(proc.communicate(data), ISSUE_WALL_SECONDS if issue else WALL_SECONDS)
    except TimeoutError as e:
        raise PdfTextError("timeout") from e
    finally:
        if proc.returncode is None:
            proc.kill()
            await proc.wait()
    if proc.returncode != 0:
        raise PdfTextError(f"exit {proc.returncode}")
    return json.loads(out)


async def extract_issue(data: bytes) -> list[str]:
    return await extract(data, issue=True)


def read_issue(data: bytes) -> list[str]:
    """Every page of a large file, for programs that wait: the harvest and the worker."""
    return asyncio.run(extract_issue(data))


def main() -> None:
    import resource

    resource.setrlimit(resource.RLIMIT_AS, (MEMORY, MEMORY))
    issue = sys.argv[1:] == ["issue"]
    seconds = ISSUE_CPU_SECONDS if issue else CPU_SECONDS
    resource.setrlimit(resource.RLIMIT_CPU, (seconds, seconds))
    data = sys.stdin.buffer.read()
    json.dump(read_pages(data, ISSUE_PAGES, ISSUE_CHARS) if issue else read_pages(data), sys.stdout)


if __name__ == "__main__":
    main()

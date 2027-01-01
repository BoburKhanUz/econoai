"""The articles of a whole issue or a collection of papers that exists only as one PDF (ADR-048).

Such a file has no list of articles a program can rely on: one real issue has a table of contents, another has
none. What every article has is its own beginning: the title in capitals, the authors, where they work, and a
summary that starts with its name («Annotatsiya», «Аннотация», «Abstract»). Only what is found this way is
taken; an article whose beginning is not clear is left out, never given to another author.
"""

import re
from dataclasses import dataclass, field

from app.connectors.text import clean_text

MIN_ARTICLES = 3  # fewer beginnings than this: an article or a book, not a collection
HEAD_LINES = 30  # between the title and the summary
SAME_ARTICLE = 6000  # characters: the title and the summary again in another language
MIN_TITLE, MAX_TITLE = 12, 400
MAX_ABSTRACT = 2000
MAX_AUTHORS = 8

_SUMMARY = re.compile(
    r"^[\s\W]*(?:ann?otats?iya(?:si)?|анн?отация(?:си)?|abstra[ck]t|ann?otation|summary|rezyume|резюме)"
    r"\b\s*[:.\-–—]?",
    re.IGNORECASE,
)
_KEYS = re.compile(
    r"\b(?:kalit\s+so['‘’ʻʼ`]?z|tayanch\s+(?:so['‘’ʻʼ`]?z|ibora)|key\s?words?|ключ\w+\s+слова|калит\s+сўз|таянч\s+(?:сўз|ибора))",
    re.IGNORECASE,
)
_REFERENCES = re.compile(
    r"^\W*(?:\w{1,4}[.)]\s*)?(?:"
    r"(?:(?:list\s+of\s+)?(?:used\s+)?(?:references?|literature)|bibliography|literature\s+cited)\W*$|"
    r"(?:adabiyotlar|manbalar)(?:\s+ro['‘’ʻʼ`]?[yx]\w*)?\W*$|адабиётлар(?:\s+рўйхат\w*)?\W*$|"
    r"(?:f\w+dalan\w+|ishlatilgan)\s+(?:manba\w*\s+va\s+)?(?:adabiyot|manba)\w*.{0,45}$|"
    r"(?:ф\w+далан\w+)\s+(?:манба\w*\s+ва\s+)?(?:адабиёт|манба)\w*.{0,45}$|"
    r"список\s*(?:\w+\s+){0,3}(?:литератур|источник)\w*.{0,20}$|"
    r"(?:использован\w*\s+|источники\s+)?литератур[аы]\W*$)",
    re.IGNORECASE,
)
_RUNNING = re.compile(r"www\.|jurnali|журнал|journal|maxsus\s+son|issn|^\W*\d+\W*$", re.IGNORECASE)
_WORK = re.compile(
    r"universitet|university|университет|institut|институт|akademiya|академи|academy|kafedra|кафедр|department|"
    r"professor|профессор|dotsent|доцент|docent|o['‘’ʻʼ`]?qituvchi|ўқитувчи|преподаватель|lecturer|teacher|student|"
    r"talaba|талаба|студент|magistr|магистр|master|doktorant|докторант|phd|dsc|tadqiqotchi|изланувчи|researcher|"
    r"соискатель|direktor|директор|director|vazirlig|министерств|ministry|bo['‘’ʻʼ`]?lim|отдел|markaz|центр|"
    r"center|bank|банк|respublika|республик|republic|o['‘’ʻʼ`]zbekiston|ўзбекистон|узбекистан|uzbekistan|toshkent|"
    r"ташкент|tashkent|filial|филиал|branch|fakultet|факультет|faculty|fanlar|фан\b|наук|college|kollej|maktab|"
    r"school|mutaxassis|specialist|специалист|e-?mail|orcid|@|http",
    re.IGNORECASE,
)
# A line that is not part of a title although it is in capitals: a code or the end of a list of references.
_CODE = re.compile(
    r"^\W*(?:udc|удк|uo['‘’ʻʼ`]?k|ўўк|уўк|jel|issn)\b|\b(?:doi|orcid|ieee|isbn)\b|//|https?:|"
    r"^\W*\d+\s?[.)]|^\W*\d[\d.,/ ]+\b|"
    r"\((?:19|20)\d\d\)|\(\d{1,3}\)|\b\d{1,3}[-–]\d{1,3}\b|[,.–-]\s*(?:19|20)\d\d\s*(?:[.,]|$)",
    re.IGNORECASE,
)
_RANK = re.compile(
    r"^(?:(?:phd|dsc|mrs?|ms|dr|prof(?:essor)?|assistant|assistent|talaba|student|ilmiy\s+rahbar|doktorant|"
    r"senior\s+lecturer|doctor\s+of\s+science|профессор|доцент|научный\s+руководитель|илмий\s+раҳбар|проф|доц)\b\W*)+",
    re.IGNORECASE,
)
_POSITION = re.compile(
    r"^\s*(?:assist|ассист|prof|проф|senior|head|lecturer|teacher|student|talaba|студент|dots|доц|docent|phd|dsc|"
    r"doktorant|докторант|magistr|магистр|researcher|o['‘’ʻʼ`]qituvchi|ўқитувчи|преподаватель|t\.f|i\.f|к\.э|д\.э)",
    re.IGNORECASE,
)
_DEGREE = re.compile(r"\((?:phd|dsc)\)|,?\s*\b(?:phd|dsc|prof\.?|dots\.?|проф\.?|доц\.?)\s*$", re.IGNORECASE)
_L = r"[^\W\d_]"
_WORD = rf"(?:[A-ZА-ЯЁЎҚҒҲ]{_L}*(?:['‘’ʻʼ`-]{_L}+)*|[A-ZА-ЯЁЎҚҒҲ][a-zа-я]?\.)"
_SON = r"(?:o['‘’ʻʼ`]?g['‘’ʻʼ`]?li|ug['‘’ʻʼ`]?li|ulı|uli|kiz|ўғли|угли|qizi|kizi|қизи|кизи)"
_NAME = re.compile(rf"{_WORD}(?:\s*{_WORD}){{1,3}}(?:\s+{_SON})?")
_SURE = re.compile(rf"\b{_SON}\b|\b\w\.\s?\w\.", re.IGNORECASE)  # a son, a daughter or initials: a person


@dataclass
class Article:
    title: str
    authors: list[str]
    abstract: str | None
    first: int  # page of the file, from 1
    text: list[str]  # its own words, page by page from `first`

    @property
    def last(self) -> int:
        return self.first + len(self.text) - 1


@dataclass
class _Line:
    page: int
    text: str
    at: int = 0
    marks: set[str] = field(default_factory=set)


# Uzbek and Russian texts are often typed with look-alike letters of the other alphabet («Aннотация» with a
# Latin A). Words are compared in both spellings; what is shown stays as printed.
_LATIN, _CYRILLIC = "AaBCcEeHKMOoPpTXxy", "АаВСсЕеНКМОоРрТХху"
_TO_LATIN, _TO_CYRILLIC = str.maketrans(_CYRILLIC, _LATIN), str.maketrans(_LATIN, _CYRILLIC)


def _is(pattern: re.Pattern[str], text: str) -> re.Match[str] | None:
    for t in (text, text.translate(_TO_LATIN), text.translate(_TO_CYRILLIC)):
        if m := pattern.search(t):
            return m
    return None


def _capitals(text: str) -> bool:
    letters = [c for c in text if c.isalpha()]
    return len(letters) >= 3 and sum(c.isupper() for c in letters) >= 0.8 * len(letters)


def _names(text: str) -> list[str]:
    """The names in a line of authors; nothing when the line says anything else."""
    out = []
    for part in re.split(r"[,;]|\s+(?:va|ва|and|и)\s+", re.sub(r"[¹²³⁴⁵*]|(?<=\w)\d\b|^\W*\d+\W+", "", text)):
        part = _DEGREE.sub("", part.strip(" .:–-\t")).strip()
        if not part:
            continue
        if not _NAME.fullmatch(part):
            return []
        if not re.search(r"[a-zа-яўқғҳё]{3}", part) or part.lower().replace(".", "") in ("dsc", "phd"):
            continue  # «TDIU», «D.Sc»
        out.append(part)
    return out


def _people(text: str) -> list[str]:
    """A line of names, or the name at the start of «Name, where they work»."""
    text = _RANK.sub("", _DEGREE.sub("", text.strip(" ,.;:–-\t")))
    if not _is(_WORK, text):
        return _names(text)
    first, *rest = re.split(r"[,(]|\s[–—-]\s", text, maxsplit=1)
    if not rest or _is(_WORK, first):
        return []
    sure = _POSITION.match(rest[0])  # «Islom Karimov, 49» is a street
    return [n for n in _names(first) if sure or len(n.split()) >= 3 or _SURE.search(n)]


def _lines(pages: list[str]) -> list[_Line]:
    out, at = [], 0
    for number, page in enumerate(pages, 1):
        raw = [t for line in page.replace("\ufffe", "-").splitlines() if (t := " ".join(line.split()))]
        for i, text in enumerate(raw):
            if i < 3 and len(text) < 120 and _RUNNING.search(text):
                continue  # the running head and the page number
            out.append(_Line(number, text, at))
            at += len(text)
    return out


def _head(lines: list[_Line], summary: int) -> tuple[int, int] | None:
    """Where the title before this summary is: the nearest lines in capitals above it that are not a name or
    a place of work."""
    low = max(0, summary - HEAD_LINES)
    i = summary - 1
    while i >= low:
        text = lines[i].text
        if _is(_REFERENCES, text) or _is(_SUMMARY, text) or _is(_KEYS, text):
            return None
        if _capitals(text) and not _is(_CODE, text) and not (_SURE.search(text) and _names(text.title())):
            end = i + 1
            while i - 1 >= low and lines[i - 1].page == lines[i].page and _capitals(lines[i - 1].text):
                if _is(_REFERENCES, lines[i - 1].text) or _is(_CODE, lines[i - 1].text):
                    break
                i -= 1
            return i, end
        i -= 1
    return None


def beginnings(pages: list[str]) -> list[Article]:
    """Every article, also one whose authors are not clear (`authors` is empty): it ends the one before it."""
    lines = _lines(pages)
    found: list[tuple[int, int, int]] = []  # title from, to, summary
    for n, line in enumerate(lines):
        labelled = _is(_SUMMARY, line.text)
        if not labelled and not _is(_KEYS, line.text):
            continue
        head = _head(lines, n)  # None for the key words under a summary already seen
        if head is None or (labelled and not any(_is(_KEYS, x.text) for x in lines[n : n + 60])):
            continue
        if found and line.at - lines[found[-1][2]].at < SAME_ARTICLE:
            between = lines[found[-1][2] : head[0]]
            if not any(_is(_REFERENCES, x.text) for x in between):
                continue  # the same article in another language
        found.append((*head, n))
    if len(found) < MIN_ARTICLES:
        return []
    out = []
    for k, (begin, end, summary) in enumerate(found):
        authors: list[str] = []
        for x in lines[end:summary]:
            authors += [a for a in _people(x.text) if a not in authors]
        if not authors and end - begin > 1 and _SURE.search(lines[end - 1].text):  # a name in capitals too
            authors = _names(lines[end - 1].text.title())
            end -= bool(authors)
        title = clean_text(" ".join(x.text for x in lines[begin:end])) or ""
        if not MIN_TITLE <= len(title) <= MAX_TITLE:
            authors = []  # not a title
        label, text, size = _is(_SUMMARY, lines[summary].text), [], 0
        if label:  # without the label it is not sure where the summary begins
            text.append(lines[summary].text[label.end() :])
            for x in lines[summary + 1 :]:
                if _is(_KEYS, x.text) or size > MAX_ABSTRACT:
                    break
                text.append(x.text)
                size += len(x.text)
        # The words of an article end at its list of references: after it there may be one more article whose
        # beginning was not seen, and its words must not be given to this author.
        following = found[k + 1][0] if k + 1 < len(found) else len(lines)
        stop = next(
            (n for n in range(summary, following) if _is(_REFERENCES, lines[n].text)),
            following,
        )
        own = lines[begin:stop]
        out.append(
            Article(
                title,
                authors[:MAX_AUTHORS],
                clean_text(" ".join(text)),
                own[0].page,
                ["\n".join(x.text for x in own if x.page == p) for p in range(own[0].page, own[-1].page + 1)],
            )
        )
    return out


def split(pages: list[str]) -> list[Article]:
    """The articles whose title and authors are both clear."""
    return [a for a in beginnings(pages) if a.authors]


def _letters(text: str) -> str:
    return re.sub(r"[\W_]", "", text.translate(_TO_LATIN).lower())


def owners(articles: list[Article], blocks: list[tuple[str, int | None]]) -> list[Article | None]:
    """Whose words each part of the file is, for parts read by another program in the same order. None: of no
    article, after its references, or not sure: on a page where one article ends and another begins, parts are
    told apart only when the title itself is seen among them."""
    out: list[Article | None] = [None] * len(blocks)
    marks: dict[int, int] = {}  # article → the part where its title is
    for k, a in enumerate(articles):
        name = _letters(a.title)
        for i, (text, page) in enumerate(blocks):
            part = _letters(text)
            if page == a.first and len(part) >= 8 and (name.startswith(part) or part.startswith(name)):
                marks[k] = i
                break
    first = {a.first for a in articles}
    for k, a in enumerate(articles):
        ended = False
        for i, (text, page) in enumerate(blocks):
            if page is None or not a.first <= page <= a.last or ended:
                continue
            if page == a.first and (k not in marks or i < marks[k]):
                continue
            ended = _is(_REFERENCES, text) is not None
            nxt = k + 1 if k + 1 < len(articles) else None
            if page in first and page != a.first and nxt is not None:
                if nxt not in marks or i >= marks[nxt]:
                    continue
            if not ended:
                out[i] = a if a.authors else None
    return out

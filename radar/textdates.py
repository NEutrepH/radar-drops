"""Repère les dates et heures dans un texte en français ou en anglais.

« vendredi 5 décembre à 18h », « DROP 05.12 — 18:00 », « Friday 6PM GMT », « demain 19h »,
« 2026-12-05T18:00:00+01:00 »… Tout est ramené à une date (et une heure si on la connaît).
"""
from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo

PARIS = ZoneInfo("Europe/Paris")

MONTHS_FR = {
    "janvier": 1, "janv": 1, "fevrier": 2, "fevr": 2, "fev": 2, "mars": 3, "avril": 4, "avr": 4,
    "mai": 5, "juin": 6, "juillet": 7, "juil": 7, "aout": 8, "septembre": 9, "sept": 9,
    "octobre": 10, "novembre": 11, "decembre": 12,
}
MONTHS_EN = {
    "january": 1, "jan": 1, "february": 2, "feb": 2, "march": 3, "april": 4, "apr": 4, "may": 5,
    "june": 6, "jun": 6, "july": 7, "jul": 7, "august": 8, "aug": 8, "september": 9, "sep": 9,
    "sept": 9, "october": 10, "oct": 10, "november": 11, "nov": 11, "december": 12, "dec": 12,
}
MONTHS_ALL = {**MONTHS_FR, **MONTHS_EN}
WEEKDAYS = {
    "lundi": 0, "mardi": 1, "mercredi": 2, "jeudi": 3, "vendredi": 4, "samedi": 5, "dimanche": 6,
    "monday": 0, "tuesday": 1, "wednesday": 2, "thursday": 3, "friday": 4, "saturday": 5, "sunday": 6,
}
WD_ABBR_EN = {"mon": 0, "tue": 1, "tues": 1, "wed": 2, "thu": 3, "thur": 3, "thurs": 3, "fri": 4, "sat": 5, "sun": 6}

TZ_WORDS = {
    "cet": "Europe/Paris", "cest": "Europe/Paris", "paris": "Europe/Paris", "heure de paris": "Europe/Paris",
    "gmt": "Europe/London", "bst": "Europe/London", "uk": "Europe/London", "uk time": "Europe/London",
    "london": "Europe/London", "utc": "UTC", "est": "America/New_York", "edt": "America/New_York",
    "et": "America/New_York", "pst": "America/Los_Angeles", "pdt": "America/Los_Angeles", "pt": "America/Los_Angeles",
}


def _alt(words) -> str:
    return "|".join(sorted((re.escape(w) for w in words), key=len, reverse=True))


def norm(s: str) -> str:
    """Minuscules, sans accents, espaces et tirets simplifiés (même longueur que l'original en pratique)."""
    s = unicodedata.normalize("NFC", s)
    out = []
    for ch in s:
        base = unicodedata.normalize("NFKD", ch)
        base = "".join(c for c in base if not unicodedata.combining(c)) or ch
        if len(base) != 1:
            base = ch
        out.append(base)
    s = "".join(out)
    s = (
        s.replace("\u00a0", " ").replace("\u202f", " ").replace("’", "'")
        .replace("–", "-").replace("—", "-").replace("·", " ")
    )
    return s.lower()


_WD = _alt(WEEKDAYS)
_WDA = _alt(WD_ABBR_EN)
_MALL = _alt(MONTHS_ALL)
_MEN = _alt(k for k in MONTHS_EN if k != "mar")

RE_ISO = re.compile(
    r"\b(20\d\d)-(\d\d)-(\d\d)(?:[t ](\d\d):(\d\d)(?::\d\d(?:\.\d+)?)?(z|[+-]\d\d:?\d\d)?)?"
)
RE_TXT_DM = re.compile(
    rf"\b(?:(?:{_WD}|{_WDA})\.?,?\s+)?(?:le\s+)?(\d{{1,2}})(?:er|eme|e|st|nd|rd|th)?(?:\s+of)?\s+({_MALL})\b\.?(?:\s+(20\d\d))?"
)
RE_TXT_MD = re.compile(
    rf"\b(?:(?:{_WD}|{_WDA})\.?,?\s+)?({_MEN})\b\.?\s+(\d{{1,2}})(?:st|nd|rd|th)?\b(?:,?\s+(20\d\d))?"
)
RE_NUM = re.compile(
    r"(?<![\d.,/:€$£-])(\d{1,2})[/.](\d{1,2})(?:[/.](20\d\d|\d\d))?"
    r"(?![\d.,/:%])(?!\s?(?:€|eur|\$|£|%|cm|mm|kg|g\b|ml|l\b|jours?|days?|j\b|semaines?|weeks?|mois|h\b|ans?\b))"
)
RE_REL = re.compile(
    r"\b(aujourd'hui|aujourd hui|aujourdhui|today|ce soir|tonight|ce matin|this morning|apres-demain|apres demain|demain|tomorrow|ce week-?end|this weekend)\b"
)
RE_WDAY = re.compile(rf"\b(ce |cette |this |next |ce prochain )?(?<!black )(?<!cyber )(?<!blue )({_WD})(\s+prochain)?\b")
RE_WDAY_ABBR = re.compile(rf"(?<!black )(?<!cyber )\b({_WDA})\b\.?(?=\s*\d)")

RE_TIME_H = re.compile(r"(?<![\d:,.])([01]?\d|2[0-3])\s?h\s?([0-5]\d)?(?![\d])")
RE_TIME_C = re.compile(r"(?<![\d:,.])([01]?\d|2[0-3]):([0-5]\d)(?![\d:])")
RE_TIME_AP = re.compile(r"(?<![\d:,.])(1[0-2]|0?[1-9])(?::([0-5]\d))?\s?(am|pm|a\.m\.?|p\.m\.?)(?![a-z])")
RE_TIME_WORD = re.compile(r"\b(midi|noon|minuit|midnight)\b")
RE_TZ = re.compile(r"^\s*\(?\s*(" + _alt(TZ_WORDS) + r")\b")


@dataclass
class Found:
    d: date
    t: time | None
    tz: str | None
    start: int
    end: int
    weak: bool = False  # jour de la semaine seul, « demain »… : moins sûr

    def as_datetime(self, default_tz: str = "Europe/Paris") -> datetime | None:
        if self.t is None:
            return None
        tz = ZoneInfo(self.tz or default_tz)
        return datetime.combine(self.d, self.t, tzinfo=tz).astimezone(PARIS)


def _infer_year(month: int, day: int, today: date) -> date | None:
    try:
        cand = date(today.year, month, day)
    except ValueError:
        try:
            cand = date(today.year + 1, month, day)
        except ValueError:
            return None
    if cand < today - timedelta(days=45):
        try:
            cand = date(today.year + 1, month, day)
        except ValueError:
            return None
    elif cand > today + timedelta(days=320):
        try:
            cand = date(today.year - 1, month, day)
        except ValueError:
            return None
    return cand


def _mk_date(y: int | None, m: int, d: int, today: date) -> date | None:
    if not (1 <= m <= 12 and 1 <= d <= 31):
        return None
    if y is not None:
        if y < 100:
            y += 2000
        try:
            return date(y, m, d)
        except ValueError:
            return None
    return _infer_year(m, d, today)


def _time_at(s: str, pos: int, end_limit: int) -> tuple[time | None, str | None, int, int]:
    """Cherche une heure dans s[pos:end_limit]. Renvoie (heure, fuseau, début, fin)."""
    chunk = s[pos:end_limit]
    best = None
    for rx, kind in ((RE_TIME_AP, "ap"), (RE_TIME_H, "h"), (RE_TIME_C, "c"), (RE_TIME_WORD, "w")):
        m = rx.search(chunk)
        if not m:
            continue
        if best is None or m.start() < best[0].start():
            best = (m, kind)
    if not best:
        return None, None, -1, -1
    m, kind = best
    if kind == "w":
        word = m.group(1)
        t = time(12, 0) if word in ("midi", "noon") else time(0, 0)
    else:
        h = int(m.group(1))
        mi = int(m.group(2)) if m.group(2) else 0
        if kind == "ap":
            ap = m.group(3).replace(".", "")
            if ap == "pm" and h != 12:
                h += 12
            if ap == "am" and h == 12:
                h = 0
        elif mi == 0 and h < 6:
            # « sous 2h », « 1h de route » : pas une heure de drop
            return None, None, -1, -1
        t = time(h, mi)
    tz = None
    tzm = RE_TZ.match(chunk[m.end():])
    if tzm:
        tz = TZ_WORDS.get(tzm.group(1))
    return t, tz, pos + m.start(), pos + m.end()


def find_dates(text: str, now: datetime) -> list[Found]:
    """Toutes les dates trouvées dans le texte, avec l'heure qui les accompagne si elle est proche."""
    s = norm(text)
    today = now.astimezone(PARIS).date()
    taken: list[tuple[int, int]] = []
    out: list[Found] = []

    def free(a: int, b: int) -> bool:
        return all(b <= x or a >= y for x, y in taken)

    def add(dd: date | None, a: int, b: int, t: time | None = None, tz: str | None = None, weak=False):
        if dd is None or not free(a, b):
            return
        taken.append((a, b))
        if t is None:
            # heure juste après (« 5 décembre à 18h ») ou juste avant (« 18h, le 5 décembre »)
            t, tz2, ta, tb = _time_at(s, b, min(len(s), b + 45))
            if t is None:
                t, tz2, ta, tb = _time_at(s, max(0, a - 28), a)
            if t is not None:
                tz = tz or tz2
                taken.append((ta, tb))
        out.append(Found(dd, t, tz, a, b, weak))

    for m in RE_ISO.finditer(s):
        dd = _mk_date(int(m.group(1)), int(m.group(2)), int(m.group(3)), today)
        t = None
        tz = None
        if m.group(4):
            t = time(int(m.group(4)), int(m.group(5)))
            off = m.group(6)
            if off and dd:
                if off == "z":
                    sign, hh, mm = 1, 0, 0
                else:
                    sign = 1 if off[0] == "+" else -1
                    hh, mm = int(off[1:3]), int(off[-2:])
                dt = datetime.combine(dd, t, tzinfo=ZoneInfo("UTC")) - sign * timedelta(hours=hh, minutes=mm)
                local = dt.astimezone(PARIS)
                dd, t, tz = local.date(), local.time().replace(second=0, microsecond=0), "Europe/Paris"
        add(dd, m.start(), m.end(), t, tz)

    for m in RE_TXT_DM.finditer(s):
        y = int(m.group(3)) if m.group(3) else None
        add(_mk_date(y, MONTHS_ALL[m.group(2)], int(m.group(1)), today), m.start(), m.end())

    for m in RE_TXT_MD.finditer(s):
        y = int(m.group(3)) if m.group(3) else None
        add(_mk_date(y, MONTHS_EN[m.group(1)], int(m.group(2)), today), m.start(), m.end())

    for m in RE_NUM.finditer(s):
        a, b = int(m.group(1)), int(m.group(2))
        if (a, b) == (24, 7):
            continue
        y = int(m.group(3)) if m.group(3) else None
        before = s[max(0, m.start() - 3):m.start()]
        if any(c in before for c in "€$£"):
            continue
        dd = _mk_date(y, b, a, today)
        if dd is None and a <= 12 < b:  # format américain 12/25
            dd = _mk_date(y, a, b, today)
        add(dd, m.start(), m.end())

    for m in RE_REL.finditer(s):
        w = m.group(1)
        if w in ("today", "ce soir", "tonight", "ce matin", "this morning") or w.startswith("aujourd"):
            dd = today
        elif w in ("demain", "tomorrow"):
            dd = today + timedelta(days=1)
        elif w.startswith("apres"):
            dd = today + timedelta(days=2)
        else:  # week-end
            dd = today + timedelta(days=(5 - today.weekday()) % 7)
        add(dd, m.start(), m.end(), weak=True)

    for m in RE_WDAY.finditer(s):
        wd = WEEKDAYS[m.group(2)]
        delta = (wd - today.weekday()) % 7
        if delta == 0 and ((m.group(1) or "").strip() in ("next", "ce prochain") or m.group(3)):
            delta = 7
        add(today + timedelta(days=delta), m.start(), m.end(), weak=True)

    for m in RE_WDAY_ABBR.finditer(s):
        wd = WD_ABBR_EN[m.group(1)]
        delta = (wd - today.weekday()) % 7
        add(today + timedelta(days=delta), m.start(), m.end(), weak=True)

    out.sort(key=lambda f: f.start)
    return out


_TS_CONTEXT = re.compile(r"countdown|count-down|timer|drop|launch|release|opening|ouverture|lancement|deadline|end[_-]?date|target|start[_-]?date", re.I)
RE_TS_ATTR = re.compile(r"""(?P<ctx>[\w-]{0,40})\s*[=:]\s*["']?(?P<val>(?:20\d\d-\d\d-\d\d[T ]\d\d:\d\d(?::\d\d)?(?:\.\d+)?(?:Z|[+-]\d\d:?\d\d)?)|1[7-9]\d{8}(?:\d{3})?)\b""")
RE_JS_DATE = re.compile(r"""new\s+Date\(\s*["'](?P<val>[^"']{8,40})["']\s*\)""")


def countdown_targets(raw_html: str, now: datetime, with_context: bool = False) -> list:
    """Dates cibles de comptes à rebours cachées dans le HTML (attributs data-*, scripts).

    with_context=True renvoie des paires (date, texte autour) pour savoir si c'est un drop ou la fin d'une promo."""
    found: list[tuple[datetime, str]] = []
    for m in RE_TS_ATTR.finditer(raw_html):
        window = raw_html[max(0, m.start() - 160):m.end() + 40]
        if not _TS_CONTEXT.search(m.group("ctx") or "") and not _TS_CONTEXT.search(window):
            continue
        dt = _parse_any_dt(m.group("val"))
        if dt:
            found.append((dt, raw_html[max(0, m.start() - 600):m.end() + 600]))
    for m in RE_JS_DATE.finditer(raw_html):
        window = raw_html[max(0, m.start() - 200):m.end() + 40]
        if not _TS_CONTEXT.search(window):
            continue
        dt = _parse_any_dt(m.group("val"))
        if dt:
            found.append((dt, raw_html[max(0, m.start() - 600):m.end() + 600]))
    lo, hi = now - timedelta(hours=12), now + timedelta(days=45)
    best: dict[datetime, str] = {}
    for d, ctx in found:
        d = d.replace(second=0, microsecond=0)
        if lo <= d <= hi and d not in best:
            best[d] = ctx
    keys = sorted(best)
    return [(k, best[k]) for k in keys] if with_context else keys


def _parse_any_dt(val: str) -> datetime | None:
    val = val.strip()
    if val.isdigit():
        n = int(val)
        if n > 10**12:
            n //= 1000
        try:
            return datetime.fromtimestamp(n, tz=PARIS)
        except (OverflowError, OSError, ValueError):
            return None
    v = val.replace("Z", "+00:00").replace(" ", "T", 1)
    try:
        dt = datetime.fromisoformat(v)
    except ValueError:
        # « December 5, 2026 18:00:00 » et autres formats de JS
        m = re.match(r"([A-Za-z]+)\s+(\d{1,2}),?\s+(20\d\d)(?:\s+(\d{1,2}):(\d\d))?", val)
        if not m or m.group(1).lower()[:3] not in {k[:3] for k in MONTHS_EN}:
            return None
        mon = next(v for k, v in MONTHS_EN.items() if k[:3] == m.group(1).lower()[:3])
        try:
            dt = datetime(int(m.group(3)), mon, int(m.group(2)), int(m.group(4) or 0), int(m.group(5) or 0))
        except ValueError:
            return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=PARIS)
    return dt.astimezone(PARIS)

"""Transforme des bouts de texte (bandeau du site, page de drop, newsletter…) en annonces datées."""
from __future__ import annotations

import hashlib
import re
from dataclasses import asdict, dataclass, field
from datetime import datetime, timedelta

from .textdates import PARIS, Found, find_dates, norm

KW_DROP = re.compile(
    r"\b(drops?|dropping|droppe|release[sd]?|releasing|launch(?:es|ing|ed)?|sortie|sort le|sortira|lancement|lance|nouvelle collection|"
    r"new collection|capsule|collab(?:oration)?|ouverture|opening|opens|coming soon|bientot|countdown|compte a rebours|"
    r"early access|acces anticipe|pre-?order|precommande|pre-?commande|raffle|tirage au sort|waitlist|liste d'attente|"
    r"en ligne|online|available|disponible|live|chapter|chapitre|volume|vol\.|saison|season|edition limitee|limited)\b"
)
KW_RESTOCK = re.compile(r"\b(restock(?:ed|ing)?|reassort|reappro\w*|back in stock|de retour|retour en stock|is back|sont de retour|reapprovisionn\w*)\b")
KW_SALE = re.compile(
    r"\b(soldes?|sales?|vente privee|private sale|black friday|cyber monday|cyber week|promo(?:tion)?s?|reduction|remise|"
    r"archive sale|sample sale|outlet|destockage|bons? plans?|offre speciale|special offer|discount)\b|-\s?\d{2}\s?%|\d{2}\s?% off"
)
KW_REGISTER = re.compile(r"\b(inscri\w*|register|sign ?up|sms|newsletter|abonne\w*|subscribe|notify me|previens-moi|alerte)\b")
BLACKLIST = re.compile(
    r"horaires?|opening hours|du (lundi|mardi|mercredi|jeudi|vendredi|samedi|dimanche) au|\d{1,2}h\d{0,2}\s?-\s?\d{1,2}h|"
    r"de \d{1,2}h\d{0,2} a \d{1,2}h|mon\s?-\s?(fri|sat)|lun\w*\s?-\s?(ven|sam)|service client|customer service|livraison|delivery|"
    r"shipping|shipped|ships\b|shipment|dispatch\w*|envoi\b|envoye|expedi\w*|expedition|retours?\b|returns?\b|pour noel|avant noel|before christmas|commandez avant|order by|"
    r"cookies?|politique|policy|conditions|cgv|terms|copyright|©|tous droits|all rights|paiement en|klarna|paypal|"
    r"click ?& ?collect|retrait en magasin|en boutique le|store hours|magasin ouvert|boutique ouverte|ouvert le dimanche"
)


@dataclass
class Event:
    brand: str
    brand_key: str
    kind: str                  # drop | restock | vente | fermeture
    title: str
    url: str
    source: str                # site | page | journal | mail | compte-a-rebours | produits
    date: str | None = None    # AAAA-MM-JJ
    time: str | None = None    # HH:MM (heure de Paris)
    weak: bool = False
    confidence: float = 0.5
    items: list[dict] = field(default_factory=list)
    hype: bool = False
    sources: list[str] = field(default_factory=list)
    note: str = ""
    ends: bool = False         # vente : la date est la fin de l'offre

    @property
    def key(self) -> str:
        return f"{self.brand_key}|{self.date}|{self.kind}"

    def to_dict(self) -> dict:
        d = asdict(self)
        d["id"] = hashlib.sha1(f"{self.key}|{self.time}|{self.title}".encode()).hexdigest()[:10]
        if not d["sources"]:
            d["sources"] = [self.source]
        return d


def classify(line_norm: str) -> str | None:
    if KW_RESTOCK.search(line_norm):
        return "restock"
    if KW_DROP.search(line_norm):
        return "drop"
    if KW_SALE.search(line_norm):
        return "vente"
    return None


def clean_title(line: str, limit: int = 96) -> str:
    t = re.sub(r"\s+", " ", line).strip(" -–—•|·:")
    t = re.sub(r"(?<=[A-Za-zÀ-ÿ])[.!](?=[A-ZÀ-Ý])", lambda m: m.group(0) + " ", t)  # « LIVE.MEMBERS » → « LIVE. MEMBERS »
    letters = [c for c in t if c.isalpha()]
    if len(letters) > 12 and sum(c.isupper() for c in letters) / len(letters) > 0.8:
        t = t.lower()  # titres tout en majuscules : plus lisibles en minuscules
        t = re.sub(r"([.!?]\s+)([a-zà-ÿ])", lambda m: m.group(1) + m.group(2).upper(), t)
    t = re.sub(r"^[^,]{2,24},\s+(?=[a-zà-ÿ])", "", t)  # « Prénom, le drop arrive » → « le drop arrive »
    if len(t) > limit:
        t = t[: limit - 1].rsplit(" ", 1)[0] + "…"
    return t[:1].upper() + t[1:] if t else t


_ENDS = re.compile(r"jusqu|until|ends?\b|ending|fin\b|se termine|derniers? jours?|last (chance|day)|right through|through")
_SENT = re.compile(r"(?<=[.!?…])\s+|\s+[|•·]\s+|\s{2,}")


def sentence_around(line: str, pos: int) -> str:
    """La phrase de `line` qui contient la position `pos` (et la précédente si elle porte le mot « drop »)."""
    bounds = [0] + [m.end() for m in _SENT.finditer(line)] + [len(line)]
    for i in range(len(bounds) - 1):
        a, b = bounds[i], bounds[i + 1]
        if a <= pos < b:
            if i > 0 and classify(norm(line[a:b])) is None:
                a = bounds[i - 1]
            return line[a:b]
    return line


def events_from_lines(lines: list[str], now: datetime, *, brand: str, brand_key: str, url: str, source: str,
                      default_tz: str = "Europe/Paris", hype: bool = False, base_conf: float = 0.5,
                      require_keyword: bool = True, title_prefix: str | None = None) -> list[Event]:
    out: list[Event] = []
    today = now.astimezone(PARIS).date()
    lo, hi = today - timedelta(days=1), today + timedelta(days=30)
    before: list[str] = []  # les deux lignes précédentes : « Tout revient, » / « tout à -40 %. » / « Jusqu'à dimanche 23h59. »
    for raw_line in lines:
        line = raw_line[:600]
        ln = norm(line)
        if BLACKLIST.search(ln):
            before = (before + [line])[-2:]
            continue
        kind = classify(ln)
        text = line
        if kind is None:
            ctx = " ".join(before)
            ck = classify(norm(ctx)) if ctx else None
            if ck and not BLACKLIST.search(norm(ctx)) and len(ctx) < 200:
                kind, text = ck, f"{ctx} {line}"
            elif require_keyword:
                before = (before + [line])[-2:]
                continue
            else:
                kind = "drop"
        before = (before + [line])[-2:]
        tn = norm(text)
        for f in find_dates(text, now):
            if not (lo <= f.d <= hi):
                continue
            dt = f.as_datetime(default_tz)
            d = dt.date() if dt else f.d
            conf = base_conf + (0.15 if f.t else 0) - (0.2 if f.weak else 0) + (0.1 if KW_REGISTER.search(tn) else 0)
            sent = clean_title(sentence_around(text, f.start), 140)
            sent_kind = classify(norm(sent))
            if f.weak and not f.t:
                # « today », « samedi » sans heure : seulement si la phrase elle-même parle d'un drop
                if sent_kind is None or re.search(r"\b(today|aujourd'?hui|aujourd hui)\b", norm(sent)):
                    continue
            kind = sent_kind or kind
            ends = kind == "vente" and bool(_ENDS.search(norm(sent)))
            out.append(Event(
                brand=brand, brand_key=brand_key, kind=kind, url=url, source=source,
                title=clean_title(title_prefix) if title_prefix else clean_title(sent),
                note=sent if title_prefix else "",
                date=d.isoformat(), time=dt.strftime("%H:%M") if dt else None, weak=f.weak,
                confidence=round(max(0.05, min(conf, 0.95)), 2), hype=hype, ends=ends,
            ))
    return out


def merge(events: list[Event]) -> list[Event]:
    """Une seule ligne par marque, jour et type ; on garde l'annonce la plus précise et toutes les sources."""
    by: dict[str, Event] = {}
    for e in events:
        k = e.key
        cur = by.get(k)
        if cur is None:
            e.sources = sorted(set(e.sources or [e.source]))
            by[k] = e
            continue
        srcs = set(cur.sources) | set(e.sources or [e.source])
        better = (e.time and not cur.time) or (bool(e.time) == bool(cur.time) and e.confidence > cur.confidence)
        if better:
            e.items = e.items or cur.items
            by[k] = e
            cur = e
        else:
            cur.items = cur.items or e.items
        cur.sources = sorted(srcs)
        cur.confidence = round(min(0.95, max(cur.confidence, e.confidence) + 0.1), 2)
        cur.weak = cur.weak and e.weak
    return sorted(by.values(), key=lambda e: (e.date or "9999", e.time or "99:99", -e.confidence))

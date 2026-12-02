"""Transforme une fiche produit (Shopify, Uniqlo…) en article comparable : catégorie, tailles, prix en euros, remise."""
from __future__ import annotations

import html as htmllib
import re
from dataclasses import asdict, dataclass, field

from .textdates import norm

SIZE_OPTION_NAMES = ("size", "taille", "grosse", "größe", "maat", "talla", "storlek", "taglia", "groesse", "sizes", "tailles")

# ---------- catégories ----------
_CAT_RULES: list[tuple[str, str]] = [
    ("autre", r"gift ?card|carte[- ]cadeau|e-?gift|cheque cadeau|sticker|autocollant|poster|affiche|\bprint\b|\bmug\b|\bcup\b|"
              r"lighter|briquet|keychain|key ?ring|porte[- ]?cles?|candle|bougie|incense|encens|\bbook\b|livre|magazine|\bzine\b|"
              r"vinyl|vinyle|\bcd\b|skateboard|\bdeck\b|griptape|wheels|bearings|shipping|insurance|protection colis|route ?package|"
              r"donation|\bdon\b|sample|echantillon|gift ?wrap|emballage|phone case|coque|\bpins?\b|badge|\bpatch\b|parapluie|umbrella|"
              r"laces|lacets|insoles?|semelles?|cleaner|crep protect|shoe care|parfum|perfume|fragrance|eau de|sunglasses|lunettes|"
              r"\bwatch\b|montre|jewel|bijou|\bring\b|bague|necklace|collier|bracelet|earring|boucle d'oreille|towel|serviette|"
              r"blanket|plaid|cushion|coussin|\bdog\b|chien|\bball\b|ballon|bottle|gourde|thermos|frisbee|playing cards|puzzle|"
              r"notebook|carnet|calendar|calendrier|tray|ashtray|cendrier|\brug\b|tapis|\bmat\b|figurine|toy|jouet|\bpen\b|stylo"),
    ("chaussures", r"\bshoes?\b|sneakers?|chaussures?|\bbaskets?\b|\bboots?\b|bottes?|bottines?|mocassins?|loafers?|sandals?|"
                   r"sandales?|\bslides?\b|claquettes?|\bmules?\b|\bclogs?\b|sabots?|trainers?|footwear|chaussons?|espadrilles?|derbys?|derbies"),
    ("accessoire", r"\bcaps?\b|casquettes?|beanies?|bonnets?|\bhats?\b|chapeaux?|bucket|\bbob\b|headband|bandeau|\bsocks?\b|chaussettes?|"
                   r"scarf|scarves|echarpes?|snood|tour de cou|neck ?warmer|gloves?|\bgants?\b|mittens?|moufles?|\bbelts?\b|ceintures?|"
                   r"\bbags?\b|\bsacs?\b|\btote\b|backpack|sacoche|banane|pouch|pochette|wallet|portefeuille|porte[- ]cartes?|card ?holder|"
                   r"balaclava|cagoule|boxers?|calecons?|\bslips?\b|briefs?|underwear|sous-vetements?|trunks"),
    ("veste", r"jackets?|\bvestes?\b|\bcoats?\b|manteaux?|manteau|parkas?|doudounes?|puffer|down jacket|windbreaker|coupe[- ]vent|anoraks?|"
              r"blousons?|bomber|overshirt|surchemise|sur-chemise|shacket|\bgilets?\b|\bvests?\b|fleece|polaires?|softshell|\bshell\b|"
              r"rain ?jacket|impermeable|\btrench\b|caban|peacoat|duffle|track ?top|harrington|chore|liner|rainjacket|rain coat|raincoat"),
    ("bas", r"\bpants?\b|pantalons?|trousers?|\bjeans?\b|\bdenim\b|\bshorts?\b|bermudas?|\bcargos?\b|joggers?|joggings?|sweat ?pants?|"
            r"track ?pants?|trackpants?|chinos?|carpenter|work ?pants?|leggings?|\bskirts?\b|\bjupes?\b|salopettes?|overalls?|dungarees?|"
            r"\bbaggy\b|\bslacks\b|jorts"),
    ("haut", r"t-?shirts?|tee-?shirts?|\btees?\b|\btops?\b|\bsweats?\b|sweatshirts?|hoodies?|hoody|capuche|crew ?necks?|\bcrew\b|\bpulls?\b|"
             r"pullovers?|sweaters?|\bknits?\b|knitwear|maille|cardigans?|chemises?|\bshirts?\b|\bpolos?\b|long ?sleeves?|longsleeves?|"
             r"\bl/s\b|\bs/s\b|\btanks?\b|debardeurs?|jerseys?|maillots?|henley|rugby|quarter[- ]zip|half[- ]zip|1/4 zip|turtleneck|"
             r"col roule|mock ?neck|\bzip\b|marinieres?|\btricot\b|blouses?|overshirts?"),
]
_CAT_RX = [(c, re.compile(rx)) for c, rx in _CAT_RULES]
_SHORT_SLEEVE = re.compile(r"short[- ]sleeves?|short[- ]sleeved|\bs/s\b|manches? courtes?")


def category(product_type: str, title: str, tags: list[str] | str = "") -> str:
    if isinstance(tags, list):
        tags = " ".join(tags)
    pt = norm(product_type or "")
    ti = norm(title or "")
    tg = norm(tags or "")
    for text in (pt, ti, f"{ti} {tg}"):
        if not text.strip():
            continue
        t = _SHORT_SLEEVE.sub(" tee ", text)
        for cat, rx in _CAT_RX:
            if rx.search(t):
                return cat
    return "autre"


# ---------- rayon ----------
_WOMEN = re.compile(r"\b(women|womens|women's|wmns|wms|w's|femmes?|woman|ladies|lady|girls?|for her|damen|dames|mujer|donna)\b")
_KIDS = re.compile(r"\b(kids?|enfants?|junior|juniors|youth|baby|babies|bebe|toddler|infant|little kids|big kids|kinder|ninos?|bambino|garcon|fille)\b")
_MEN = re.compile(r"\b(men|mens|men's|homme|hommes|\bman\b|herren|heren|hombre|uomo)\b")
_UNISEX = re.compile(r"\b(unisex|unisexe|genderless|gender neutral)\b")
_WOMEN_GARMENT = re.compile(r"\b(jupes?|robes?|dress(es)?|skirts?|leggings?|brassieres?|soutien-gorge|bras?|bralettes?|bikinis?|culottes?|bodysuits?|maillot de bain une piece|tankini|nuisettes?)\b")


def gender(product_type: str, title: str, tags: list[str] | str = "", vendor: str = "") -> str:
    if isinstance(tags, list):
        tags = " ".join(tags)
    text = norm(f"{product_type} | {title} | {tags}")
    if _KIDS.search(text):
        return "enfant"
    if _WOMEN_GARMENT.search(norm(f"{product_type} | {title}")):
        return "femme"
    women = bool(_WOMEN.search(text))
    men = bool(_MEN.search(text))
    if _UNISEX.search(text) or (women and men):
        return "unisexe"
    if women:
        return "femme"
    if men:
        return "homme"
    return "?"


# ---------- tailles ----------
_LETTER = {
    "XXXS": "XXXS", "XXS": "XXS", "XS": "XS", "S": "S", "M": "M", "L": "L", "XL": "XL", "XXL": "XXL", "XXXL": "XXXL",
    "2XS": "XXS", "2XL": "XXL", "3XL": "XXXL", "4XL": "4XL", "XXXXL": "4XL",
    "SMALL": "S", "MEDIUM": "M", "LARGE": "L", "XLARGE": "XL", "XSMALL": "XS", "XXLARGE": "XXL", "XXSMALL": "XXS",
    "EXTRALARGE": "XL", "EXTRASMALL": "XS", "XXXLARGE": "XXXL", "2XLARGE": "XXL", "3XLARGE": "XXXL",
    "MED": "M", "SM": "S", "LG": "L", "XLG": "XL", "LRG": "L", "SML": "S", "XLRG": "XL",
}
_ONE = {"TU", "OS", "O/S", "ONESIZE", "TAILLEUNIQUE", "UNIQUE", "NOSIZE", "DEFAULTTITLE", "ONE", "UNI", "ALL", "OSFA", "OSFM", "U", "UNICA", "ONESIZEFITSALL"}


def size_tokens(value: str) -> set[str]:
    """« L/XL » → {L, XL} ; « X-Large » → {XL} ; « One size » → {TU} ; « W32 L32 » → {W32}."""
    if value is None:
        return set()
    v = norm(str(value)).upper()
    v = re.sub(r"\(.*?\)", " ", v)
    compact = re.sub(r"[\s\-_.]", "", v)
    if compact in _ONE or compact.startswith("ONESIZE") or compact.startswith("TAILLEUNIQUE"):
        return {"TU"}
    out: set[str] = set()
    for part in re.split(r"[/|,+]| - ", v):
        p = re.sub(r"[\s\-_.]", "", part)
        if not p:
            continue
        if p in _LETTER:
            out.add(_LETTER[p])
            continue
        m = re.match(r"^(XXXS|XXS|XS|S|M|L|XL|XXL|XXXL|2XL|3XL)(?=\d|$)", p)
        if m and not re.match(r"^(S|M|L)\d{2}", p):
            out.add(_LETTER.get(m.group(1), m.group(1)))
            continue
        m = re.match(r"^W?(\d{2})(?:L\d{2}|X\d{2}|/\d{2})?$", p)
        if m:
            out.add(("W" if p.startswith("W") else "") + m.group(1))
            continue
        m = re.match(r"^(?:EU|FR|UK|US)?(\d{2}(?:[.,]5)?)$", p)
        if m:
            out.add(m.group(1).replace(",", "."))
    return out


def size_option_index(options: list[dict]) -> int | None:
    for i, o in enumerate(options or []):
        name = norm(o.get("name") or "")
        if any(k in name for k in SIZE_OPTION_NAMES):
            return i
    if options and len(options) == 1:
        vals = options[0].get("values") or []
        if vals and all(size_tokens(v) for v in vals):
            return 0
    return None


def fits(tokens: set[str], cat: str, prefs: dict) -> str | None:
    """Renvoie la taille qui lui va (« XL », « TU »…) ou None."""
    if "TU" in tokens:
        return "TU" if cat in ("accessoire", "haut", "veste", "bas") else None
    if cat in ("haut", "veste", "accessoire"):
        want = (prefs.get("taille_haut") or "XL").upper()
        return want if want in tokens else None
    if cat == "bas":
        want = prefs.get("taille_bas")
        letter = (prefs.get("taille_haut") or "XL").upper()
        if letter in tokens and not any(t[:1].isdigit() or t.startswith("W") for t in tokens):
            return letter  # jogging, short en S/M/L/XL : même lettre que le haut
        if not want:
            return None
        w = str(want).upper().replace(" ", "")
        m = re.match(r"^W?(\d{2})", w)
        if m:
            n = int(m.group(1))
            cands = {f"W{n}", str(n)} if n < 36 else {str(n), f"W{n - 10}"}
            if n < 36:
                cands.add(str(n + 10))  # W32 ≈ 42 en taille française
            hit = tokens & cands
            return w if hit else None
        return w if w in tokens else None
    if cat == "chaussures":
        want = prefs.get("pointure")
        if not want:
            return None
        return str(want) if str(want) in tokens else None
    return None


# ---------- article ----------
@dataclass
class Item:
    id: str
    store: str
    store_key: str
    brand: str
    title: str
    url: str
    img: str
    category: str
    gender: str
    price: float          # prix le plus bas parmi les variantes retenues, en euros
    compare: float | None  # prix barré correspondant, en euros
    currency: str
    sizes: list[str] = field(default_factory=list)   # tailles disponibles
    fit: str | None = None                            # taille qui lui va, si dispo
    fit_price: float | None = None
    fit_compare: float | None = None
    available: bool = True
    published: str = ""
    cote: float = 0.3
    source: str = "shopify"
    region: str = ""

    @property
    def discount(self) -> float:
        p = self.fit_price if self.fit_price is not None else self.price
        c = self.fit_compare if self.fit_price is not None else self.compare
        if c and c > p * 1.01:
            return 1 - p / c
        return 0.0

    def to_dict(self) -> dict:
        d = asdict(self)
        d["discount"] = round(self.discount, 3)
        return d


def _f(x) -> float | None:
    if x in (None, "", 0, "0", "0.00"):
        return None
    try:
        return float(x)
    except (TypeError, ValueError):
        return None


def img_url(src: str | None, width: int = 400) -> str:
    if not src:
        return ""
    if src.startswith("//"):
        src = "https:" + src
    if "cdn.shopify.com" in src or "/cdn/shop/" in src:
        sep = "&" if "?" in src else "?"
        src = f"{src}{sep}width={width}"
    return src


def from_shopify(p: dict, shop: dict, prefs: dict, to_eur) -> Item | None:
    """shop = {key, nom, site, cote, devise, region}; to_eur(montant, devise) -> euros."""
    variants = p.get("variants") or []
    if not variants:
        return None
    cur = shop.get("devise") or "EUR"
    cat = category(p.get("product_type") or "", p.get("title") or "", p.get("tags") or [])
    gen = gender(p.get("product_type") or "", p.get("title") or "", p.get("tags") or [], p.get("vendor") or "")
    idx = size_option_index(p.get("options") or [])
    sizes_avail: list[str] = []
    best = None      # (prix, barré) parmi les variantes dispo
    best_fit = None  # (prix, barré, taille) parmi les variantes dispo à sa taille
    for v in variants:
        price = _f(v.get("price"))
        if price is None:
            continue
        comp = _f(v.get("compare_at_price"))
        price_e = to_eur(price, cur)
        comp_e = to_eur(comp, cur) if comp else None
        if not v.get("available"):
            continue
        if idx is not None:
            val = v.get(f"option{idx + 1}")
        elif v.get("title") in (None, "Default Title"):
            val = "TU"
        else:
            val = v.get("option1")
        toks = size_tokens(val)
        for t in toks:
            if t not in sizes_avail:
                sizes_avail.append(t)
        if best is None or price_e < best[0]:
            best = (price_e, comp_e)
        ft = fits(toks, cat, prefs)
        if ft and (best_fit is None or price_e < best_fit[0]):
            best_fit = (price_e, comp_e, ft)
    available = best is not None
    if best is None:  # rien de dispo : on garde le prix pour les drops à venir
        v0 = variants[0]
        pr = _f(v0.get("price")) or 0.0
        cp = _f(v0.get("compare_at_price"))
        best = (to_eur(pr, cur), to_eur(cp, cur) if cp else None)
    images = p.get("images") or []
    site = shop["site"]
    brand = shop.get("nom") if shop.get("type") != "revendeur" else (p.get("vendor") or shop.get("nom"))
    return Item(
        id=f"{shop['key']}:{p.get('id')}",
        store=shop["nom"],
        store_key=shop["key"],
        brand=brand or "",
        title=htmllib.unescape(p.get("title") or "").strip(),
        url=f"https://{site}/products/{p.get('handle')}",
        img=img_url(images[0].get("src") if images else None),
        category=cat,
        gender=gen,
        price=round(best[0], 2),
        compare=round(best[1], 2) if best[1] else None,
        currency=cur,
        sizes=sizes_avail,
        fit=best_fit[2] if best_fit else None,
        fit_price=round(best_fit[0], 2) if best_fit else None,
        fit_compare=round(best_fit[1], 2) if best_fit and best_fit[1] else None,
        available=available,
        published=p.get("published_at") or p.get("created_at") or "",
        cote=float(shop.get("cote") or 0.3),
        region=shop.get("pays") or "",
    )

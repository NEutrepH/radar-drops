"""Lecture d'une boutique Shopify : produits, bandeau d'accueil, pages de drop, journal, soldes."""
from __future__ import annotations

import html as htmllib
import re
from datetime import datetime, timedelta
from urllib.parse import urlsplit

from .drops import Event, classify, clean_title, events_from_lines
from .htmltext import announcement_lines, merge_short_lines, text_of, visible_lines
from .products import Item, from_shopify
from .textdates import PARIS, find_dates, norm

SALE_HANDLE = re.compile(
    r"(^|[-_])(sale|sales|soldes?|outlet|promos?|promotions?|archive-sale|last-chance|derniere-chance|bons-plans|"
    r"reductions?|discounts?|final-sale|black-friday|blackfriday|cyber|winter-sale|summer-sale|private-sale|vente-privee|"
    r"deals?|clearance|dernieres-pieces|fin-de-serie|markdown|reduced|demarque|end-of-season|archive)([-_]|$)"
)
NOT_FOR_HIM = re.compile(r"(^|[-_])(women|womens|woman|femme|femmes|ladies|kids|kid|enfant|enfants|junior|girls?|baby|bebe|damen|wmns)([-_]|$)")
UPCOMING_HANDLE = re.compile(r"coming-soon|upcoming|prochainement|bientot|next-drop|pre-?order|precommande|launch|teaser")
DROP_PAGE = re.compile(
    r"drop|launch|countdown|coming|bientot|soon|register|inscription|raffle|release|calendar|calendrier|waitlist|"
    r"prochain|next|programme|days|week|sms|vip|early|acces|access|club|member|membre"
)
COMING = re.compile(r"coming[- ]?soon|upcoming|bientot|prochainement|pre-?order|precommande|launch|teaser|soon|a venir|disponible le|available on|drops? on")
INSTA = re.compile(r"instagram\.com/([A-Za-z0-9_.]{2,30})")
INSTA_SKIP = {"p", "explore", "reel", "reels", "stories", "accounts", "sharer", "share", "tv", "direct", "web", "about", "legal", "developer", "shopify"}
LOC = re.compile(r"<loc>\s*([^<\s]+)\s*</loc>")


class Stop(Exception):
    def __init__(self, status: str, note: str = ""):
        super().__init__(note)
        self.status = status
        self.note = note


def _products(fetcher, base: str, path: str, max_pages: int) -> list[dict]:
    out: list[dict] = []
    for page in range(1, max_pages + 1):
        r = fetcher.get(f"{base}{path}?limit=250&page={page}")
        if r.blocked:
            raise Stop("bloque", "contrôle anti-robot")
        if "/password" in (r.final_url or ""):
            raise Stop("ferme", "boutique fermée par mot de passe")
        if not (r.ok and r.is_json):
            if page == 1 and r.status in (401, 402, 403, 404):
                raise Stop("erreur", f"catalogue illisible ({r.status or r.error})")
            break
        ps = r.json().get("products") or []
        out.extend(ps)
        if len(ps) < 250:
            break
    return out


def _sitemap_children(fetcher, base: str) -> list[str]:
    r = fetcher.get(f"{base}/sitemap.xml")
    if not r.ok:
        return []
    return [htmllib.unescape(u) for u in LOC.findall(r.text)]


def _sitemap_urls(fetcher, child: str) -> list[str]:
    r = fetcher.get(child)
    if not r.ok:
        return []
    return [htmllib.unescape(u) for u in LOC.findall(r.text)]


def _insta(raw: str) -> str | None:
    for h in INSTA.findall(raw or ""):
        h = h.strip(".")
        if h.lower() not in INSTA_SKIP:
            return h
    return None


def _countdown_events(raw: str, now: datetime, shop: dict, url: str, where: str) -> list[Event]:
    from .textdates import countdown_targets

    evs = []
    for dt, ctx in countdown_targets(raw, now, with_context=True):
        kind = classify(norm(text_of(ctx) or re.sub(r"<[^>]+>", " ", ctx))) or "drop"
        evs.append(Event(
            brand=shop["nom"], brand_key=shop["key"], kind=kind,
            title=f"Compte à rebours sur {where}", url=url, source="compte-a-rebours",
            date=dt.date().isoformat(), time=dt.strftime("%H:%M"), confidence=0.75 if kind == "drop" else 0.5,
            hype=shop.get("cote", 0) >= 0.6,
        ))
    return evs


def _choose_sale_collections(fetcher, base: str, limit: int = 2) -> list[str]:
    handles: list[tuple[str, str]] = []
    for page in range(1, 4):
        r = fetcher.get(f"{base}/collections.json?limit=250&page={page}")
        if not (r.ok and r.is_json):
            break
        cols = r.json().get("collections") or []
        handles.extend((c.get("handle") or "", c.get("title") or "") for c in cols)
        if len(cols) < 250:
            break
    scored = []
    for h, t in handles:
        hn = norm(h)
        if not SALE_HANDLE.search(hn) or NOT_FOR_HIM.search(hn):
            continue
        score = 0
        if hn in ("sale", "soldes", "outlet", "archive-sale", "black-friday", "promotions", "promo"):
            score += 10
        if re.search(r"(^|-)(men|mens|homme|hommes|man)(-|$)", hn):
            score += 6
        if re.search(r"(^|-)(all|tout|toutes)(-|$)", hn):
            score += 4
        if re.search(r"(^|-)(shoes|footwear|sneakers|chaussures|accessories|accessoires|bags)(-|$)", hn):
            score -= 6
        score -= len(hn) / 20
        scored.append((score, h))
    scored.sort(reverse=True)
    return [h for _, h in scored[:limit]]


def collect(fetcher, shop: dict, prefs: dict, rates, now: datetime, prev: dict, vendor_filter=None) -> dict:
    """shop : {key, nom, site, type (drops|quali|revendeur), cote, pays, fuseau, pages}.
    prev : état d'hier pour cette boutique {product_id: [première_vue, dispo]}."""
    site = shop["site"]
    base = f"https://{site}"
    res: dict = {
        "key": shop["key"], "nom": shop["nom"], "site": site, "type": shop["type"], "status": "ok", "note": "",
        "items": [], "events": [], "new": [], "restocks": [], "upcoming": [], "insta": None, "count": 0, "state": {},
    }
    tz = shop.get("fuseau") or prefs.get("fuseau") or "Europe/Paris"
    hype = float(shop.get("cote") or 0) >= 0.6
    today = now.astimezone(PARIS).date().isoformat()
    try:
        meta = fetcher.get(f"{base}/meta.json")
        if meta.blocked:
            raise Stop("bloque", "contrôle anti-robot")
        count = 0
        if meta.ok and meta.is_json:
            m = meta.json()
            shop["devise"] = m.get("currency") or "EUR"
            count = int(m.get("published_products_count") or 0)
        elif "/password" in (meta.final_url or ""):
            shop["devise"] = shop.get("devise") or "EUR"
        res["count"] = count
        res["devise"] = shop.get("devise") or "EUR"

        # ---------- page d'accueil (marques à drops) ----------
        if shop["type"] == "drops":
            home = fetcher.get(f"{base}/")
            if home.blocked:
                raise Stop("bloque", "contrôle anti-robot")
            if home.ok or home.status in (401, 403):
                res["insta"] = _insta(home.text)
                lines = announcement_lines(home.text) + visible_lines(home.text)
                closed = "/password" in (home.final_url or "")
                if closed:
                    res["status"] = "ferme"
                    res["note"] = "boutique fermée : drop imminent probable"
                    evs = events_from_lines(lines, now, brand=shop["nom"], brand_key=shop["key"], url=base,
                                            source="site", default_tz=tz, hype=hype, base_conf=0.6, require_keyword=False)
                    if not evs:
                        res["upcoming"].append({"kind": "fermeture", "title": "Boutique fermée par mot de passe", "url": base,
                                                "text": clean_title(" ".join(lines[:6]), 140)})
                    res["events"].extend(evs)
                else:
                    res["events"].extend(events_from_lines(lines, now, brand=shop["nom"], brand_key=shop["key"], url=base,
                                                           source="site", default_tz=tz, hype=hype, base_conf=0.55))
                res["events"].extend(_countdown_events(home.text, now, shop, base, "la page d'accueil"))

        # ---------- catalogue ----------
        if shop["type"] == "drops":
            prods = _products(fetcher, base, "/products.json", int(shop.get("pages") or 2))
        elif shop["type"] == "quali":
            if count and count <= 2500:
                prods = _products(fetcher, base, "/products.json", 10)
            else:
                prods = []
                for h in _choose_sale_collections(fetcher, base):
                    prods.extend(_products(fetcher, base, f"/collections/{h}/products.json", 8))
                if not prods and not count:
                    prods = _products(fetcher, base, "/products.json", 6)
        else:  # revendeur
            prods = []
            handles = _choose_sale_collections(fetcher, base)
            if not handles:
                res["note"] = "pas de rayon soldes trouvé"
            for h in handles:
                prods.extend(_products(fetcher, base, f"/collections/{h}/products.json", 20))

        seen_ids: set = set()
        new_cut = now - timedelta(hours=36)
        upcoming_cut = now - timedelta(days=21)
        for p in prods:
            pid = str(p.get("id"))
            if pid in seen_ids:
                continue
            seen_ids.add(pid)
            sd = dict(shop)
            if vendor_filter is not None:
                cote = vendor_filter(p.get("vendor") or "")
                if cote is None:
                    continue
                sd["cote"] = cote
            it = from_shopify(p, sd, prefs, rates.to_eur)
            if it is None:
                continue
            res["items"].append(it)
            if shop["type"] != "drops":
                continue
            # ---- signaux de drop au niveau des produits ----
            res["state"][pid] = [prev.get(pid, [today, 0])[0], 1 if it.available else 0]
            try:
                pub = datetime.fromisoformat((p.get("published_at") or "").replace("Z", "+00:00"))
            except ValueError:
                pub = None
            card = {"title": it.title, "price": it.price, "compare": it.compare, "img": it.img, "url": it.url,
                    "available": it.available, "sizes": it.sizes[:8]}
            if pub and pub >= new_cut and it.available:
                res["new"].append(card)
            was = prev.get(pid)
            if was and was[1] == 0 and it.available and pub and pub < now - timedelta(days=3):
                res["restocks"].append(card)
            if not it.available and pub and pub >= upcoming_cut:
                body = text_of(p.get("body_html") or "")
                tagtxt = norm(" ".join(p.get("tags") or []) + " " + it.title)
                evs = events_from_lines([it.title] + body.split("\n")[:60], now, brand=shop["nom"], brand_key=shop["key"],
                                        url=it.url, source="produits", default_tz=tz, hype=hype, base_conf=0.6,
                                        title_prefix=f"{it.title} : annoncé")
                for e in evs:
                    e.items = [card]
                if evs:
                    res["events"].extend(evs[:1])
                elif COMING.search(tagtxt) or COMING.search(norm(body[:400])):
                    res["upcoming"].append({"kind": "produit", "title": it.title, "url": it.url, "item": card,
                                            "text": "en ligne mais pas encore en vente"})
                elif prev and pid not in prev and pub >= now - timedelta(days=3):
                    res["upcoming"].append({"kind": "produit-faible", "title": it.title, "url": it.url, "item": card,
                                            "text": "tout juste mis en ligne, rien de dispo (épuisé ou pas encore ouvert)"})
        # garder la mémoire des produits qui ne sont plus listés pendant 30 jours
        if shop["type"] == "drops":
            for pid, v in prev.items():
                if pid not in res["state"] and v and v[0] >= (now - timedelta(days=30)).date().isoformat():
                    res["state"][pid] = v

        # ---------- pages de drop, collections « à venir », journal ----------
        if shop["type"] == "drops":
            children = _sitemap_children(fetcher, base)
            pages = []
            for c in children:
                if "sitemap_pages" in c:
                    pages = _sitemap_urls(fetcher, c)
                    break
            cands = [u for u in pages if DROP_PAGE.search(norm(urlsplit(u).path.rsplit("/", 1)[-1]))][:3]
            for u in cands:
                r = fetcher.get(u)
                if not r.ok:
                    continue
                lines = announcement_lines(r.text) + merge_short_lines(visible_lines(r.text))
                res["events"].extend(events_from_lines(lines, now, brand=shop["nom"], brand_key=shop["key"], url=u,
                                                       source="page", default_tz=tz, hype=hype, base_conf=0.6))
                res["events"].extend(_countdown_events(r.text, now, shop, u, "la page " + urlsplit(u).path.rsplit("/", 1)[-1]))
            colls = []
            for c in children:
                if "sitemap_collections" in c:
                    colls = _sitemap_urls(fetcher, c)
                    break
            for u in [u for u in colls if UPCOMING_HANDLE.search(norm(urlsplit(u).path.rsplit("/", 1)[-1]))][:2]:
                handle = urlsplit(u).path.rsplit("/", 1)[-1]
                try:
                    for p in _products(fetcher, base, f"/collections/{handle}/products.json", 1)[:12]:
                        it = from_shopify(p, dict(shop), prefs, rates.to_eur)
                        if it and not it.available:
                            res["upcoming"].append({"kind": "produit", "title": it.title, "url": it.url, "text": f"dans « {handle} »",
                                                    "item": {"title": it.title, "price": it.price, "img": it.img, "url": it.url}})
                except Stop:
                    pass
            blog = None
            for c in children:
                if "sitemap_blogs" in c:
                    for u in _sitemap_urls(fetcher, c):
                        parts = urlsplit(u).path.strip("/").split("/")
                        if len(parts) >= 2 and parts[0] == "blogs":
                            blog = parts[1]
                            break
                    break
            if blog:
                r = fetcher.get(f"{base}/blogs/{blog}.atom")
                if r.ok:
                    cut = (now - timedelta(days=14)).isoformat()
                    for entry in re.findall(r"<entry>(.*?)</entry>", r.text, flags=re.S)[:8]:
                        pubm = re.search(r"<published>([^<]+)</published>", entry)
                        if not pubm or pubm.group(1) < cut[:10]:
                            continue
                        title = htmllib.unescape(re.sub(r"<[^>]+>", "", (re.search(r"<title[^>]*>(.*?)</title>", entry, re.S) or [None, ""])[1]))
                        linkm = re.search(r'<link[^>]+href="([^"]+)"', entry)
                        content = htmllib.unescape((re.search(r"<(?:content|summary)[^>]*>(.*?)</(?:content|summary)>", entry, re.S) or [None, ""])[1])
                        lines = [title] + merge_short_lines(visible_lines(htmllib.unescape(content)))[:40]
                        res["events"].extend(events_from_lines(lines, now, brand=shop["nom"], brand_key=shop["key"],
                                                               url=linkm.group(1) if linkm else base, source="journal",
                                                               default_tz=tz, hype=hype, base_conf=0.55,
                                                               title_prefix=title.strip() or None))
    except Stop as s:
        res["status"] = s.status
        res["note"] = s.note
    except Exception as e:  # une boutique cassée ne doit pas casser le reste
        res["status"] = "erreur"
        res["note"] = f"{type(e).__name__}: {str(e)[:120]}"
    return res

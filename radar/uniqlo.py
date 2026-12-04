"""Uniqlo France : les « prix en baisse » hommes et unisexes, avec le stock réel à ta taille."""
from __future__ import annotations

from .products import Item, category, fits, size_tokens

API = "https://www.uniqlo.com/fr/api/commerce/v5/fr"
HEADERS = {"x-fr-clientid": "uq.fr.web-spa", "Accept": "application/json"}


def collect(fetcher, shop: dict, prefs: dict, now, max_price: float = 40.0) -> dict:
    res = {"key": shop["key"], "nom": shop["nom"], "site": shop["site"], "type": shop["type"], "status": "ok", "note": "",
           "items": [], "events": [], "new": [], "restocks": [], "upcoming": [], "insta": "uniqlo", "count": 0, "state": {}}
    try:
        cands = []
        offset = 0
        while offset < 1200:
            r = fetcher.get(f"{API}/products?flagCodes=discount&limit=100&offset={offset}", headers=HEADERS, delay=0.5)
            if r.blocked:
                res.update(status="bloque", note="contrôle anti-robot")
                return res
            if not (r.ok and r.is_json):
                if offset == 0:
                    res.update(status="erreur", note=f"API illisible ({r.status or r.error})")
                    return res
                break
            data = r.json().get("result") or {}
            items = data.get("items") or []
            total = (data.get("pagination") or {}).get("total") or 0
            res["count"] = total
            for it in items:
                if it.get("genderCategory") not in ("MEN", "UNISEX"):
                    continue
                pr = it.get("prices") or {}
                promo = (pr.get("promo") or {}).get("value")
                base = (pr.get("base") or {}).get("value")
                if not promo or promo > max_price:
                    continue
                cands.append(it)
            offset += 100
            if offset >= total:
                break
        for it in cands[:110]:
            pid = it.get("productId")
            pg = it.get("priceGroup") or "00"
            name = it.get("name") or ""
            cat = category("", name)
            if cat == "autre":
                continue
            code_to_size = {s.get("code"): s.get("name") for s in (it.get("sizes") or [])}
            r = fetcher.get(f"{API}/products/{pid}/price-groups/{pg}/l2s?withPrices=true&withStocks=true&includePreviousPrice=false",
                            headers=HEADERS, delay=0.5)
            if not (r.ok and r.is_json):
                continue
            j = r.json().get("result") or {}
            stocks = j.get("stocks") or {}
            prices = j.get("prices") or {}
            avail_sizes: list[str] = []
            best = None
            best_fit = None
            for l2 in j.get("l2s") or []:
                l2id = l2.get("l2Id")
                st = stocks.get(l2id) or {}
                if st.get("statusCode") not in ("IN_STOCK", "LOW_STOCK"):
                    continue
                sz = code_to_size.get((l2.get("size") or {}).get("code"), "")
                toks = size_tokens(sz)
                for t in toks:
                    if t not in avail_sizes:
                        avail_sizes.append(t)
                p = prices.get(l2id) or {}
                promo = (p.get("promo") or {}).get("value") or (p.get("base") or {}).get("value")
                base = (p.get("base") or {}).get("value")
                if promo is None:
                    continue
                if best is None or promo < best[0]:
                    best = (promo, base)
                ft = fits(toks, cat, prefs)
                if ft and (best_fit is None or promo < best_fit[0]):
                    best_fit = (promo, base, ft)
            if best is None:
                continue
            color = it.get("representativeColorDisplayCode")
            imgs = ((it.get("images") or {}).get("main") or {})
            img = (imgs.get(color) or next(iter(imgs.values()), {})).get("image", "") if imgs else ""
            res["items"].append(Item(
                id=f"uniqlo:{pid}", store="Uniqlo", store_key="uniqlo", brand="Uniqlo", title=name,
                url=f"https://www.uniqlo.com/fr/fr/products/{pid}/{pg}", img=img, category=cat,
                gender="homme" if it.get("genderCategory") == "MEN" else "unisexe",
                price=float(best[0]), compare=float(best[1]) if best[1] and best[1] > best[0] else None, currency="EUR",
                sizes=avail_sizes, fit=best_fit[2] if best_fit else None,
                fit_price=float(best_fit[0]) if best_fit else None,
                fit_compare=float(best_fit[1]) if best_fit and best_fit[1] and best_fit[1] > best_fit[0] else None,
                available=True, cote=float(shop.get("cote") or 0.2), source="uniqlo", region="FR",
            ))
    except Exception as e:
        res.update(status="erreur", note=f"{type(e).__name__}: {str(e)[:120]}")
    return res

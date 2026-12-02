"""Tri des affaires : « 20 € max », « presque », et coups à revendre."""
from __future__ import annotations

from .products import Item
from .textdates import norm

GARMENTS = ("haut", "veste", "bas")


def _dedupe(rows: list[dict], key_price: str) -> list[dict]:
    best: dict[str, dict] = {}
    for r in rows:
        k = norm(f"{r['brand']}|{r['title']}")
        if k not in best or r[key_price] < best[k][key_price]:
            best[k] = r
    return list(best.values())


def _cap(rows: list[dict], per: int, field: str = "store_key") -> list[dict]:
    """Pas plus de `per` articles par boutique, pour que Uniqlo ou un gros revendeur ne prenne pas toute la place."""
    seen: dict[str, int] = {}
    out = []
    for r in rows:
        k = r.get(field) or ""
        if seen.get(k, 0) >= per:
            continue
        seen[k] = seen.get(k, 0) + 1
        out.append(r)
    return out


def select(items: list[Item], prefs: dict) -> dict:
    rayon = prefs.get("rayon") or "homme"
    pmax = float(prefs.get("prix_max") or 20)
    qmax = float(prefs.get("presque_max") or 40)
    qrem = float(prefs.get("presque_remise_min") or 50) / 100
    rmax = float(prefs.get("revente_prix_max") or 40)
    rmarge = float(prefs.get("revente_marge_min") or 10)

    top, presque, revente = [], [], []
    for it in items:
        if not it.available or it.category == "autre" or it.price <= 0:
            continue
        d = it.to_dict()
        # ---------- pour toi ----------
        mine = rayon != "homme" or it.gender not in ("femme", "enfant")
        price = comp = size = None
        if mine:
            if it.category == "bas" and not prefs.get("taille_bas"):
                price, comp, size = it.price, it.compare, None  # taille du bas pas encore réglée : on montre tout
            elif it.category == "chaussures" and not prefs.get("pointure"):
                price = None
            elif it.fit:
                price, comp, size = it.fit_price, it.fit_compare, it.fit
        if price is not None:
            disc = (1 - price / comp) if comp and comp > price * 1.01 else 0.0
            row = {**d, "deal_price": round(price, 2), "deal_compare": round(comp, 2) if comp and disc else None,
                   "deal_discount": round(disc, 3), "deal_size": size}
            if price <= pmax and (disc >= 0.2 or it.category in GARMENTS):
                top.append(row)
            elif pmax < price <= qmax and disc >= qrem:
                presque.append(row)
        # ---------- revente ----------
        if it.gender != "enfant" and it.price <= rmax:
            discounted = bool(it.compare and it.compare > it.price * 1.01)
            ref = it.compare if discounted else it.price
            # une pièce soldée ne se revend pas au-dessus de son prix d'origine, même chez une marque très demandée
            resale = ref * (min(it.cote, 1.0) if discounted else it.cote)
            margin = resale - it.price
            if margin >= rmarge:
                revente.append({**d, "deal_price": it.price, "deal_compare": it.compare if it.compare and it.compare > it.price else None,
                                "deal_discount": round(it.discount, 3), "resale": round(resale), "margin": round(margin)})

    top = _cap(sorted(_dedupe(top, "deal_price"), key=lambda r: (-r["deal_discount"], r["deal_price"])), 10)[:90]
    presque = _cap(sorted(_dedupe(presque, "deal_price"), key=lambda r: (-r["deal_discount"], r["deal_price"])), 8)[:60]
    revente = _cap(sorted(_dedupe(revente, "deal_price"), key=lambda r: -r["margin"]), 6, "brand")[:40]
    return {"top": top, "presque": presque, "revente": revente}

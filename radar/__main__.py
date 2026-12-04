"""Radar : un passage complet. `python -m radar --help`"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
import time
import unicodedata
from concurrent.futures import ThreadPoolExecutor, as_completed
from concurrent.futures import TimeoutError as FuturesTimeout
from datetime import datetime, timedelta
from pathlib import Path

import yaml

from . import deals, mail, shopify, state, uniqlo
from .drops import Event, merge
from .fx import Rates
from .http import Fetcher
from .textdates import PARIS, norm

ROOT = Path(__file__).resolve().parent.parent


def slug(s: str) -> str:
    s = unicodedata.normalize("NFKD", s)
    s = "".join(c for c in s if not unicodedata.combining(c)).lower()
    return re.sub(r"[^a-z0-9]+", "-", s).strip("-")


def load_config(path: Path) -> tuple[dict, list[dict], dict]:
    cfg = yaml.safe_load(path.read_text())
    prefs = cfg.get("reglages") or {}
    shops: list[dict] = []
    for typ in ("drops", "quali", "revendeurs"):
        for s in cfg.get(typ) or []:
            if not s or not s.get("site"):
                continue
            d = dict(s)
            d["type"] = "revendeur" if typ == "revendeurs" else typ
            d["key"] = slug(d["nom"])
            d["cote"] = float(d.get("cote") or 0.3)
            shops.append(d)
    vendors: dict[str, float] = {}
    for names, cote in (cfg.get("marques_quali") or {}).items():
        for n in str(names).split("|"):
            n = norm(n).strip()
            if n:
                vendors[n] = float(cote)
    return prefs, shops, vendors


def vendor_matcher(vendors: dict[str, float]):
    keys = sorted(vendors, key=len, reverse=True)

    def match(vendor: str) -> float | None:
        v = norm(vendor or "").strip()
        if not v:
            return None
        if v in vendors:
            return vendors[v]
        for k in keys:
            if len(k) >= 4 and (v.startswith(k + " ") or v.startswith(k + "-") or v == k):
                return vendors[k]
        return None

    return match


def week_days(now: datetime) -> list[dict]:
    jours = ["lundi", "mardi", "mercredi", "jeudi", "vendredi", "samedi", "dimanche"]
    mois = ["janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août", "septembre", "octobre", "novembre", "décembre"]
    today = now.astimezone(PARIS).date()
    out = []
    for i in range(7):
        d = today + timedelta(days=i)
        label = "Aujourd'hui" if i == 0 else "Demain" if i == 1 else jours[d.weekday()].capitalize()
        out.append({"date": d.isoformat(), "label": label, "jour": jours[d.weekday()], "num": d.day,
                    "mois": mois[d.month - 1], "weekend": d.weekday() >= 5})
    return out


def run(args) -> int:
    t0 = time.monotonic()
    now = datetime.now(PARIS) if not args.now else datetime.fromisoformat(args.now).astimezone(PARIS)
    prefs, shops, vendors = load_config(Path(args.config))
    if args.only:
        wanted = {slug(x) for x in args.only.split(",")}
        shops = [s for s in shops if s["key"] in wanted or slug(s["site"]) in wanted]
    out_dir = Path(args.out)
    local_state = ROOT / "out" / "state.json"

    fetcher = Fetcher(delay=args.delay)
    rates = Rates(fetcher)
    prev = state.load(fetcher, local_state)
    prev_stores = prev.get("stores") or {}
    match_vendor = vendor_matcher(vendors)

    results: list[dict] = []

    def work(shop: dict) -> dict:
        if shop.get("plateforme") == "uniqlo":
            return uniqlo.collect(fetcher, shop, prefs, now, max_price=float(prefs.get("presque_max") or 40))
        vf = match_vendor if shop["type"] == "revendeur" else None
        return shopify.collect(fetcher, shop, prefs, rates, now, prev_stores.get(shop["key"]) or {}, vendor_filter=vf)

    print(f"Radar : {len(shops)} boutiques à lire…", flush=True)

    def failed(s: dict, status: str, note: str) -> dict:
        return {"key": s["key"], "nom": s["nom"], "site": s["site"], "type": s["type"], "status": status, "note": note,
                "items": [], "events": [], "new": [], "restocks": [], "upcoming": [], "insta": None, "count": 0, "state": {}}

    # Pas de « with » : si une boutique reste coincée (réseau, Mac en veille), on ne l'attend pas au-delà de --deadline.
    ex = ThreadPoolExecutor(max_workers=args.workers)
    futs = {ex.submit(work, s): s for s in shops}
    mail_fut = ex.submit(mail.collect, shops, now, prev.get("mail_cache") or {}) if not args.no_mail else None
    done = 0
    stuck = False
    try:
        for f in as_completed(futs, timeout=args.deadline):
            s = futs[f]
            try:
                r = f.result()
            except Exception as e:  # filet de sécurité
                r = failed(s, "erreur", type(e).__name__)
            r["pays"] = s.get("pays")
            r["cote"] = s.get("cote")
            results.append(r)
            done += 1
            print(f"  [{done:>2}/{len(shops)}] {r['nom']:<22} {r['status']:<7} {len(r['items']):>4} articles  {len(r['events'])} annonce(s)  {r['note']}", flush=True)
    except FuturesTimeout:
        stuck = True
        for f, s in futs.items():
            if not f.done():
                r = failed(s, "erreur", "trop lente, abandonnée pour ce matin")
                r["pays"], r["cote"] = s.get("pays"), s.get("cote")
                results.append(r)
                print(f"  [--/{len(shops)}] {s['nom']:<22} trop lente, abandonnée", flush=True)
    mail_res = {"status": "off", "note": "désactivé", "events": [], "ventes": [], "count": 0, "cache": {}}
    if mail_fut is not None:
        try:
            mail_res = mail_fut.result(timeout=30 if stuck else max(30, args.deadline - (time.monotonic() - t0)))
        except FuturesTimeout:
            stuck = True
            mail_res = {**mail_res, "status": "erreur", "note": "Gmail trop lent, abandonné pour ce matin"}
    ex.shutdown(wait=not stuck, cancel_futures=True)
    print(f"  Mails : {mail_res['status']} — {mail_res['note']}", flush=True)

    # ---------- annonces ----------
    shop_by_key = {s["key"]: s for s in shops}
    insta = {r["key"]: r.get("insta") for r in results}
    all_events: list[Event] = []
    for r in results:
        all_events.extend(r["events"])
    all_events.extend(mail_res["events"])
    merged = merge(all_events)
    today = now.astimezone(PARIS).date()
    days = week_days(now)
    day_keys = {d["date"] for d in days}
    week: dict[str, list] = {d["date"]: [] for d in days}
    later: list[dict] = []
    for e in merged:
        d = e.to_dict()
        d["insta"] = insta.get(e.brand_key)
        d["pays"] = (shop_by_key.get(e.brand_key) or {}).get("pays")
        if e.date in day_keys:
            week[e.date].append(d)
        elif e.date and e.date > max(day_keys):
            later.append(d)
    watch = []
    for r in results:
        for u in r["upcoming"]:
            watch.append({**u, "brand": r["nom"], "brand_key": r["key"], "insta": r.get("insta")})
    recent = [{"brand": r["nom"], "brand_key": r["key"], "url": f"https://{r['site']}", "items": r["new"][:12],
               "insta": r.get("insta"), "count": len(r["new"])} for r in results if r["new"]]
    recent.sort(key=lambda x: -x["count"])
    restocks = [{"brand": r["nom"], "brand_key": r["key"], "url": f"https://{r['site']}", "items": r["restocks"][:12],
                 "count": len(r["restocks"]), "hype": (r.get("cote") or 0) >= 0.6} for r in results if r["restocks"]]

    # ---------- affaires ----------
    items = [it for r in results for it in r["items"]]
    picked = deals.select(items, prefs)

    # ---------- état pour demain ----------
    new_state = {"version": 1, "updated": now.isoformat(), "stores": {}, "mail_cache": {}}
    for r in results:
        if r["state"]:
            new_state["stores"][r["key"]] = r["state"]
        elif r["key"] in prev_stores and r["status"] != "ok":
            new_state["stores"][r["key"]] = prev_stores[r["key"]]  # boutique bloquée aujourd'hui : on garde hier
    cache = dict(prev.get("mail_cache") or {})
    cache.update(mail_res.get("cache") or {})
    new_state["mail_cache"] = dict(list(cache.items())[-300:])

    status = sorted(
        [{"nom": r["nom"], "key": r["key"], "site": r["site"], "type": r["type"], "status": r["status"], "note": r["note"],
          "count": r["count"], "items": len(r["items"]), "insta": r.get("insta"), "pays": r.get("pays")} for r in results],
        key=lambda x: (x["type"], x["nom"].lower()),
    )
    data = {
        "generated": now.isoformat(),
        "prefs": {k: prefs.get(k) for k in ("taille_haut", "taille_bas", "pointure", "prix_max", "presque_max", "presque_remise_min", "rayon")},
        "days": days,
        "week": week,
        "later": later[:30],
        "watch": watch[:40],
        "recent": recent,
        "restocks": restocks,
        "deals": picked,
        "ventes": sorted(mail_res["ventes"], key=lambda v: -v["pct"])[:20],
        "mail": {"status": mail_res["status"], "note": mail_res["note"]},
        "sources": status,
        "stats": {
            "boutiques": len(results),
            "ok": sum(1 for r in results if r["status"] == "ok"),
            "fermees": sum(1 for r in results if r["status"] == "ferme"),
            "bloquees": sum(1 for r in results if r["status"] == "bloque"),
            "erreurs": sum(1 for r in results if r["status"] == "erreur"),
            "articles": len(items),
            "annonces": len(merged),
            "requetes": fetcher.stats.get("requete", 0),
            "duree": round(time.monotonic() - t0),
            "fx": rates.source,
        },
    }

    from . import render

    out_dir.mkdir(parents=True, exist_ok=True)
    render.write_site(data, out_dir)
    state.save(new_state, out_dir / "state.json", local_state)
    (ROOT / "out").mkdir(exist_ok=True)
    (ROOT / "out" / "data.json").write_text(json.dumps(data, ensure_ascii=False, indent=1))
    s = data["stats"]
    print(
        f"Fini en {s['duree']} s : {s['ok']}/{s['boutiques']} boutiques lues, {s['annonces']} annonce(s), "
        f"{len(picked['top'])} à 20 € max, {len(picked['presque'])} « presque », {len(picked['revente'])} à revendre.",
        flush=True,
    )
    if args.open:
        import webbrowser

        webbrowser.open((out_dir / "index.html").resolve().as_uri())
    if stuck:  # une requête coincée ne doit pas empêcher le programme de se terminer
        sys.stdout.flush()
        os._exit(0)
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(prog="radar", description="Drops de la semaine et bonnes affaires.")
    ap.add_argument("--config", default=str(ROOT / "marques.yaml"))
    ap.add_argument("--out", default=str(ROOT / "out" / "site"))
    ap.add_argument("--only", help="ne lire que ces boutiques (noms séparés par des virgules)")
    ap.add_argument("--no-mail", action="store_true", help="ne pas lire Gmail")
    ap.add_argument("--open", action="store_true", help="ouvrir la page à la fin")
    ap.add_argument("--workers", type=int, default=10)
    ap.add_argument("--delay", type=float, default=0.8, help="secondes entre deux requêtes sur un même site")
    ap.add_argument("--deadline", type=float, default=720, help="secondes max pour lire toutes les boutiques")
    ap.add_argument("--now", help="faire comme si on était à cette date (tests)")
    return run(ap.parse_args())


if __name__ == "__main__":
    sys.exit(main())

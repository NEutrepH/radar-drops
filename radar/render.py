"""Page du radar : un seul fichier HTML statique, pensé pour l'iPhone, avec un peu de JS (filtres, copie)."""
from __future__ import annotations

import html
import json
from datetime import datetime
from pathlib import Path

from .textdates import PARIS

JOURS = ["lundi", "mardi", "mercredi", "jeudi", "vendredi", "samedi", "dimanche"]
MOIS = ["janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août", "septembre", "octobre", "novembre", "décembre"]
NB = " "   # espace insécable
NNB = " "  # espace fine insécable

SOURCE_LABEL = {
    "site": "bandeau du site",
    "page": "page de drop",
    "journal": "journal de la marque",
    "mail": "newsletter",
    "compte-a-rebours": "compte à rebours du site",
    "produits": "fiche produit",
}
KIND_LABEL = {"drop": "Drop", "restock": "Restock", "vente": "Vente"}
CATS = [("tout", "Tout"), ("haut", "Hauts"), ("veste", "Vestes"), ("bas", "Bas"), ("accessoire", "Accessoires"), ("chaussures", "Chaussures")]
REGION_NOTE = {"UK": "envoi du Royaume-Uni, douane possible", "US": "", "JP": ""}


def esc(s) -> str:
    return html.escape(str(s if s is not None else ""), quote=True)


def eur(x) -> str:
    if x is None:
        return ""
    x = float(x)
    if abs(x - round(x)) < 0.005:
        return f"{int(round(x))}{NB}€"
    return f"{x:.2f}".replace(".", ",") + f"{NB}€"


def pct(d) -> str:
    return f"−{round(float(d) * 100)}{NNB}%"


def date_long(iso: str) -> str:
    d = datetime.fromisoformat(iso).date() if "T" in iso else datetime.strptime(iso, "%Y-%m-%d").date()
    return f"{JOURS[d.weekday()]} {d.day} {MOIS[d.month - 1]}"


MOIS_COURT = ["janv.", "févr.", "mars", "avr.", "mai", "juin", "juil.", "août", "sept.", "oct.", "nov.", "déc."]


def date_short(iso: str) -> str:
    d = datetime.strptime(iso, "%Y-%m-%d").date()
    return f"{JOURS[d.weekday()][:3]}. {d.day} {MOIS_COURT[d.month - 1]}"


def sizes_text(it: dict, prefs: dict) -> str:
    if it.get("deal_size") == "TU" or it.get("fit") == "TU":
        return "taille unique"
    if it.get("deal_size"):
        return f"{it['deal_size']} dispo"
    sz = [s for s in (it.get("sizes") or []) if s != "TU"]
    if not sz:
        return ""
    return "tailles " + ", ".join(sz[:6]) + ("…" if len(sz) > 6 else "")


# ---------------------------------------------------------------- morceaux

def prompt_for(e: dict) -> str:
    when = date_long(e["date"]) + (f" à {e['time']}" if e.get("time") else "")
    return (
        f"Prépare un bot d'achat pour ce drop : {e['brand']}, « {e['title']} », {when}. Lien : {e['url']}. "
        "Mêmes règles que pour Noclout : pas de captcha contourné, jamais avant l'ouverture officielle, "
        "et demande-moi le plafond de prix et la taille avant de lancer."
    )


def event_li(e: dict) -> str:
    kind = e.get("kind") or "drop"
    tags = [f'<span class="tag tag--{esc(kind)}">{esc(KIND_LABEL.get(kind, kind))}</span>']
    if e.get("hype") and kind != "vente":
        tags.append('<span class="hype">se revend bien</span>')
    if e.get("weak"):
        tags.append('<span class="weak">date à confirmer</span>')
    until = '<span class="ev-until">jusqu’à</span>' if e.get("ends") else ""
    time = (
        f'{until}<span class="ev-time">{esc(e["time"])}</span>' if e.get("time")
        else ('<span class="ev-time ev-time--none">jusqu’à ce jour</span>' if e.get("ends")
              else '<span class="ev-time ev-time--none">dans la journée</span>')
    )
    srcs = [SOURCE_LABEL.get(s, s) for s in (e.get("sources") or [e.get("source")])]
    seen = ", ".join(dict.fromkeys(srcs))
    note = e.get("note") or ""
    detail = f'<p class="ev-note">{esc(note)}</p>' if note and note != e["title"] else ""
    items = [i.get("title") for i in (e.get("items") or []) if i.get("title")]
    pieces = f'<p class="ev-note">Pièces : {esc(", ".join(items[:5]))}</p>' if items and not e.get("title", "").startswith(items[0]) else ""
    buy = ""
    if kind in ("drop", "restock"):
        buy = f' <button type="button" class="btn" data-prompt="{esc(prompt_for(e))}">Préparer l\'achat</button>'
    insta = f' <a class="lnk" href="https://www.instagram.com/{esc(e["insta"])}/" target="_blank" rel="noopener">Instagram</a>' if e.get("insta") else ""
    return (
        f'<li class="ev ev--{esc(kind)}">'
        f'<p class="ev-head">{time}<strong class="ev-brand">{esc(e["brand"])}</strong></p>'
        f'<p class="ev-tags">{" ".join(tags)}</p>'
        f'<p class="ev-title">{esc(e["title"])}</p>{detail}{pieces}'
        f'<p class="ev-meta">Vu sur : {esc(seen)}. <a class="lnk" href="{esc(e["url"])}" target="_blank" rel="noopener">Ouvrir</a>{insta}{buy}</p>'
        f"</li>"
    )


def thumb(it: dict, with_price: bool = True) -> str:
    img = it.get("img") or ""
    price = ""
    if with_price and it.get("price"):
        price = f'<span class="th-price">{eur(it["price"])}</span>'
    pic = f'<img src="{esc(img)}" alt="" loading="lazy" decoding="async">' if img else '<span class="th-noimg"></span>'
    return (
        f'<a class="th" href="{esc(it.get("url"))}" target="_blank" rel="noopener" title="{esc(it.get("title"))}">'
        f'<span class="th-img">{pic}</span><span class="th-name">{esc(it.get("title"))}</span>{price}</a>'
    )


def tile(it: dict, prefs: dict) -> str:
    price = it.get("deal_price", it.get("price"))
    comp = it.get("deal_compare")
    disc = it.get("deal_discount") or 0
    off = f"<i>{pct(disc)}</i>" if disc >= 0.05 else ""
    old = f"<s>{eur(comp)}</s> " if comp else ""
    size = sizes_text(it, prefs)
    shop = f" chez {esc(it['store'])}" if it.get("store") and it.get("store") != it.get("brand") else ""
    region = REGION_NOTE.get(it.get("region") or "", "")
    region_html = f'<span class="tile-warn">{esc(region)}</span>' if region else ""
    img = it.get("img") or ""
    pic = f'<img src="{esc(img)}" alt="" loading="lazy" decoding="async">' if img else '<span class="th-noimg"></span>'
    return (
        f'<li class="tile" data-cat="{esc(it.get("category"))}">'
        f'<a class="tile-link" href="{esc(it.get("url"))}" target="_blank" rel="noopener">'
        f'<span class="tile-img">{pic}<span class="sticker"><b>{eur(price)}</b>{off}</span></span>'
        f'<span class="tile-brand">{esc(it.get("brand"))}</span>'
        f'<span class="tile-name">{esc(it.get("title"))}</span>'
        f'<span class="tile-meta">{old}{esc(size)}{shop}</span>{region_html}'
        f"</a></li>"
    )


def resale_row(it: dict) -> str:
    img = it.get("img") or ""
    pic = f'<img src="{esc(img)}" alt="" loading="lazy" decoding="async">' if img else '<span class="th-noimg"></span>'
    sz = [s for s in (it.get("sizes") or []) if s != "TU"]
    sizes = ("Tailles " + ", ".join(sz[:7]) + ".") if sz else ("Taille unique." if "TU" in (it.get("sizes") or []) else "")
    old = f" au lieu de {eur(it['deal_compare'])}" if it.get("deal_compare") else ""
    shop = f", chez {esc(it['store'])}" if it.get("store") and it.get("store") != it.get("brand") else ""
    region = REGION_NOTE.get(it.get("region") or "", "")
    return (
        f'<li class="rs"><a class="rs-link" href="{esc(it.get("url"))}" target="_blank" rel="noopener">'
        f'<span class="rs-img">{pic}</span>'
        f'<span class="rs-main"><span class="rs-brand">{esc(it.get("brand"))}</span>'
        f'<span class="rs-name">{esc(it.get("title"))}</span>'
        f'<span class="rs-meta">{eur(it["deal_price"])}{old}{shop}. Revente estimée : {eur(it["resale"])}. {esc(sizes)}'
        f'{(" " + esc(region[:1].upper() + region[1:]) + ".") if region else ""}</span></span>'
        f'<span class="rs-margin">+{eur(it["margin"])}</span></a></li>'
    )


def group_watch(watch: list[dict]) -> list[dict]:
    groups: dict[str, dict] = {}
    for w in watch:
        g = groups.setdefault(w["brand_key"], {"brand": w["brand"], "insta": w.get("insta"), "closed": None, "items": [],
                                               "titles": set(), "weak": 0, "strong": 0})
        if w["kind"] == "fermeture":
            g["closed"] = w
            continue
        t = (w.get("title") or "").split("|")[0].strip().lower()
        if t in g["titles"]:
            continue
        g["titles"].add(t)
        if w.get("item"):
            g["items"].append(w["item"])
        if w["kind"] == "produit-faible":
            g["weak"] += 1
        else:
            g["strong"] += 1
    out = list(groups.values())
    out.sort(key=lambda g: (g["closed"] is None, -g["strong"], -g["weak"]))
    return out


# ---------------------------------------------------------------- page

def build(data: dict) -> str:
    prefs = data.get("prefs") or {}
    gen = datetime.fromisoformat(data["generated"]).astimezone(PARIS)
    st = data["stats"]
    days = data["days"]
    week = data["week"]

    # ---- en-tête
    lu = st["ok"] + st.get("fermees", 0)
    status_bits = [f"Mis à jour à {gen.hour}{NB}h{NB}{gen.minute:02d}. {lu} boutiques lues sur {st['boutiques']}"]
    if st.get("bloquees"):
        status_bits.append(f"{st['bloquees']} bloquée{'s' if st['bloquees'] > 1 else ''} par un contrôle anti-robot")
    mail = data.get("mail") or {}
    mail_txt = {"ok": "newsletters lues", "off": "newsletters pas encore branchées", "erreur": "newsletters en erreur"}.get(mail.get("status"), "")
    status = ", ".join(status_bits) + (f", {mail_txt}." if mail_txt else ".")

    total_week = sum(len(v) for v in week.values())

    # ---- semaine
    day_html = []
    for d in days:
        evs = week.get(d["date"]) or []
        cls = ["day"]
        if d["label"] == "Aujourd'hui":
            cls.append("day--today")
        if not evs:
            cls.append("day--empty")
        name = d["label"] if d["label"] in ("Aujourd'hui", "Demain") else d["jour"].capitalize()
        sub = d["jour"] if d["label"] in ("Aujourd'hui", "Demain") else d["mois"]
        body = (
            f'<ul class="evs">{"".join(event_li(e) for e in evs)}</ul>' if evs
            else '<p class="day-none">Rien d\'annoncé.</p>'
        )
        day_html.append(
            f'<li class="{" ".join(cls)}"><div class="day-head"><span class="day-num">{d["num"]}</span>'
            f'<span class="day-name">{esc(name)}<small>{esc(sub)}</small></span></div>{body}</li>'
        )

    later = data.get("later") or []
    later_html = ""
    if later:
        rows = "".join(
            f'<li><span class="later-date">{esc(date_short(e["date"]))}{(" " + esc(e["time"])) if e.get("time") else ""}</span>'
            f'<span><strong>{esc(e["brand"])}</strong> {esc(e["title"])} '
            f'<a class="lnk" href="{esc(e["url"])}" target="_blank" rel="noopener">Ouvrir</a></span></li>'
            for e in later
        )
        later_html = f'<section class="block"><h3 class="h3">Plus tard</h3><ul class="later">{rows}</ul></section>'

    groups = group_watch(data.get("watch") or [])
    watch_html = ""
    if groups:
        rows = []
        for g in groups[:10]:
            if g["closed"]:
                why = "La boutique est fermée par un mot de passe : un drop arrive sans doute."
                if g["closed"].get("text"):
                    why += f" Message affiché : « {g['closed']['text']} »"
            elif g["strong"]:
                n = g["strong"]
                why = f"{n} pièce{'s' if n > 1 else ''} en ligne mais pas encore en vente."
            else:
                n = g["weak"]
                why = f"{n} pièce{'s' if n > 1 else ''} mise{'s' if n > 1 else ''} en ligne depuis hier, rien de disponible : épuisé ou pas encore ouvert."
            strip = f'<div class="strip">{"".join(thumb(i, with_price=True) for i in g["items"][:10])}</div>' if g["items"] else ""
            rows.append(f'<li class="watch-item"><p><strong>{esc(g["brand"])}</strong> {esc(why)}</p>{strip}</li>')
        watch_html = f'<section class="block"><h3 class="h3">À surveiller</h3><ul class="watch">{"".join(rows)}</ul></section>'

    recent = data.get("recent") or []
    recent_html = ""
    if recent:
        rows = []
        for r in recent[:10]:
            n = r["count"]
            rows.append(
                f'<li class="watch-item"><p><strong>{esc(r["brand"])}</strong> {n} nouveauté{"s" if n > 1 else ""} en 36{NB}h. '
                f'<a class="lnk" href="{esc(r["url"])}" target="_blank" rel="noopener">Voir la boutique</a></p>'
                f'<div class="strip">{"".join(thumb(i) for i in r["items"][:12])}</div></li>'
            )
        recent_html = f'<section class="block"><h3 class="h3">Sorti ces dernières 36{NB}heures</h3><ul class="watch">{"".join(rows)}</ul></section>'

    restocks = data.get("restocks") or []
    restock_html = ""
    if restocks:
        rows = []
        for r in restocks:
            n = r["count"]
            hype = ' <span class="hype">se revend bien</span>' if r.get("hype") else ""
            rows.append(
                f'<li class="watch-item"><p><strong>{esc(r["brand"])}</strong> {n} pièce{"s" if n > 1 else ""} de retour en stock.{hype}</p>'
                f'<div class="strip">{"".join(thumb(i) for i in r["items"][:12])}</div></li>'
            )
        restock_html = f'<section class="block"><h3 class="h3">Restocks depuis hier</h3><ul class="watch">{"".join(rows)}</ul></section>'

    # ---- affaires
    dl = data.get("deals") or {}
    top, presque, revente = dl.get("top") or [], dl.get("presque") or [], dl.get("revente") or []

    def chips(items: list[dict], target: str) -> str:
        counts = {}
        for it in items:
            counts[it.get("category")] = counts.get(it.get("category"), 0) + 1
        btns = []
        for key, label in CATS:
            n = len(items) if key == "tout" else counts.get(key, 0)
            if key != "tout" and not n:
                continue
            btns.append(f'<button type="button" data-f="{key}" aria-pressed="{"true" if key == "tout" else "false"}">{label} <span>{n}</span></button>')
        return f'<div class="chips" role="group" aria-label="Filtrer par type" data-target="{target}">{"".join(btns)}</div>'

    size_line = f"Hauts et vestes en {esc(prefs.get('taille_haut') or 'XL')}"
    if not prefs.get("taille_bas"):
        size_line += ", bas : toutes les tailles dispo (ta taille de pantalon n'est pas encore réglée)"
    pmax = prefs.get("prix_max") or 20
    ventes = data.get("ventes") or []
    ventes_html = ""
    if ventes:
        rows = "".join(
            f'<li><strong>{esc(v["brand"])}</strong> {esc(v["title"])}'
            f'{(" : jusqu’à −" + str(v["pct"]) + NNB + "%") if v.get("pct") else ""}'
            f'{(", jusqu’au " + esc(date_long(v["fin"]))) if v.get("fin") else ""}. '
            f'<span class="weak">Mail du {esc(v["mail"])}, le code éventuel est dans ta boîte.</span> '
            f'<a class="lnk" href="{esc(v["url"])}" target="_blank" rel="noopener">Ouvrir</a></li>'
            for v in ventes
        )
        ventes_html = f'<div class="ventes"><h3 class="h3">Ventes annoncées par mail</h3><ul>{rows}</ul></div>'

    top_html = (
        f'{chips(top, "#grid-top")}<ul class="grid" id="grid-top" data-filter="tout">{"".join(tile(i, prefs) for i in top)}</ul>'
        if top else f'<p class="empty">Rien à {pmax}{NB}€ ou moins à ta taille ce matin. Regarde la rubrique « presque » juste en dessous.</p>'
    )
    presque_html = ""
    if presque:
        presque_html = (
            f'<details class="more"><summary>Presque : de {pmax} à {prefs.get("presque_max") or 40}{NB}€, '
            f'à {pct((prefs.get("presque_remise_min") or 50) / 100)} et plus <span class="count">{len(presque)}</span></summary>'
            f'{chips(presque, "#grid-presque")}<ul class="grid" id="grid-presque" data-filter="tout">{"".join(tile(i, prefs) for i in presque)}</ul></details>'
        )

    revente_html = (
        f'<ul class="resale">{"".join(resale_row(i) for i in revente)}</ul>' if revente
        else '<p class="empty">Aucun coup de revente évident aujourd\'hui.</p>'
    )

    # ---- boutiques suivies
    etat = {"ok": "lue", "ferme": "fermée", "bloque": "bloquée", "erreur": "erreur"}
    type_label = {"drops": "Marques à drops", "quali": "Marques quali", "revendeur": "Revendeurs (soldes seulement)"}
    src_blocks = []
    for typ in ("drops", "quali", "revendeur"):
        rows = []
        for s in [x for x in data.get("sources") or [] if x["type"] == typ]:
            ig = f' <a class="lnk" href="https://www.instagram.com/{esc(s["insta"])}/" target="_blank" rel="noopener">Instagram</a>' if s.get("insta") else ""
            note = f' <span class="weak">{esc(s["note"])}</span>' if s.get("note") and s["status"] != "ok" else ""
            rows.append(
                f'<li class="src src--{esc(s["status"])}"><a class="lnk" href="https://{esc(s["site"])}" target="_blank" rel="noopener">{esc(s["nom"])}</a>'
                f'{ig} <span class="src-state">{etat.get(s["status"], s["status"])}</span>{note}'
                f'<span class="src-n">{s["items"]} articles</span></li>'
            )
        if rows:
            src_blocks.append(f'<h4 class="h4">{type_label[typ]}</h4><ul class="srcs">{"".join(rows)}</ul>')

    week_intro = (
        f"{total_week} annonce{'s' if total_week > 1 else ''} repérée{'s' if total_week > 1 else ''} pour les 7 prochains jours."
        if total_week else "Aucune date annoncée pour les 7 prochains jours. Les signaux plus faibles sont sous le calendrier."
    )

    page = f"""<!doctype html>
<html lang="fr">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<title>Radar du {esc(date_long(gen.date().isoformat()))}</title>
<meta name="description" content="Drops de la semaine et bonnes affaires du jour.">
<meta name="theme-color" content="#E3E4E0">
<meta name="apple-mobile-web-app-capable" content="yes">
<meta name="apple-mobile-web-app-title" content="Radar">
<meta name="apple-mobile-web-app-status-bar-style" content="default">
<link rel="manifest" href="manifest.webmanifest">
<link rel="icon" href="icon-192.png">
<link rel="apple-touch-icon" href="apple-touch-icon.png">
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Anybody:wdth,wght@50..150,400..900&display=swap" rel="stylesheet">
<style>{CSS}</style>
</head>
<body data-generated="{esc(data['generated'])}">
<a class="skip" href="#semaine">Aller au calendrier</a>
<header class="top">
  <div class="masthead">
    <p class="wordmark">Radar</p>
    <p class="today">{esc(date_long(gen.date().isoformat()))}</p>
  </div>
  <p class="status">{esc(status)}</p>
  <p class="stale" hidden></p>
</header>
<nav class="tabs" aria-label="Rubriques">
  <a href="#semaine">Semaine</a><a href="#affaires">Affaires <span>{len(top)}</span></a><a href="#revente">Revente <span>{len(revente)}</span></a>
</nav>
<main>
<section id="semaine" class="section">
  <h1 class="h2">Cette semaine</h1>
  <p class="lede">{esc(week_intro)}</p>
  <ol class="days">{"".join(day_html)}</ol>
  {later_html}{watch_html}{recent_html}{restock_html}
</section>
<section id="affaires" class="section">
  <h2 class="h2">Affaires pour toi</h2>
  <p class="lede">{size_line}, {pmax}{NB}€ maximum. Les plus grosses remises d'abord.</p>
  {ventes_html}
  {top_html}
  {presque_html}
</section>
<section id="revente" class="section">
  <h2 class="h2">À revendre</h2>
  <p class="lede">Marge estimée = prix d'origine × cote de la marque − prix payé. C'est une estimation : regarde les ventes récentes sur Vinted avant d'acheter.</p>
  {revente_html}
</section>
</main>
<footer class="foot">
  <details class="more"><summary>Boutiques suivies <span class="count">{st['boutiques']}</span></summary>
  <p class="weak">Pour en retirer ou en ajouter une, modifie marques.yaml (ou demande-le à Claude).</p>
  {"".join(src_blocks)}</details>
  <p class="foot-note">Le radar passe chaque matin vers 6{NB}h. Il lit les boutiques, leurs pages de drop, leur journal et, une fois branchées, tes newsletters. {st['articles']} articles lus en {st['duree']}{NB}s. Prix convertis en euros (taux {esc(st.get('fx'))}).</p>
</footer>
<div class="toast" role="status" aria-live="polite"></div>
<script>{JS}</script>
</body>
</html>"""
    return page


CSS = r"""
:root{
  --beton:#E3E4E0; --blanc:#FFFFFF; --encre:#000000; --gris:#555852; --trait:#C6C8C2; --pale:#9A9D96;
  --jaune:#FFE500; --rouge:#E00000; --rouge-txt:#B80000;
  --display:"Anybody","Arial Narrow","Helvetica Neue",sans-serif;
  --texte:-apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,"Helvetica Neue",sans-serif;
  --pad:clamp(16px,4.5vw,28px);
}
*{box-sizing:border-box}
html{-webkit-text-size-adjust:100%;scroll-behavior:smooth;scroll-padding-top:56px}
body{margin:0;background:var(--beton);color:var(--encre);font:16px/1.45 var(--texte);font-variant-numeric:tabular-nums}
a{color:inherit}
img{display:block;max-width:100%}
:focus-visible{outline:3px solid var(--encre);outline-offset:2px}
.skip{position:absolute;left:-999px}.skip:focus{left:8px;top:8px;background:var(--blanc);padding:8px;z-index:9}

.top{padding:calc(var(--pad) + env(safe-area-inset-top)) var(--pad) 10px;max-width:880px;margin:0 auto}
.masthead{display:flex;align-items:baseline;justify-content:space-between;gap:12px}
.wordmark{margin:0;font:900 26px/1 var(--display);font-stretch:140%;letter-spacing:-.01em}
.today{margin:0;font:700 17px/1 var(--display);font-stretch:85%}
.status{margin:8px 0 0;color:var(--gris);font-size:14px;max-width:62ch}
.stale{margin:10px 0 0;background:var(--rouge);color:var(--blanc);padding:8px 10px;font-size:14px;font-weight:600}

.tabs{position:sticky;top:0;z-index:5;display:flex;gap:4px;padding:8px var(--pad);background:var(--beton);border-bottom:2px solid var(--encre);max-width:880px;margin:0 auto}
.tabs a{font:800 15px/1 var(--display);font-stretch:95%;text-decoration:none;padding:9px 12px;border-radius:999px}
.tabs a span{font-weight:500;color:var(--gris)}
.tabs a:hover,.tabs a:focus-visible{background:var(--blanc)}

main,.foot{max-width:880px;margin:0 auto;padding:0 var(--pad)}
.section{padding:28px 0 8px}
.h2{margin:0;font:900 44px/.92 var(--display);font-stretch:62%;letter-spacing:-.005em}
.h3{margin:0 0 10px;font:800 22px/1.05 var(--display);font-stretch:78%}
.h4{margin:18px 0 6px;font:800 16px/1.1 var(--display);font-stretch:90%}
.lede{margin:8px 0 18px;color:var(--gris);font-size:15px;max-width:62ch}
.block{margin-top:30px}
.lnk{font-weight:600;text-underline-offset:3px}
.weak{color:var(--gris);font-size:13px}
.empty{background:var(--blanc);padding:14px 16px;margin:0 0 12px}

/* ---- calendrier */
.days{list-style:none;margin:0;padding:0}
.day{display:grid;grid-template-columns:4rem minmax(0,1fr);gap:4px 12px;padding:14px 0;border-top:1px solid var(--trait)}
.day:first-child{border-top:0}
.day--today{background:var(--blanc);margin:0 calc(var(--pad) * -1);padding:16px var(--pad);border-top:0;box-shadow:inset 6px 0 0 var(--rouge)}
.day--today + .day{border-top:0}
.day-head{display:flex;flex-direction:column;gap:4px}
.day-num{font:900 58px/.8 var(--display);font-stretch:50%;letter-spacing:-.02em}
.day-name{font:800 14px/1.1 var(--display);font-stretch:68%}
.day-name small{display:block;font:500 12px/1.2 var(--texte);color:var(--gris)}
.day--empty{padding:9px 0}
.day--today.day--empty{padding:12px var(--pad)}
.day--empty .day-num{font-size:34px;color:var(--pale)}
.day--empty .day-name{color:var(--gris)}
.day--empty.day--today .day-num{color:var(--encre)}
.day-none{margin:2px 0 0;color:var(--gris);font-size:14px;align-self:center}
.evs{list-style:none;margin:0;padding:0;display:grid;grid-template-columns:minmax(0,1fr);gap:18px}
.ev-head{margin:0;display:flex;align-items:baseline;gap:10px;flex-wrap:wrap}
.ev-time{font:900 32px/.9 var(--display);font-stretch:58%;color:var(--rouge)}
.ev-time--none{font:600 13px/1 var(--texte);color:var(--gris)}
.ev--vente .ev-time{color:var(--encre)}
.ev-until{font:600 13px/1 var(--texte);color:var(--gris);margin-right:-4px}
.ev-brand{font:800 21px/1.05 var(--display);font-stretch:80%}
.ev-tags{margin:6px 0 0;display:flex;gap:6px;flex-wrap:wrap;align-items:center}
.tag{font:700 12px/1 var(--texte);padding:4px 7px;border-radius:3px;background:var(--encre);color:var(--blanc)}
.tag--vente{background:var(--jaune);color:var(--encre)}
.tag--restock{background:var(--blanc);color:var(--encre);box-shadow:inset 0 0 0 1.5px var(--encre)}
.tag--fin{background:transparent;color:var(--encre);box-shadow:inset 0 0 0 1px var(--encre);font-weight:600}
.hype{font:700 12px/1 var(--texte);color:var(--rouge-txt)}
.ev-title{margin:6px 0 0;font-size:16px;max-width:60ch}
.ev-note{margin:4px 0 0;font-size:14px;color:var(--gris);max-width:60ch}
.ev-meta{margin:8px 0 0;font-size:13px;color:var(--gris);display:flex;flex-wrap:wrap;gap:6px 12px;align-items:center}
.ev-meta .lnk{color:var(--encre)}
.btn{font:700 13px/1 var(--texte);color:var(--blanc);background:var(--encre);border:0;border-radius:999px;padding:9px 13px;cursor:pointer}
.btn:active{transform:translateY(1px)}

.later{list-style:none;margin:0;padding:0;display:grid;gap:8px}
.later li{display:grid;grid-template-columns:7.5rem 1fr;gap:10px;font-size:15px}
.later-date{font:800 15px/1.3 var(--display);font-stretch:80%}

.watch{list-style:none;margin:0;padding:0;display:grid;grid-template-columns:minmax(0,1fr);gap:18px}
.watch-item,.ev,.day>*{min-width:0}
.watch-item p{margin:0 0 8px;font-size:15px;max-width:64ch}
.strip{display:flex;gap:10px;overflow-x:auto;padding-bottom:6px;scroll-snap-type:x proximity;margin-right:calc(var(--pad) * -1)}
.th{flex:0 0 112px;text-decoration:none;scroll-snap-align:start}
.th-img{display:block;aspect-ratio:4/5;background:var(--blanc);overflow:hidden;border-radius:4px}
.th-img img{width:100%;height:100%;object-fit:contain}
.th-noimg{display:block;width:100%;height:100%;background:var(--trait)}
.th-name{display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical;overflow:hidden;font-size:12px;line-height:1.3;margin-top:5px}
.th-price{display:block;font:800 14px/1.2 var(--display);font-stretch:80%;margin-top:2px}

/* ---- affaires */
.chips{display:flex;gap:6px;overflow-x:auto;padding:2px 0 12px;margin-right:calc(var(--pad) * -1)}
.chips button{flex:0 0 auto;font:600 14px/1 var(--texte);color:var(--encre);background:transparent;border:1.5px solid var(--encre);border-radius:999px;padding:8px 12px;cursor:pointer}
.chips button span{color:var(--gris);font-weight:500}
.chips button[aria-pressed="true"]{background:var(--encre);color:var(--blanc)}
.chips button[aria-pressed="true"] span{color:var(--trait)}
.grid{list-style:none;margin:0;padding:0;display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:22px 12px}
@media (min-width:640px){.grid{grid-template-columns:repeat(3,minmax(0,1fr))}}
@media (min-width:860px){.grid{grid-template-columns:repeat(4,minmax(0,1fr))}}
.grid[data-filter="haut"] .tile:not([data-cat="haut"]),
.grid[data-filter="veste"] .tile:not([data-cat="veste"]),
.grid[data-filter="bas"] .tile:not([data-cat="bas"]),
.grid[data-filter="accessoire"] .tile:not([data-cat="accessoire"]),
.grid[data-filter="chaussures"] .tile:not([data-cat="chaussures"]){display:none}
.tile-link{display:flex;flex-direction:column;text-decoration:none}
.tile-img{position:relative;display:block;aspect-ratio:4/5;background:var(--blanc);border-radius:4px}
.tile-img img{width:100%;height:100%;object-fit:contain;border-radius:4px}
.sticker{position:absolute;left:-4px;bottom:10px;display:flex;flex-direction:column;align-items:flex-start;background:var(--jaune);padding:5px 8px 6px;transform:rotate(-3deg);border-radius:2px;box-shadow:0 1px 0 rgba(0,0,0,.25)}
.sticker b{font:900 22px/.95 var(--display);font-stretch:72%}
.sticker i{font:800 13px/1 var(--display);font-stretch:85%;font-style:normal;color:var(--rouge-txt);margin-top:2px}
.tile-brand{margin-top:10px;font:800 15px/1.1 var(--display);font-stretch:85%}
.tile-name{font-size:14px;line-height:1.3;display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical;overflow:hidden;margin-top:2px}
.tile-meta{font-size:12.5px;color:var(--gris);margin-top:4px}
.tile-meta s{color:var(--gris)}
.tile-warn{font-size:12px;color:var(--rouge-txt);margin-top:2px}
.more{margin-top:26px;border-top:2px solid var(--encre)}
.more>summary{cursor:pointer;list-style:none;padding:14px 0;font:800 20px/1.1 var(--display);font-stretch:78%}
.more>summary::-webkit-details-marker{display:none}
.more>summary::before{content:"+";display:inline-block;width:1.1em;font-weight:900}
.more[open]>summary::before{content:"−"}
.count{font:600 14px/1 var(--texte);color:var(--gris);margin-left:4px}
.ventes{background:var(--blanc);padding:14px 16px;margin:0 0 18px}
.ventes ul{margin:0;padding-left:18px;display:grid;gap:8px;font-size:15px}

/* ---- revente */
.resale{list-style:none;margin:0;padding:0;display:grid;gap:2px}
.rs-link{display:grid;grid-template-columns:64px 1fr auto;gap:12px;align-items:center;padding:10px 0;text-decoration:none;border-top:1px solid var(--trait)}
.rs:first-child .rs-link{border-top:0}
.rs-img{display:block;aspect-ratio:4/5;background:var(--blanc);border-radius:4px;overflow:hidden}
.rs-img img{width:100%;height:100%;object-fit:contain}
.rs-main{display:flex;flex-direction:column;min-width:0}
.rs-brand{font:800 15px/1.1 var(--display);font-stretch:85%}
.rs-name{font-size:14px;line-height:1.3;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.rs-meta{font-size:12.5px;color:var(--gris);margin-top:3px}
.rs-margin{font:900 26px/1 var(--display);font-stretch:60%;white-space:nowrap}

/* ---- pied */
.foot{padding-top:24px;padding-bottom:calc(40px + env(safe-area-inset-bottom))}
.srcs{list-style:none;margin:0;padding:0;display:grid;gap:4px;font-size:14px}
.src{display:flex;flex-wrap:wrap;gap:4px 10px;align-items:baseline;padding:4px 0;border-top:1px solid var(--trait)}
.src-state{font-size:12px;font-weight:700}
.src--bloque .src-state,.src--erreur .src-state{color:var(--rouge-txt)}
.src-n{margin-left:auto;color:var(--gris);font-size:12px}
.foot-note{color:var(--gris);font-size:13px;margin:24px 0 0;max-width:64ch}

.toast{position:fixed;left:50%;bottom:calc(18px + env(safe-area-inset-bottom));transform:translate(-50%,140%);background:var(--encre);color:var(--blanc);padding:12px 16px;border-radius:10px;font-size:14px;max-width:min(92vw,420px);transition:transform .22s ease;z-index:10}
.toast.on{transform:translate(-50%,0)}
@media (prefers-reduced-motion:reduce){html{scroll-behavior:auto}.toast{transition:none}}
"""

JS = r"""
(function(){
  var toast=document.querySelector('.toast'),t;
  function say(msg){toast.textContent=msg;toast.classList.add('on');clearTimeout(t);t=setTimeout(function(){toast.classList.remove('on')},3200)}
  document.addEventListener('click',function(e){
    var chip=e.target.closest('.chips button');
    if(chip){
      var group=chip.parentNode;
      group.querySelectorAll('button').forEach(function(b){b.setAttribute('aria-pressed',b===chip?'true':'false')});
      var grid=document.querySelector(group.getAttribute('data-target'));
      if(grid)grid.setAttribute('data-filter',chip.getAttribute('data-f'));
      return;
    }
    var btn=e.target.closest('[data-prompt]');
    if(btn){
      var text=btn.getAttribute('data-prompt');
      var done=function(){say("Copié. Colle-le dans Claude pour préparer le bot d'achat.")};
      if(navigator.clipboard&&navigator.clipboard.writeText){navigator.clipboard.writeText(text).then(done,function(){fallback(text);done()})}
      else{fallback(text);done()}
    }
  });
  function fallback(text){var a=document.createElement('textarea');a.value=text;a.setAttribute('readonly','');a.style.position='fixed';a.style.opacity='0';document.body.appendChild(a);a.select();try{document.execCommand('copy')}catch(_){}document.body.removeChild(a)}
  var gen=new Date(document.body.getAttribute('data-generated'));
  var hours=(Date.now()-gen.getTime())/36e5;
  if(hours>26){
    var el=document.querySelector('.stale');
    el.textContent="Pas de mise à jour depuis "+Math.round(hours)+" h : le passage de ce matin a sans doute échoué. Les dates ci-dessous peuvent être dépassées.";
    el.hidden=false;
  }
})();
"""


def write_site(data: dict, out: Path) -> None:
    out.mkdir(parents=True, exist_ok=True)
    (out / "index.html").write_text(build(data), encoding="utf-8")
    (out / "data.json").write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    manifest = {
        "name": "Radar",
        "short_name": "Radar",
        "description": "Drops de la semaine et bonnes affaires du jour.",
        "start_url": "./",
        "scope": "./",
        "display": "standalone",
        "background_color": "#E3E4E0",
        "theme_color": "#E3E4E0",
        "lang": "fr",
        "icons": [
            {"src": "icon-192.png", "sizes": "192x192", "type": "image/png"},
            {"src": "icon-512.png", "sizes": "512x512", "type": "image/png"},
        ],
    }
    (out / "manifest.webmanifest").write_text(json.dumps(manifest, ensure_ascii=False, indent=1), encoding="utf-8")
    icons = Path(__file__).resolve().parent.parent / "icons"
    for name in ("icon-192.png", "icon-512.png", "apple-touch-icon.png"):
        src = icons / name
        if src.exists():
            (out / name).write_bytes(src.read_bytes())


if __name__ == "__main__":  # reconstruire la page depuis out/data.json sans tout relire
    import sys

    src = Path(sys.argv[1] if len(sys.argv) > 1 else "out/data.json")
    write_site(json.loads(src.read_text()), Path(sys.argv[2] if len(sys.argv) > 2 else "out/site"))
    print("page reconstruite")

"""Newsletters des marques dans Gmail (lecture seule, par IMAP et mot de passe d'application).

Rien de personnel ne sort d'ici vers la page publique : ni l'objet brut, ni les liens du mail
(ils contiennent ton identifiant de suivi), ni les codes promo. Seulement : marque, type, date,
heure, un titre nettoyé, et le site de la marque.
"""
from __future__ import annotations

import email
import hashlib
import imaplib
import os
import re
from datetime import datetime, timedelta
from email import policy
from email.utils import parseaddr, parsedate_to_datetime

from . import llm
from .drops import Event, clean_title, events_from_lines
from .htmltext import merge_short_lines, visible_lines
from .textdates import PARIS, norm

PCT = re.compile(r"(?:-|jusqu'a -?|up to |moins )\s?(\d{2})\s?%|(\d{2})\s?% (?:off|de remise|de reduction|sur)")


def _root(site: str) -> str:
    parts = site.lower().split(".")
    parts = [p for p in parts if p not in ("www", "eu", "de", "fr", "shop", "store")]
    return parts[0] if parts else site


def _all_mail(M: imaplib.IMAP4_SSL) -> str:
    typ, data = M.list()
    for raw in data or []:
        line = raw.decode(errors="ignore") if isinstance(raw, bytes) else str(raw)
        if "\\All" in line:
            m = re.search(r'"([^"]+)"\s*$', line)
            if m:
                return f'"{m.group(1)}"'
    return "INBOX"


def _mask(s: str) -> str:
    s = re.sub(r"\S+@\S+", " ", s)
    s = re.sub(r"https?://\S+", " ", s)
    for name in filter(None, (os.environ.get("MASK_NAMES") or "").split(",")):
        s = re.sub(re.escape(name.strip()), " ", s, flags=re.I)
    return s


def collect(shops: list[dict], now: datetime, cache: dict, days: int = 8, max_mails: int = 80) -> dict:
    out = {"status": "off", "note": "", "events": [], "ventes": [], "count": 0, "cache": {}}
    user = os.environ.get("GMAIL_USER")
    pwd = os.environ.get("GMAIL_APP_PASSWORD")
    if not user or not pwd:
        out["note"] = "pas encore branché (mot de passe d'application Gmail à ajouter)"
        return out
    by_root = {}
    for s in shops:
        by_root.setdefault(_root(s["site"]), s)
    roots = sorted(by_root)
    try:
        M = imaplib.IMAP4_SSL("imap.gmail.com", timeout=30)
        M.login(user, pwd.replace(" ", ""))
        M.select(_all_mail(M), readonly=True)
        uids: list[bytes] = []
        for i in range(0, len(roots), 25):
            chunk = roots[i:i + 25]
            q = f"newer_than:{days}d from:({' OR '.join(chunk)})"
            typ, data = M.uid("SEARCH", "X-GM-RAW", '"' + q + '"')
            if typ == "OK" and data and data[0]:
                uids.extend(data[0].split())
        uids = sorted(set(uids), key=int)[-max_mails:]
        today = now.astimezone(PARIS).date().isoformat()
        use_llm = llm.available()
        for uid in uids:
            typ, data = M.uid("FETCH", uid, "(BODY.PEEK[])")
            if typ != "OK" or not data or not isinstance(data[0], tuple):
                continue
            msg = email.message_from_bytes(data[0][1], policy=policy.default)
            name, addr = parseaddr(str(msg.get("From", "")))
            dom = addr.split("@")[-1].lower() if "@" in addr else ""
            shop = next((by_root[r] for r in roots if r in dom), None)
            if shop is None:
                shop = next((s for s in shops if norm(s["nom"]) and norm(s["nom"]) in norm(name)), None)
            if shop is None:
                continue
            subject = str(msg.get("Subject", "") or "")
            try:
                received = parsedate_to_datetime(str(msg.get("Date"))).astimezone(PARIS)
            except (TypeError, ValueError):
                received = now
            body = msg.get_body(preferencelist=("plain", "html"))
            raw = body.get_content() if body is not None else ""
            if body is not None and body.get_content_type() == "text/html":
                lines = visible_lines(raw)
            else:
                lines = [l.strip() for l in raw.splitlines() if l.strip()]
            text = _mask("\n".join(lines))
            subject_m = _mask(subject)
            out["count"] += 1
            mid = hashlib.sha1(str(msg.get("Message-ID", uid)).encode()).hexdigest()[:16]
            base_url = f"https://{shop['site']}"
            annonces = cache.get(mid)
            if annonces is None and use_llm:
                annonces = llm.extract(subject_m, text, received.strftime("%A %d/%m/%Y %H:%M"), today)
            if annonces is not None:
                out["cache"][mid] = annonces
                for a in annonces:
                    _from_llm(a, shop, base_url, received, now, out)
                continue
            # ---------- règles maison ----------
            evs = events_from_lines([subject_m] + merge_short_lines(text.split("\n"))[:120], now, brand=shop["nom"],
                                    brand_key=shop["key"], url=base_url, source="mail", base_conf=0.6,
                                    hype=float(shop.get("cote") or 0) >= 0.6)
            for e in evs:
                e.note = f"mail du {received.strftime('%d/%m')}"
            out["events"].extend(evs)
            m = PCT.search(norm(subject_m + " " + text[:1500]))
            if m and received >= now - timedelta(days=5):
                pct = int(m.group(1) or m.group(2))
                out["ventes"].append({"brand": shop["nom"], "brand_key": shop["key"], "pct": pct, "url": base_url,
                                      "title": clean_title(subject_m, 80), "mail": received.strftime("%d/%m"),
                                      "fin": None})
        M.logout()
        out["status"] = "ok"
        out["note"] = f"{out['count']} mail(s) de marques lus" + (" par Claude" if use_llm else "")
    except imaplib.IMAP4.error as e:
        out["status"] = "erreur"
        out["note"] = "connexion Gmail refusée (vérifie le mot de passe d'application)" if "AUTH" in str(e).upper() else f"IMAP : {str(e)[:80]}"
    except (OSError, TimeoutError) as e:
        out["status"] = "erreur"
        out["note"] = f"Gmail injoignable ({type(e).__name__})"
    return out


def _from_llm(a: dict, shop: dict, base_url: str, received: datetime, now: datetime, out: dict) -> None:
    kind = a.get("type")
    title = clean_title(_mask(a.get("titre") or ""), 80)
    date_s = (a.get("date") or "").strip()
    heure = (a.get("heure") or "").strip() or None
    today = now.astimezone(PARIS).date()
    if kind == "vente":
        fin = (a.get("fin") or "").strip() or None
        if fin and fin < today.isoformat():
            return
        if not fin and received < now - timedelta(days=5):
            return
        out["ventes"].append({"brand": shop["nom"], "brand_key": shop["key"], "pct": int(a.get("remise_pct") or 0),
                              "url": base_url, "title": title, "mail": received.strftime("%d/%m"), "fin": fin})
        if not date_s or date_s <= today.isoformat():
            return
    if not re.match(r"^\d{4}-\d{2}-\d{2}$", date_s):
        return
    if not (today - timedelta(days=1)).isoformat() <= date_s <= (today + timedelta(days=30)).isoformat():
        return
    if heure and not re.match(r"^\d{2}:\d{2}$", heure):
        heure = None
    out["events"].append(Event(
        brand=shop["nom"], brand_key=shop["key"], kind=kind if kind in ("drop", "restock", "vente") else "drop",
        title=title or "Annonce par mail", url=base_url, source="mail", date=date_s, time=heure,
        confidence=0.8 if heure else 0.7, hype=float(shop.get("cote") or 0) >= 0.6,
        items=[{"title": p} for p in (a.get("pieces") or [])[:6]], note=f"mail du {received.strftime('%d/%m')}",
    ))

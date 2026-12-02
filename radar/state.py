"""Mémoire d'un passage à l'autre : produits déjà vus et leur disponibilité.

Dans le cloud, l'état d'hier est relu sur la page publiée (state.json) ; en local, dans out/state.json.
S'il est perdu, rien de grave : on repère simplement moins bien les restocks pendant un jour.
"""
from __future__ import annotations

import json
import os
from pathlib import Path


def load(fetcher, local_path: Path) -> dict:
    url = os.environ.get("STATE_URL")
    if url and fetcher is not None:
        r = fetcher.get(url, delay=0)
        if r.ok:
            try:
                data = r.json()
                if isinstance(data, dict) and data.get("version") == 1:
                    return data
            except ValueError:
                pass
    if local_path.exists():
        try:
            data = json.loads(local_path.read_text())
            if data.get("version") == 1:
                return data
        except (ValueError, OSError):
            pass
    return {"version": 1, "stores": {}}


def save(state: dict, *paths: Path) -> None:
    payload = json.dumps(state, ensure_ascii=False, separators=(",", ":"))
    for p in paths:
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(payload)

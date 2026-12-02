"""Lecture des newsletters par Claude (facultatif : seulement si ANTHROPIC_API_KEY est défini).

Sans clé, le radar lit les mails avec ses propres règles, moins fines mais gratuites.
"""
from __future__ import annotations

import json
import os

MODEL = "claude-opus-5-5"

SCHEMA = {
    "type": "object",
    "properties": {
        "annonces": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "type": {"type": "string", "enum": ["drop", "restock", "vente", "autre"]},
                    "titre": {"type": "string"},
                    "date": {"type": "string"},
                    "heure": {"type": "string"},
                    "fin": {"type": "string"},
                    "remise_pct": {"type": "integer"},
                    "pieces": {"type": "array", "items": {"type": "string"}},
                },
                "required": ["type", "titre", "date", "heure", "fin", "remise_pct", "pieces"],
                "additionalProperties": False,
            },
        }
    },
    "required": ["annonces"],
    "additionalProperties": False,
}

SYSTEM = (
    "Tu lis la newsletter d'une marque de vêtements pour un radar de drops. Repère uniquement les annonces "
    "de drop (sortie, lancement, collection, collab, accès anticipé), de restock, ou de vente (soldes, promo, "
    "vente privée). Pour chacune : type ; titre court en français (70 caractères max) qui dit ce qui sort ; "
    "date au format AAAA-MM-JJ et heure HH:MM en heure de Paris, seulement si elles sont écrites ou se "
    "déduisent sans doute (« vendredi 18h » à partir de la date de réception) ; fin = date de fin d'une vente "
    "si elle est écrite ; remise_pct = pourcentage de remise s'il est écrit, sinon 0 ; pieces = noms des "
    "pièces citées. Laisse les champs vides plutôt que de deviner. N'écris jamais de prénom, d'adresse, de "
    "code promo ni de lien. Un mail sans annonce de ce genre donne une liste vide."
)


def available() -> bool:
    return bool(os.environ.get("ANTHROPIC_API_KEY"))


def extract(subject: str, text: str, received: str, today: str) -> list[dict] | None:
    """Renvoie la liste des annonces, ou None si l'appel a échoué (on retombe alors sur les règles)."""
    import anthropic

    client = anthropic.Anthropic()
    prompt = (
        f"Reçue le {received} (aujourd'hui : {today}).\n"
        f"Objet : {subject}\n\n"
        f"Texte :\n{text[:7000]}"
    )
    try:
        response = client.beta.messages.create(
            model=MODEL,
            max_tokens=4000,
            betas=["server-side-fallback-2026-07-01"],
            fallbacks="default",
            system=SYSTEM,
            output_config={"effort": "low", "format": {"type": "json_schema", "schema": SCHEMA}},
            messages=[{"role": "user", "content": prompt}],
        )
    except anthropic.RateLimitError:
        return None
    except anthropic.APIStatusError:
        return None
    except anthropic.APIConnectionError:
        return None
    if response.stop_reason in ("refusal", "max_tokens"):
        return None
    raw = next((b.text for b in response.content if b.type == "text"), "")
    try:
        data = json.loads(raw)
    except ValueError:
        return None
    return [a for a in data.get("annonces", []) if a.get("type") != "autre"]

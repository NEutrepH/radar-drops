"""Taux de change du jour (Banque centrale européenne), avec des valeurs de secours."""
from __future__ import annotations

import re

FALLBACK = {"EUR": 1.0, "GBP": 0.85, "USD": 1.08, "DKK": 7.46, "SEK": 11.3, "AUD": 1.65, "CAD": 1.5, "CHF": 0.94, "JPY": 165.0, "NOK": 11.7, "PLN": 4.3}


class Rates:
    def __init__(self, fetcher=None):
        self.rates = dict(FALLBACK)  # 1 euro = X devise
        self.source = "valeurs de secours"
        if fetcher is not None:
            r = fetcher.get("https://www.ecb.europa.eu/stats/eurofxref/eurofxref-daily.xml")
            if r.ok:
                found = dict(re.findall(r"currency='([A-Z]{3})'\s+rate='([\d.]+)'", r.text))
                if found:
                    self.rates.update({k: float(v) for k, v in found.items()})
                    self.source = "BCE"

    def to_eur(self, amount: float | None, currency: str) -> float | None:
        if amount is None:
            return None
        rate = self.rates.get((currency or "EUR").upper())
        if not rate:
            return amount
        return amount / rate

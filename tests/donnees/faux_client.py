"""Faux client TradeLocker : même forme que tradelocker.TLAPI, sans réseau."""

import pandas as pd

PAS_MS = {"1m": 60_000, "5m": 300_000, "15m": 900_000, "30m": 1_800_000, "1H": 3_600_000, "4H": 14_400_000, "1D": 86_400_000}


class FauxClient:
    def __init__(self, premiere_bougie: str = "2000-01-01", max_lignes: int = 1000, trou_heure_ny: int | None = None):
        self.premiere_ms = int(pd.Timestamp(premiere_bougie, tz="UTC").value // 1_000_000)
        self.max_lignes = max_lignes
        self.trou_heure_ny = trou_heure_ny
        self.requetes = []

    def get_instrument_id_from_symbol_name(self, symbol_name: str) -> int:
        assert symbol_name == "XAUUSD"
        return 42

    def max_price_history_rows(self) -> int:
        return self.max_lignes

    def get_price_history(self, instrument_id, resolution="15m", lookback_period="", start_timestamp=0, end_timestamp=0):
        assert instrument_id == 42
        self.requetes.append((resolution, start_timestamp, end_timestamp))
        pas = PAS_MS[resolution]
        # La bibliothèque refuse une demande plus grande que la limite.
        if (end_timestamp - start_timestamp) // pas > self.max_lignes:
            raise ValueError("No. of requested rows larger than max allowed")
        debut = max(start_timestamp, self.premiere_ms)
        debut = -(-debut // pas) * pas
        t = list(range(debut, end_timestamp, pas))
        if self.trou_heure_ny is not None and t:
            heures = pd.to_datetime(t, unit="ms", utc=True).tz_convert("America/New_York").hour
            t = [x for x, h in zip(t, heures) if h != self.trou_heure_ny]
        prix = [2000.0 + (x // pas) % 7 for x in t]
        return pd.DataFrame({"t": t, "o": prix, "h": [p + 1 for p in prix], "l": [p - 1 for p in prix], "c": [p + 0.5 for p in prix], "v": [3.0] * len(t)})

    def get_quotes(self, instrument_id: int) -> dict:
        """Cotation live factice : bp/ap comme TradeLocker QUOTES. Bid/ask jamais inventés côté source réelle."""
        assert instrument_id == 42
        self.requetes.append(("quotes", instrument_id))
        quotes = getattr(self, "quotes", None)
        if quotes is None:
            return {"bp": 2000.0, "ap": 2000.11, "bs": 1.0, "as": 1.0}
        return dict(quotes)

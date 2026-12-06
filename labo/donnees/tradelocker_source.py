"""Lecture des bougies XAUUSD sur le compte démo TradeLocker. Lecture seule : aucun ordre."""

import math
import os
from datetime import datetime

import pandas as pd

from labo.donnees.stockage import COLONNES

ENVIRONNEMENT = "https://demo.tradelocker.com"
SYMBOLE = "XAUUSD"
DUREES = {
    "1m": pd.Timedelta(minutes=1),
    "5m": pd.Timedelta(minutes=5),
    "15m": pd.Timedelta(minutes=15),
    "30m": pd.Timedelta(minutes=30),
    "1H": pd.Timedelta(hours=1),
    "4H": pd.Timedelta(hours=4),
    "1D": pd.Timedelta(days=1),
}
BOUGIES_PAR_REQUETE_DEFAUT = 1000


def _maintenant() -> pd.Timestamp:
    return pd.Timestamp.now(tz="UTC")


def _utc(moment: datetime) -> pd.Timestamp:
    t = pd.Timestamp(moment)
    return t.tz_localize("UTC") if t.tzinfo is None else t.tz_convert("UTC")


def _ms(t: pd.Timestamp) -> int:
    return int(t.value // 1_000_000)


class SourceTradeLocker:
    """Bougies XAUUSD lues avec la bibliothèque `tradelocker` (version 0.56.2).

    Ce que dit le code source installé de la bibliothèque (la documentation
    officielle n'a pas pu être lue) :

    - `TLAPI(environment, username, password, server, ..., log_level="debug")` :
      s'authentifie dès la construction (POST d'identifiants) ; une instance est
      réutilisée pour les mêmes paramètres tant que le jeton est valide.
    - `get_instrument_id_from_symbol_name(symbol_name) -> int` : cherche le nom
      dans `get_all_instruments()` et rend `tradableInstrumentId` ; lève
      `ValueError` si le symbole n'existe pas.
    - `get_price_history(instrument_id, resolution="15m", lookback_period="",
      start_timestamp=0, end_timestamp=0) -> DataFrame` : GET `/trade/history`
      sur la route INFO de l'instrument, paramètres `from`/`to` en
      **millisecondes** UTC. Résolutions admises : "1M" (mois), "1W", "1D",
      "4H", "1H", "30m", "15m", "5m", "1m". Colonnes rendues : `t` (int64,
      millisecondes depuis l'époque, début de bougie), `o`, `h`, `l`, `c`, `v`
      (float). Réponse `no_data` : tableau vide avec ces colonnes.
    - Prix historique : la requête ne précise aucun type de prix et la réponse
      n'a aucune colonne bid ou ask. Le code ne dit pas si `o/h/l/c` sont bid,
      ask ou milieu. Ici `bid_c` et `ask_c` restent donc vides (NaN), jamais
      inventés.
    - Cotation live : `get_quotes(instrument_id)` (route QUOTES) rend
      `bp` (bid), `ap` (ask), `bs`/`as` (tailles). C'est la seule source bid/ask
      déjà câblée dans la bibliothèque pour mesurer un spread réel.
    - Taille : si (fin - début) / durée de bougie dépasse
      `max_price_history_rows()` (limite `QUOTES_HISTORY_BARS` de `/trade/config`),
      la bibliothèque lève `ValueError` sans rien demander. D'où le découpage.
    - Débit : `get_price_history_rate_limit()` lit la limite `QUOTES_HISTORY`
      de la configuration, mais la bibliothèque ne l'applique pas. Elle attend
      1 s avant chaque requête et la refait jusqu'à 3 fois si `requests` lève
      une erreur réseau ; une réponse 429 n'est pas refaite et remonte en
      `requests.exceptions.HTTPError` dont le texte contient « 429 ».
    """

    def __init__(self, client, bougies_par_requete: int | None = None):
        self.client = client
        if bougies_par_requete is None:
            lire_limite = getattr(client, "max_price_history_rows", None)
            bougies_par_requete = lire_limite() if lire_limite else BOUGIES_PAR_REQUETE_DEFAUT
        self.bougies_par_requete = int(bougies_par_requete)
        self.colonnes_recues: list[str] | None = None
        self._instrument_id: int | None = None

    @property
    def instrument_id(self) -> int:
        if self._instrument_id is None:
            self._instrument_id = int(self.client.get_instrument_id_from_symbol_name(SYMBOLE))
        return self._instrument_id

    def bougies(self, debut: datetime, fin: datetime, resolution: str = "1m") -> pd.DataFrame:
        """Bougies closes dans [debut, fin), triées, sans doublon, aux colonnes communes."""
        duree = DUREES[resolution]
        d, f = _utc(debut), _utc(fin)
        pas_requete = duree * self.bougies_par_requete
        morceaux = []
        a = d
        while a < f:
            b = min(a + pas_requete, f)
            brut = self.client.get_price_history(
                self.instrument_id,
                resolution=resolution,
                lookback_period="",
                start_timestamp=_ms(a),
                end_timestamp=_ms(b),
            )
            if self.colonnes_recues is None or len(brut):
                self.colonnes_recues = [str(c) for c in brut.columns]
            morceaux.append(brut)
            a = b
        return self._convertir(morceaux, d, f, duree)

    @staticmethod
    def _convertir(morceaux: list[pd.DataFrame], d: pd.Timestamp, f: pd.Timestamp, duree: pd.Timedelta) -> pd.DataFrame:
        pleins = [m for m in morceaux if len(m)]
        brut = pd.concat(pleins, ignore_index=True) if pleins else pd.DataFrame(columns=["t", "o", "h", "l", "c"])
        df = pd.DataFrame(
            {
                "t": pd.to_datetime(brut["t"].astype("int64"), unit="ms", utc=True).astype("datetime64[ns, UTC]"),
                **{c: brut[c].astype("float64") for c in ("o", "h", "l", "c")},
            }
        )
        df["bid_c"] = float("nan")
        df["ask_c"] = float("nan")
        garde = (df["t"] >= d) & (df["t"] < f) & (df["t"] + duree <= _maintenant())
        df = df[garde].drop_duplicates(subset="t").sort_values("t").reset_index(drop=True)
        return df[COLONNES]

    def cotation(self, maintenant: datetime | None = None) -> dict:
        """Cotation live XAUUSD via `get_quotes` : bid (`bp`), ask (`ap`), spread.

        Lève ValueError si bid/ask absents, non finis, ou ask < bid. N'invente rien.
        """
        lire = getattr(self.client, "get_quotes", None)
        if lire is None:
            raise ValueError("client sans get_quotes")
        brut = lire(self.instrument_id) or {}
        if "bp" not in brut or "ap" not in brut:
            raise ValueError("cotation sans bid ou ask")
        bid, ask = float(brut["bp"]), float(brut["ap"])
        # math.isfinite couvre NaN, +inf et -inf (bid != bid rate -inf ; == inf rate -inf).
        if not math.isfinite(bid) or not math.isfinite(ask):
            raise ValueError("cotation bid/ask non valable")
        if ask < bid:
            raise ValueError("cotation ask < bid")
        t = _utc(maintenant) if maintenant is not None else _maintenant()
        return {
            "t": t.isoformat(),
            "heure_utc": int(t.hour),
            "bid": bid,
            "ask": ask,
            "spread": ask - bid,
        }


def client_depuis_environnement():
    """Client TradeLocker du compte démo, identifiants lus dans l'environnement."""
    email = os.environ.get("TL_EMAIL")
    mot_de_passe = os.environ.get("TL_MOT_DE_PASSE")
    serveur = os.environ.get("TL_SERVEUR")
    if not (email and mot_de_passe and serveur):
        raise SystemExit("identifiants TradeLocker absents")
    from tradelocker import TLAPI

    # Pas de journal "debug" : il écrirait les en-têtes (jeton) de chaque requête.
    return TLAPI(environment=ENVIRONNEMENT, username=email, password=mot_de_passe, server=serveur, log_level="warning")

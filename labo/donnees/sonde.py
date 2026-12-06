"""Sonde du compte démo TradeLocker : jusqu'où remonte l'historique XAUUSD, et sous quelle forme.

`python -m labo.donnees.sonde` écrit labo/sorties/sonde.json.
"""

import json
import time
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

from labo.donnees.calendrier import charger_calendrier
from labo.donnees.tradelocker_source import SourceTradeLocker, client_depuis_environnement

SORTIE = Path(__file__).resolve().parents[1] / "sorties" / "sonde.json"
RESOLUTIONS = ("1m", "5m", "1H", "1D")
HORIZON_JOURS = 25 * 365  # on ne cherche pas plus loin
FENETRE = pd.Timedelta(days=7)  # couvre un week-end et un jour férié
JOURS_RECENTS = 30
ESSAIS = 5
_NOMS_JOURS = ["lundi", "mardi", "mercredi", "jeudi", "vendredi", "samedi", "dimanche"]


def _attendre() -> None:
    time.sleep(30)


def _est_erreur_debit(erreur: Exception) -> bool:
    texte = str(erreur).lower()
    return "429" in texte or "too many requests" in texte or "rate limit" in texte


class _Lecteur:
    """Appelle la source et note les erreurs de débit ; réessaie après une pause."""

    def __init__(self, source: SourceTradeLocker, attente):
        self.source = source
        self.attente = attente
        self.erreurs_debit: list[str] = []
        self.refus_anciens: list[str] = []

    def bougies(self, debut, fin, resolution):
        for essai in range(ESSAIS):
            try:
                return self.source.bougies(debut, fin, resolution)
            except Exception as erreur:
                if not _est_erreur_debit(erreur) or essai == ESSAIS - 1:
                    raise
                self.erreurs_debit.append(f"{resolution} : {erreur}")
                self.attente()


def _plus_ancienne(lecteur: _Lecteur, resolution: str, maintenant: pd.Timestamp) -> pd.Timestamp | None:
    """Plus ancienne bougie, par dichotomie sur le jour de début d'une fenêtre de 7 jours."""
    origine = maintenant.floor("D") - pd.Timedelta(days=HORIZON_JOURS)

    def fenetre(k: int, tolerer: bool = True) -> pd.DataFrame:
        """Fenêtre au jour k. Une erreur (hors débit) sur une date ancienne compte comme « pas de
        données » : certains serveurs répondent par une erreur plutôt que par zéro bougie. Elle est notée."""
        debut = origine + pd.Timedelta(days=k)
        try:
            return lecteur.bougies(debut, min(debut + FENETRE, maintenant), resolution)
        except Exception as erreur:
            if not tolerer or _est_erreur_debit(erreur):
                raise
            lecteur.refus_anciens.append(f"{resolution} {debut.date().isoformat()} : {erreur}")
            return pd.DataFrame()

    haut = HORIZON_JOURS - FENETRE.days
    trouve = fenetre(haut, tolerer=False)  # la fenêtre récente doit répondre
    if trouve.empty:
        return None
    au_plus_loin = fenetre(0)
    if not au_plus_loin.empty:
        return au_plus_loin["t"].iloc[0]
    bas = 0  # fenêtre vide ; haut : fenêtre pleine
    while haut - bas > 1:
        milieu = (bas + haut) // 2
        essai = fenetre(milieu)
        if essai.empty:
            bas = milieu
        else:
            haut, trouve = milieu, essai
    return trouve["t"].iloc[0]


def _spread_par_heure(bougies: pd.DataFrame) -> dict | None:
    avec = bougies.dropna(subset=["bid_c", "ask_c"])
    if avec.empty:
        return None
    spread = (avec["ask_c"] - avec["bid_c"]).groupby(avec["t"].dt.hour).median()
    return {f"{h:02d}": float(v) for h, v in spread.items()}


def _heures_sans_bougie(bougies: pd.DataFrame, debut: pd.Timestamp, fin: pd.Timestamp, fuseau: str) -> list[str]:
    """Heures (jour et heure de New York) qui n'ont eu aucune bougie sur toute la période."""

    def etiquettes(instants: pd.Series | pd.DatetimeIndex) -> set[str]:
        local = pd.DatetimeIndex(instants).tz_convert(fuseau)
        return {f"{_NOMS_JOURS[j]} {h:02d}:00" for j, h in zip(local.day_of_week, local.hour)}

    toutes = pd.date_range(debut.ceil("h"), fin.floor("h"), freq="h", inclusive="left", tz="UTC")
    vides = etiquettes(toutes) - etiquettes(bougies["t"])
    return sorted(vides, key=lambda e: (_NOMS_JOURS.index(e.split()[0]), e.split()[1]))


def sonder(source: SourceTradeLocker, maintenant: datetime, attente=_attendre) -> dict:
    lecteur = _Lecteur(source, attente)
    m = pd.Timestamp(maintenant)
    m = m.tz_localize("UTC") if m.tzinfo is None else m.tz_convert("UTC")

    plus_anciennes = {r: _plus_ancienne(lecteur, r, m) for r in RESOLUTIONS}

    debut_recent = m - pd.Timedelta(days=JOURS_RECENTS)
    recentes = lecteur.bougies(debut_recent, m, "1m")
    colonnes = source.colonnes_recues or []
    bid_ask = any("bid" in c.lower() or "ask" in c.lower() for c in colonnes)
    fuseau = charger_calendrier()["fuseau"]

    # Historique sans bid/ask : une cotation live (get_quotes) confirme la voie de mesure.
    cotation_live = None
    try:
        cotation_live = source.cotation(m.to_pydatetime())
    except Exception as erreur:
        lecteur.erreurs_debit.append(f"cotation : {erreur}")

    premiere_1m = plus_anciennes["1m"]
    assez_long = premiere_1m is not None and premiere_1m <= m - pd.DateOffset(years=2)
    return {
        "mesure_le": m.isoformat(),
        "symbole": "XAUUSD",
        "plus_ancienne": {r: (t.isoformat() if t is not None else None) for r, t in plus_anciennes.items()},
        "bougies_par_requete": source.bougies_par_requete,
        "colonnes_recues": colonnes,
        "bid_ask": bid_ask,
        "cotation_live": cotation_live,
        "spread_median_par_heure_utc": _spread_par_heure(recentes) if bid_ask else None,
        "heures_sans_bougie": {
            "fuseau": fuseau,
            "jours": JOURS_RECENTS,
            "heures": _heures_sans_bougie(recentes, debut_recent, m, fuseau),
        },
        "erreurs_debit": lecteur.erreurs_debit,
        "refus_dates_anciennes": lecteur.refus_anciens,
        "verdict_historique_long": "inutile" if assez_long else "necessaire",
    }


def main() -> None:
    source = SourceTradeLocker(client_depuis_environnement())
    rapport = sonder(source, datetime.now(timezone.utc))
    SORTIE.parent.mkdir(parents=True, exist_ok=True)
    temporaire = SORTIE.with_suffix(".json.tmp")
    temporaire.write_text(json.dumps(rapport, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    temporaire.replace(SORTIE)
    print(f"sonde écrite : {SORTIE}")


if __name__ == "__main__":
    main()

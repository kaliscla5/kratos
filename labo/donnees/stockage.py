"""Stockage des bougies minute XAUUSD : un parquet par jour UTC.

Les jours **clos** ne sont pas réécrits, sauf un dernier jour incomplet que la collecte
complète (`remplacer=True`). Le fichier est écrit à côté, synchronisé sur disque, puis renommé.
"""

import os
from datetime import date, datetime
from pathlib import Path

import pandas as pd

COLONNES = ["t", "o", "h", "l", "c", "bid_c", "ask_c"]


def _dossier_source(racine: Path, source: str) -> Path:
    return Path(racine) / "xauusd" / source


def _fichier_jour(racine: Path, source: str, jour: date) -> Path:
    return _dossier_source(racine, source) / f"{jour.year:04d}" / f"{jour.isoformat()}.parquet"


def ecrire_jour(
    racine: Path, source: str, jour: date, bougies: pd.DataFrame, *, remplacer: bool = False
) -> bool:
    """Écrit les bougies du jour.

    Par défaut ne touche pas un fichier déjà là (jours clos immuables).
    `remplacer=True` : réservé au dernier jour stocké resté incomplet, que la collecte complète.
    """
    if list(bougies.columns) != COLONNES:
        raise ValueError(f"colonnes attendues {COLONNES}, reçues {list(bougies.columns)}")
    t = pd.to_datetime(bougies["t"], utc=True)
    if not (t.dt.date == jour).all():
        raise ValueError(f"bougie hors du jour {jour.isoformat()} (UTC)")
    fichier = _fichier_jour(racine, source, jour)
    if fichier.exists() and not remplacer:
        return False
    donnees = bougies.copy()
    donnees["t"] = t.astype("datetime64[ns, UTC]")
    fichier.parent.mkdir(parents=True, exist_ok=True)
    temporaire = fichier.with_suffix(".parquet.tmp")
    try:
        donnees.to_parquet(temporaire, index=False)
        with open(temporaire, "rb") as f:
            os.fsync(f.fileno())
        os.replace(temporaire, fichier)
    except BaseException:
        temporaire.unlink(missing_ok=True)
        raise
    return True


def jours_stockes(racine: Path, source: str) -> list[date]:
    dossier = _dossier_source(racine, source)
    return sorted(date.fromisoformat(f.stem) for f in dossier.glob("*/*.parquet"))


def lire(racine: Path, source: str, debut: datetime, fin: datetime) -> pd.DataFrame:
    """Bougies de la source dans [debut, fin), triées par t, sans doublon."""
    debut_ts, fin_ts = pd.Timestamp(debut), pd.Timestamp(fin)
    morceaux = [
        pd.read_parquet(_fichier_jour(racine, source, jour))
        for jour in jours_stockes(racine, source)
        if debut_ts.normalize() <= pd.Timestamp(jour, tz="UTC") <= fin_ts
    ]
    if not morceaux:
        return pd.DataFrame({"t": pd.Series(dtype="datetime64[ns, UTC]"), **{c: pd.Series(dtype="float64") for c in COLONNES[1:]}})
    tout = pd.concat(morceaux, ignore_index=True)
    tout = tout[(tout["t"] >= debut_ts) & (tout["t"] < fin_ts)]
    tout = tout.drop_duplicates(subset="t").sort_values("t")
    return tout.reset_index(drop=True)[COLONNES]

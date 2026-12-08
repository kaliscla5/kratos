"""Unités de temps longues, recalculées à partir des bougies d'une minute."""

import pandas as pd

from labo.donnees.calendrier import _minute_du_jour
from labo.donnees.stockage import COLONNES

_DUREES = {"5min": "5min", "15min": "15min", "1h": "1h"}
UNITES = {"1min", *_DUREES, "1j"}
_AGREGATS = {"o": "first", "h": "max", "l": "min", "c": "last", "bid_c": "last", "ask_c": "last"}


def reechantillonner(bougies_1min: pd.DataFrame, unite: str, cal: dict) -> pd.DataFrame:
    """Agrège les minutes en bougies de l'unité demandée.

    Une bougie n'existe que si au moins une minute existe, et seules les
    périodes finies dans les données sont rendues.
    """
    if unite not in UNITES:
        raise ValueError(f"unité inconnue : {unite}")
    if unite == "1min" or bougies_1min.empty:
        return bougies_1min.copy()

    t = bougies_1min["t"]
    if unite == "1j":
        debut, fin = _debut_fin_seance(t, cal)
    else:
        debut = t.dt.floor(_DUREES[unite])
        fin = debut + pd.Timedelta(_DUREES[unite])

    fin_donnees = t.max() + pd.Timedelta(minutes=1)
    df = bougies_1min.assign(_debut=debut.to_numpy(), _fin=fin.to_numpy())
    df = df[df["_fin"] <= fin_donnees]
    if df.empty:
        return bougies_1min.iloc[0:0].copy()
    agrege = df.groupby("_debut", sort=True).agg(_AGREGATS).rename_axis("t").reset_index()
    return agrege[COLONNES]


def seance_courante_1j(bougies_1min: pd.DataFrame, cal: dict) -> pd.DataFrame:
    """0 ou 1 bougie : séance 1j commencée mais pas encore close dans les minutes.

    Prix réels seulement (agrégat des minutes présentes). Sert au papier pour
    exécuter un fill à l'ouverture / lire un stop pendant la séance en cours,
    sans inventer la clôture.
    """
    if bougies_1min.empty:
        return bougies_1min.iloc[0:0].copy()
    t = bougies_1min["t"]
    debut, fin = _debut_fin_seance(t, cal)
    fin_donnees = t.max() + pd.Timedelta(minutes=1)
    df = bougies_1min.assign(_debut=debut.to_numpy(), _fin=fin.to_numpy())
    ouverte = df[df["_fin"] > fin_donnees]
    if ouverte.empty:
        return bougies_1min.iloc[0:0].copy()
    # Une seule séance courante : la plus récente commencée.
    dernier = ouverte["_debut"].max()
    ouverte = ouverte[ouverte["_debut"] == dernier]
    return (
        ouverte.groupby("_debut", sort=True)
        .agg(_AGREGATS)
        .rename_axis("t")
        .reset_index()[COLONNES]
    )


def _debut_fin_seance(t: pd.Series, cal: dict) -> tuple[pd.Series, pd.Series]:
    """Ouverture et fin (UTC) de la séance de cotation de chaque minute."""
    fuseau = cal["fuseau"]
    pause_debut, pause_fin = (_minute_du_jour(h) for h in cal["pause_quotidienne"])
    local = t.dt.tz_convert(fuseau).dt.tz_localize(None)
    jour = (local - pd.Timedelta(minutes=pause_fin)).dt.normalize()
    debut = (jour + pd.Timedelta(minutes=pause_fin)).dt.tz_localize(fuseau).dt.tz_convert("UTC")
    fin = (jour + pd.Timedelta(days=1, minutes=pause_debut)).dt.tz_localize(fuseau).dt.tz_convert("UTC")
    return debut, fin

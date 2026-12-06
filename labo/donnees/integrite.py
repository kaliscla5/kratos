"""Contrôles d'intégrité des bougies minute : on écarte et on signale, on ne comble jamais."""

from datetime import datetime

import pandas as pd

from labo.donnees.calendrier import minutes_ouvertes
from labo.donnees.stockage import COLONNES


def _iso(t: pd.Timestamp) -> str:
    return t.isoformat()


def _motif(ligne) -> str | None:
    prix = [ligne.o, ligne.h, ligne.l, ligne.c]
    if any(pd.isna(p) or p <= 0 for p in prix):
        return "prix nul, négatif ou absent"
    if ligne.h < ligne.l:
        return "h < l"
    if ligne.h < max(ligne.o, ligne.c):
        return "h < max(o, c)"
    if ligne.l > min(ligne.o, ligne.c):
        return "l > min(o, c)"
    return None


def controler(
    bougies: pd.DataFrame, maintenant: datetime, cal: dict, debut: datetime | None = None
) -> tuple[pd.DataFrame, dict]:
    """Contrôle des bougies minute ; rend (bougies retenues, rapport). Ne rajoute jamais de ligne.

    Retire la bougie dont la minute n'est pas finie à `maintenant` (finie si t + 1 min <= maintenant),
    écarte les incohérentes (h < l, h < max(o, c), l > min(o, c), prix <= 0 ou absent, doublon de t :
    la première occurrence reste), puis cherche les minutes ouvertes sans bougie.

    Le rapport est un dict :
      - "ecartees" : liste de {"t": str ISO UTC, "motif": str}, une entrée par bougie écartée ;
      - "trous" : liste de {"debut": str ISO UTC, "fin": str ISO UTC, "minutes": int}, une suite
        de minutes ouvertes sans bougie, de `debut` à la dernière minute finie ; sans `debut`, de la première bougie
        à la dernière minute finie. Avec `debut`, un jour sans aucune bougie donne un trou entier.
        `fin` est exclu (début de la minute qui suit le trou) ; les trous ne sont jamais remplis ;
      - "ouverte_exclue" : True si une bougie non finie a été retirée.
    """
    if list(bougies.columns) != COLONNES:
        raise ValueError(f"colonnes attendues {COLONNES}, reçues {list(bougies.columns)}")
    maint = pd.Timestamp(maintenant)
    maint = maint.tz_localize("UTC") if maint.tzinfo is None else maint.tz_convert("UTC")

    donnees = bougies.reset_index(drop=True)  # un index non unique ferait choisir de mauvaises lignes
    donnees["t"] = pd.to_datetime(donnees["t"], utc=True)
    rapport = {"ecartees": [], "trous": [], "ouverte_exclue": False}

    finie = donnees["t"] + pd.Timedelta(minutes=1) <= maint
    rapport["ouverte_exclue"] = bool((~finie).any())
    donnees = donnees[finie]

    gardees = []
    vus = set()
    for ligne in donnees.itertuples():
        motif = "doublon de t" if ligne.t in vus else _motif(ligne)
        if motif:
            rapport["ecartees"].append({"t": _iso(ligne.t), "motif": motif})
        else:
            vus.add(ligne.t)
            gardees.append(ligne.Index)
    retenues = donnees.loc[gardees].reset_index(drop=True)

    if debut is not None:
        depart = pd.Timestamp(debut)
        depart = depart.tz_localize("UTC") if depart.tzinfo is None else depart.tz_convert("UTC")
    else:
        depart = donnees["t"].min() if len(donnees) else None
    if depart is not None:
        attendues = minutes_ouvertes(depart, maint.floor("min"), cal)
        manquantes = attendues.difference(pd.DatetimeIndex(retenues["t"]))
        debut = precedente = None
        for t in manquantes:
            if debut is not None and attendues.get_loc(t) == attendues.get_loc(precedente) + 1:
                precedente = t
                continue
            if debut is not None:
                rapport["trous"].append(_trou(debut, precedente, attendues))
            debut = precedente = t
        if debut is not None:
            rapport["trous"].append(_trou(debut, precedente, attendues))
    return retenues, rapport


def _trou(debut: pd.Timestamp, dernier: pd.Timestamp, attendues: pd.DatetimeIndex) -> dict:
    n = attendues.get_loc(dernier) - attendues.get_loc(debut) + 1
    return {"debut": _iso(debut), "fin": _iso(dernier + pd.Timedelta(minutes=1)), "minutes": int(n)}

"""Calendrier de cotation de l'or : quelles minutes doivent avoir une bougie.

Les règles sont écrites en heure de New York pour suivre l'heure d'été ;
les minutes rendues sont en UTC.
"""

import json
from datetime import datetime
from pathlib import Path

import pandas as pd

CHEMIN_DEFAUT = Path(__file__).with_name("calendrier.json")
_JOURS = {"lundi": 0, "mardi": 1, "mercredi": 2, "jeudi": 3, "vendredi": 4, "samedi": 5, "dimanche": 6}


def charger_calendrier(chemin: Path | None = None) -> dict:
    """Lit calendrier.json (par défaut celui qui est à côté de ce fichier)."""
    with open(chemin or CHEMIN_DEFAUT, encoding="utf-8") as f:
        return json.load(f)


def _jour_et_minute(texte: str) -> tuple[int, int]:
    jour, heure = texte.split()
    return _JOURS[jour], _minute_du_jour(heure)


def _minute_du_jour(heure: str) -> int:
    h, m = heure.split(":")
    return int(h) * 60 + int(m)


def _instant_local(texte: str, fuseau: str) -> pd.Timestamp:
    t = pd.Timestamp(texte)
    return t.tz_localize(fuseau) if t.tzinfo is None else t.tz_convert(fuseau)


def minutes_ouvertes(debut: datetime, fin: datetime, cal: dict) -> pd.DatetimeIndex:
    """Débuts de minute (UTC) qui devraient avoir une bougie dans [debut, fin)."""
    d = pd.Timestamp(debut)
    f = pd.Timestamp(fin)
    d = d.tz_localize("UTC") if d.tzinfo is None else d.tz_convert("UTC")
    f = f.tz_localize("UTC") if f.tzinfo is None else f.tz_convert("UTC")
    minutes = pd.date_range(d.ceil("min"), f.ceil("min"), freq="min", inclusive="left", tz="UTC")

    local = minutes.tz_convert(cal["fuseau"])
    jour = local.day_of_week
    minute = local.hour * 60 + local.minute

    jour_ouv, min_ouv = _jour_et_minute(cal["ouverture_semaine"])
    jour_fer, min_fer = _jour_et_minute(cal["fermeture_semaine"])
    pause_debut, pause_fin = (_minute_du_jour(h) for h in cal["pause_quotidienne"])

    ouvert = ~((minute >= pause_debut) & (minute < pause_fin))
    ouvert &= ~((jour == jour_ouv) & (minute < min_ouv))
    ouvert &= ~((jour == jour_fer) & (minute >= min_fer))
    # Jours entièrement fermés : ceux qui tombent entre la fermeture et l'ouverture.
    ecart = (jour - jour_fer) % 7
    ouvert &= ~((ecart > 0) & (ecart < (jour_ouv - jour_fer) % 7))
    for fermeture in cal.get("fermetures") or []:
        debut_f = _instant_local(fermeture["debut"], cal["fuseau"])
        fin_f = _instant_local(fermeture["fin"], cal["fuseau"])
        ouvert &= ~((local >= debut_f) & (local < fin_f))
    return minutes[ouvert]


def minute_ouverte(moment: datetime, cal: dict | None = None) -> bool:
    """True si la minute UTC de `moment` est une minute de cotation selon le calendrier or."""
    regles = cal if cal is not None else charger_calendrier()
    t = pd.Timestamp(moment)
    t = t.tz_localize("UTC") if t.tzinfo is None else t.tz_convert("UTC")
    debut = t.floor("min")
    return len(minutes_ouvertes(debut, debut + pd.Timedelta(minutes=1), regles)) > 0

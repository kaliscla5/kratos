"""Famille « orc » : continuation après la petite range d'ouverture de New York.

Les deux premières bougies de 15 minutes ouvertes à 08:00 et 08:15 America/New_York
forment la range d'ouverture (OR). Dès 08:30 NY, une clôture strictement hors de cette
range dans la fenêtre [08:30, 11:00) NY donne l'entrée, filtrée par la moyenne
exponentielle horaire (`ema`) : achat seulement au-dessus, vente seulement en dessous.

Stop = extrémité opposée de l'OR. Objectif = `objectif_r` × risque. Breakeven dès
`breakeven_r`. Une seule entrée par jour. Sortie à `heure_sortie` UTC si besoin.

État tenu sur l'instance. Un appel qui ne prolonge pas la série déjà vue recommence.
"""

import math

import pandas as pd

from labo.strategies.base import SORTIE, Entree, Strategie

FUSEAU = "America/New_York"
HEURE_OR_DEBUT = 8
HEURE_OR_FIN = 8  # 08:00 et 08:15 = heures 8, minutes < 30
HEURE_BREAK_DEBUT = 8  # à partir de 08:30
HEURE_BREAK_FIN = 11
PAS = pd.Timedelta(minutes=15)


def _instant(t) -> pd.Timestamp:
    instant = pd.Timestamp(t)
    if instant.tzinfo is None:
        raise ValueError(f"bougie sans fuseau : {t}")
    return instant.tz_convert("UTC")


def _accumuler(moyenne: float | None, cours: float, longueur: int) -> float:
    alpha = 2 / (longueur + 1)
    if moyenne is None:
        return cours
    return alpha * cours + (1 - alpha) * moyenne


def _params(params: dict) -> tuple[int, float, float, int]:
    try:
        ema = params["ema"]
        objectif_r = params["objectif_r"]
        breakeven_r = params["breakeven_r"]
        heure_sortie = params["heure_sortie"]
    except KeyError as exc:
        raise ValueError(f"paramètre manquant : {exc.args[0]}") from exc
    except TypeError as exc:
        raise ValueError("paramètres illisibles") from exc
    if type(ema) is not int or ema < 1:
        raise ValueError(f"ema non valable : {ema}")
    if isinstance(objectif_r, bool) or not isinstance(objectif_r, (int, float)) or not math.isfinite(objectif_r) or objectif_r <= 0:
        raise ValueError(f"objectif_r non valable : {objectif_r}")
    if isinstance(breakeven_r, bool) or not isinstance(breakeven_r, (int, float)) or not math.isfinite(breakeven_r) or breakeven_r <= 0:
        raise ValueError(f"breakeven_r non valable : {breakeven_r}")
    if type(heure_sortie) is not int or not 0 <= heure_sortie <= 23:
        raise ValueError(f"heure_sortie non valable : {heure_sortie}")
    return ema, float(objectif_r), float(breakeven_r), heure_sortie


class Orc(Strategie):
    description = (
        "Continuation hors de la range d'ouverture New York (08:00–08:30 America/New_York), "
        "filtrée par la moyenne horaire. Stop à l'autre bord de l'OR, objectif en R, "
        "breakeven, sortie du soir."
    )
    idee = (
        "La petite range du début de New York, cassée dans le sens de la tendance horaire, "
        "porte souvent la continuation de la matinée américaine."
    )
    unites = ("15min",)
    # EMA / objectif / BE densifiés (hors pause) — sortie figée.
    grille = {
        "ema": [50, 100, 150, 200],
        "objectif_r": [1.5, 2.0, 2.5, 3.0],
        "breakeven_r": [0.5, 0.75, 1.0],
        "heure_sortie": [22],
    }

    def __init__(self, unite: str):
        super().__init__(unite)
        if unite != "15min":
            raise ValueError(f"orc ne lit que les bougies de 15 minutes, reçu : {unite}")
        self.id = "orc-15min"
        self._precedent: pd.Timestamp | None = None
        self._ema: float | None = None
        self._jour = None
        self._or_h: float | None = None
        self._or_l: float | None = None
        self._or_prete = False
        self._pris = False
        self._entree_jour: pd.Timestamp | None = None

    def _raz_jour(self, jour) -> None:
        self._jour = jour
        self._or_h = None
        self._or_l = None
        self._or_prete = False
        self._pris = False

    def decider(self, bougies: pd.DataFrame, params: dict, en_position: int):
        ema_n, objectif_r, breakeven_r, heure_sortie = _params(params)
        if not isinstance(bougies, pd.DataFrame) or not {"t", "o", "h", "l", "c"} <= set(bougies.columns):
            raise ValueError("bougies illisibles")
        if bougies.empty:
            return None

        derniere = bougies.iloc[-1]
        instant = _instant(derniere["t"])
        if self._precedent is not None and len(bougies) >= 2:
            avant = _instant(bougies["t"].iloc[-2])
            if avant != self._precedent:
                self._ema = None
                self._raz_jour(None)
                self._entree_jour = None
        elif self._precedent is not None and len(bougies) < 2:
            self._ema = None
            self._raz_jour(None)
            self._entree_jour = None
        self._precedent = instant

        o, h, l, c = (float(derniere[k]) for k in ("o", "h", "l", "c"))
        if any(pd.isna(x) for x in (o, h, l, c)):
            return None

        # EMA des clôtures horaires (dernière bougie 15min de chaque heure).
        if instant + PAS == (instant + PAS).floor("h"):
            self._ema = _accumuler(self._ema, c, ema_n)

        if en_position != 0:
            if self._entree_jour is not None and instant.hour >= heure_sortie and instant.date() == self._entree_jour.date():
                return SORTIE
            return None

        jour = instant.tz_convert(FUSEAU).date()
        if self._jour != jour:
            self._raz_jour(jour)

        local = instant.tz_convert(FUSEAU)
        if local.hour == HEURE_OR_DEBUT and local.minute < 30:
            self._or_h = h if self._or_h is None else max(self._or_h, h)
            self._or_l = l if self._or_l is None else min(self._or_l, l)
            return None
        if not self._or_prete:
            if self._or_h is not None and self._or_l is not None and self._or_h > self._or_l:
                self._or_prete = True
            else:
                return None

        if self._pris or self._ema is None:
            return None
        if not (local.hour > HEURE_BREAK_DEBUT or (local.hour == HEURE_BREAK_DEBUT and local.minute >= 30)):
            return None
        if local.hour >= HEURE_BREAK_FIN:
            return None

        if c > self._or_h and c > self._ema:
            stop = self._or_l
            distance = c - stop
            if distance <= 0:
                return None
            self._pris = True
            self._entree_jour = instant
            return Entree(1, stop, c + objectif_r * distance, breakeven_r)
        if c < self._or_l and c < self._ema:
            stop = self._or_h
            distance = stop - c
            if distance <= 0:
                return None
            self._pris = True
            self._entree_jour = instant
            return Entree(-1, stop, c - objectif_r * distance, breakeven_r)
        return None

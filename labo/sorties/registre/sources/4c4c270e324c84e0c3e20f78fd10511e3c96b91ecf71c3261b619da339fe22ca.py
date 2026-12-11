"""Famille « newyork » : cassure du range asiatique pendant la fenêtre d'ouverture US.

Le range est le haut et le bas des bougies de 15 minutes ouvertes dans [00:00, 07:00) UTC,
comme pour Londres. Une bougie manquante, ou un haut égal au bas, et la journée ne donne
pas d'entrée.

L'entrée se décide à une clôture strictement hors de ce range, sur une bougie dont
l'ouverture tombe dans [08:00, 10:00) America/New_York (14h–16h à Paris). Achat seulement
au-dessus de la moyenne exponentielle des clôtures horaires, vente seulement en dessous.
Cette moyenne ne compte que les heures dont la bougie de 15 minutes qui les ferme est
bien là.

Plusieurs cassures valides dans la fenêtre peuvent entrer : une excursion hors du range
peut donner une entrée ; il faut revenir dans le range avant d'en reprendre une du même
côté. Une cassure refusée par le filtre ne bloque pas la barre suivante. Le moteur n'ouvre
quand même qu'une position à la fois.

Le stop est le milieu du range. L'objectif est `objectif_r` fois la distance entre
la clôture de décision et ce stop. Si ni le stop ni l'objectif n'a sorti la position,
la stratégie demande la sortie à la première clôture qui atteint `heure_sortie` UTC
du jour d'entrée (22:00 dans la grille) : le moteur l'exécute à l'ouverture suivante.

État tenu sur l'instance, bougie par bougie. Un appel qui ne prolonge pas la série
déjà vue recommence le calcul depuis le début.
"""

import math

import pandas as pd

from labo.strategies.base import SORTIE, Entree, Strategie

HEURE_ASIE_DEBUT = 0
HEURE_ASIE_FIN = 7
FUSEAU_ENTREE = "America/New_York"
HEURE_ENTREE_DEBUT = 8
HEURE_ENTREE_FIN = 10
PAS = pd.Timedelta(minutes=15)
BOUGIES_ASIE = (HEURE_ASIE_FIN - HEURE_ASIE_DEBUT) * 60 // 15


def _instant(t) -> pd.Timestamp:
    instant = pd.Timestamp(t)
    if instant.tzinfo is None:
        raise ValueError(f"bougie sans fuseau : {t}")
    return instant.tz_convert("UTC")


def _accumuler(moyenne: float | None, cours: float, longueur: int) -> float:
    """Moyenne exponentielle, même formule que pandas `ewm(span, adjust=False)`."""
    alpha = 2 / (longueur + 1)
    if moyenne is None:
        return cours
    return alpha * cours + (1 - alpha) * moyenne


def _params(params: dict) -> tuple[int, float, int]:
    try:
        ema = params["ema"]
        objectif = params["objectif_r"]
        heure = params["heure_sortie"]
    except KeyError as exc:
        raise ValueError(f"paramètre manquant : {exc.args[0]}") from exc
    except TypeError as exc:
        raise ValueError("paramètres illisibles") from exc
    if type(ema) is not int or ema < 1:
        raise ValueError(f"ema non valable : {ema}")
    if isinstance(objectif, bool) or not isinstance(objectif, (int, float)):
        raise ValueError(f"objectif_r non valable : {objectif}")
    if not math.isfinite(objectif) or objectif <= 0:
        raise ValueError(f"objectif_r non valable : {objectif}")
    if type(heure) is not int or not 0 <= heure <= 23:
        raise ValueError(f"heure_sortie non valable : {heure}")
    return ema, float(objectif), heure


def _dans_fenetre_entree(instant: pd.Timestamp) -> bool:
    local = instant.tz_convert(FUSEAU_ENTREE)
    return HEURE_ENTREE_DEBUT <= local.hour < HEURE_ENTREE_FIN


class Newyork(Strategie):
    description = (
        "Cassure du range asiatique 00:00–07:00 UTC pendant 08:00–10:00 America/New_York, "
        "dans le sens de la moyenne horaire. Stop au milieu du range. "
        "Plusieurs cassures valides possibles. Sortie le soir à l'heure de la grille "
        "si le stop et l'objectif sont intacts."
    )
    idee = (
        "La cassure du range asiatique, filtrée par la tendance horaire, "
        "se joue à l'ouverture de New York et se ferme le soir."
    )
    unites = ("15min",)
    # EMA 150 + objectif 2.5 = paliers Faiseur encore absents du cartésien racine.
    grille = {"ema": [100, 150, 200], "objectif_r": [1.0, 1.5, 2.0, 2.5], "heure_sortie": [22]}

    def __init__(self, unite: str):
        super().__init__(unite)
        if unite != "15min":
            raise ValueError(f"newyork ne lit que les bougies de 15 minutes, reçu : {unite}")
        self.id = "newyork-15min"
        self._span: int | None = None
        self._raz()

    def _raz(self) -> None:
        self._precedent: pd.Timestamp | None = None
        self._t: pd.Timestamp | None = None
        self._c: float | None = None
        self._jour: pd.Timestamp | None = None
        self._haut: float | None = None
        self._bas: float | None = None
        self._asie_n = 0
        self._asie_ok = True
        self._asie_precedente: pd.Timestamp | None = None
        self._ema: float | None = None
        self._ema_n = 0
        self._jour_position: pd.Timestamp | None = None
        self._cote_pris: int = 0  # côté déjà pris sur l'excursion en cours

    def decider(self, bougies: pd.DataFrame, params: dict, en_position: int):
        span, objectif_r, heure_sortie = _params(params)
        if span != self._span:
            self._raz()
            self._span = span
        self._assurer(bougies)
        if self._t is None:
            return None
        return self._choix(objectif_r, heure_sortie, en_position)

    def _assurer(self, bougies: pd.DataFrame) -> None:
        if not isinstance(bougies, pd.DataFrame) or not {"t", "h", "l", "c"} <= set(bougies.columns):
            raise ValueError("bougies illisibles")
        if bougies.empty:
            raise ValueError("aucune bougie")
        if (
            self._precedent is not None
            and len(bougies) >= 2
            and _instant(bougies["t"].iloc[-2]) == self._precedent
        ):
            row = bougies.iloc[-1]
            self._integrer(row["t"], row["h"], row["l"], row["c"])
            return
        self._raz()
        for row in bougies.itertuples(index=False):
            self._integrer(row.t, row.h, row.l, row.c)

    def _integrer(self, t, h, l, c) -> None:
        instant = _instant(t)
        if self._precedent is not None and instant <= self._precedent:
            raise ValueError(f"bougies non croissantes : {instant}")
        self._precedent = instant
        jour = instant.normalize()
        if self._jour != jour:
            self._jour = jour
            self._haut = None
            self._bas = None
            self._asie_n = 0
            self._asie_ok = True
            self._asie_precedente = None
            self._cote_pris = 0
        self._t = instant
        self._c = None if pd.isna(c) else float(c)
        self._voir_asie(instant, h, l, jour)
        if instant + PAS == (instant + PAS).floor("h") and self._c is not None:
            self._ema = _accumuler(self._ema, self._c, self._span)
            self._ema_n += 1

    def _voir_asie(self, instant: pd.Timestamp, h, l, jour: pd.Timestamp) -> None:
        debut = jour + pd.Timedelta(hours=HEURE_ASIE_DEBUT)
        fin = jour + pd.Timedelta(hours=HEURE_ASIE_FIN)
        if not debut <= instant < fin:
            return
        attendu = debut if self._asie_precedente is None else self._asie_precedente + PAS
        if instant != attendu or pd.isna(h) or pd.isna(l) or float(h) < float(l):
            self._asie_ok = False
        else:
            haut, bas = float(h), float(l)
            self._haut = haut if self._haut is None else max(self._haut, haut)
            self._bas = bas if self._bas is None else min(self._bas, bas)
        self._asie_n += 1
        self._asie_precedente = instant

    def _range_valide(self) -> bool:
        return (
            self._asie_ok
            and self._asie_n == BOUGIES_ASIE
            and self._haut is not None
            and self._bas is not None
            and self._haut > self._bas
        )

    def _cote(self) -> int:
        if self._c is None or not self._range_valide():
            return 0
        if self._c > self._haut:
            return 1
        if self._c < self._bas:
            return -1
        return 0

    def _choix(self, objectif_r: float, heure_sortie: int, en_position: int):
        jour = self._jour
        cote = self._cote()
        if cote == 0:
            self._cote_pris = 0
        if en_position != 0:
            if self._jour_position is None:
                self._jour_position = jour
            if jour > self._jour_position or self._t + PAS >= self._jour_position + pd.Timedelta(hours=heure_sortie):
                return SORTIE
            return None
        self._jour_position = None
        if self._c is None or cote == 0 or cote == self._cote_pris:
            return None
        if not _dans_fenetre_entree(self._t) or not self._range_valide():
            return None
        if self._ema is None or self._ema_n < self._span or cote * (self._c - self._ema) <= 0:
            return None
        stop = (self._haut + self._bas) / 2
        distance = cote * (self._c - stop)
        if distance <= 0:
            return None
        self._cote_pris = cote
        return Entree(cote, stop, self._c + cote * objectif_r * distance)

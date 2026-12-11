"""Famille « tjr » : balayage du range asiatique, retournement (MSS), puis entrée sur FVG.

Modèle libre inspiré des setups ICT / TJR, ramené à des règles mesurables :

1. Range asiatique = haut/bas des 15 minutes ouvertes dans [00:00, 07:00) UTC.
2. Pendant 07:00–11:00 America/New_York, un balayage est une mèche hors du range avec
   clôture revenue du bon côté (bas balayé + clôture au-dessus = haussier, miroir baissier).
3. MSS : dans les `mss_barres` suivantes, une clôture casse le swing opposé formé sur les
   `swing` bougies qui précèdent le balayage.
4. FVG : écart entre le haut de la bougie avant l'impulsion MSS et le bas de la bougie
   après (hausse), miroir pour la baisse. L'entrée attend un retour de la mèche dans le trou
   avec clôture encore du bon côté.
5. Stop = extrémité de la mèche de balayage. Objectif = `objectif_r` × risque.
   Breakeven au moteur dès `breakeven_r`. Une seule tentative par jour UTC.
   Sortie forcée à `heure_sortie` UTC si toujours en position.

État tenu sur l'instance. Un appel qui ne prolonge pas la série déjà vue recommence.
"""

import math

import pandas as pd

from labo.strategies.base import SORTIE, Entree, Strategie

HEURE_ASIE_DEBUT = 0
HEURE_ASIE_FIN = 7
FUSEAU = "America/New_York"
HEURE_KZ_DEBUT = 7
HEURE_KZ_FIN = 11
PAS = pd.Timedelta(minutes=15)


def _instant(t) -> pd.Timestamp:
    instant = pd.Timestamp(t)
    if instant.tzinfo is None:
        raise ValueError(f"bougie sans fuseau : {t}")
    return instant.tz_convert("UTC")


def _params(params: dict) -> tuple[int, int, float, float, int]:
    try:
        swing = params["swing"]
        mss_barres = params["mss_barres"]
        objectif_r = params["objectif_r"]
        breakeven_r = params["breakeven_r"]
        heure_sortie = params["heure_sortie"]
    except KeyError as exc:
        raise ValueError(f"paramètre manquant : {exc.args[0]}") from exc
    except TypeError as exc:
        raise ValueError("paramètres illisibles") from exc
    if type(swing) is not int or swing < 2:
        raise ValueError(f"swing non valable : {swing}")
    if type(mss_barres) is not int or mss_barres < 1:
        raise ValueError(f"mss_barres non valable : {mss_barres}")
    if isinstance(objectif_r, bool) or not isinstance(objectif_r, (int, float)) or not math.isfinite(objectif_r) or objectif_r <= 0:
        raise ValueError(f"objectif_r non valable : {objectif_r}")
    if isinstance(breakeven_r, bool) or not isinstance(breakeven_r, (int, float)) or not math.isfinite(breakeven_r) or breakeven_r <= 0:
        raise ValueError(f"breakeven_r non valable : {breakeven_r}")
    if type(heure_sortie) is not int or not 0 <= heure_sortie <= 23:
        raise ValueError(f"heure_sortie non valable : {heure_sortie}")
    return swing, mss_barres, float(objectif_r), float(breakeven_r), heure_sortie


def _dans_kz(instant: pd.Timestamp) -> bool:
    local = instant.tz_convert(FUSEAU)
    return HEURE_KZ_DEBUT <= local.hour < HEURE_KZ_FIN


class Tjr(Strategie):
    description = (
        "Balayage du range asiatique en killzone New York, retournement MSS, "
        "puis entrée sur retour dans le FVG. Stop sous/sur le balayage, objectif en R, "
        "breakeven, sortie du soir."
    )
    idee = (
        "Quand la liquidité asiatique est balayée à New York puis le marché bascule, "
        "le retour dans le trou d'inefficience donne souvent le vrai départ."
    )
    unites = ("15min",)
    # mss_barres 5 (palier Faiseur) × swing × objectif — BE / sortie figés.
    grille = {
        "swing": [3, 5, 8],
        "mss_barres": [5, 8],
        "objectif_r": [1.5, 2.0, 2.5],
        "breakeven_r": [1.0],
        "heure_sortie": [22],
    }

    def __init__(self, unite: str):
        super().__init__(unite)
        if unite != "15min":
            raise ValueError(f"tjr ne lit que les bougies de 15 minutes, reçu : {unite}")
        self.id = "tjr-15min"
        self._precedent: pd.Timestamp | None = None
        self._jour = None
        self._asia_h: float | None = None
        self._asia_l: float | None = None
        self._asia_prete = False
        self._etape = "attente"  # attente|mss|fvg|fini
        self._sens = 0
        self._sweep_ext: float | None = None
        self._sweep_i: int | None = None
        self._swing_niv: float | None = None
        self._fvg_bas: float | None = None
        self._fvg_haut: float | None = None
        self._entree_jour: pd.Timestamp | None = None
        self._n = 0

    def _raz_jour(self, jour) -> None:
        self._jour = jour
        self._asia_h = None
        self._asia_l = None
        self._asia_prete = False
        self._etape = "attente"
        self._sens = 0
        self._sweep_ext = None
        self._sweep_i = None
        self._swing_niv = None
        self._fvg_bas = None
        self._fvg_haut = None

    def decider(self, bougies: pd.DataFrame, params: dict, en_position: int):
        swing, mss_barres, objectif_r, breakeven_r, heure_sortie = _params(params)
        if not isinstance(bougies, pd.DataFrame) or not {"t", "o", "h", "l", "c"} <= set(bougies.columns):
            raise ValueError("bougies illisibles")
        if bougies.empty:
            return None

        derniere = bougies.iloc[-1]
        instant = _instant(derniere["t"])
        if self._precedent is not None and len(bougies) >= 2:
            avant = _instant(bougies["t"].iloc[-2])
            if avant != self._precedent:
                self._raz_jour(None)
                self._entree_jour = None
                self._n = 0
        elif self._precedent is not None and len(bougies) < 2:
            self._raz_jour(None)
            self._entree_jour = None
            self._n = 0
        self._precedent = instant
        self._n = len(bougies)

        if en_position != 0:
            if self._entree_jour is not None and instant.hour >= heure_sortie and instant.date() == self._entree_jour.date():
                return SORTIE
            return None

        jour = instant.date()
        if self._jour != jour:
            self._raz_jour(jour)

        o, h, l, c = (float(derniere[k]) for k in ("o", "h", "l", "c"))
        if any(pd.isna(x) for x in (o, h, l, c)):
            return None

        # Accumulation range asiatique.
        if HEURE_ASIE_DEBUT <= instant.hour < HEURE_ASIE_FIN:
            self._asia_h = h if self._asia_h is None else max(self._asia_h, h)
            self._asia_l = l if self._asia_l is None else min(self._asia_l, l)
            return None
        if not self._asia_prete:
            if self._asia_h is not None and self._asia_l is not None and self._asia_h > self._asia_l:
                self._asia_prete = True
            else:
                return None

        if self._etape == "fini":
            return None

        i = len(bougies) - 1

        # 1) Balayage en killzone.
        if self._etape == "attente" and _dans_kz(instant):
            if l < self._asia_l and c > self._asia_l:
                if i < swing:
                    return None
                fenetre = bougies.iloc[i - swing : i]
                self._sens = 1
                self._sweep_ext = l
                self._sweep_i = i
                self._swing_niv = float(fenetre["h"].max())
                self._etape = "mss"
            elif h > self._asia_h and c < self._asia_h:
                if i < swing:
                    return None
                fenetre = bougies.iloc[i - swing : i]
                self._sens = -1
                self._sweep_ext = h
                self._sweep_i = i
                self._swing_niv = float(fenetre["l"].min())
                self._etape = "mss"

        # 2) MSS après le balayage, puis FVG à 3 bougies (trou entre i-2 et i).
        if self._etape == "mss" and self._sweep_i is not None:
            if i - self._sweep_i > mss_barres:
                self._etape = "fini"
                return None
            if i <= self._sweep_i or i < 2:
                return None
            if self._sens == 1 and c > self._swing_niv:
                haut_ref = float(bougies.iloc[i - 2]["h"])
                if haut_ref < l:
                    self._fvg_bas, self._fvg_haut = haut_ref, l
                    self._etape = "fvg"
                # Sinon on reste en mss : une impulsion plus nette peut encore ouvrir un FVG.
            elif self._sens == -1 and c < self._swing_niv:
                bas_ref = float(bougies.iloc[i - 2]["l"])
                if bas_ref > h:
                    self._fvg_bas, self._fvg_haut = h, bas_ref
                    self._etape = "fvg"

        # 3) Retour dans le FVG.
        if self._etape == "fvg" and self._fvg_bas is not None and self._fvg_haut is not None:
            if not _dans_kz(instant) and instant.tz_convert(FUSEAU).hour >= HEURE_KZ_FIN:
                self._etape = "fini"
                return None
            if self._sens == 1:
                if l <= self._fvg_haut and c >= self._fvg_bas and c > self._sweep_ext:
                    stop = self._sweep_ext
                    distance = c - stop
                    if distance <= 0:
                        return None
                    self._etape = "fini"
                    self._entree_jour = instant
                    return Entree(1, stop, c + objectif_r * distance, breakeven_r)
            else:
                if h >= self._fvg_bas and c <= self._fvg_haut and c < self._sweep_ext:
                    stop = self._sweep_ext
                    distance = stop - c
                    if distance <= 0:
                        return None
                    self._etape = "fini"
                    self._entree_jour = instant
                    return Entree(-1, stop, c - objectif_r * distance, breakeven_r)
        return None

"""Famille « sweep » : balayage d'un order block H4, entrée sur l'unité de la stratégie.

L'order block haussier est la dernière bougie baissière H4 avant une impulsion haussière :
une bougie dont le corps tient au moins `impulsion` fois la moyenne des `corps_ref`
corps précédents. Miroir pour l'order block baissier.

Le H4 est recalculé depuis les bougies de l'unité (15 minutes ou 1 heure). Seules les
périodes H4 finies comptent. Un OB est mort si une clôture H4 ultérieure le traverse
du mauvais côté.

L'entrée se décide sur l'unité de la stratégie : mèche strictement au-delà de l'OB,
clôture revenue dans la zone [bas, haut]. Stop = extrémité de cette mèche.
Objectif = plus haut (achat) ou plus bas (vente) des `haut_ref` bougies H4 qui
précèdent la bougie d'impulsion, plafonné à `objectif_r_max` fois la distance
clôture–stop. Breakeven demandé au moteur dès `breakeven_r` fois ce risque.

État tenu sur l'instance. Un appel qui ne prolonge pas la série déjà vue recommence.
Les H4 et OB sont mis en cache et avancés barre par barre (le moteur envoie le préfixe
croissant) pour éviter de réagréger toute l'histoire à chaque décision.
# déclenche le juge (concurrency cancel-in-progress)
"""

import math

import pandas as pd

from labo.donnees.stockage import COLONNES
from labo.strategies.base import Entree, Strategie

PAS = {"15min": pd.Timedelta(minutes=15), "1h": pd.Timedelta(hours=1)}
H4 = pd.Timedelta(hours=4)


def _params(params: dict) -> tuple[float, int, float, float, int]:
    try:
        impulsion = params["impulsion"]
        corps_ref = params["corps_ref"]
        objectif_r_max = params["objectif_r_max"]
        breakeven_r = params["breakeven_r"]
        haut_ref = params["haut_ref"]
    except KeyError as exc:
        raise ValueError(f"paramètre manquant : {exc.args[0]}") from exc
    except TypeError as exc:
        raise ValueError("paramètres illisibles") from exc
    if isinstance(impulsion, bool) or not isinstance(impulsion, (int, float)) or not math.isfinite(impulsion) or impulsion <= 0:
        raise ValueError(f"impulsion non valable : {impulsion}")
    if type(corps_ref) is not int or corps_ref < 1:
        raise ValueError(f"corps_ref non valable : {corps_ref}")
    if (
        isinstance(objectif_r_max, bool)
        or not isinstance(objectif_r_max, (int, float))
        or not math.isfinite(objectif_r_max)
        or objectif_r_max <= 0
    ):
        raise ValueError(f"objectif_r_max non valable : {objectif_r_max}")
    if (
        isinstance(breakeven_r, bool)
        or not isinstance(breakeven_r, (int, float))
        or not math.isfinite(breakeven_r)
        or breakeven_r <= 0
    ):
        raise ValueError(f"breakeven_r non valable : {breakeven_r}")
    if type(haut_ref) is not int or haut_ref < 1:
        raise ValueError(f"haut_ref non valable : {haut_ref}")
    return float(impulsion), corps_ref, float(objectif_r_max), float(breakeven_r), haut_ref


def _h4(bougies: pd.DataFrame, unite: str) -> pd.DataFrame:
    """Agrège l'unité en H4 finis, mêmes colonnes que le stockage."""
    if bougies.empty:
        return bougies.iloc[0:0].copy()
    pas = PAS[unite]
    t = pd.to_datetime(bougies["t"], utc=True)
    debut = t.dt.floor("4h")
    fin = debut + H4
    fin_donnees = t.iloc[-1] + pas
    df = bougies.assign(_debut=debut.to_numpy(), _fin=fin.to_numpy())
    df = df[df["_fin"] <= fin_donnees]
    if df.empty:
        return bougies.iloc[0:0].copy()
    agrege = (
        df.groupby("_debut", sort=True)
        .agg({"o": "first", "h": "max", "l": "min", "c": "last", "bid_c": "last", "ask_c": "last"})
        .rename_axis("t")
        .reset_index()
    )
    return agrege[COLONNES]


def _obs(h4: pd.DataFrame, impulsion: float, corps_ref: int, haut_ref: int) -> list[dict]:
    """Order blocks encore valides à la fin de la série H4."""
    if len(h4) <= corps_ref:
        return []
    o = h4["o"].to_numpy(dtype=float)
    h = h4["h"].to_numpy(dtype=float)
    l = h4["l"].to_numpy(dtype=float)
    c = h4["c"].to_numpy(dtype=float)
    t = h4["t"].to_numpy()
    corps = abs(c - o)
    valides: list[dict] = []
    for j in range(corps_ref, len(h4)):
        moy = float(corps[j - corps_ref : j].mean())
        if not math.isfinite(moy) or moy <= 0 or corps[j] < impulsion * moy:
            continue
        if c[j] > o[j]:
            sens, cherche = 1, -1
        elif c[j] < o[j]:
            sens, cherche = -1, 1
        else:
            continue
        k = None
        for i in range(j - 1, -1, -1):
            signe = 1 if c[i] > o[i] else -1 if c[i] < o[i] else 0
            if signe == cherche:
                k = i
                break
        if k is None:
            continue
        debut_ref = max(0, j - haut_ref)
        if debut_ref >= j:
            continue
        cible = float(h[debut_ref:j].max()) if sens == 1 else float(l[debut_ref:j].min())
        mort = False
        for i in range(j + 1, len(h4)):
            if sens == 1 and c[i] < l[k]:
                mort = True
                break
            if sens == -1 and c[i] > h[k]:
                mort = True
                break
        if mort:
            continue
        valides.append({
            "sens": sens,
            "haut": float(h[k]),
            "bas": float(l[k]),
            "fin_impulsion": pd.Timestamp(t[j]) + H4,
            "cible": cible,
        })
    return valides


def _ligne_h4(debut: pd.Timestamp, o: float, h: float, l: float, c: float, bid_c: float, ask_c: float) -> dict:
    return {"t": debut, "o": o, "h": h, "l": l, "c": c, "bid_c": bid_c, "ask_c": ask_c}


class Sweep(Strategie):
    description = (
        "Balayage d'un order block H4 : mèche hors zone puis clôture dedans, "
        "sur quinze minutes ou une heure. Stop à la mèche, objectif l'ancien "
        "extrême H4 plafonné, breakeven une fois le trade parti."
    )
    idee = (
        "Un order block de quatre heures balayé puis repris donne souvent le début du vrai mouvement, "
        "avec un stop serré sous la mèche et une cible sur l'ancien extrême."
    )
    unites = ("15min", "1h")
    # Leviers Faiseur densifiés : impulsion / refs / objectif / BE (hors pause).
    grille = {
        "impulsion": [1.0, 1.5, 2.0],
        "corps_ref": [10, 20],
        "objectif_r_max": [1.5, 2.0, 2.5],
        "breakeven_r": [0.5, 1.0],
        "haut_ref": [10, 20],
    }

    def __init__(self, unite: str):
        super().__init__(unite)
        if unite not in PAS:
            raise ValueError(f"sweep ne lit que 15min ou 1h, reçu : {unite}")
        self.id = f"sweep-{unite}"
        self._precedent: pd.Timestamp | None = None
        self._pris: set[tuple] = set()
        self._n = 0
        self._h4_lignes: list[dict] = []
        self._cur: dict | None = None
        self._obs_cache: list[dict] | None = None
        self._obs_cle: tuple | None = None

    def _vider_cache(self) -> None:
        self._n = 0
        self._h4_lignes = []
        self._cur = None
        self._obs_cache = None
        self._obs_cle = None

    def _h4_df(self) -> pd.DataFrame:
        if not self._h4_lignes:
            return pd.DataFrame(columns=COLONNES)
        return pd.DataFrame(self._h4_lignes, columns=COLONNES)

    def _pousser_h4(self, ligne: dict) -> None:
        self._h4_lignes.append(ligne)
        self._obs_cache = None

    def _repartir(self, bougies: pd.DataFrame) -> None:
        """Recalcule le cache depuis zéro (reprise hors séquence)."""
        pas = PAS[self.unite]
        h4 = _h4(bougies, self.unite)
        self._h4_lignes = h4.to_dict(orient="records") if not h4.empty else []
        self._n = len(bougies)
        self._obs_cache = None
        self._obs_cle = None
        instant = pd.Timestamp(bougies["t"].iloc[-1]).tz_convert("UTC")
        debut = instant.floor("4h")
        if debut + H4 <= instant + pas:
            self._cur = None
            return
        t = pd.to_datetime(bougies["t"], utc=True)
        part = bougies.loc[t.dt.floor("4h") == debut]
        self._cur = _ligne_h4(
            debut,
            float(part["o"].iloc[0]),
            float(part["h"].max()),
            float(part["l"].min()),
            float(part["c"].iloc[-1]),
            float(part["bid_c"].iloc[-1]) if "bid_c" in part.columns else float("nan"),
            float(part["ask_c"].iloc[-1]) if "ask_c" in part.columns else float("nan"),
        )

    def _avancer_une(self, derniere) -> None:
        """Intègre la dernière bougie dans le cache H4 (série prolongée d'une barre)."""
        pas = PAS[self.unite]
        instant = pd.Timestamp(derniere["t"]).tz_convert("UTC")
        debut = instant.floor("4h")
        o, h, l, c = (float(derniere[k]) for k in ("o", "h", "l", "c"))
        bid = float(derniere["bid_c"]) if "bid_c" in derniere.index and pd.notna(derniere["bid_c"]) else float("nan")
        ask = float(derniere["ask_c"]) if "ask_c" in derniere.index and pd.notna(derniere["ask_c"]) else float("nan")
        if self._cur is None or self._cur["t"] != debut:
            self._cur = _ligne_h4(debut, o, h, l, c, bid, ask)
        else:
            self._cur["h"] = max(self._cur["h"], h)
            self._cur["l"] = min(self._cur["l"], l)
            self._cur["c"] = c
            self._cur["bid_c"] = bid
            self._cur["ask_c"] = ask
        if debut + H4 <= instant + pas:
            self._pousser_h4(self._cur)
            self._cur = None
        self._n += 1

    def _obs_courants(self, impulsion: float, corps_ref: int, haut_ref: int) -> list[dict]:
        cle = (len(self._h4_lignes), impulsion, corps_ref, haut_ref)
        if self._obs_cache is not None and self._obs_cle == cle:
            return self._obs_cache
        self._obs_cache = _obs(self._h4_df(), impulsion, corps_ref, haut_ref)
        self._obs_cle = cle
        return self._obs_cache

    def decider(self, bougies: pd.DataFrame, params: dict, en_position: int):
        impulsion, corps_ref, objectif_r_max, breakeven_r, haut_ref = _params(params)
        if en_position != 0:
            return None
        if not isinstance(bougies, pd.DataFrame) or not {"t", "o", "h", "l", "c"} <= set(bougies.columns):
            raise ValueError("bougies illisibles")
        if bougies.empty:
            return None
        derniere = bougies.iloc[-1]
        instant = pd.Timestamp(derniere["t"])
        if instant.tzinfo is None:
            raise ValueError(f"bougie sans fuseau : {derniere['t']}")
        instant = instant.tz_convert("UTC")

        continue_serie = False
        if self._precedent is not None and len(bougies) >= 2:
            avant = pd.Timestamp(bougies["t"].iloc[-2]).tz_convert("UTC")
            if avant != self._precedent:
                self._pris = set()
                self._vider_cache()
            elif len(bougies) == self._n + 1:
                continue_serie = True
            else:
                self._vider_cache()
        elif self._precedent is not None and len(bougies) < 2:
            self._pris = set()
            self._vider_cache()
        elif self._n == 0:
            pass
        elif len(bougies) != self._n + 1:
            self._vider_cache()

        if continue_serie:
            self._avancer_une(derniere)
        elif self._n != len(bougies):
            self._repartir(bougies)

        self._precedent = instant
        obs = self._obs_courants(impulsion, corps_ref, haut_ref)
        if not obs:
            return None
        o, h, l, c = (float(derniere[k]) for k in ("o", "h", "l", "c"))
        if any(pd.isna(x) for x in (o, h, l, c)):
            return None

        # Plus récent d'abord.
        for ob in reversed(obs):
            if instant < ob["fin_impulsion"]:
                continue
            cle = (ob["sens"], ob["haut"], ob["bas"], ob["fin_impulsion"].value)
            if cle in self._pris:
                continue
            if ob["sens"] == 1:
                if not (l < ob["bas"] and ob["bas"] <= c <= ob["haut"]):
                    continue
                stop = l
                distance = c - stop
                if distance <= 0:
                    continue
                cible = min(ob["cible"], c + objectif_r_max * distance)
                if cible <= c:
                    continue
                self._pris.add(cle)
                return Entree(1, stop, cible, breakeven_r)
            if not (h > ob["haut"] and ob["bas"] <= c <= ob["haut"]):
                continue
            stop = h
            distance = stop - c
            if distance <= 0:
                continue
            cible = max(ob["cible"], c - objectif_r_max * distance)
            if cible >= c:
                continue
            self._pris.add(cle)
            return Entree(-1, stop, cible, breakeven_r)
        return None

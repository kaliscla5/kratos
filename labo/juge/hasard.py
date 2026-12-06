"""Test du hasard : chaque setup face au meilleur des essais fournis sur des séries de contrôle (spec § 5.5).

Le passage fournit tout le registre de la version (orphelins compris) sur les unités des gardés.

Une série de contrôle reprend l'ancien `placebo` : le signe de chaque variation de clôture est tiré
à pile ou face ; les mèches et le spread de chaque bougie sont gardés. Elle est construite une fois
par graine sur les minutes, puis rééchantillonnée à l'unité de chaque essai.
"""

import math
import multiprocessing
import os
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
import pandas as pd

from labo.donnees.calendrier import charger_calendrier
from labo.donnees.unites import reechantillonner
from labo.juge.registre import DOSSIER_REGISTRE, charger_strategie
from labo.juge.zones import ZONES_JUGEES, juger_essai
from labo.moteur.couts import Couts


def serie_de_controle(bougies: pd.DataFrame, graine: int) -> pd.DataFrame:
    """Même série, variations de clôture de signe tiré au hasard ; mèches et spread conservés."""
    o, h, l, c = (bougies[k].to_numpy(dtype=float) for k in ("o", "h", "l", "c"))
    if len(c) < 2:
        return bougies.copy()
    signes = np.where(np.random.default_rng(graine).random(len(c) - 1) < 0.5, -1.0, 1.0)
    nouvelle_c = np.concatenate([[c[0]], c[0] + np.cumsum(signes * np.diff(c))])
    nouvelle_o = np.concatenate([[o[0]], nouvelle_c[:-1]])
    haute = h - np.maximum(o, c)
    basse = np.minimum(o, c) - l
    controle = bougies.copy()
    controle["o"] = nouvelle_o
    controle["c"] = nouvelle_c
    controle["h"] = np.maximum(nouvelle_o, nouvelle_c) + haute
    controle["l"] = np.minimum(nouvelle_o, nouvelle_c) - basse
    controle["bid_c"] = nouvelle_c + (bougies["bid_c"].to_numpy(dtype=float) - c)  # NaN reste NaN
    controle["ask_c"] = nouvelle_c + (bougies["ask_c"].to_numpy(dtype=float) - c)
    controle.iloc[0] = bougies.iloc[0]
    return controle


def _meilleur_sur_serie(graine, essais_registre, bougies_par_zone, couts, barre, racine, cal) -> float:
    """Meilleur score des essais gardés sur la série de contrôle `graine` ; -inf si aucun n'est gardé."""
    controle = {zone: serie_de_controle(bougies_par_zone[zone], graine) for zone in ZONES_JUGEES}
    par_unite: dict[str, dict] = {}
    meilleur = -math.inf
    for entree in essais_registre:
        unite = entree["unite"]
        if unite not in par_unite:
            par_unite[unite] = {z: reechantillonner(controle[z], unite, cal) for z in ZONES_JUGEES}
        strategie = charger_strategie(entree, racine=racine)  # instance neuve par essai et par série
        essai = juger_essai(par_unite[unite], strategie, entree["params"], couts, barre)
        if essai["garde"]:
            meilleur = max(meilleur, essai["score"])
    return meilleur


def meilleurs_par_serie(
    essais_registre: list[dict],
    bougies_par_zone: dict,
    couts: Couts,
    barre: dict,
    *,
    racine: Path = DOSSIER_REGISTRE,
    cal: dict | None = None,
    processus: int | None = None,
) -> list[float]:
    """Meilleur score du registre sur chacune des `series_controle` séries (-inf si aucun gardé)."""
    cal = cal if cal is not None else charger_calendrier()
    series = int(barre["series_controle"])
    graines = range(1, series + 1)
    arguments = (essais_registre, bougies_par_zone, couts, barre, Path(racine), cal)
    if processus == 1:
        return [_meilleur_sur_serie(g, *arguments) for g in graines]
    with ProcessPoolExecutor(
        max_workers=processus or os.cpu_count(), mp_context=multiprocessing.get_context("spawn")
    ) as pool:
        return list(pool.map(_meilleur_sur_serie, graines, *(([a] * series) for a in arguments)))


def part_de_hasard(
    score: float,
    essais_registre: list[dict],
    bougies_par_zone: dict,
    couts: Couts,
    barre: dict,
    *,
    racine: Path = DOSSIER_REGISTRE,
    cal: dict | None = None,
    processus: int | None = None,
) -> tuple[int, int]:
    """(séries dont le meilleur essai du registre fait au moins `score`, nombre de séries)."""
    meilleurs = meilleurs_par_serie(
        essais_registre, bougies_par_zone, couts, barre, racine=racine, cal=cal, processus=processus
    )
    return sum(m >= score for m in meilleurs), len(meilleurs)

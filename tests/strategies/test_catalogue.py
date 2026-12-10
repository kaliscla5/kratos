import itertools

import numpy as np
import pandas as pd
import pytest

from labo.donnees.stockage import COLONNES
from labo.moteur.couts import Couts
from labo.moteur.execution import simuler
from labo.strategies.base import Strategie
from labo.strategies.catalogue import catalogue

# Cœur figé — les variantes pause* auto (materialiser) s'ajoutent sans patcher ce dict.
UNITES_COEUR = {
    "pause": ("1j", "1h", "15min"),
    "barre": ("1j", "1h", "15min"),
    "londres": ("15min",),
    "newyork": ("15min",),
    "sweep": ("15min", "1h"),
    "tjr": ("15min",),
    "orc": ("15min",),
    "pullback": ("15min",),
    "pausegain": ("1j",),
    "pausestop": ("1j",),
    "pauseproche": ("1j",),
    "pausecran": ("1j",),
    "pauseserre": ("1j",),
    "pausetenue": ("1j",),
    "pausegaincran": ("1j",),
}
PAS = {"1j": "1D", "1h": "1h", "15min": "15min"}


def _serie(unite, n=400, graine=3):
    """Marche aléatoire avec des phases calmes, pour que pause et barre entrent."""
    rng = np.random.default_rng(graine)
    pas = rng.normal(0, 1, n) * np.where((np.arange(n) // 25) % 2 == 0, 0.2, 2.0)
    c = 2000 + np.cumsum(pas)
    o = np.concatenate([[2000.0], c[:-1]])
    h = np.maximum(o, c) + rng.uniform(0.05, 0.6, n)
    l = np.minimum(o, c) - rng.uniform(0.05, 0.6, n)
    df = pd.DataFrame({"o": o, "h": h, "l": l, "c": c})
    df.insert(0, "t", pd.date_range("2025-01-06", periods=n, freq=PAS[unite], tz="UTC"))
    df["bid_c"] = np.nan
    df["ask_c"] = np.nan
    return df[COLONNES]


def _couts():
    return Couts({h: 0.3 + 0.01 * h for h in range(24)}, 0.05, -0.2, -0.1)


def _familles():
    return sorted({s.__class__ for s in catalogue()}, key=lambda c: c.__name__)


def test_catalogue_trouve_pause_et_barre():
    cat = catalogue()
    ids = {s.id for s in cat}
    attendus = {f"{f}-{u}" for f, us in UNITES_COEUR.items() for u in us}
    assert attendus <= ids
    assert len(ids) == len(cat)
    for s in cat:
        assert isinstance(s, Strategie)
        famille = s.id.split("-")[0]
        if famille in UNITES_COEUR:
            assert s.unite in UNITES_COEUR[famille]
        else:
            # Variantes auto pause* : journalier, grille d'un point.
            assert famille.startswith("pause"), famille
            assert s.unite == "1j"
            assert s.grille and all(len(v) == 1 for v in s.grille.values())
        assert s.description


def test_famille_sans_unite_non_instanciable():
    for famille in _familles():
        with pytest.raises(TypeError):
            famille()


def test_chaque_famille_a_une_idee_sans_chiffre():
    for famille in _familles():
        assert famille.idee and not any(ch.isdigit() for ch in famille.idee)


@pytest.mark.parametrize("nom", ["pause", "barre"])
def test_chaque_entree_a_un_stop(nom):
    """Toute la grille sur chaque unité : ni exception, ni StrategieSansStop, et des trades."""
    total = 0
    for s in (s for s in catalogue() if s.id.startswith(nom + "-")):
        bougies = _serie(s.unite)
        cles = list(s.grille)
        for valeurs in itertools.product(*(s.grille[k] for k in cles)):
            total += len(simuler(bougies, s, dict(zip(cles, valeurs)), _couts()))
    assert total > 0


def test_pause_donnees_courtes_ne_decide_pas():
    s = next(s for s in catalogue() if s.id == "pause-1h")
    assert s.decider(_serie("1h", n=15), {"pause": 10, "amplitude": 1.5, "tenue": 3}, 0) is None


def test_grilles_ecrites_dans_le_fichier():
    par_id = {s.id: s for s in catalogue()}
    assert par_id["pause-1h"].grille == {
        "pause": [3, 5, 10, 20], "amplitude": [0.5, 1, 1.5], "tenue": [3, 8, 13]}
    assert par_id["barre-1h"].grille == {"fenetre": [10, 20, 40], "tenue": [3, 8, 13]}

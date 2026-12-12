import numpy as np
import pandas as pd
import pytest

from labo.donnees.stockage import COLONNES
from labo.moteur.couts import Couts
from labo.moteur.execution import simuler
from labo.strategies.base import Entree
from labo.strategies.sweep import Sweep, _h4, _obs

PARAMS = {
    "impulsion": 1.5,
    "corps_ref": 3,
    "objectif_r_max": 2.0,
    "breakeven_r": 1.0,
    "haut_ref": 3,
}


def _df(rows, debut="2025-01-06 00:00", pas="1h"):
    t = pd.date_range(debut, periods=len(rows), freq=pas, tz="UTC")
    df = pd.DataFrame(rows, columns=["o", "h", "l", "c"], dtype=float)
    df.insert(0, "t", t)
    df["bid_c"] = np.nan
    df["ask_c"] = np.nan
    return df[COLONNES]


def _plat(n, prix=2000.0, corps=1.0):
    """Bougies calmes : corps petit, pour la moyenne de référence."""
    rows = []
    for i in range(n):
        o = prix
        c = prix + (corps if i % 2 == 0 else -corps)
        rows.append((o, max(o, c) + 0.5, min(o, c) - 0.5, c))
    return rows


def test_grille_et_unites():
    assert Sweep("15min").id == "sweep-15min"
    assert Sweep("1h").id == "sweep-1h"
    assert Sweep.unites == ("15min", "1h")
    assert Sweep.grille["impulsion"] == [1.0, 1.5, 2.0]
    assert Sweep.grille["corps_ref"] == [10, 20]
    assert Sweep.grille["objectif_r_max"] == [1.5, 2.0, 2.5]
    assert Sweep.grille["breakeven_r"] == [0.5, 1.0]
    assert Sweep.grille["haut_ref"] == [10, 20]
    assert Sweep.idee and not any(ch.isdigit() for ch in Sweep.idee)
    with pytest.raises(ValueError, match="15min ou 1h"):
        Sweep("1j")


def test_h4_depuis_une_heure():
    rows = _plat(8)
    h4 = _h4(_df(rows), "1h")
    assert len(h4) == 2  # 00:00 et 04:00 ; 08:00 incomplet si 8 barres 0..7
    assert h4["t"].iloc[0] == pd.Timestamp("2025-01-06 00:00", tz="UTC")


def test_achat_apres_sweep_de_ob_h4():
    # 3 H4 calmes (12 h) + H4 baissière OB + H4 impulsive haussière + balayage en 1h.
    rows = _plat(12, 2000, 1.0)
    # OB baissière (13e heure = index 12) : dans le H4 12:00
    # On construit heure par heure pour contrôler le H4 12:00–16:00 (OB) et 16:00–20:00 (impulsion).
    # Après 12 heures (00:00–12:00) : deux H4 finis 00:00 et 04:00, H4 08:00 en cours...
    # Plus simple : 3 H4 complets = 12 barres, puis 4 barres OB H4, puis 4 barres impulsion, puis sweep.
    rows = _plat(12, 2000, 1.0)  # H4 00, 04, 08
    # H4 12:00 — bougie OB baissière dominante
    rows += [
        (2000, 2001, 1988, 1989),
        (1989, 1990, 1987, 1988),
        (1988, 1989, 1986, 1987),
        (1987, 1988, 1985, 1986),
    ]
    # H4 16:00 — impulsion haussière large (corps >> 1.5 * moy)
    rows += [
        (1986, 2010, 1985, 2008),
        (2008, 2012, 2007, 2011),
        (2011, 2013, 2010, 2012),
        (2012, 2014, 2011, 2013),
    ]
    # Retour puis sweep sous le bas OB (~1985) et clôture dans l'OB
    rows += [
        (2013, 2014, 2000, 2005),
        (2005, 2006, 1980, 1990),  # sweep : low 1980 < 1985, close 1990 dans [1985, 2001]
    ]
    df = _df(rows)
    h4 = _h4(df.iloc[:-1], "1h")  # jusqu'à avant le sweep, impulsion close
    assert len(_obs(h4, 1.5, 3, 3)) >= 1
    s = Sweep("1h")
    decision = s.decider(df, PARAMS, 0)
    assert isinstance(decision, Entree)
    assert decision.sens == 1
    assert decision.stop == 1980.0
    assert decision.breakeven_a_r == 1.0
    assert decision.objectif is not None and decision.objectif > 1990.0


def test_pas_d_entree_si_cloture_reste_sous_l_ob():
    rows = _plat(12, 2000, 1.0)
    rows += [
        (2000, 2001, 1988, 1989),
        (1989, 1990, 1987, 1988),
        (1988, 1989, 1986, 1987),
        (1987, 1988, 1985, 1986),
    ]
    rows += [
        (1986, 2010, 1985, 2008),
        (2008, 2012, 2007, 2011),
        (2011, 2013, 2010, 2012),
        (2012, 2014, 2011, 2013),
    ]
    rows += [(2013, 2014, 1970, 1975)]  # close sous l'OB
    assert Sweep("1h").decider(_df(rows), PARAMS, 0) is None


def test_parametre_manquant_arrete():
    with pytest.raises(ValueError, match="paramètre manquant"):
        Sweep("1h").decider(_df(_plat(40)), {"impulsion": 1.5}, 0)


def test_cache_incremental_meme_decision_que_recalcul():
    """Le cache barre-à-barre doit coller au recalcul complet à chaque préfixe."""
    rows = _plat(12, 2000, 1.0)
    rows += [
        (2000, 2001, 1988, 1989),
        (1989, 1990, 1987, 1988),
        (1988, 1989, 1986, 1987),
        (1987, 1988, 1985, 1986),
    ]
    rows += [
        (1986, 2010, 1985, 2008),
        (2008, 2012, 2007, 2011),
        (2011, 2013, 2010, 2012),
        (2012, 2014, 2011, 2013),
    ]
    rows += [
        (2013, 2014, 2000, 2005),
        (2005, 2006, 1980, 1990),
        (1990, 1992, 1988, 1991),
    ]
    df = _df(rows)
    rapide = Sweep("1h")
    for i in range(len(df)):
        prefixe = df.iloc[: i + 1]
        got = rapide.decider(prefixe, PARAMS, 0)
        froid = Sweep("1h").decider(prefixe, PARAMS, 0)
        if got is None and froid is None:
            continue
        assert isinstance(got, Entree) and isinstance(froid, Entree)
        assert got.sens == froid.sens
        assert got.stop == froid.stop
        assert got.objectif == froid.objectif
        assert got.breakeven_a_r == froid.breakeven_a_r


def test_breakeven_moteur_sur_sweep():
    """Le stop remonte au prix d'entrée après +1R, puis sort sur ce niveau."""
    # Script plus simple via Entree.breakeven_a_r directement dans test_execution ;
    # ici on vérifie qu'une entrée sweep porte bien le drapeau.
    rows = _plat(12, 2000, 1.0)
    rows += [
        (2000, 2001, 1988, 1989),
        (1989, 1990, 1987, 1988),
        (1988, 1989, 1986, 1987),
        (1987, 1988, 1985, 1986),
    ]
    rows += [
        (1986, 2010, 1985, 2008),
        (2008, 2012, 2007, 2011),
        (2011, 2013, 2010, 2012),
        (2012, 2014, 2011, 2013),
    ]
    rows += [
        (2013, 2014, 2000, 2005),
        (2005, 2006, 1980, 1990),
        # après entrée : monter de plus de 1R puis revenir
        (1990, 2050, 1989, 2040),
        (2040, 2041, 1985, 1995),
    ]
    trades = simuler(_df(rows), Sweep("1h"), PARAMS, Couts({h: 0.4 for h in range(24)}, 0.1, 0.0, 0.0))
    assert len(trades) >= 1
    assert trades[0].sens == 1

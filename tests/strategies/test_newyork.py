import numpy as np
import pandas as pd
import pytest

from labo.donnees.stockage import COLONNES
from labo.moteur.couts import Couts
from labo.moteur.execution import simuler
from labo.strategies.base import SORTIE, Entree
from labo.strategies.londres import BOUGIES_ASIE
from labo.strategies.newyork import Newyork

# 4 juin 2024 : heure d'été US. 08:00 New York = 12:00 UTC.
JOUR = pd.Timestamp("2024-06-04", tz="UTC")
PARAMS = {"ema": 200, "objectif_r": 1.5, "heure_sortie": 22}


def _serie(fin: str, prix: float = 2000.0) -> pd.DataFrame:
    debut = JOUR - pd.Timedelta(days=12)
    idx = pd.date_range(debut, pd.Timestamp(f"2024-06-04 {fin}", tz="UTC"), freq="15min", tz="UTC")
    df = pd.DataFrame({"t": idx, "o": prix, "h": prix, "l": prix, "c": prix})
    df["bid_c"] = np.nan
    df["ask_c"] = np.nan
    return df[COLONNES]


def _range(df: pd.DataFrame, haut: float, bas: float, cloture: float) -> None:
    masque = (df["t"] >= JOUR) & (df["t"] < JOUR + pd.Timedelta(hours=7))
    df.loc[masque, ["o", "c"]] = cloture
    df.loc[masque, "h"] = haut
    df.loc[masque, "l"] = bas
    assert int(masque.sum()) == BOUGIES_ASIE


def _bougie(df: pd.DataFrame, heure: str, o: float, h: float, l: float, c: float) -> None:
    masque = df["t"] == pd.Timestamp(f"2024-06-04 {heure}", tz="UTC")
    assert int(masque.sum()) == 1
    df.loc[masque, ["o", "h", "l", "c"]] = [o, h, l, c]


def _jusqua(df: pd.DataFrame, heure: str) -> pd.DataFrame:
    return df[df["t"] <= pd.Timestamp(f"2024-06-04 {heure}", tz="UTC")].reset_index(drop=True)


def test_grille_figee_et_unite_quinze_minutes():
    s = Newyork("15min")
    assert s.id == "newyork-15min"
    assert s.unites == ("15min",)
    assert s.grille == {
        "ema": [100, 150, 200],
        "objectif_r": [1.0, 1.5, 2.0, 2.5],
        "heure_sortie": [22],
    }
    assert s.idee and not any(ch.isdigit() for ch in s.idee)
    with pytest.raises(ValueError, match="15 minutes"):
        Newyork("1h")


def test_pas_d_entree_a_londres_mais_oui_a_l_ouverture_us():
    tot = _serie("07:00")
    _range(tot, 2010, 1990, 2000)
    _bougie(tot, "07:00", 2008, 2012, 2007, 2012)
    assert Newyork("15min").decider(tot, PARAMS, 0) is None

    ny = _serie("12:00")
    _range(ny, 2010, 1990, 2000)
    _bougie(ny, "12:00", 2008, 2012, 2007, 2012)
    assert Newyork("15min").decider(ny, PARAMS, 0) == Entree(1, 2000.0, 2030.0)


def test_vente_sous_le_range_dans_la_fenetre_us():
    df = _serie("12:00")
    _range(df, 2010, 1990, 2000)
    _bougie(df, "12:00", 1992, 1993, 1988, 1988)
    assert Newyork("15min").decider(df, PARAMS, 0) == Entree(-1, 2000.0, 1970.0)


def test_filtre_refuse_puis_accepte_sans_bloquer_la_journee():
    df = _serie("12:15", prix=3000)
    _range(df, 2010, 1990, 2000)
    _bougie(df, "12:00", 2008, 2012, 2007, 2012)
    _bougie(df, "12:15", 2010, 2014, 2009, 2014)
    # À 12:15 on redescend le niveau de prix pour que l'EMA (tirée à ~3000) refuse encore,
    # puis on vérifie qu'un prix bas plus tard, sous la moyenne, peut vendre.
    s = Newyork("15min")
    assert s.decider(_jusqua(df, "12:00"), PARAMS, 0) is None
    assert s.decider(_jusqua(df, "12:15"), PARAMS, 0) is None

    bas = _serie("12:30", prix=3000)
    _range(bas, 2010, 1990, 2000)
    _bougie(bas, "12:00", 2008, 2012, 2007, 2012)
    _bougie(bas, "12:15", 2005, 2006, 2000, 2001)
    _bougie(bas, "12:30", 1995, 1996, 1980, 1980)
    s2 = Newyork("15min")
    assert s2.decider(_jusqua(bas, "12:00"), PARAMS, 0) is None
    assert s2.decider(_jusqua(bas, "12:15"), PARAMS, 0) is None
    assert s2.decider(bas, PARAMS, 0) == Entree(-1, 2000.0, 1950.0)


def test_deuxieme_cassure_apres_retour_dans_le_range():
    df = _serie("13:00")
    _range(df, 2010, 1990, 2000)
    _bougie(df, "12:00", 2008, 2012, 2007, 2012)
    _bougie(df, "12:15", 2005, 2008, 2001, 2005)  # revient dans le range
    _bougie(df, "12:30", 2004, 2006, 2002, 2004)
    _bougie(df, "12:45", 2005, 2007, 2003, 2005)
    _bougie(df, "13:00", 2008, 2015, 2007, 2015)
    s = Newyork("15min")
    assert s.decider(_jusqua(df, "12:00"), PARAMS, 0) == Entree(1, 2000.0, 2030.0)
    assert s.decider(_jusqua(df, "12:15"), PARAMS, 0) is None
    assert s.decider(_jusqua(df, "13:00"), PARAMS, 0) == Entree(1, 2000.0, 2015 + 1.5 * (2015 - 2000))


def test_pas_de_rentree_tant_que_le_prix_reste_dehors():
    df = _serie("12:30")
    _range(df, 2010, 1990, 2000)
    _bougie(df, "12:00", 2008, 2012, 2007, 2012)
    _bougie(df, "12:15", 2010, 2014, 2009, 2013)
    _bougie(df, "12:30", 2011, 2015, 2010, 2014)
    s = Newyork("15min")
    assert s.decider(_jusqua(df, "12:00"), PARAMS, 0) == Entree(1, 2000.0, 2030.0)
    assert s.decider(_jusqua(df, "12:15"), PARAMS, 0) is None
    assert s.decider(df, PARAMS, 0) is None


def test_fenetre_fermee_a_dix_heures_new_york():
    # 10:00 NY en été = 14:00 UTC
    df = _serie("14:00")
    _range(df, 2010, 1990, 2000)
    _bougie(df, "14:00", 2008, 2012, 2007, 2012)
    assert Newyork("15min").decider(df, PARAMS, 0) is None


def test_sortie_a_vingt_deux_heures_utc():
    df = _serie("22:00")
    _range(df, 2010, 1990, 2000)
    masque = (df["t"] >= JOUR + pd.Timedelta(hours=12)) & (df["t"] <= JOUR + pd.Timedelta(hours=22))
    df.loc[masque, ["o", "h", "c"]] = 2012
    df.loc[masque, "l"] = 2011
    trades = simuler(df, Newyork("15min"), PARAMS, Couts({h: 0.4 for h in range(24)}, 0.1, 0.0, 0.0))
    assert len(trades) == 1
    assert trades[0].sens == 1
    assert trades[0].entree_t == JOUR + pd.Timedelta(hours=12, minutes=15)
    assert trades[0].sortie_t == JOUR + pd.Timedelta(hours=22)


def test_sortie_demandee_des_que_la_cloture_atteint_vingt_deux_heures():
    df = _serie("22:00")
    _range(df, 2010, 1990, 2000)
    _bougie(df, "12:00", 2008, 2012, 2007, 2012)
    s = Newyork("15min")
    assert isinstance(s.decider(_jusqua(df, "12:00"), PARAMS, 0), Entree)
    assert s.decider(_jusqua(df, "21:30"), PARAMS, 1) is None
    assert s.decider(_jusqua(df, "21:45"), PARAMS, 1) == SORTIE

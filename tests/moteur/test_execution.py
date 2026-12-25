import json
from typing import ClassVar

import numpy as np
import pandas as pd
import pytest

from labo.donnees.stockage import COLONNES
from labo.moteur.couts import Couts
from labo.moteur.execution import simuler
from labo.strategies.base import SORTIE, Entree, Strategie, StrategieSansStop

SPREAD = 0.4  # demi-spread 0,2
GLISSEMENT = 0.1


def _bougies(prix, debut="2025-01-07 10:00", pas="1h"):
    """prix : liste de (o, h, l, c). Pas de bid/ask, comme l'historique TradeLocker."""
    t = pd.date_range(debut, periods=len(prix), freq=pas, tz="UTC")
    df = pd.DataFrame(prix, columns=["o", "h", "l", "c"], dtype=float)
    df.insert(0, "t", t)
    df["bid_c"] = np.nan
    df["ask_c"] = np.nan
    return df[COLONNES]


def _couts(swap_long=0.0, swap_court=0.0):
    return Couts({h: SPREAD for h in range(24)}, GLISSEMENT, swap_long, swap_court)


class Script(Strategie):
    """Rend l'action prévue pour chaque appel (indice de la bougie de décision)."""

    id = "script"
    description = "Stratégie de test."
    unite = "1h"
    grille: ClassVar[dict] = {}

    def __init__(self, actions):
        self.actions = actions

    def decider(self, bougies, params, en_position):
        return self.actions.get(len(bougies) - 1)


def test_entree_a_l_ouverture_suivante_au_ask():
    b = _bougies([(100, 101, 99, 100), (102, 103, 101.5, 102.5), (102.5, 103, 102, 102.8)])
    trades = simuler(b, Script({0: Entree(+1, stop=95)}), {}, _couts())
    assert len(trades) == 1
    tr = trades[0]
    assert tr.entree_t == b["t"][1]
    assert tr.prix_entree == pytest.approx(102 + 0.2 + 0.1)  # ouverture de t+1, ask, glissement
    assert tr.sens == 1
    # fermée à la fin de la dernière bougie, au bid, glissement contre soi
    assert tr.sortie_t == b["t"][2] + pd.Timedelta(hours=1)
    assert tr.prix_sortie == pytest.approx(102.8 - 0.2 - 0.1)


def test_vente_au_bid():
    b = _bougies([(100, 101, 99, 100), (102, 102.5, 101.5, 102), (102, 102.5, 101.5, 102)])
    tr = simuler(b, Script({0: Entree(-1, stop=110)}), {}, _couts())[0]
    assert tr.prix_entree == pytest.approx(102 - 0.2 - 0.1)
    assert tr.prix_sortie == pytest.approx(102 + 0.2 + 0.1)


def test_stop_et_objectif_meme_bougie_compte_le_stop():
    b = _bougies([(100, 101, 99, 100), (100, 100.5, 99.5, 100), (100, 120, 80, 100)])
    tr = simuler(b, Script({0: Entree(+1, stop=95, objectif=105)}), {}, _couts())[0]
    assert tr.prix_sortie == pytest.approx(95 - 0.1)
    assert tr.resultat_usd < 0


def test_objectif_atteint_seul():
    b = _bougies([(100, 101, 99, 100), (100, 100.5, 99.5, 100), (100, 106, 99, 100)])
    tr = simuler(b, Script({0: Entree(+1, stop=95, objectif=105)}), {}, _couts())[0]
    assert tr.prix_sortie == pytest.approx(105 - 0.1)
    assert tr.sortie_t == b["t"][2] + pd.Timedelta(hours=1)


def test_stop_au_bid_compte_le_demi_spread():
    # bas à 95,1 : le bid descend à 94,9, sous le stop à 95
    b = _bougies([(100, 101, 99, 100), (100, 100.5, 99.5, 100), (100, 100.5, 95.1, 100)])
    tr = simuler(b, Script({0: Entree(+1, stop=95)}), {}, _couts())[0]
    assert tr.sortie_t == b["t"][2] + pd.Timedelta(hours=1)
    assert tr.prix_sortie == pytest.approx(95 - 0.1)


def test_stop_en_gap_sort_a_l_ouverture():
    b = _bougies([(100, 101, 99, 100), (100, 100.5, 99.5, 100), (90, 91, 89, 90)])
    tr = simuler(b, Script({0: Entree(+1, stop=95)}), {}, _couts())[0]
    assert tr.prix_sortie == pytest.approx(90 - 0.2 - 0.1)


def test_stop_vendeur_au_ask():
    b = _bougies([(100, 101, 99, 100), (100, 100.5, 99.5, 100), (100, 104.9, 99, 100)])
    tr = simuler(b, Script({0: Entree(-1, stop=105)}), {}, _couts())[0]
    assert tr.sortie_t == b["t"][2] + pd.Timedelta(hours=1)
    assert tr.prix_sortie == pytest.approx(105 + 0.1)


def test_perte_au_stop_vaut_un_pourcent_du_compte():
    b = _bougies([(2000, 2001, 1999, 2000), (2000, 2001, 1999, 2000), (2000, 2001, 1980, 1985)])
    tr = simuler(b, Script({0: Entree(+1, stop=1990)}), {}, _couts())[0]
    assert tr.compte_avant == 10_000
    assert tr.resultat_usd == pytest.approx(-100, abs=0.01)
    assert tr.couts_usd == pytest.approx(tr.onces * (0.2 + 0.2 + 0.1 + 0.1))


def test_perte_au_stop_vendeur_vaut_un_pourcent_du_compte():
    b = _bougies([(2000, 2001, 1999, 2000), (2000, 2001, 1999, 2000), (2000, 2020, 1999, 2015)])
    tr = simuler(b, Script({0: Entree(-1, stop=2010)}), {}, _couts())[0]
    assert tr.resultat_usd == pytest.approx(-100, abs=0.01)


def test_taille_suit_le_compte_du_moment():
    # premier trade perd 1 % au stop, le second est dimensionné sur 9 900
    b = _bougies(
        [
            (2000, 2001, 1999, 2000),
            (2000, 2001, 1999, 2000),
            (2000, 2001, 1980, 1985),
            (1985, 1986, 1984, 1985),
            (1985, 1986, 1984, 1985),
            (1985, 1986, 1960, 1965),
        ]
    )
    actions = {0: Entree(+1, stop=1990), 3: Entree(+1, stop=1975)}
    t1, t2 = simuler(b, Script(actions), {}, _couts())
    assert t2.compte_avant == pytest.approx(10_000 + t1.resultat_usd)
    assert t2.resultat_usd == pytest.approx(-0.01 * t2.compte_avant, abs=0.01)
    assert t2.onces == pytest.approx(0.01 * t2.compte_avant / ((t2.prix_entree - 1975) + 0.1))


def test_sortie_demandee_a_l_ouverture_suivante():
    b = _bougies([(100, 101, 99, 100), (100, 101, 99, 100), (100, 101, 99, 100), (103, 104, 102, 103)])
    tr = simuler(b, Script({0: Entree(+1, stop=90), 2: SORTIE}), {}, _couts())[0]
    assert tr.sortie_t == b["t"][3]
    assert tr.prix_sortie == pytest.approx(103 - 0.2 - 0.1)


def test_breakeven_apres_un_r_sort_au_prix_d_entree():
    # Décision à t0, entrée à t1 (ask+g). À t2 le haut fait +1R depuis l'entrée → BE armé.
    # À t3 le bas repasse sous le prix d'entrée → sortie au stop = prix d'entrée.
    b = _bougies([
        (100, 101, 99, 100),
        (100, 100.5, 99.5, 100),
        (100, 120, 99.5, 110),
        (110, 111, 90, 95),
    ])
    tr = simuler(b, Script({0: Entree(+1, stop=95, breakeven_a_r=1.0)}), {}, _couts())[0]
    prix_entree = 100 + 0.2 + 0.1
    assert tr.prix_entree == pytest.approx(prix_entree)
    assert tr.prix_sortie == pytest.approx(prix_entree - 0.1)  # stop au bid, glissement
    assert tr.sortie_t == b["t"][3] + pd.Timedelta(hours=1)


def test_une_position_a_la_fois():
    b = _bougies([(100, 101, 99, 100)] * 5)
    actions = {0: Entree(+1, stop=90), 1: Entree(-1, stop=110), 2: Entree(+1, stop=90)}
    trades = simuler(b, Script(actions), {}, _couts())
    assert len(trades) == 1 and trades[0].sens == 1


def test_swap_preleve_a_la_bascule():
    # entrée à 20:00 UTC, sortie à 23:00 UTC le 7 janvier 2025 : 17:00 NY = 22:00 UTC (hiver)
    b = _bougies([(100, 101, 99, 100)] * 5, debut="2025-01-07 19:00")
    avec = simuler(b, Script({0: Entree(+1, stop=90)}), {}, _couts(swap_long=-0.5))[0]
    sans = simuler(b, Script({0: Entree(+1, stop=90)}), {}, _couts())[0]
    assert avec.onces == pytest.approx(sans.onces)
    assert avec.resultat_usd == pytest.approx(sans.resultat_usd - 0.5 * avec.onces)
    assert avec.couts_usd == pytest.approx(sans.couts_usd + 0.5 * avec.onces)


def test_trou_ne_change_pas_la_fin_de_la_bougie_de_sortie():
    b = _bougies([(100, 101, 99, 100)] * 4, debut="2025-01-07 12:00")
    b = pd.concat([b.iloc[:2], b.iloc[3:]], ignore_index=True)  # un trou d'une heure
    tr = simuler(b, Script({0: Entree(+1, stop=90)}), {}, _couts())[0]
    assert tr.sortie_t == b["t"].iloc[-1] + pd.Timedelta(hours=1)


def test_swap_compte_la_bascule_tombee_dans_la_bougie_de_sortie():
    # hiver : 17:00 NY = 22:00 UTC. La bougie de 21:00 contient cette heure.
    # Entrée à 20:00, stop touché dans la bougie de 21:00 : la sortie est à 22:00.
    b = _bougies(
        [(100, 101, 99, 100), (100, 101, 99, 100), (100, 101, 90, 95)],
        debut="2025-01-07 19:00",
    )
    avec = simuler(b, Script({0: Entree(+1, stop=95)}), {}, _couts(swap_long=-0.5))[0]
    sans = simuler(b, Script({0: Entree(+1, stop=95)}), {}, _couts())[0]
    assert avec.sortie_t == pd.Timestamp("2025-01-07 22:00", tz="UTC")
    assert avec.resultat_usd == pytest.approx(sans.resultat_usd - 0.5 * avec.onces)


def test_swap_absent_sans_bascule():
    b = _bougies([(100, 101, 99, 100)] * 4, debut="2025-01-07 12:00")
    avec = simuler(b, Script({0: Entree(+1, stop=90)}), {}, _couts(swap_long=-0.5))[0]
    sans = simuler(b, Script({0: Entree(+1, stop=90)}), {}, _couts())[0]
    assert avec.resultat_usd == pytest.approx(sans.resultat_usd)


def test_swap_court_utilise_pour_la_vente():
    b = _bougies([(100, 101, 99, 100)] * 5, debut="2025-01-07 19:00")
    avec = simuler(b, Script({0: Entree(-1, stop=110)}), {}, _couts(swap_long=-9, swap_court=0.3))[0]
    sans = simuler(b, Script({0: Entree(-1, stop=110)}), {}, _couts())[0]
    assert avec.resultat_usd == pytest.approx(sans.resultat_usd + 0.3 * avec.onces)


def test_swap_compte_chaque_bascule_au_passage_a_l_heure_d_hiver():
    # entrée le dimanche 2 novembre 2025 (fin de l'heure d'été), sortie le mardi 4 : 2 bascules
    b = _bougies([(100, 101, 99, 100)] * 4, debut="2025-11-01 12:00", pas="1D")
    avec = simuler(b, Script({0: Entree(+1, stop=90)}), {}, _couts(swap_long=-1))[0]
    sans = simuler(b, Script({0: Entree(+1, stop=90)}), {}, _couts())[0]
    # la sortie est à la fin de la dernière bougie journalière : une bascule de plus
    assert avec.resultat_usd == pytest.approx(sans.resultat_usd - 3 * avec.onces)


def test_ouverture_au_dela_du_stop_sort_immediatement_avec_perte():
    b = _bougies([(100, 101, 99, 100), (94, 95, 93, 94), (94, 95, 93, 94)])
    trades = simuler(b, Script({0: Entree(+1, stop=95)}), {}, _couts())
    assert len(trades) == 1
    tr = trades[0]
    assert tr.sortie_t == tr.entree_t == b["t"][1]
    assert tr.prix_entree == pytest.approx(94 + 0.2 + 0.1)
    assert tr.prix_sortie == pytest.approx(94 - 0.2 - 0.1)
    # taille calculée sur la clôture de décision (100), pas sur l'ouverture
    assert tr.onces == pytest.approx(100 / (100 - 95 + 0.2 + 0.2))
    # entrée et sortie à la même ouverture : la perte est l'aller-retour (spread + glissement)
    assert tr.resultat_usd == pytest.approx(-tr.onces * (0.2 + 0.2 + 0.1 + 0.1))
    assert tr.resultat_usd < 0


def test_ouverture_au_dela_du_stop_vendeur():
    b = _bougies([(100, 101, 99, 100), (106, 107, 105, 106), (106, 107, 105, 106)])
    tr = simuler(b, Script({0: Entree(-1, stop=105)}), {}, _couts())[0]
    assert tr.sortie_t == tr.entree_t
    assert tr.prix_sortie == pytest.approx(106 + 0.2 + 0.1)
    assert tr.resultat_usd == pytest.approx(-tr.onces * (0.2 + 0.2 + 0.1 + 0.1))


def test_strategie_sans_stop_refusee():
    b = _bougies([(100, 101, 99, 100)] * 3)
    with pytest.raises(StrategieSansStop):
        simuler(b, Script({0: Entree(+1, stop=None)}), {}, _couts())


def test_stop_du_mauvais_cote_refuse():
    b = _bougies([(100, 101, 99, 100)] * 3)
    with pytest.raises(StrategieSansStop):
        simuler(b, Script({0: Entree(+1, stop=105)}), {}, _couts())
    with pytest.raises(StrategieSansStop):
        simuler(b, Script({0: Entree(-1, stop=95)}), {}, _couts())


def test_stop_nan_refuse():
    b = _bougies([(100, 101, 99, 100)] * 3)
    for stop in (float("nan"), float("inf"), float("-inf")):
        with pytest.raises(StrategieSansStop):
            simuler(b, Script({0: Entree(+1, stop=stop)}), {}, _couts())


def test_objectif_nan_refuse():
    b = _bougies([(100, 101, 99, 100)] * 3)
    with pytest.raises(StrategieSansStop):
        simuler(b, Script({0: Entree(+1, stop=95, objectif=float("nan"))}), {}, _couts())


def test_stop_egal_a_l_entree_refuse():
    b = _bougies([(100, 101, 99, 100)] * 3)
    with pytest.raises(StrategieSansStop):
        simuler(b, Script({0: Entree(+1, stop=100)}), {}, _couts())


def test_strategie_ne_voit_jamais_le_futur():
    class Espionne(Strategie):
        id = "espionne"
        description = "Enregistre ce qu'elle reçoit."
        unite = "1h"
        grille: ClassVar[dict] = {}

        def __init__(self):
            self.vus = []

        def decider(self, bougies, params, en_position):
            self.vus.append((len(bougies), bougies["t"].iloc[-1]))

    b = _bougies([(100, 101, 99, 100)] * 6)
    espionne = Espionne()
    simuler(b, espionne, {}, _couts())
    assert len(espionne.vus) == 6
    for n, (longueur, dernier_t) in enumerate(espionne.vus, start=1):
        assert longueur == n
        assert dernier_t == b["t"][n - 1]


def test_en_position_transmis():
    class Note(Strategie):
        id = "note"
        description = "Note en_position."
        unite = "1h"
        grille: ClassVar[dict] = {}

        def __init__(self):
            self.etats = []

        def decider(self, bougies, params, en_position):
            self.etats.append(en_position)
            return Entree(-1, stop=110) if len(bougies) == 1 else None

    b = _bougies([(100, 101, 99, 100)] * 3)
    note = Note()
    simuler(b, note, {}, _couts())
    assert note.etats == [0, -1, -1]


def test_unite_inconnue_refusee():
    with pytest.raises(ValueError):

        class Mauvaise(Strategie):
            id = "m"
            description = "m"
            unite = "2h"
            grille: ClassVar[dict] = {}


# --- Coûts ---


def test_bid_ask_utilises_quand_presents():
    b = _bougies([(100, 101, 99, 100)] * 3)
    b["bid_c"] = 99.0
    b["ask_c"] = 101.0  # demi-spread 1
    tr = simuler(b, Script({0: Entree(+1, stop=90)}), {}, _couts())[0]
    assert tr.prix_entree == pytest.approx(100 + 1 + 0.1)


def test_ouverture_utilise_le_spread_connu_avant():
    b = _bougies([(100, 101, 99, 100)] * 3)
    b["bid_c"] = [98.0, 99.5, 99.5]  # demi-spread 2 à la clôture 0, 0,5 ensuite
    b["ask_c"] = [102.0, 100.5, 100.5]
    tr = simuler(b, Script({0: Entree(+1, stop=90)}), {}, _couts())[0]
    assert tr.prix_entree == pytest.approx(100 + 2 + 0.1)
    # fermeture en fin de données : cotation de la dernière bougie (0,5) contre modèle (0,2)
    assert tr.prix_sortie == pytest.approx(100 - 0.5 - 0.1)


def test_spread_de_cotation_inferieur_au_modele_ignore():
    b = _bougies([(100, 101, 99, 100)] * 3)
    b["bid_c"] = 99.95
    b["ask_c"] = 100.05  # demi-spread 0,05 < modèle 0,2
    tr = simuler(b, Script({0: Entree(+1, stop=90)}), {}, _couts())[0]
    assert tr.prix_entree == pytest.approx(100 + 0.2 + 0.1)


@pytest.mark.parametrize("bid, ask", [(100.0, 100.0), (101.0, 99.0)])
def test_spread_nul_ou_negatif_ignore(bid, ask):
    b = _bougies([(100, 101, 99, 100)] * 3)
    b["bid_c"] = bid
    b["ask_c"] = ask
    tr = simuler(b, Script({0: Entree(+1, stop=90)}), {}, _couts())[0]
    assert tr.prix_entree == pytest.approx(100 + 0.2 + 0.1)
    assert tr.prix_sortie == pytest.approx(100 - 0.2 - 0.1)


def test_stop_intrabarre_utilise_la_cotation_de_la_bougie():
    # demi-spread de cotation 1 sur la bougie 2 : bas 96 → bid 95, le stop à 95 est touché
    b = _bougies([(100, 101, 99, 100), (100, 100.5, 99.5, 100), (100, 100.5, 96, 100)])
    b["bid_c"] = [np.nan, np.nan, 99.0]
    b["ask_c"] = [np.nan, np.nan, 101.0]
    tr = simuler(b, Script({0: Entree(+1, stop=95)}), {}, _couts())[0]
    assert tr.sortie_t == b["t"][2] + pd.Timedelta(hours=1)
    assert tr.prix_sortie == pytest.approx(95 - 0.1)


def test_stop_franchi_par_l_ouverture_au_spread_connu_avant():
    # bas de la bougie 2 au-dessus du stop, mais le bid d'ouverture (cotation précédente, demi-spread 3) est dessous
    b = _bougies([(100, 101, 99, 100), (100, 100.5, 99.5, 100), (97.5, 98, 97.2, 97.5)])
    b["bid_c"] = [np.nan, 97.0, np.nan]
    b["ask_c"] = [np.nan, 103.0, np.nan]
    tr = simuler(b, Script({0: Entree(+1, stop=95)}), {}, _couts())[0]
    assert tr.sortie_t == b["t"][2]
    assert tr.prix_sortie == pytest.approx(97.5 - 3 - 0.1)


def test_heure_absente_prend_le_spread_maximal():
    c = Couts({10: 0.2, 11: 0.6}, 0.1, 0.0, 0.0)
    assert c.demi_spread(pd.Timestamp("2025-01-07 03:00", tz="UTC")) == pytest.approx(0.3)
    assert c.demi_spread(pd.Timestamp("2025-01-07 10:30", tz="UTC")) == pytest.approx(0.1)


def test_spread_negatif_ou_infini_refuse(tmp_path):
    chemin = _fichier_couts(tmp_path, swap_long=-0.2, swap_court=0.1)
    with pytest.raises(ValueError, match="coût non valable"):
        Couts.depuis_sonde({"spread_median_par_heure_utc": {"00": -0.2}}, chemin)
    with pytest.raises(ValueError, match="coût non valable"):
        Couts.depuis_sonde({"spread_median_par_heure_utc": {"00": float("inf")}}, chemin)


def test_spread_vide_refuse():
    c = Couts({}, 0.1, 0.0, 0.0)
    with pytest.raises(ValueError, match="spread inconnu"):
        c.demi_spread(pd.Timestamp("2025-01-07 03:00", tz="UTC"))


def _fichier_couts(tmp_path, **valeurs):
    contenu = {"spread_par_heure": {}, "glissement": None, "swap_long": None, "swap_court": None,
               "frais_ouverture_par_once": 0.0, "source": "test"}
    contenu.update(valeurs)
    chemin = tmp_path / "couts.json"
    chemin.write_text(json.dumps(contenu), encoding="utf-8")
    return chemin


def test_depuis_sonde_glissement_par_defaut_demi_spread_median(tmp_path):
    chemin = _fichier_couts(tmp_path, swap_long=-0.2, swap_court=0.05)
    sonde = {"spread_median_par_heure_utc": {"00": 0.2, "01": 0.4, "02": 0.9}}
    c = Couts.depuis_sonde(sonde, chemin)
    assert c.spread_par_heure == {0: 0.2, 1: 0.4, 2: 0.9}
    assert c.glissement == pytest.approx(0.2)
    assert (c.swap_long, c.swap_court) == (-0.2, 0.05)
    assert c.heure_bascule_ny == "17:00"


def test_depuis_sonde_lit_le_fichier_si_la_sonde_n_a_pas_de_spread(tmp_path):
    chemin = _fichier_couts(tmp_path, spread_par_heure={"5": 0.3}, glissement=0.05, swap_long=-0.2, swap_court=0.1)
    c = Couts.depuis_sonde({"spread_median_par_heure_utc": None}, chemin)
    assert c.spread_par_heure == {5: 0.3}
    assert c.glissement == 0.05


@pytest.mark.parametrize("manquant", ["spread_par_heure", "swap_long", "swap_court", "frais_ouverture_par_once"])
def test_depuis_sonde_refuse_un_cout_inconnu(tmp_path, manquant):
    valeurs = {"spread_par_heure": {"5": 0.3}, "swap_long": -0.2, "swap_court": 0.1}
    valeurs[manquant] = {} if manquant == "spread_par_heure" else None
    chemin = _fichier_couts(tmp_path, **valeurs)
    with pytest.raises(ValueError, match=manquant):
        Couts.depuis_sonde({}, chemin)


def test_fichier_couts_versionne_vient_du_profil_mesure():
    """couts.json = médianes live mesurées ; heures absentes non inventées ; swaps fiche."""
    import statistics

    from labo.donnees.mesurer_spread import charger, profil_median
    from labo.moteur.couts import CHEMIN_COUTS

    contenu = json.loads(CHEMIN_COUTS.read_text(encoding="utf-8"))
    heures = set(contenu["spread_par_heure"])
    assert len(heures) >= 12
    assert heures <= {str(h) for h in range(24)}
    # heures non mesurées dans le journal actuel : absentes, pas inventées
    journal = charger()
    heures_journal = {str(int(h)) for h in profil_median(journal.get("echantillons") or [])}
    assert heures == heures_journal
    assert all(float(v) >= 0 for v in contenu["spread_par_heure"].values())
    assert contenu["glissement"] == pytest.approx(
        statistics.median(float(v) for v in contenu["spread_par_heure"].values()) / 2
    )
    assert contenu["swap_long"] == -0.6369 and contenu["swap_court"] == 0.2561
    assert contenu["frais_ouverture_par_once"] == 0.04
    assert "mesuré" in contenu["source"].lower()


def test_frais_d_ouverture_preleves_une_fois_par_trade():
    b = _bougies([(100, 101, 99, 100), (102, 103, 101.5, 102.5), (102.5, 103, 102, 102.8)])
    sans = simuler(b, Script({0: Entree(+1, stop=95)}), {}, _couts())[0]
    avec_couts = Couts({h: SPREAD for h in range(24)}, GLISSEMENT, 0.0, 0.0, frais_ouverture=0.5)
    avec = simuler(b, Script({0: Entree(+1, stop=95)}), {}, avec_couts)[0]
    # taille un peu plus petite (frais dans le dénominateur), et frais retirés du résultat
    assert avec.onces < sans.onces
    brut = (avec.prix_sortie - avec.prix_entree) * avec.onces
    assert avec.resultat_usd == pytest.approx(brut - 0.5 * avec.onces)
    assert avec.couts_usd == pytest.approx(avec.onces * (0.2 + 0.2 + 2 * GLISSEMENT + 0.5))


def test_objectif_du_mauvais_cote_refuse():
    b = _bougies([(100, 101, 99, 100), (100, 100.5, 99.5, 100)])
    with pytest.raises(StrategieSansStop, match="objectif"):
        simuler(b, Script({0: Entree(+1, stop=95, objectif=99)}), {}, _couts())


def test_trade_garde_stop_et_motif_de_sortie():
    b = _bougies([(100, 101, 99, 100), (100, 100.5, 99.5, 100), (100, 100.5, 90, 92)])
    tr = simuler(b, Script({0: Entree(+1, stop=95)}), {}, _couts())[0]
    assert tr.stop == 95
    assert tr.sortie == "stop"


def test_simuler_detail_laisse_la_position_ouverte():
    from labo.moteur.execution import simuler_detail

    b = _bougies([(100, 101, 99, 100), (102, 103, 101.5, 102.5), (102.5, 103, 102, 102.8)])
    detail = simuler_detail(b, Script({0: Entree(+1, stop=95)}), {}, _couts(), fermer_en_fin=False)
    assert detail.trades == []
    assert detail.position.entree_t == b["t"][1]
    assert detail.position.stop == 95
    assert detail.position.prix_entree == pytest.approx(102 + 0.2 + 0.1)


def test_simuler_detail_rend_l_entree_en_attente():
    from labo.moteur.execution import simuler_detail

    b = _bougies([(100, 101, 99, 100), (100, 101, 99, 100)])
    detail = simuler_detail(b, Script({1: Entree(-1, stop=105)}), {}, _couts(), fermer_en_fin=False)
    assert detail.position is None
    assert detail.en_attente == Entree(-1, stop=105)


def test_simuler_detail_n_entre_pas_avant_debut():
    from labo.moteur.execution import simuler_detail

    b = _bougies([(100, 101, 99, 100), (100, 101, 99, 100), (100, 101, 99, 100), (100, 101, 99, 100)])
    actions = {0: Entree(+1, stop=95), 2: Entree(+1, stop=95)}
    debut = b["t"][1] + pd.Timedelta(minutes=30)  # la bougie 1 clôt après, la bougie 0 avant
    actions = {0: Entree(+1, stop=95), 1: Entree(+1, stop=95)}
    detail = simuler_detail(b, Script(actions), {}, _couts(), debut=debut, fermer_en_fin=False)
    assert detail.position.entree_t == b["t"][2]  # la décision en 0 est ignorée, celle en 1 passe


def test_simuler_detail_ignore_decision_apres_index_mais_execute_stop():
    from labo.moteur.execution import simuler_detail

    # Décision entrée à la bougie 0 ; bougie 1 = séance courante (pas de décision) qui touche le stop.
    b = _bougies([(100, 101, 99, 100), (100.5, 101, 90, 91)])
    detail = simuler_detail(
        b,
        Script({0: Entree(+1, stop=95), 1: Entree(+1, stop=50)}),
        {},
        _couts(),
        fermer_en_fin=False,
        decisions_jusqua_index=0,
    )
    assert len(detail.trades) == 1
    assert detail.trades[0].sortie == "stop"
    assert detail.position is None

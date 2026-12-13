import json

import numpy as np
import pandas as pd

from labo.donnees.stockage import COLONNES
from labo.juge import coffre
from labo.moteur.couts import Couts
from labo.strategies.base import SORTIE, Entree, Strategie

COUTS = Couts({h: 0.0 for h in range(24)}, 0.0, 0.0, 0.0)
BARRE = {"version": 1, "compte": 10_000, "risque": 0.01, "trades_min": 5}


class Monte(Strategie):
    """Achète à plat, ressort à la clôture suivante ; stop loin."""

    id = "monte"
    description = "Stratégie de test."
    grille = {}

    def decider(self, bougies, params, en_position):
        if en_position:
            return SORTIE
        return Entree(+1, stop=bougies["c"].iloc[-1] - 50)


class Plante(Monte):
    def decider(self, bougies, params, en_position):
        raise ValueError("boum")


def _bougies(n=40):
    c = 2000 + np.arange(n, dtype=float)
    o = np.concatenate([[2000.0], c[:-1]])
    df = pd.DataFrame({"t": pd.date_range("2025-01-07 10:00", periods=n, freq="1h", tz="UTC"),
                       "o": o, "h": c + 0.5, "l": o - 0.5, "c": c})
    df["bid_c"] = np.nan
    df["ask_c"] = np.nan
    return df[COLONNES]


def test_coffre_ouvert_une_seule_fois_par_identite(tmp_path):
    chemin = tmp_path / "coffre.json"
    resultat = coffre.ouvrir("abc", _bougies(), Monte("1h"), {}, COUTS, BARRE, chemin=chemin)
    assert resultat["passe"] is True
    assert resultat["mesures"]["trades"] >= 5
    assert resultat["motif"]

    enregistre = json.loads(chemin.read_text(encoding="utf-8"))
    assert [e["identite"] for e in enregistre] == ["abc"]
    assert enregistre[0]["resultat"] == resultat
    assert enregistre[0]["ouvert_le"]

    assert coffre.ouvrir("abc", _bougies(), Monte("1h"), {}, COUTS, BARRE, chemin=chemin) is None
    assert coffre.MOTIF_DEJA_OUVERT == "coffre déjà ouvert pour cet essai"
    assert len(json.loads(chemin.read_text(encoding="utf-8"))) == 1


def test_coffre_refuse_trop_peu_de_trades_ou_strategie_qui_plante(tmp_path):
    chemin = tmp_path / "coffre.json"
    peu = coffre.ouvrir("peu", _bougies(6), Monte("1h"), {}, COUTS, BARRE, chemin=chemin)
    assert peu["passe"] is False
    assert peu["motif"] == "moins de 5 trades au coffre"

    plante = coffre.ouvrir("plante", _bougies(), Plante("1h"), {}, COUTS, BARRE, chemin=chemin)
    assert plante["passe"] is False
    assert plante["motif"].startswith("la stratégie a planté")
    assert [e["identite"] for e in json.loads(chemin.read_text(encoding="utf-8"))] == ["peu", "plante"]


def test_coffre_note_la_cle_et_applique_la_perte_max(tmp_path):
    chemin = tmp_path / "coffre.json"
    barre = {**BARRE, "perte_max_pct_coffre": 10}
    resultat = coffre.ouvrir("abc", _bougies(), Monte("1h"), {}, COUTS, barre, chemin=chemin, source="tradelocker")
    assert resultat["passe"] is True
    enregistre = json.loads(chemin.read_text(encoding="utf-8"))[0]
    assert (enregistre["strategie_id"], enregistre["params"], enregistre["source"]) == ("monte", {}, "tradelocker")

    pire = {**resultat, "mesures": {**resultat["mesures"], "perte_max_pct": 12.5}}
    rejuge = coffre.rejuger(pire, barre)
    assert rejuge["passe"] is False
    assert rejuge["motif"] == "perte max 12,5 % > 10 % au coffre"
    assert coffre.rejuger({"passe": False, "mesures": None, "motif": "plantée"}, barre)["motif"] == "plantée"


def test_coffre_refuse_gain_sous_plancher(tmp_path):
    chemin = tmp_path / "coffre.json"
    barre = {**BARRE, "resultat_min_usd": 10_000}
    resultat = coffre.ouvrir("mince", _bougies(), Monte("1h"), {}, COUTS, barre, chemin=chemin)
    assert resultat["passe"] is False
    assert resultat["mesures"]["resultat_usd"] > 0
    assert "USD au coffre" in resultat["motif"]
    assert "10000" in resultat["motif"].replace(" ", "")


def test_coffre_neuf_si_fenetre_change(tmp_path):
    """Même identité, nouvelles dates de coffre → réouverture (zones_coffre)."""
    chemin = tmp_path / "coffre.json"
    v4 = ["2025-12-29", "2026-12-09"]
    v5 = ["2025-12-29", "2026-12-12"]
    premier = coffre.ouvrir(
        "abc", _bougies(), Monte("1h"), {}, COUTS, BARRE, chemin=chemin, zones_coffre=v4
    )
    assert premier["passe"] is True
    assert coffre.ouvrir(
        "abc", _bougies(), Monte("1h"), {}, COUTS, BARRE, chemin=chemin, zones_coffre=v4
    ) is None

    second = coffre.ouvrir(
        "abc", _bougies(), Monte("1h"), {}, COUTS, BARRE, chemin=chemin, zones_coffre=v5
    )
    assert second is not None
    assert second["passe"] is True
    enregistre = json.loads(chemin.read_text(encoding="utf-8"))
    assert [e["zones_coffre"] for e in enregistre] == [v4, v5]
    assert coffre.resultat_enregistre(enregistre, "abc", v4) == premier
    assert coffre.resultat_enregistre(enregistre, "abc", v5) == second
    assert coffre.resultat_enregistre(enregistre, "abc", ["autre"]) is None

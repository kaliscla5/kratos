import json
from datetime import UTC, datetime
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from labo.donnees.stockage import COLONNES
from labo.moteur.couts import Couts
from labo.papier import suivre as module
from labo.papier.suivre import UNITE_PAPIER, suivre
from labo.strategies.base import SORTIE, Entree, Strategie

COUTS = Couts({h: 0.2 for h in range(24)}, 0.05, 0.0, 0.0, frais_ouverture=0.04)


def _journal(tmp_path: Path, **extra) -> Path:
    chemin = tmp_path / "labo" / "papier" / "journal.json"
    chemin.parent.mkdir(parents=True)
    chemin.write_text(json.dumps({
        "etat": "ouvert",
        "strategie_id": "script-1j",
        "params": {"x": 1},
        "ouvert_le": "2026-11-01",
        "mode": "papier",
        "live": False,
        "ordre_reel": False,
        "compte_usd": 10_000,
        "risque_par_trade": 0.01,
        "lignes": [],
        **extra,
    }), encoding="utf-8")
    return chemin


def _jours(prix, debut="2026-11-02 23:00"):
    """prix : liste de (o, h, l, c), une bougie par jour."""
    df = pd.DataFrame(prix, columns=["o", "h", "l", "c"], dtype=float)
    df.insert(0, "t", pd.date_range(debut, periods=len(prix), freq="1D", tz="UTC"))
    df["bid_c"] = np.nan
    df["ask_c"] = np.nan
    return df[COLONNES]


class Script(Strategie):
    id = "script-1j"
    description = "test"
    grille = {}
    actions: dict = {}

    def __init__(self, unite="1j"):
        super().__init__(unite)

    def decider(self, bougies, params, en_position):
        return self.actions.get(len(bougies) - 1)


@pytest.fixture
def brancher(monkeypatch):
    def faire(bougies, actions, decisions_jusqua_index=None):
        Script.actions = actions
        idx = len(bougies) - 1 if decisions_jusqua_index is None else decisions_jusqua_index
        monkeypatch.setattr(
            module,
            "_bougies_papier",
            lambda racine, maintenant: (bougies, idx if len(bougies) else None),
        )
        monkeypatch.setattr(module, "_couts", lambda racine: COUTS)
        monkeypatch.setattr(module, "catalogue", lambda: [Script()])
    return faire


def _lire(chemin):
    return json.loads(chemin.read_text(encoding="utf-8"))


def test_suivre_ignore_si_journal_ferme(tmp_path):
    chemin = tmp_path / "labo" / "papier" / "journal.json"
    chemin.parent.mkdir(parents=True)
    chemin.write_text(json.dumps({"etat": "fermé", "lignes": []}), encoding="utf-8")
    assert suivre(racine=tmp_path, journal_chemin=chemin)["etat"] == "ignore"


def test_stop_touche_dans_la_bougie_suivante_donne_une_perte(tmp_path, brancher):
    """Le cas du 4 décembre : vente, stop juste au-dessus, la bougie suivante monte au-delà du stop."""
    chemin = _journal(tmp_path)
    bougies = _jours([
        (3730, 3745, 3728, 3741.74),   # décision : vente, stop 3744,37
        (3741.74, 3754.12, 3727, 3733),  # le haut franchit le stop
        (3733, 3734, 3690, 3698),
        (3698, 3700, 3640, 3645.76),   # l'ancien suivi sortait ici « en gain »
    ])
    brancher(bougies, {0: Entree(-1, stop=3744.37), 3: SORTIE})
    out = suivre(racine=tmp_path, maintenant=datetime(2026, 12, 6, tzinfo=UTC), journal_chemin=chemin)
    assert out["lignes_ajoutees"] == 2
    entree, sortie = _lire(chemin)["lignes"]
    assert entree["evenement"] == "entree" and entree["unite"] == "1j"
    assert sortie["motif_sortie"] == "stop"
    assert sortie["resultat_usd"] < 0
    assert sortie["prix_ref"] >= 3744.37  # sortie au stop (au ask), pas au prix plus bas d'après
    assert sortie["couts_usd"] > 0
    assert sortie["ordre_reel"]["statut"] == "refusé"


def test_entree_a_l_ouverture_suivante_avec_couts(tmp_path, brancher):
    chemin = _journal(tmp_path)
    bougies = _jours([(100, 101, 99, 100), (102, 103, 101, 102.5), (102.5, 104, 102, 103.5)])
    brancher(bougies, {0: Entree(+1, stop=95), 1: SORTIE})
    suivre(racine=tmp_path, maintenant=datetime(2026, 12, 6, tzinfo=UTC), journal_chemin=chemin)
    entree, sortie = _lire(chemin)["lignes"]
    assert entree["prix_entree"] == pytest.approx(102 + 0.1 + 0.05)  # ouverture de t+1, ask, glissement
    assert sortie["prix_ref"] == pytest.approx(102.5 - 0.1 - 0.05)
    brut = (sortie["prix_ref"] - sortie["prix_entree"]) * sortie["onces"]
    assert sortie["resultat_usd"] < brut  # frais d'ouverture prélevés


def test_rien_avant_l_ouverture_du_journal(tmp_path, brancher):
    chemin = _journal(tmp_path, ouvert_le="2026-11-04")
    bougies = _jours([(100, 101, 99, 100)] * 5)  # bougies du 2 au 6 novembre, 23:00
    brancher(bougies, {0: Entree(+1, stop=95), 3: Entree(+1, stop=95)})
    suivre(racine=tmp_path, maintenant=datetime(2026, 12, 6, tzinfo=UTC), journal_chemin=chemin)
    journal = _lire(chemin)
    assert [ligne["evenement"] for ligne in journal["lignes"]] == ["entree"]
    assert journal["position"]["bougie_entree"].startswith("2026-11-06")


def test_position_ouverte_puis_fermee_sans_reecrire(tmp_path, brancher):
    chemin = _journal(tmp_path)
    debut = _jours([(100, 101, 99, 100), (100, 101, 99, 100.5), (100.5, 101, 100, 100.8)])
    brancher(debut, {0: Entree(+1, stop=95)})
    suivre(racine=tmp_path, maintenant=datetime(2026, 12, 6, tzinfo=UTC), journal_chemin=chemin)
    premier = _lire(chemin)
    assert premier["position"] is not None
    assert len(premier["lignes"]) == 1
    entree = premier["lignes"][0]

    suite = _jours([(100, 101, 99, 100), (100, 101, 99, 100.5), (100.5, 101, 100, 100.8), (100.8, 101, 90, 91)])
    brancher(suite, {0: Entree(+1, stop=95)})
    out = suivre(racine=tmp_path, maintenant=datetime(2026, 12, 7, tzinfo=UTC), journal_chemin=chemin)
    assert out["lignes_ajoutees"] == 1
    second = _lire(chemin)
    assert second["lignes"][0] == entree  # la ligne déjà écrite ne change pas
    assert second["lignes"][1]["motif_sortie"] == "stop"
    assert second["position"] is None

    again = suivre(racine=tmp_path, maintenant=datetime(2026, 12, 7, tzinfo=UTC), journal_chemin=chemin)
    assert again["lignes_ajoutees"] == 0
    assert _lire(chemin)["lignes"] == second["lignes"]


def test_ancien_suivi_1h_mis_de_cote(tmp_path, brancher):
    anciennes = [
        {"evenement": "entree", "unite": "1h", "bougie_t": "2026-12-04T00:00:00+00:00", "sens": -1, "prix_ref": 3741.74},
        {"evenement": "sortie", "unite": "1h", "bougie_t": "2026-12-04T05:00:00+00:00", "sens": -1, "prix_ref": 3645.76,
         "resultat_usd": 252.43},
    ]
    chemin = _journal(tmp_path, unite_papier="1h", lot_onces=2.63, lignes=anciennes,
                      position={"sens": 1, "prix_entree": 3784.53, "unite": "1h"})
    brancher(_jours([(100, 101, 99, 100)] * 3), {})
    suivre(racine=tmp_path, maintenant=datetime(2026, 12, 6, tzinfo=UTC), journal_chemin=chemin)
    journal = _lire(chemin)
    assert journal["lignes"] == []
    assert journal["position"] is None
    assert journal["unite_papier"] == "1j"
    assert "lot_onces" not in journal
    assert journal["archive_1h"]["lignes"] == anciennes
    assert journal["archive_1h"]["position"]["unite"] == "1h"
    assert "stop" in journal["archive_1h"]["motif"]


def test_journal_live_arrete(tmp_path):
    chemin = _journal(tmp_path, live=True)
    with pytest.raises(SystemExit, match="live"):
        suivre(racine=tmp_path, journal_chemin=chemin)


def test_strategie_suivie_est_celle_du_catalogue_dans_son_unite():
    from labo.strategies.catalogue import catalogue

    pausegain = [s for s in catalogue() if s.id == "pausegain-1j"]
    assert pausegain and pausegain[0].unite == UNITE_PAPIER == "1j"


def test_sortie_executee_a_l_ouverture_de_la_seance_courante(tmp_path, brancher):
    """Décision SORTIE sur la dernière close ; fill à l'open de la séance en cours."""
    chemin = _journal(tmp_path)
    bougies = _jours([
        (100, 101, 99, 100),
        (100, 101, 99, 100.5),
        (100.5, 101, 100, 100.8),  # séance courante (pas de décision dessus)
    ])
    brancher(bougies, {0: Entree(+1, stop=95), 1: SORTIE}, decisions_jusqua_index=1)
    out = suivre(racine=tmp_path, maintenant=datetime(2026, 12, 8, tzinfo=UTC), journal_chemin=chemin)
    assert out["lignes_ajoutees"] == 2
    assert out["seance_courante"].startswith("2026-11-04")
    assert out["derniere_bougie_fermee"].startswith("2026-11-03")
    journal = _lire(chemin)
    assert [l["evenement"] for l in journal["lignes"]] == ["entree", "sortie"]
    assert journal["lignes"][1]["motif_sortie"] == "strategie"
    assert journal["position"] is None


def test_mark_latent_sur_position_ouverte(tmp_path, brancher):
    """Sans nouvelle close : le mark spot met à jour le latent (mouvements visibles)."""
    chemin = _journal(tmp_path)
    bougies = _jours([(100, 101, 99, 100), (100, 101, 99, 100.5)])
    brancher(bougies, {0: Entree(-1, stop=110)}, decisions_jusqua_index=0)
    out = suivre(
        racine=tmp_path,
        maintenant=datetime(2026, 12, 6, tzinfo=UTC),
        journal_chemin=chemin,
        prix_mark=95.0,
    )
    assert out["position"] is not None
    pos = _lire(chemin)["position"]
    assert pos["prix_mark"] == 95.0
    assert pos["resultat_latent_usd"] is not None
    assert pos["resultat_latent_usd"] > 0  # short + prix bas
    assert "mark_horodatage" in pos

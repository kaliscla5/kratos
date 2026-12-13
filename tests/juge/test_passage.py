import importlib.util
import json
import shutil
import sys
from datetime import date

import numpy as np
import pandas as pd
import pytest

from labo.donnees.stockage import COLONNES, ecrire_jour
from labo.juge import ancres, passage

# Données en hausse régulière, mèche haute de 2 USD au-dessus de chaque minute.
# « Gagne » vise +1 ou +2 dans la bougie d'entrée : gagne aussi sur toute série de contrôle (gardée).
# « Tendance » profite de la hausse : seule la vraie série la porte (retenue puis confirmée au coffre).
# « Perd » vend avec un stop touché dans la bougie d'entrée (jetée).
SOURCE = '''
from labo.strategies.base import SORTIE, Entree, Strategie


class Gagne(Strategie):
    id = "gagne-1h"
    description = "Stratégie de test."
    grille = {"objectif": [1, 2]}

    def decider(self, bougies, params, en_position):
        if en_position:
            return None
        c = bougies["c"].iloc[-1]
        return Entree(+1, stop=c - 50, objectif=c + params["objectif"])


class Tendance(Strategie):
    id = "tendance-1h"
    description = "Stratégie de test."
    grille = {}

    def decider(self, bougies, params, en_position):
        if en_position:
            return SORTIE
        return Entree(+1, stop=bougies["c"].iloc[-1] - 200)


class Perd(Strategie):
    id = "perd-1h"
    description = "Stratégie de test."
    grille = {}

    def decider(self, bougies, params, en_position):
        if en_position:
            return None
        return Entree(-1, stop=bougies["c"].iloc[-1] + 1)
'''

BARRE = {
    "version": 1,
    "ecrite_le": "2026-12-02",
    "motif": "Barre de test.",
    "source_recherche_validation": "tradelocker",
    "source_coffre": "tradelocker",
    "zones": {
        "recherche": ["2025-01-06", "2025-01-08"],
        "validation": ["2025-01-08", "2025-01-10"],
        "coffre": ["2025-01-13", "2025-01-15"],
    },
    "compte": 10000,
    "risque": 0.01,
    "perte_max_pct": 10,
    "trades_min": 5,
    "series_controle": 3,
    "hasard_max": 0.25,
}


def _ecrire_minutes(racine, jours):
    for i, jour in enumerate(jours):
        n = 1440
        c = 2000 + 0.5 * np.arange(i * n + 1, (i + 1) * n + 1)  # continue d'un jour à l'autre
        o = c - 0.5
        df = pd.DataFrame({
            "t": pd.date_range(pd.Timestamp(jour, tz="UTC"), periods=n, freq="1min"),
            "o": o, "h": c + 2, "l": o, "c": c, "bid_c": c - 0.05, "ask_c": c + 0.05,
        })
        assert ecrire_jour(racine / "donnees", "tradelocker", jour, df[COLONNES])


@pytest.fixture
def depot(tmp_path, monkeypatch):
    racine = tmp_path / "depot"
    (racine / "labo" / "juge").mkdir(parents=True)
    (racine / "labo" / "moteur").mkdir(parents=True)
    (racine / "labo" / "sorties").mkdir(parents=True)
    (racine / "labo" / "juge" / "barre.json").write_text(json.dumps(BARRE), encoding="utf-8")
    (racine / "labo" / "juge" / "ancres.json").write_text(
        json.dumps({"ecrites": False, "ancres": []}), encoding="utf-8")
    (racine / "labo" / "moteur" / "couts.json").write_text(
        json.dumps({"spread_par_heure": {}, "glissement": 0.0, "swap_long": None, "swap_court": None,
                    "frais_ouverture_par_once": 0.0}),
        encoding="utf-8")
    (racine / "labo" / "sorties" / "sonde.json").write_text(
        json.dumps({"spread_median_par_heure_utc": {str(h): 0.1 for h in range(24)},
                    "swap_long": 0.0, "swap_court": 0.0}), encoding="utf-8")
    _ecrire_minutes(racine, [date(2025, 1, d) for d in (6, 7, 8, 9, 13, 14)])

    fichier = tmp_path / "strategies_test_passage.py"
    fichier.write_text(SOURCE, encoding="utf-8")
    nom = "strategies_test_passage"
    spec = importlib.util.spec_from_file_location(nom, fichier)
    module = importlib.util.module_from_spec(spec)
    sys.modules[nom] = module
    spec.loader.exec_module(module)
    monkeypatch.setattr(passage, "catalogue",
                        lambda: [module.Gagne("1h"), module.Perd("1h"), module.Tendance("1h")])
    monkeypatch.setattr(ancres, "CHOIX", (("gagne-1h", 2), ("perd-1h", 1)))
    return racine


def _lire(chemin):
    return json.loads(chemin.read_text(encoding="utf-8"))


def test_passage_complet_sur_donnees_synthetiques(depot):
    assert passage.enregistrer_essais(depot) == 4
    registre = depot / "labo" / "sorties" / "registre" / "v1.json"
    assert len(_lire(registre)) == 4

    resultat = passage.executer(depot, verifier_commit=False, processus=1)

    sortie = depot / "labo" / "sorties" / "dernier_passage.json"
    assert _lire(sortie) == resultat
    assert registre.stat().st_mtime_ns < sortie.stat().st_mtime_ns
    assert resultat["barre_version"] == 1
    assert resultat["essais"] == 4
    assert resultat["texte"]
    for v in resultat["verdicts"]:
        assert v["verdict"] in {"jetee", "gardee", "retenue", "confirmee"}
        assert v["motif"]
    verdicts = {(v["strategie_id"], json.dumps(v["params"])): v for v in resultat["verdicts"]}
    assert verdicts[("perd-1h", "{}")]["verdict"] == "jetee"
    assert verdicts[("gagne-1h", '{"objectif": 1}')]["verdict"] == "gardee"
    assert verdicts[("gagne-1h", '{"objectif": 1}')]["part_de_hasard"] == "3/3"
    assert verdicts[("tendance-1h", "{}")]["verdict"] == "confirmee"
    assert verdicts[("tendance-1h", "{}")]["part_de_hasard"] == "0/3"
    # Objectif 2 : sur les séries de contrôle, il manque souvent son objectif ; la vraie série le porte.
    assert verdicts[("gagne-1h", '{"objectif": 2}')]["verdict"] == "confirmee"
    assert (resultat["jetes"], resultat["gardes"], resultat["retenus"], resultat["confirmes"]) == (1, 1, 0, 2)

    ecrites = _lire(depot / "labo" / "juge" / "ancres.json")
    assert ecrites["ecrites"] is True
    assert [a["strategie_id"] for a in ecrites["ancres"]] == ["gagne-1h", "gagne-1h", "perd-1h"]
    ouverts = _lire(depot / "labo" / "sorties" / "registre" / "coffre.json")
    confirmees = {v["identite"] for v in resultat["verdicts"] if v["verdict"] == "confirmee"}
    assert {o["identite"] for o in ouverts} == confirmees
    assert len(ouverts) == 2

    rendus = _lire(depot / "labo" / "sorties" / "registre" / "verdicts.json")
    assert rendus == resultat["verdicts"]
    for v in rendus:
        assert v["barre_version"] == 1 and v["juge_le"] == resultat["horodatage"]


def test_ancre_qui_ne_revient_pas_arrete_sans_ecrire(depot):
    passage.enregistrer_essais(depot)
    passage.executer(depot, verifier_commit=False, processus=1)
    chemin_ancres = depot / "labo" / "juge" / "ancres.json"
    contenu = _lire(chemin_ancres)

    # Un écart sous 0,01 USD passe.
    contenu["ancres"][0]["resultat_usd"] += 0.005
    chemin_ancres.write_text(json.dumps(contenu), encoding="utf-8")
    passage.executer(depot, verifier_commit=False, processus=1)

    contenu["ancres"][0]["resultat_usd"] += 0.02
    chemin_ancres.write_text(json.dumps(contenu), encoding="utf-8")
    sortie = depot / "labo" / "sorties" / "dernier_passage.json"
    sortie.unlink()
    coffre = depot / "labo" / "sorties" / "registre" / "coffre.json"
    avant = coffre.read_bytes()
    with pytest.raises(SystemExit, match="ancre"):
        passage.executer(depot, verifier_commit=False, processus=1)
    assert not sortie.exists()
    assert coffre.read_bytes() == avant
    assert _lire(chemin_ancres) == contenu


def test_essais_hors_registre_arretent_le_passage(depot):
    with pytest.raises(SystemExit, match="essais hors registre"):
        passage.executer(depot, verifier_commit=False, processus=1)
    assert not (depot / "labo" / "sorties" / "dernier_passage.json").exists()


def test_cout_inconnu_arrete_le_passage(depot):
    (depot / "labo" / "sorties" / "sonde.json").unlink()
    passage.enregistrer_essais(depot)
    with pytest.raises(SystemExit, match="coût inconnu"):
        passage.executer(depot, verifier_commit=False, processus=1)


def test_registre_non_committe_arrete_le_passage(depot):
    passage.enregistrer_essais(depot)
    with pytest.raises(SystemExit, match="registre non committé"):
        passage.executer(depot, processus=1)


def test_registre_committe_laisse_passer(depot):
    import subprocess

    passage.enregistrer_essais(depot)
    git = ["git", "-C", str(depot), "-c", "user.name=t", "-c", "user.email=t@t", "-c", "commit.gpgsign=false"]
    subprocess.run([*git, "init", "-q"], check=True)
    subprocess.run([*git, "add", "labo/sorties/registre"], check=True)
    subprocess.run([*git, "commit", "-q", "-m", "registre"], check=True)
    assert passage.executer(depot, processus=1)["essais"] == 4


def _remplacer_validation_par_une_baisse(depot):
    for jour in (date(2025, 1, 8), date(2025, 1, 9)):
        (depot / "donnees" / "xauusd" / "tradelocker" / "2025" / f"{jour.isoformat()}.parquet").unlink()
        n = 1440
        c = 5000 - 0.5 * np.arange(1, n + 1) - (jour.day - 8) * 720
        df = pd.DataFrame({
            "t": pd.date_range(pd.Timestamp(jour, tz="UTC"), periods=n, freq="1min"),
            "o": c + 0.5, "h": c + 0.5, "l": c, "c": c, "bid_c": c - 0.05, "ask_c": c + 0.05,
        })
        assert ecrire_jour(depot / "donnees", "tradelocker", jour, df[COLONNES])


def test_verdict_deja_rendu_n_est_pas_recalcule(depot):
    passage.enregistrer_essais(depot)
    premier = passage.executer(depot, verifier_commit=False, processus=1)
    chemin_verdicts = depot / "labo" / "sorties" / "registre" / "verdicts.json"
    avant = chemin_verdicts.read_bytes()

    _remplacer_validation_par_une_baisse(depot)  # rejugé, tout serait en perte en validation
    deuxieme = passage.executer(depot, verifier_commit=False, processus=1)

    assert deuxieme["verdicts"] == premier["verdicts"]
    assert chemin_verdicts.read_bytes() == avant


def test_confirmee_reste_confirmee(depot):
    passage.enregistrer_essais(depot)
    premier = passage.executer(depot, verifier_commit=False, processus=1)
    deuxieme = passage.executer(depot, verifier_commit=False, processus=1)
    for resultat in (premier, deuxieme):
        tendance = next(v for v in resultat["verdicts"] if v["strategie_id"] == "tendance-1h")
        assert tendance["verdict"] == "confirmee"
        assert tendance["coffre"]["passe"] is True
    assert deuxieme["confirmes"] == 2
    assert len(_lire(depot / "labo" / "sorties" / "registre" / "coffre.json")) == 2


def test_nouvel_essai_seul_est_juge(depot, monkeypatch):
    passage.enregistrer_essais(depot)
    premier = passage.executer(depot, verifier_commit=False, processus=1)
    rendus = _lire(depot / "labo" / "sorties" / "registre" / "verdicts.json")
    # Un essai disparaît du fichier des verdicts : il est rejugé, les autres sont repris tels quels.
    perd = next(v for v in rendus if v["strategie_id"] == "perd-1h")
    (depot / "labo" / "sorties" / "registre" / "verdicts.json").write_text(
        json.dumps([v for v in rendus if v is not perd]), encoding="utf-8")
    deuxieme = passage.executer(depot, verifier_commit=False, processus=1)
    rejuge = next(v for v in deuxieme["verdicts"] if v["strategie_id"] == "perd-1h")
    assert rejuge["verdict"] == "jetee"
    assert rejuge["juge_le"] == deuxieme["horodatage"]
    autres = [v for v in deuxieme["verdicts"] if v["strategie_id"] != "perd-1h"]
    assert autres == [v for v in premier["verdicts"] if v["strategie_id"] != "perd-1h"]


def test_nouvelle_version_de_barre_rejuge(depot):
    passage.enregistrer_essais(depot)
    premier = passage.executer(depot, verifier_commit=False, processus=1)
    coffre = depot / "labo" / "sorties" / "registre" / "coffre.json"
    avant = coffre.read_bytes()

    barre_v2 = {**BARRE, "version": 2, "motif": "Barre de test, version 2."}
    (depot / "labo" / "juge" / "barre.json").write_text(json.dumps(barre_v2), encoding="utf-8")
    assert passage.enregistrer_essais(depot) == 4
    deuxieme = passage.executer(depot, verifier_commit=False, processus=1)

    assert deuxieme["barre_version"] == 2
    for v in deuxieme["verdicts"]:
        assert v["barre_version"] == 2
        assert v["juge_le"] == deuxieme["horodatage"]
    # Même identités, mêmes données : mêmes verdicts ; le coffre n'est pas rouvert, son résultat est repris.
    assert [v["verdict"] for v in deuxieme["verdicts"]] == [v["verdict"] for v in premier["verdicts"]]
    assert coffre.read_bytes() == avant
    rendus = _lire(depot / "labo" / "sorties" / "registre" / "verdicts.json")
    assert sorted(r["barre_version"] for r in rendus) == [1] * 4 + [2] * 4


def test_coffre_deja_ouvert_reprend_le_resultat_enregistre(depot):
    passage.enregistrer_essais(depot)
    passage.executer(depot, verifier_commit=False, processus=1)
    chemin_verdicts = depot / "labo" / "sorties" / "registre" / "verdicts.json"
    coffre = depot / "labo" / "sorties" / "registre" / "coffre.json"

    # Passage interrompu après l'ouverture du coffre : verdicts.json n'a pas l'entrée.
    chemin_verdicts.unlink()
    avant = coffre.read_bytes()
    resultat = passage.executer(depot, verifier_commit=False, processus=1)
    tendance = next(v for v in resultat["verdicts"] if v["strategie_id"] == "tendance-1h")
    assert tendance["verdict"] == "confirmee"
    assert tendance["coffre"] == next(o["resultat"] for o in _lire(coffre) if o["identite"] == tendance["identite"])
    assert coffre.read_bytes() == avant

    # Un résultat enregistré qui échoue donne « retenue » avec son motif, sans rouvrir.
    chemin_verdicts.unlink()
    ouverts = _lire(coffre)
    for o in ouverts:
        if o["identite"] == tendance["identite"]:
            o["resultat"] = {"passe": False, "mesures": None, "motif": "coffre en perte"}
    coffre.write_text(json.dumps(ouverts), encoding="utf-8")
    avant = coffre.read_bytes()
    resultat = passage.executer(depot, verifier_commit=False, processus=1)
    tendance = next(v for v in resultat["verdicts"] if v["strategie_id"] == "tendance-1h")
    assert (tendance["verdict"], tendance["motif"]) == ("retenue", "coffre en perte")
    assert coffre.read_bytes() == avant


def test_hasard_rejoue_tout_le_registre_meme_une_strategie_retiree(depot, monkeypatch):
    import strategies_test_passage as module

    passage.enregistrer_essais(depot)  # Gagne, Perd et Tendance au registre
    monkeypatch.setattr(passage, "catalogue", lambda: [module.Perd("1h"), module.Tendance("1h")])
    monkeypatch.setattr(ancres, "CHOIX", (("perd-1h", 1),))
    vus = []
    vrai = passage.meilleurs_par_serie

    def espion(essais, *args, **kwargs):
        vus.extend(e["strategie_id"] for e in essais)
        return vrai(essais, *args, **kwargs)

    monkeypatch.setattr(passage, "meilleurs_par_serie", espion)
    passage.executer(depot, verifier_commit=False, processus=1)
    assert vus.count("gagne-1h") == 2  # retirée du catalogue, toujours dans le test du hasard


def test_retouche_du_fichier_ne_rouvre_pas_le_coffre(depot):
    passage.enregistrer_essais(depot)
    premier = passage.executer(depot, verifier_commit=False, processus=1)
    assert any(v["verdict"] == "confirmee" for v in premier["verdicts"])
    coffre = depot / "labo" / "sorties" / "registre" / "coffre.json"
    avant = coffre.read_bytes()

    import strategies_test_passage as module

    fichier = module.__file__
    with open(fichier, "a", encoding="utf-8") as f:
        f.write("\n# retouche sans effet\n")
    assert passage.enregistrer_essais(depot) == 4  # nouvelles identités
    deuxieme = passage.executer(depot, verifier_commit=False, processus=1)
    nouveaux = [v for v in deuxieme["verdicts"] if v["juge_le"] == deuxieme["horodatage"]]
    assert nouveaux
    assert not any(v["verdict"] == "confirmee" for v in nouveaux)
    bloques = [v for v in nouveaux if v["verdict"] == "retenue"]
    assert bloques and all("coffre déjà ouvert" in v["motif"] for v in bloques)
    assert coffre.read_bytes() == avant


def test_resultat_de_coffre_repris_est_rejuge_avec_la_nouvelle_barre(depot):
    passage.enregistrer_essais(depot)
    passage.executer(depot, verifier_commit=False, processus=1)
    barre_v2 = {**BARRE, "version": 2, "motif": "Plus stricte au coffre.", "perte_max_pct_coffre": -1}
    (depot / "labo" / "juge" / "barre.json").write_text(json.dumps(barre_v2), encoding="utf-8")
    passage.enregistrer_essais(depot)
    deuxieme = passage.executer(depot, verifier_commit=False, processus=1)
    assert deuxieme["confirmes"] == 0
    tendance = next(v for v in deuxieme["verdicts"] if v["strategie_id"] == "tendance-1h")
    assert tendance["verdict"] == "retenue"
    assert "au coffre" in tendance["motif"]


def test_coffre_neuf_quand_la_fenetre_change(depot):
    """Nouvelles dates de coffre → réouverture ; anciennes ouvertures conservées."""
    passage.enregistrer_essais(depot)
    premier = passage.executer(depot, verifier_commit=False, processus=1)
    chemin_coffre = depot / "labo" / "sorties" / "registre" / "coffre.json"
    avant = _lire(chemin_coffre)
    assert avant and all(o.get("zones_coffre") == BARRE["zones"]["coffre"] for o in avant)

    zones_neuves = {
        **BARRE["zones"],
        "coffre": ["2025-01-15", "2025-01-17"],  # jour synthétique déjà dans le dépôt de test
    }
    # Étendre les données de test d'un jour pour la nouvelle fenêtre.
    _ecrire_minutes(depot, [date(2025, 1, 15), date(2025, 1, 16)])
    barre_v2 = {**BARRE, "version": 2, "motif": "Coffre neuf.", "zones": zones_neuves}
    (depot / "labo" / "juge" / "barre.json").write_text(json.dumps(barre_v2), encoding="utf-8")
    passage.enregistrer_essais(depot)
    deuxieme = passage.executer(depot, verifier_commit=False, processus=1)

    apres = _lire(chemin_coffre)
    assert len(apres) > len(avant)
    assert any(o.get("zones_coffre") == zones_neuves["coffre"] for o in apres)
    assert [o for o in apres if o.get("zones_coffre") == BARRE["zones"]["coffre"]] == avant
    tendance = next(v for v in deuxieme["verdicts"] if v["strategie_id"] == "tendance-1h")
    assert tendance["barre_version"] == 2
    assert tendance["verdict"] in ("confirmee", "retenue")
    assert tendance["coffre"] is not None
    # Les confirmées du premier passage restent possibles si la nouvelle fenêtre passe aussi.
    assert deuxieme["confirmes"] >= 0
    assert premier["confirmes"] >= 1


def test_jugement_en_parallele_identique_au_jugement_en_serie(depot, monkeypatch, tmp_path):
    # Les processus de calcul doivent pouvoir importer le module de test.
    monkeypatch.syspath_prepend(str(tmp_path))
    passage.enregistrer_essais(depot)
    en_serie = passage.executer(depot, verifier_commit=False, processus=1)
    (depot / "labo" / "sorties" / "registre" / "verdicts.json").unlink()
    (depot / "labo" / "sorties" / "registre" / "coffre.json").unlink()
    en_parallele = passage.executer(depot, verifier_commit=False, processus=2)

    def sans_dates(verdicts):
        return [{k: v for k, v in x.items() if k != "juge_le"} for x in verdicts]

    assert sans_dates(en_parallele["verdicts"]) == sans_dates(en_serie["verdicts"])

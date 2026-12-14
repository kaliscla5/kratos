import json
from pathlib import Path

from labo.decisions.appliquer import appliquer
from labo.decisions.ecrire_reponse import ecrire


def _decision(tmp: Path, statut="en_attente", reponse=None):
    dossier = tmp / "labo" / "decisions"
    dossier.mkdir(parents=True)
    (dossier / "suivi-papier.json").write_text(json.dumps({
        "id": "suivi-papier",
        "question": "Suivre pausegain-1j ?",
        "statut": statut,
        "reponse": reponse,
        "strategie_id": "pausegain-1j",
        "params": {"pause": 4, "amplitude": 1.7, "tenue": 6},
        "date": "2026-12-02",
    }), encoding="utf-8")


def test_oui_ouvre_le_journal(tmp_path):
    _decision(tmp_path, "prise", "oui")
    resume = appliquer(tmp_path)
    assert resume["etat"] == "ouvert"
    journal = json.loads((tmp_path / "labo" / "papier" / "journal.json").read_text(encoding="utf-8"))
    assert journal["strategie_id"] == "pausegain-1j"
    assert journal["params"]["amplitude"] == 1.7
    assert journal["live"] is False
    assert journal["ordre_reel"] is False
    assert journal["lignes"] == []


def test_non_ferme_le_journal(tmp_path):
    _decision(tmp_path, "prise", "non")
    resume = appliquer(tmp_path)
    assert resume["etat"] == "fermé"
    journal = json.loads((tmp_path / "labo" / "papier" / "journal.json").read_text(encoding="utf-8"))
    assert journal["etat"] == "fermé"


def test_ecrire_reponse_oui(tmp_path):
    _decision(tmp_path)
    out = ecrire("suivi-papier", "oui", tmp_path)
    assert out["decision"]["statut"] == "prise"
    assert out["decision"]["reponse"] == "oui"
    assert out["journal"]["etat"] == "ouvert"

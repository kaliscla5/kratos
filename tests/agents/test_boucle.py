"""Boucle agents : enchaînement soft-fail, pas d'ordre / pas de live."""

import json
from datetime import UTC, datetime
from pathlib import Path

from labo.agents.boucle import enchainer

MAINTENANT = datetime(2026, 12, 9, 10, 0, tzinfo=UTC)


def _ecrire(chemin: Path, contenu) -> None:
    chemin.parent.mkdir(parents=True, exist_ok=True)
    if isinstance(contenu, (dict, list)):
        chemin.write_text(json.dumps(contenu, ensure_ascii=False), encoding="utf-8")
    else:
        chemin.write_text(str(contenu), encoding="utf-8")


def _depot(tmp_path: Path) -> Path:
    (tmp_path / "labo" / "strategies").mkdir(parents=True)
    (tmp_path / "labo" / "strategies" / "CONTRAT.md").write_text(
        "# contrat\nUne seule hypothèse.\n", encoding="utf-8"
    )
    sources = tmp_path / "labo" / "agents" / "sources"
    sources.mkdir(parents=True)
    (sources / "note-tenue.md").write_text(
        "# Note\n\n- Une tenue trop longue laisse filer la plus mauvaise descente\n"
        "- Filtrer les séances calmes évite d'empiler les petites pertes\n",
        encoding="utf-8",
    )
    passage = {
        "horodatage": "2026-12-09T09:00:00+00:00",
        "prochaines": [
            {
                "strategie_id": "pause-1j",
                "identite": "abc",
                "params": {"amplitude": 1.5, "pause": 3, "tenue": 3},
                "motif": "perte max 10,6 % > 10 % en recherche",
                "suggestion": (
                    "Variante de pause : stop plus près ou moins de trades "
                    "pour tenir la perte max en recherche."
                ),
            }
        ],
        "verdicts": [],
    }
    _ecrire(tmp_path / "labo" / "sorties" / "dernier_passage.json", passage)
    _ecrire(tmp_path / "labo" / "sorties" / "registre" / "sources_vues.json", [])
    return tmp_path


def test_boucle_sans_web_produit_proposition(tmp_path):
    racine = _depot(tmp_path)
    rapport = enchainer(racine, web=False, maintenant=MAINTENANT)
    assert rapport["ordre"] is False and rapport["live"] is False
    assert rapport["web"] is False
    assert rapport["faiseur"] is not None
    assert rapport["faiseur"]["delta_grille"] == {"tenue": 4}
    assert rapport["lecteur"] is not None
    assert rapport["resumeur"] is not None
    prop = json.loads((racine / "labo" / "sorties" / "proposition.json").read_text(encoding="utf-8"))
    assert prop["live"] is False and prop["ordre"] is False


def test_boucle_soft_si_rien_inédit(tmp_path):
    racine = _depot(tmp_path)
    params = {"amplitude": 1.5, "pause": 3, "tenue": 3}
    juges = [
        {"strategie_id": "pause-1j", "params": {**params, "tenue": t}, "verdict": "jetee"}
        for t in (4, 5, 6, 7, 8, 13)
    ] + [
        {"strategie_id": "pause-1j", "params": {**params, "pause": p}, "verdict": "jetee"}
        for p in (4, 5, 10, 20)
    ] + [
        {"strategie_id": "pause-1j", "params": {**params, "amplitude": a}, "verdict": "jetee"}
        for a in (1.6, 1.7, 1.8, 1.85, 1.9, 1.95, 2.0, 2.1, 2.2)
    ]
    passage = json.loads(
        (racine / "labo" / "sorties" / "dernier_passage.json").read_text(encoding="utf-8")
    )
    passage["verdicts"] = juges
    _ecrire(racine / "labo" / "sorties" / "dernier_passage.json", passage)
    rapport = enchainer(racine, web=False, maintenant=MAINTENANT)
    assert rapport["faiseur"] is None
    assert any(s.startswith("faiseur:") for s in rapport["soft"])
    assert rapport["ordre"] is False

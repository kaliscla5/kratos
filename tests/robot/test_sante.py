import json
from datetime import UTC, datetime
from pathlib import Path

from labo.robot.ordre_reel import INTERRUPTEUR
from labo.robot.sante import BATTEMENT_MAX_S, DONNEES_MAX_S, evaluer_depot, evaluer_sante


SEANCE = datetime(2026, 12, 16, 15, 0, tzinfo=UTC)  # mercredi, séance ouverte
WEEKEND = datetime(2026, 12, 19, 15, 0, tzinfo=UTC)  # samedi, fermé


def test_interrupteur_reste_eteint_pour_sante():
    assert INTERRUPTEUR is False


def test_battement_frais_et_bougie_recente_ok():
    sante = evaluer_sante(
        {"horodatage": "2026-12-16T14:55:00+00:00", "live": False, "ordre_reel": False},
        {"dernier_cours": {"t": "2026-12-16T14:50:00+00:00", "c": 3600.0}},
        SEANCE,
    )
    assert sante["ok"] is True
    assert sante["battement_stale"] is False
    assert sante["donnees_stale"] is False
    assert sante["seance_ouverte"] is True
    assert sante["alertes"] == []
    assert sante["live"] is False


def test_battement_absent_ou_trop_vieux():
    vieux = evaluer_sante(
        {"horodatage": "2026-12-16T14:00:00+00:00"},
        {"dernier_cours": {"t": "2026-12-16T14:50:00+00:00", "c": 3600.0}},
        SEANCE,
    )
    assert vieux["battement_stale"] is True
    assert vieux["battement_age_s"] > BATTEMENT_MAX_S
    assert any(a["code"] == "battement_stale" for a in vieux["alertes"])

    absent = evaluer_sante({}, {"dernier_cours": {"t": "2026-12-16T14:50:00+00:00"}}, SEANCE)
    assert absent["battement_stale"] is True
    assert any(a["code"] == "battement_stale" for a in absent["alertes"])


def test_donnees_stale_seulement_en_seance():
    donnees = {"dernier_cours": {"t": "2026-12-16T10:00:00+00:00", "c": 3600.0}}
    robot = {"horodatage": "2026-12-16T14:55:00+00:00"}
    seance = evaluer_sante(robot, donnees, SEANCE)
    assert seance["donnees_age_s"] > DONNEES_MAX_S
    assert seance["donnees_stale"] is True
    assert any(a["code"] == "donnees_stale" for a in seance["alertes"])

    weekend = evaluer_sante(
        {"horodatage": "2026-12-19T14:55:00+00:00"},
        {"dernier_cours": {"t": "2026-12-18T21:59:00+00:00", "c": 3657.83}},
        WEEKEND,
    )
    assert weekend["seance_ouverte"] is False
    assert weekend["donnees_stale"] is False
    assert weekend["ok"] is True


def test_donnees_stale_faux_un_jour_ferie():
    # 25 déc. 2026 15:00 NY : férié. Cours du 24 déc. 13:44 NY, plus de 3 h.
    ferie = evaluer_sante(
        {"horodatage": "2026-12-25T19:55:00+00:00"},
        {"dernier_cours": {"t": "2026-12-24T18:44:00+00:00", "c": 3636.57}},
        datetime(2026, 12, 25, 20, 0, tzinfo=UTC),
    )
    assert ferie["donnees_age_s"] > DONNEES_MAX_S
    assert ferie["seance_ouverte"] is False
    assert ferie["donnees_stale"] is False
    assert ferie["ok"] is True


def test_live_allume_alerte():
    sante = evaluer_sante(
        {
            "horodatage": "2026-12-16T14:55:00+00:00",
            "live": True,
            "ordre_reel": False,
        },
        {"dernier_cours": {"t": "2026-12-16T14:50:00+00:00", "c": 3600.0}},
        SEANCE,
    )
    assert sante["ok"] is False
    assert any(a["code"] == "live_allume" for a in sante["alertes"])
    assert sante["live"] is False  # le diagnostic n'allume rien


def test_evaluer_depot_sans_robot_en_marche(tmp_path):
    (tmp_path / "labo" / "sorties").mkdir(parents=True)
    (tmp_path / "labo" / "robot").mkdir(parents=True)
    (tmp_path / "labo" / "sorties" / "donnees.json").write_text(json.dumps({
        "dernier_cours": {"t": "2026-12-16T14:50:00+00:00", "c": 3600.0},
    }), encoding="utf-8")
    (tmp_path / "labo" / "robot" / "config.json").write_text(json.dumps({
        "mode": "demo", "etat": "prepare", "live": False, "ordre_reel": False,
    }), encoding="utf-8")
    sante = evaluer_depot(tmp_path, SEANCE)
    assert sante["battement_stale"] is False
    assert sante["ok"] is True


def test_workflow_robot_n_annule_plus_le_run_en_cours():
    yml = Path(__file__).resolve().parents[2] / ".github" / "workflows" / "robot-demo.yml"
    texte = yml.read_text(encoding="utf-8")
    assert "cancel-in-progress: false" in texte
    assert "cancel-in-progress: true" not in texte
    assert "runs-on: ubuntu-latest" in texte
    assert "if: ${{ !cancelled() }}" in texte
    veille = Path(__file__).resolve().parents[2] / ".github" / "workflows" / "veille-robot.yml"
    assert "python -m labo.robot.sante" in veille.read_text(encoding="utf-8")

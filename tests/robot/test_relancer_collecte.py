import importlib.util
from datetime import datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

NY = ZoneInfo("America/New_York")
RACINE = Path(__file__).resolve().parents[2]


def _mod():
    chemin = RACINE / ".github" / "scripts" / "relancer-collecte.py"
    spec = importlib.util.spec_from_file_location("relancer_collecte", chemin)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


SEANCE = datetime(2026, 12, 28, 15, 0, tzinfo=NY)
WEEKEND = datetime(2026, 12, 26, 15, 0, tzinfo=NY)
PAUSE = datetime(2026, 12, 28, 17, 30, tzinfo=NY)
FERIE = datetime(2026, 12, 25, 15, 0, tzinfo=NY)
REOUVERTURE = datetime(2026, 12, 27, 18, 0, tzinfo=NY)


def test_pas_de_dispatch_si_run_en_file_ou_en_cours():
    mod = _mod()
    assert mod.doit_dispatcher_collecte([{"databaseId": 1, "status": "queued"}], SEANCE) is False
    assert mod.doit_dispatcher_collecte([{"databaseId": 2, "status": "in_progress"}], SEANCE) is False
    assert mod.doit_dispatcher_collecte([{"databaseId": 3, "status": "pending"}], SEANCE) is False
    assert mod.doit_dispatcher_collecte(
        [
            {"databaseId": 4, "status": "completed"},
            {"databaseId": 5, "status": "in_progress"},
        ],
        SEANCE,
    ) is False


def test_dispatch_si_aucun_run_actif_en_seance():
    mod = _mod()
    assert mod.doit_dispatcher_collecte([], SEANCE) is True
    assert mod.doit_dispatcher_collecte([{"databaseId": 9, "status": "completed"}], SEANCE) is True
    assert mod.doit_dispatcher_collecte([{"databaseId": 8, "status": "COMPLETED"}], SEANCE) is True
    assert mod.doit_dispatcher_collecte([], REOUVERTURE) is True


def test_pas_de_dispatch_hors_seance():
    mod = _mod()
    assert mod.seance_or_ouverte(SEANCE) is True
    assert mod.seance_or_ouverte(WEEKEND) is False
    assert mod.seance_or_ouverte(PAUSE) is False
    assert mod.seance_or_ouverte(FERIE) is False
    assert mod.doit_dispatcher_collecte([], WEEKEND) is False
    assert mod.doit_dispatcher_collecte([], PAUSE) is False
    assert mod.doit_dispatcher_collecte([], FERIE) is False
    assert mod.doit_dispatcher_collecte(
        [{"databaseId": 1, "status": "completed"}],
        datetime(2026, 12, 28, 22, 30, tzinfo=timezone.utc),
    ) is False


def test_reutilise_le_garde_de_la_veille():
    mod = _mod()
    assert mod.WORKFLOW == "donnees.yml"
    assert mod.VEILLE.WORKFLOW == "veille-robot.yml"
    assert mod.VEILLE.doit_dispatcher([]) is True
    assert mod.VEILLE.ACTIFS == {"queued", "in_progress", "pending", "waiting", "requested"}


def test_cron_github_reste_le_filet():
    yml = RACINE / ".github" / "workflows" / "donnees.yml"
    texte = yml.read_text(encoding="utf-8")
    assert 'cron: "35 0 * * *"' in texte
    assert 'cron: "20 * * * 1-5"' in texte
    assert "workflow_dispatch:" in texte
    assert "python -m labo.donnees.collecter" in texte


def test_main_hors_seance_ne_liste_pas(monkeypatch):
    mod = _mod()
    monkeypatch.setattr(mod, "seance_or_ouverte", lambda moment=None: False)

    def boom(*_a, **_k):
        raise AssertionError("hors seance : pas de liste gh")

    monkeypatch.setattr(mod.VEILLE, "lister_runs", boom)
    monkeypatch.setattr(mod.VEILLE, "dispatcher", boom)
    assert mod.main([]) == 0


def test_main_saute_si_run_actif(monkeypatch, capsys):
    mod = _mod()
    monkeypatch.setattr(mod, "seance_or_ouverte", lambda moment=None: True)
    monkeypatch.setattr(
        mod.VEILLE,
        "lister_runs",
        lambda repo, workflow=None: [{"databaseId": 67, "status": "queued"}],
    )

    def boom(*_a, **_k):
        raise AssertionError("run deja actif : pas de dispatch")

    monkeypatch.setattr(mod.VEILLE, "dispatcher", boom)
    assert mod.main([]) == 0
    assert "deja en file ou en cours (67)" in capsys.readouterr().out


def test_installeur_collecte_a_cote_de_la_veille():
    installeur = (RACINE / ".github" / "scripts" / "installer-planificateur-collecte.ps1").read_text(
        encoding="utf-8"
    )
    planifier = (RACINE / ".github" / "scripts" / "planifier-collecte.ps1").read_text(encoding="utf-8")
    veille = (RACINE / ".github" / "scripts" / "installer-planificateur-veille.ps1").read_text(
        encoding="utf-8"
    )
    assert "KratosCollecteDonnees1h" in installeur
    assert "KratosVeilleRobot15min" in veille
    assert "relancer-collecte.py" in planifier
    assert "New-TimeSpan -Hours 1" in installeur

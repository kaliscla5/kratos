import importlib.util
from pathlib import Path


def _mod():
    chemin = Path(__file__).resolve().parents[2] / ".github" / "scripts" / "relancer-veille.py"
    spec = importlib.util.spec_from_file_location("relancer_veille", chemin)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_pas_de_dispatch_si_run_en_file_ou_en_cours():
    mod = _mod()
    assert mod.doit_dispatcher([{"databaseId": 1, "status": "queued"}]) is False
    assert mod.doit_dispatcher([{"databaseId": 2, "status": "in_progress"}]) is False
    assert mod.doit_dispatcher([{"databaseId": 3, "status": "pending"}]) is False
    assert mod.doit_dispatcher(
        [
            {"databaseId": 4, "status": "completed"},
            {"databaseId": 5, "status": "in_progress"},
        ]
    ) is False


def test_dispatch_si_aucun_run_actif():
    mod = _mod()
    assert mod.doit_dispatcher([]) is True
    assert mod.doit_dispatcher([{"databaseId": 9, "status": "completed"}]) is True
    assert mod.doit_dispatcher([{"databaseId": 8, "status": "COMPLETED"}]) is True


def test_cron_github_reste_le_filet():
    yml = Path(__file__).resolve().parents[2] / ".github" / "workflows" / "veille-robot.yml"
    texte = yml.read_text(encoding="utf-8")
    assert 'cron: "*/15 * * * *"' in texte
    assert "workflow_dispatch:" in texte
    assert "python -m labo.robot.sante" in texte

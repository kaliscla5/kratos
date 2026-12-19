import importlib.util
from pathlib import Path


def _mod():
    chemin = Path(__file__).resolve().parents[2] / ".github" / "scripts" / "relancer-robot.py"
    spec = importlib.util.spec_from_file_location("relancer_robot", chemin)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_pas_de_relance_si_autre_run_actif():
    mod = _mod()
    runs = [
        {"id": 10, "status": "in_progress"},
        {"id": 11, "status": "queued"},
    ]
    assert mod.doit_relancer(runs, "10") is False
    assert mod.doit_relancer(runs, "11") is False


def test_relance_si_seul_le_run_courant_tourne():
    mod = _mod()
    runs = [
        {"id": 10, "status": "in_progress"},
        {"id": 9, "status": "completed"},
    ]
    assert mod.doit_relancer(runs, "10") is True
    assert mod.doit_relancer([], "10") is True

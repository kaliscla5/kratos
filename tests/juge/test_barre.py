import json

import pytest

from labo.juge import barre


def test_barre_initiale_copiee_de_la_spec():
    contenu = json.loads(barre.CHEMIN_BARRE.read_text(encoding="utf-8"))
    assert contenu["version"] == 4
    assert contenu["perte_max_pct_coffre"] == 9
    assert contenu["compte"] == 10_000
    assert contenu["risque"] == 0.01
    assert contenu["perte_max_pct"] == 9
    assert contenu["trades_min"] == 40
    assert contenu["series_controle"] == 100
    assert contenu["hasard_max"] == 0.15
    assert contenu["resultat_min_usd"] == 100
    assert contenu["zones"] == {
        "recherche": ["2023-03-02", "2025-01-19"],
        "validation": ["2025-01-19", "2025-12-29"],
        "coffre": ["2025-12-29", "2026-12-09"],
    }
    for champ in ("ecrite_le", "motif", "source_recherche_validation", "source_coffre"):
        assert contenu[champ]


def test_barre_sans_zones_arrete_le_passage(tmp_path):
    chemin = tmp_path / "barre.json"
    chemin.write_text(json.dumps({"version": 1, "zones": None}), encoding="utf-8")
    with pytest.raises(SystemExit, match="barre non écrite : zones absentes"):
        barre.charger_barre(chemin)
    ecrite = {"version": 2, "zones": {"recherche": ["2024-01-01", "2024-06-30"]}}
    chemin.write_text(json.dumps(ecrite), encoding="utf-8")
    assert barre.charger_barre(chemin) == ecrite
    # Zones écrites : la version est archivée à côté, dans barres/.
    assert json.loads((tmp_path / "barres" / "v2.json").read_text(encoding="utf-8")) == ecrite
    assert barre.charger_barre(chemin) == ecrite


def test_barre_modifiee_sans_nouvelle_version_refusee(tmp_path):
    chemin = tmp_path / "barre.json"
    ecrite = {"version": 2, "trades_min": 30, "zones": {"recherche": ["2024-01-01", "2024-06-30"]}}
    chemin.write_text(json.dumps(ecrite), encoding="utf-8")
    barre.charger_barre(chemin)
    chemin.write_text(json.dumps({**ecrite, "trades_min": 20}), encoding="utf-8")
    with pytest.raises(SystemExit, match="barre modifiée sans nouvelle version"):
        barre.charger_barre(chemin)


def test_archiver_ne_reecrit_jamais_une_version(tmp_path):
    v1 = {"version": 1, "zones": None}
    chemin = barre.archiver(v1, tmp_path)
    assert chemin == tmp_path / "v1.json"
    assert json.loads(chemin.read_text(encoding="utf-8")) == v1
    with pytest.raises(FileExistsError):
        barre.archiver({"version": 1, "zones": {}}, tmp_path)
    assert json.loads(chemin.read_text(encoding="utf-8")) == v1

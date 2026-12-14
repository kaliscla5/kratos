"""`.env.example` : noms seulement, pas de secrets."""

from __future__ import annotations

from pathlib import Path

RACINE = Path(__file__).resolve().parents[1]
ENV_EXAMPLE = RACINE / ".env.example"

REQUIS = (
    "XAI_API_KEY",
    "XAI_MODEL",
    "APINEX_API_KEY",
    "APINEX_MODEL",
    "APINEX_BASE_URL",
    "LLM_ROUTER",
    "ECLAIREUR_FAITS",
    "KRATOS_PAUSE_MATERIALISER",
    "FIRECRAWL_API_KEY",
    "KRATOS_RUNS_ON",
)


def test_env_example_liste_les_noms_sans_valeurs():
    assert ENV_EXAMPLE.is_file()
    texte = ENV_EXAMPLE.read_text(encoding="utf-8")
    for nom in REQUIS:
        assert f"{nom}=" in texte, nom
    # Aucune valeur après le = (placeholders vides seulement).
    for ligne in texte.splitlines():
        brut = ligne.strip()
        if not brut or brut.startswith("#"):
            continue
        assert "=" in brut, brut
        cle, _, val = brut.partition("=")
        assert cle.strip()
        assert val.strip() == "", f"valeur interdite pour {cle}: {val!r}"
        assert "sk-" not in brut.lower()
        assert "secret" not in val.lower()

"""Résumé LLM optionnel Éclaireur : soft-skip sans clé, mock HTTP avec clé."""

from __future__ import annotations

import io
import json
from datetime import UTC, datetime
from pathlib import Path
from urllib.error import HTTPError

import pytest

from labo.agents.eclaireur import explorer, valider_eclaireur
from labo.agents.eclaireur_llm import (
    APINEX_BASE_DEFAUT,
    APINEX_MODELE_DEFAUT,
    ENV_APINEX_CLE,
    ENV_CLE,
    ENV_PROVIDER,
    ENV_ROUTER,
    LlmRefuse,
    PROVIDER_APINEX,
    _nettoyer_resume,
    lire_url_chat,
    resumer_sources,
    valider_bloc_llm,
)

MAINTENANT = datetime(2026, 12, 9, 14, 0, tzinfo=UTC)


class _FausseReponse:
    def __init__(self, corps: dict, *, code: int = 200):
        self._brut = json.dumps(corps).encode("utf-8")
        self.status = code
        self.headers = {"Content-Type": "application/json"}

    def read(self, n: int = -1):  # noqa: ARG002
        return self._brut

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False


def _ouvre_ok(contenu: str):
    def _ouvrir(requete, timeout=None):  # noqa: ARG001
        assert "Authorization" in requete.headers
        assert requete.headers["Authorization"].startswith("Bearer ")
        return _FausseReponse({
            "choices": [{"message": {"content": contenu}}],
        })

    return _ouvrir


def _ouvre_http_erreur(code: int = 401):
    def _ouvrir(requete, timeout=None):  # noqa: ARG001
        raise HTTPError(
            requete.full_url if hasattr(requete, "full_url") else "https://api.x.ai/v1/chat/completions",
            code,
            "unauthorized",
            hdrs=None,
            fp=io.BytesIO(b'{"error":"nope"}'),
        )

    return _ouvrir


def test_skip_sans_cle():
    out = resumer_sources(
        [{"chemin": "a.md", "titre": "Idee calme", "empreinte": "a" * 32}],
        environ={},
    )
    assert out["etat"] == "skip"
    assert out["resume"] is None
    assert ENV_CLE in out["motif"]
    assert out.get("provider") == "xai"
    assert out.get("cle_env") == ENV_CLE


def test_skip_cle_vide():
    out = resumer_sources(
        [{"chemin": "a.md", "titre": "Idee calme", "empreinte": "a" * 32}],
        environ={ENV_CLE: "   "},
    )
    assert out["etat"] == "skip"
    assert out["resume"] is None
    assert out.get("provider") == "xai"
    assert out.get("cle_env") == ENV_CLE


def test_skip_cle_ok_sans_nouvelles():
    """Clé présente + rien à résumer : motif distinct + provider visible."""
    out = resumer_sources([], environ={ENV_CLE: "test-key-fake"})
    assert out["etat"] == "skip"
    assert out["resume"] is None
    assert "cle OK" in out["motif"]
    assert out.get("provider") == "xai"
    assert out.get("cle_env") == ENV_CLE
    assert valider_bloc_llm(out)["provider"] == "xai"
    assert valider_bloc_llm(out)["cle_env"] == ENV_CLE


def test_ok_avec_mock():
    out = resumer_sources(
        [{"chemin": "a.md", "titre": "Idee calme", "empreinte": "a" * 32}],
        environ={ENV_CLE: "test-key-fake"},
        ouvrir=_ouvre_ok("Une pause etroite precede souvent la suite sur l or."),
    )
    assert out["etat"] == "ok"
    assert out["resume"]
    assert "pause" in out["resume"].lower()
    assert not any(ch.isdigit() for ch in out["resume"])
    assert out.get("provider") == "xai"


def test_apinex_flag_sans_cle_skip():
    out = resumer_sources(
        [{"chemin": "a.md", "titre": "Idee calme", "empreinte": "a" * 32}],
        environ={ENV_PROVIDER: PROVIDER_APINEX},
    )
    assert out["etat"] == "skip"
    assert out["resume"] is None
    assert ENV_APINEX_CLE in out["motif"]
    assert out.get("provider") == PROVIDER_APINEX
    assert out.get("cle_env") == ENV_APINEX_CLE


def test_apinex_flag_ok_mock():
    vu = {}

    def _ouvrir(requete, timeout=None):  # noqa: ARG001
        vu["url"] = requete.full_url
        assert requete.headers["Authorization"].startswith("Bearer ")
        return _FausseReponse({
            "choices": [{"message": {"content": "Les sources evoquent une tenue calme."}}],
        })

    out = resumer_sources(
        [{"chemin": "a.md", "titre": "Idee calme", "empreinte": "a" * 32}],
        environ={
            ENV_PROVIDER: PROVIDER_APINEX,
            ENV_APINEX_CLE: "sk-apx-fake",
        },
        ouvrir=_ouvrir,
    )
    assert out["etat"] == "ok"
    assert out["provider"] == PROVIDER_APINEX
    assert out["modele"] == APINEX_MODELE_DEFAUT
    assert vu["url"] == APINEX_BASE_DEFAUT.rstrip("/") + "/chat/completions"
    assert "APInex" in out["motif"]


def test_lire_url_chat_providers():
    assert lire_url_chat({}) == "https://api.x.ai/v1/chat/completions"
    assert lire_url_chat({ENV_PROVIDER: PROVIDER_APINEX}) == (
        APINEX_BASE_DEFAUT.rstrip("/") + "/chat/completions"
    )


def test_router_flag_choisit_apinex_sans_llm_provider():
    vu = {}

    def _ouvrir(requete, timeout=None):  # noqa: ARG001
        vu["url"] = requete.full_url
        return _FausseReponse({
            "choices": [{"message": {"content": "Tenue calme evoquee par les sources."}}],
        })

    out = resumer_sources(
        [{"chemin": "a.md", "titre": "Idee calme", "empreinte": "a" * 32}],
        environ={
            ENV_ROUTER: "1",
            ENV_APINEX_CLE: "sk-apx-fake",
            ENV_CLE: "xai-also-present",
        },
        ouvrir=_ouvrir,
    )
    assert out["etat"] == "ok"
    assert out["provider"] == PROVIDER_APINEX
    assert vu["url"] == APINEX_BASE_DEFAUT.rstrip("/") + "/chat/completions"
    assert "routeur" in out["motif"]


def test_sans_router_apinex_key_ignoree_defaut_xai():
    """Sans LLM_ROUTER / LLM_PROVIDER, défaut reste xAI même si APINEX_API_KEY présente."""
    vu = {}

    def _ouvrir(requete, timeout=None):  # noqa: ARG001
        vu["url"] = requete.full_url
        return _FausseReponse({
            "choices": [{"message": {"content": "Tenue calme evoquee par les sources."}}],
        })

    out = resumer_sources(
        [{"chemin": "a.md", "titre": "Idee calme", "empreinte": "a" * 32}],
        environ={ENV_APINEX_CLE: "sk-apx-fake", ENV_CLE: "xai-key"},
        ouvrir=_ouvrir,
    )
    assert out["etat"] == "ok"
    assert out["provider"] == "xai"
    assert vu["url"] == "https://api.x.ai/v1/chat/completions"


def test_soft_erreur_http():
    out = resumer_sources(
        [{"chemin": "a.md", "titre": "Idee calme", "empreinte": "a" * 32}],
        environ={ENV_CLE: "test-key-fake"},
        ouvrir=_ouvre_http_erreur(401),
    )
    assert out["etat"] == "erreur"
    assert out["resume"] is None
    assert "soft-fail" in out["motif"]


def test_soft_erreur_chiffre_dans_reponse():
    out = resumer_sources(
        [{"chemin": "a.md", "titre": "Idee calme", "empreinte": "a" * 32}],
        environ={ENV_CLE: "test-key-fake"},
        ouvrir=_ouvre_ok("Le prix a 2650 dollars monte."),
    )
    assert out["etat"] == "erreur"
    assert out["resume"] is None


def test_nettoyer_refuse_chiffre():
    with pytest.raises(LlmRefuse, match="chiffre"):
        _nettoyer_resume("gain de 12 pourcent")


def test_valider_bloc_interdit_resume_en_skip():
    with pytest.raises(LlmRefuse):
        valider_bloc_llm({
            "etat": "skip",
            "motif": "clé absente",
            "resume": "faux résumé inventé",
        })


def test_explorer_skip_sans_cle(tmp_path):
    src = tmp_path / "labo" / "agents" / "sources"
    src.mkdir(parents=True)
    (src / "alpha.md").write_text(
        "# Idee calme\n\n- Une pause etroite precede souvent la suite\n",
        encoding="utf-8",
    )
    (tmp_path / "labo" / "sorties").mkdir(parents=True)
    rapport = explorer(
        racine_depot=tmp_path,
        maintenant=MAINTENANT,
        environ_llm={},
    )
    assert rapport["nouvelles"]
    assert rapport["llm"]["etat"] == "skip"
    assert rapport["llm"]["resume"] is None
    ecrit = json.loads((tmp_path / "labo" / "sorties" / "eclaireur.json").read_text(encoding="utf-8"))
    assert ecrit["llm"]["etat"] == "skip"


def test_explorer_llm_ok_mock(tmp_path):
    src = tmp_path / "labo" / "agents" / "sources"
    src.mkdir(parents=True)
    (src / "alpha.md").write_text(
        "# Idee calme\n\n- Une pause etroite precede souvent la suite\n",
        encoding="utf-8",
    )
    (tmp_path / "labo" / "sorties").mkdir(parents=True)
    rapport = explorer(
        racine_depot=tmp_path,
        maintenant=MAINTENANT,
        environ_llm={ENV_CLE: "test-key-fake"},
        ouvrir_llm=_ouvre_ok(
            "Les sources soulignent une tenue calme avant d ouvrir une piste."
        ),
    )
    assert rapport["llm"]["etat"] == "ok"
    assert rapport["llm"]["resume"]
    assert rapport["ordre"] is False and rapport["live"] is False
    assert valider_eclaireur(rapport)["llm"]["etat"] == "ok"


def test_explorer_llm_erreur_ne_casse_pas_scan(tmp_path):
    src = tmp_path / "labo" / "agents" / "sources"
    src.mkdir(parents=True)
    (src / "alpha.md").write_text(
        "# Idee calme\n\n- Une pause etroite precede souvent la suite\n",
        encoding="utf-8",
    )
    (tmp_path / "labo" / "sorties").mkdir(parents=True)
    rapport = explorer(
        racine_depot=tmp_path,
        maintenant=MAINTENANT,
        environ_llm={ENV_CLE: "test-key-fake"},
        ouvrir_llm=_ouvre_http_erreur(500),
    )
    assert len(rapport["nouvelles"]) == 1
    assert rapport["llm"]["etat"] == "erreur"
    assert rapport["llm"]["resume"] is None

"""Routeur LLM : free volume / Grok critique / juge sans LLM."""

from __future__ import annotations

from labo.agents.llm_routeur import (
    ENV_APINEX_CLE,
    ENV_GROQ_CLE,
    ENV_PROVIDER,
    ENV_XAI_CLE,
    PROVIDER_APINEX,
    PROVIDER_GROQ,
    PROVIDER_XAI,
    TACHE_BOT_PC,
    TACHE_ECLAIREUR,
    TACHE_FAISEUR,
    TACHE_JUGE,
    TACHE_LAB,
    TACHE_LECTEUR,
    choisir_route,
    resume_politique,
    specs_provider,
)


def test_juge_et_lab_interdits():
    for tache in (TACHE_JUGE, TACHE_LAB, TACHE_BOT_PC):
        r = choisir_route(tache, environ={ENV_XAI_CLE: "x", ENV_APINEX_CLE: "a"})
        assert r.autorise is False
        assert r.provider is None
        assert "interdit" in r.motif.lower() or "LLM interdit" in r.motif


def test_eclaireur_free_apinex_si_cle():
    r = choisir_route(
        TACHE_ECLAIREUR,
        environ={ENV_APINEX_CLE: "sk-apx-fake", ENV_XAI_CLE: "xai-also"},
    )
    assert r.autorise is True
    assert r.provider == PROVIDER_APINEX
    assert r.free_ok is True
    assert r.modele == "free/gpt-6-luna"


def test_eclaireur_groq_si_pas_apinex():
    r = choisir_route(
        TACHE_ECLAIREUR,
        environ={ENV_GROQ_CLE: "gsk-fake"},
    )
    assert r.autorise is True
    assert r.provider == PROVIDER_GROQ


def test_eclaireur_fallback_xai():
    r = choisir_route(TACHE_ECLAIREUR, environ={ENV_XAI_CLE: "xai-only"})
    assert r.autorise is True
    assert r.provider == PROVIDER_XAI


def test_eclaireur_sans_cle_skip():
    r = choisir_route(TACHE_ECLAIREUR, environ={})
    assert r.autorise is False
    assert ENV_XAI_CLE in (r.motif or "")


def test_faiseur_reste_xai():
    r = choisir_route(
        TACHE_FAISEUR,
        environ={ENV_APINEX_CLE: "sk-apx", ENV_XAI_CLE: "xai"},
    )
    assert r.autorise is True
    assert r.provider == PROVIDER_XAI
    assert r.free_ok is False


def test_lecteur_xai_sauf_allow_free():
    r = choisir_route(
        TACHE_LECTEUR,
        environ={ENV_APINEX_CLE: "sk-apx", ENV_XAI_CLE: "xai"},
    )
    assert r.provider == PROVIDER_XAI
    r2 = choisir_route(
        TACHE_LECTEUR,
        environ={
            ENV_APINEX_CLE: "sk-apx",
            ENV_XAI_CLE: "xai",
            "LLM_ALLOW_FREE_MOYENNE": "1",
        },
    )
    assert r2.provider == PROVIDER_APINEX


def test_override_global():
    r = choisir_route(
        TACHE_ECLAIREUR,
        environ={ENV_PROVIDER: "xai", ENV_XAI_CLE: "x", ENV_APINEX_CLE: "a"},
    )
    assert r.provider == PROVIDER_XAI


def test_specs_et_politique():
    cle, modele, url = specs_provider(PROVIDER_APINEX, {})
    assert cle == ENV_APINEX_CLE
    assert "luna" in modele
    assert url.endswith("/chat/completions")
    table = resume_politique()
    assert {row["tache"] for row in table} >= {TACHE_ECLAIREUR, TACHE_JUGE}
    juge = next(row for row in table if row["tache"] == TACHE_JUGE)
    assert juge["llm"] == "interdit"

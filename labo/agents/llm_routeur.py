"""Routeur LLM multi-provider (design + résolution, pas d'appel HTTP).

Choisit provider / modèle / clé **par tâche** à bon escient.
Défaut Project : Grok via xAI. Live OFF. Pas de swap prod sans GO.

Politique (résumé) :
- juge / lab déterministe : **aucun** LLM (le code juge).
- éclaireur (propose-only) : free quotas OK (Apinex, Groq, OpenRouter) si clé ;
  sinon xAI ; soft-skip si rien.
- lecteur / résuméur / faiseur : pas de LLM aujourd'hui ; si un jour → xAI
  (sensibilité moyenne), free seulement en lab local explicite.
- bot_pc : xAI only (packs trading-adjacents).

Overrides env (optionnels) :
- `LLM_PROVIDER` — forçage global (xai|apinex|groq|openrouter)
- `LLM_TASK_<TACHE>_PROVIDER` — ex. `LLM_TASK_ECLAIREUR_PROVIDER=apinex`
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from typing import Any

# --- Providers OpenAI-compat -------------------------------------------------

PROVIDER_XAI = "xai"
PROVIDER_APINEX = "apinex"
PROVIDER_GROQ = "groq"
PROVIDER_OPENROUTER = "openrouter"
PROVIDERS = frozenset({
    PROVIDER_XAI,
    PROVIDER_APINEX,
    PROVIDER_GROQ,
    PROVIDER_OPENROUTER,
})

ENV_PROVIDER = "LLM_PROVIDER"
ENV_XAI_CLE = "XAI_API_KEY"
ENV_XAI_MODELE = "XAI_MODEL"
ENV_APINEX_CLE = "APINEX_API_KEY"
ENV_APINEX_MODELE = "APINEX_MODEL"
ENV_APINEX_BASE = "APINEX_BASE_URL"
ENV_GROQ_CLE = "GROQ_API_KEY"
ENV_GROQ_MODELE = "GROQ_MODEL"
ENV_OPENROUTER_CLE = "OPENROUTER_API_KEY"
ENV_OPENROUTER_MODELE = "OPENROUTER_MODEL"

XAI_MODELE_DEFAUT = "grok-4.7"
XAI_URL = "https://api.x.ai/v1/chat/completions"
APINEX_MODELE_DEFAUT = "free/gpt-6-luna"
APINEX_BASE_DEFAUT = "https://api.apinex.bond/v1"
GROQ_MODELE_DEFAUT = "openai/gpt-oss-20b"
GROQ_URL = "https://api.groq.com/openai/v1/chat/completions"
OPENROUTER_MODELE_DEFAUT = "openrouter/free"
OPENROUTER_URL = "https://openrouter.ai/api/v1/chat/completions"

# --- Tâches ------------------------------------------------------------------

TACHE_ECLAIREUR = "eclaireur"
TACHE_LECTEUR = "lecteur"
TACHE_RESUMEUR = "resumeur"
TACHE_FAISEUR = "faiseur"
TACHE_JUGE = "juge"
TACHE_LAB = "lab"
TACHE_BOT_PC = "bot_pc"

TACHES = frozenset({
    TACHE_ECLAIREUR,
    TACHE_LECTEUR,
    TACHE_RESUMEUR,
    TACHE_FAISEUR,
    TACHE_JUGE,
    TACHE_LAB,
    TACHE_BOT_PC,
})

# Sensibilité → politique (doc vivante dans choisir_route).
# free = peut consommer quotas gratuits ; xai = provider Project ; none = interdit.
SENSIBILITE = {
    TACHE_ECLAIREUR: "basse",      # résumé qualitatif propose-only
    TACHE_LECTEUR: "moyenne",      # lecture source → encore propose-only
    TACHE_RESUMEUR: "moyenne",
    TACHE_FAISEUR: "haute",        # deltas stratégie — préférer xAI / code
    TACHE_JUGE: "critique",        # déterministe obligatoire
    TACHE_LAB: "critique",         # grilles / backtest — code only
    TACHE_BOT_PC: "critique",      # packs trading-adjacents
}


@dataclass(frozen=True)
class Route:
    """Décision de routage (pas d'appel réseau)."""

    tache: str
    autorise: bool
    provider: str | None
    modele: str | None
    url: str | None
    cle_env: str | None
    motif: str
    sensibilite: str
    free_ok: bool


def _env(environ: dict[str, str] | None) -> dict[str, str]:
    return environ if environ is not None else os.environ


def _get(env: dict[str, str], cle: str) -> str:
    brut = env.get(cle, "")
    return brut.strip() if isinstance(brut, str) else ""


def _cle_presente(env: dict[str, str], cle_env: str) -> bool:
    return bool(_get(env, cle_env))


def _override_provider(tache: str, env: dict[str, str]) -> str | None:
    """Override par tâche puis global. None = laisser la politique décider."""
    spe = _get(env, f"LLM_TASK_{tache.upper()}_PROVIDER").lower()
    if spe in PROVIDERS:
        return spe
    glob = _get(env, ENV_PROVIDER).lower()
    if glob in PROVIDERS:
        return glob
    return None


def specs_provider(provider: str, env: dict[str, str] | None = None) -> tuple[str, str, str]:
    """Retourne (cle_env, modele, url_chat) pour un provider OpenAI-compat."""
    env = _env(env)
    if provider == PROVIDER_APINEX:
        base = _get(env, ENV_APINEX_BASE) or APINEX_BASE_DEFAUT
        modele = _get(env, ENV_APINEX_MODELE) or APINEX_MODELE_DEFAUT
        return ENV_APINEX_CLE, modele, base.rstrip("/") + "/chat/completions"
    if provider == PROVIDER_GROQ:
        modele = _get(env, ENV_GROQ_MODELE) or GROQ_MODELE_DEFAUT
        return ENV_GROQ_CLE, modele, GROQ_URL
    if provider == PROVIDER_OPENROUTER:
        modele = _get(env, ENV_OPENROUTER_MODELE) or OPENROUTER_MODELE_DEFAUT
        return ENV_OPENROUTER_CLE, modele, OPENROUTER_URL
    # xai
    modele = _get(env, ENV_XAI_MODELE) or XAI_MODELE_DEFAUT
    return ENV_XAI_CLE, modele, XAI_URL


# Alias interne (tests / appels historiques).
_specs_provider = specs_provider


def _premier_free_dispo(env: dict[str, str]) -> str | None:
    """Ordre : Apinex (quota Kalis) → Groq → OpenRouter."""
    for p, cle in (
        (PROVIDER_APINEX, ENV_APINEX_CLE),
        (PROVIDER_GROQ, ENV_GROQ_CLE),
        (PROVIDER_OPENROUTER, ENV_OPENROUTER_CLE),
    ):
        if _cle_presente(env, cle):
            return p
    return None


def _route_provider(
    tache: str,
    provider: str,
    *,
    env: dict[str, str],
    free_ok: bool,
    motif: str,
) -> Route:
    sens = SENSIBILITE[tache]
    cle_env, modele, url = _specs_provider(provider, env)
    if not _cle_presente(env, cle_env):
        return Route(
            tache=tache,
            autorise=False,
            provider=provider,
            modele=modele,
            url=url,
            cle_env=cle_env,
            motif=f"cle absente ({cle_env}) - soft-skip",
            sensibilite=sens,
            free_ok=free_ok,
        )
    return Route(
        tache=tache,
        autorise=True,
        provider=provider,
        modele=modele,
        url=url,
        cle_env=cle_env,
        motif=motif,
        sensibilite=sens,
        free_ok=free_ok,
    )


def choisir_route(
    tache: str,
    *,
    environ: dict[str, str] | None = None,
) -> Route:
    """Résout la route LLM pour une tâche Artémis.

    N'appelle pas le réseau. Soft-refus si tâche critique / clé absente.
    """
    nom = (tache or "").strip().lower()
    if nom not in TACHES:
        return Route(
            tache=nom or "?",
            autorise=False,
            provider=None,
            modele=None,
            url=None,
            cle_env=None,
            motif=f"tâche inconnue : {tache!r}",
            sensibilite="?",
            free_ok=False,
        )

    env = _env(environ)
    sens = SENSIBILITE[nom]
    free_ok = sens == "basse"

    # Critique : juge / lab / bot_pc — jamais de LLM via ce routeur.
    if sens == "critique":
        return Route(
            tache=nom,
            autorise=False,
            provider=None,
            modele=None,
            url=None,
            cle_env=None,
            motif=(
                f"{nom} : LLM interdit (deterministe / sensibilite critique) "
                "- l'IA propose, le code juge ; live OFF"
            ),
            sensibilite=sens,
            free_ok=False,
        )

    # Override explicite (même sur tâches moyennes/hautes) — opérateur assume.
    force = _override_provider(nom, env)
    if force is not None:
        if force != PROVIDER_XAI and sens == "haute" and _get(env, "LLM_ALLOW_FREE_HAUTE") != "1":
            return Route(
                tache=nom,
                autorise=False,
                provider=force,
                modele=None,
                url=None,
                cle_env=None,
                motif=(
                    f"{nom} : free/aggregator refuse (sensibilite haute) "
                    "sans LLM_ALLOW_FREE_HAUTE=1 - utiliser xai"
                ),
                sensibilite=sens,
                free_ok=False,
            )
        return _route_provider(
            nom,
            force,
            env=env,
            free_ok=free_ok,
            motif=f"override {ENV_PROVIDER}/{nom} -> {force}",
        )

    # Haute (faiseur) : xAI only par défaut.
    if sens == "haute":
        return _route_provider(
            nom,
            PROVIDER_XAI,
            env=env,
            free_ok=False,
            motif="faiseur / haute : xAI seulement (defaut Project)",
        )

    # Moyenne (lecteur / résuméur) : xAI ; free seulement si LLM_ALLOW_FREE_MOYENNE=1.
    if sens == "moyenne":
        if _get(env, "LLM_ALLOW_FREE_MOYENNE") == "1":
            free = _premier_free_dispo(env)
            if free:
                return _route_provider(
                    nom,
                    free,
                    env=env,
                    free_ok=True,
                    motif=f"{nom} : free autorise (LLM_ALLOW_FREE_MOYENNE) -> {free}",
                )
        return _route_provider(
            nom,
            PROVIDER_XAI,
            env=env,
            free_ok=False,
            motif=f"{nom} : xAI (sensibilite moyenne)",
        )

    # Basse (éclaireur) : free d'abord si clé, sinon xAI.
    free = _premier_free_dispo(env)
    if free:
        return _route_provider(
            nom,
            free,
            env=env,
            free_ok=True,
            motif=f"eclaireur : quota free -> {free}",
        )
    return _route_provider(
        nom,
        PROVIDER_XAI,
        env=env,
        free_ok=True,
        motif="eclaireur : pas de free key -> xAI",
    )


def resume_politique() -> list[dict[str, Any]]:
    """Table compacte pour docs / dashboard (pas de secrets)."""
    lignes = []
    for tache in sorted(TACHES):
        lignes.append({
            "tache": tache,
            "sensibilite": SENSIBILITE[tache],
            "llm": "interdit" if SENSIBILITE[tache] == "critique" else "optionnel",
            "free_ok": SENSIBILITE[tache] == "basse",
            "defaut": (
                "none"
                if SENSIBILITE[tache] == "critique"
                else ("free->xai" if SENSIBILITE[tache] == "basse" else "xai")
            ),
        })
    return lignes

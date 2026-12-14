"""Résumé LLM optionnel pour l'Éclaireur (propose-only).

Défaut prod : Grok via xAI (`XAI_API_KEY`, optionnel `XAI_MODEL`).
Flags (off en prod sans GO) :
- `LLM_PROVIDER=apinex` + `APINEX_API_KEY` → APInex `free/gpt-6-luna`
- `LLM_ROUTER=1` → `labo.agents.llm_routeur` (free volume si clé, sinon xAI)

Sans flag / sans clé : soft-skip, aucun faux résumé.
Pas d'ordre, pas de live, pas de chiffre marché inventé.
"""

from __future__ import annotations

import json
import os
import re
import urllib.error
import urllib.request
from typing import Any

from labo.agents import llm_routeur as routeur

ENV_CLE = "XAI_API_KEY"
ENV_MODELE = "XAI_MODEL"
ENV_PROVIDER = "LLM_PROVIDER"
ENV_ROUTER = "LLM_ROUTER"
ENV_APINEX_CLE = "APINEX_API_KEY"
ENV_APINEX_MODELE = "APINEX_MODEL"
ENV_APINEX_BASE = "APINEX_BASE_URL"

PROVIDER_XAI = "xai"
PROVIDER_APINEX = "apinex"
PROVIDERS = frozenset(routeur.PROVIDERS)

MODELE_DEFAUT = "grok-4.7"
URL_CHAT = "https://api.x.ai/v1/chat/completions"
APINEX_MODELE_DEFAUT = "free/gpt-6-luna"
APINEX_BASE_DEFAUT = "https://api.apinex.bond/v1"
TIMEOUT_S = 30.0
MAX_RESUME_CHARS = 640
MAX_EXTRAIT_SOURCE = 900
MAX_SOURCES_RESUME = 8

_CHIFFRE = re.compile(r"\d")

_SYSTEME = (
    "Tu es l'Éclaireur Artémis : résumé qualitatif de sources de recherche "
    "papier sur l'or. Propose seulement. Si une source évoque une idée de "
    "setup, relie-la clairement à une famille Artémis parmi : pause, barre, "
    "londres, newyork, orc, pullback, sweep, tjr — sans inventer de grille. "
    "Interdits : prix, spreads, PnL, Sharpe, scores, pourcentages, dates "
    "chiffrées, tickers numériques, tout chiffre arabe. Français, deux ou "
    "trois phrases courtes, sans liste, sans inventer de fait absent des sources."
)


class LlmRefuse(ValueError):
    """Réponse LLM illisible ou hors garde-fous."""


def _sans_chiffre(texte: str) -> bool:
    return not _CHIFFRE.search(texte or "")


def _router_actif(environ: dict[str, str] | None = None) -> bool:
    env = environ if environ is not None else os.environ
    brut = env.get(ENV_ROUTER, "")
    return isinstance(brut, str) and brut.strip() in {"1", "true", "yes", "on"}


def _route_eclaireur(environ: dict[str, str] | None = None):
    """Route via llm_routeur si LLM_ROUTER=1 ; sinon None (chemin legacy)."""
    if not _router_actif(environ):
        return None
    return routeur.choisir_route(routeur.TACHE_ECLAIREUR, environ=environ)


def lire_provider(environ: dict[str, str] | None = None) -> str:
    """Provider LLM : `xai` (défaut) ; `apinex` si flag ; routeur si `LLM_ROUTER=1`."""
    route = _route_eclaireur(environ)
    if route is not None and route.provider:
        return route.provider
    env = environ if environ is not None else os.environ
    brut = env.get(ENV_PROVIDER, "")
    if isinstance(brut, str) and brut.strip():
        nom = brut.strip().lower()
        if nom in PROVIDERS:
            return nom
    return PROVIDER_XAI


def lire_cle(environ: dict[str, str] | None = None) -> str:
    """Clé API selon le provider ; chaîne vide = absente (soft-skip)."""
    route = _route_eclaireur(environ)
    if route is not None:
        if not route.autorise or not route.cle_env:
            return ""
        env = environ if environ is not None else os.environ
        brut = env.get(route.cle_env, "")
        return brut.strip() if isinstance(brut, str) else ""
    env = environ if environ is not None else os.environ
    provider = lire_provider(env)
    cle_env, _, _ = routeur.specs_provider(provider, env)
    brut = env.get(cle_env, "")
    return brut.strip() if isinstance(brut, str) else ""


def lire_modele(environ: dict[str, str] | None = None) -> str:
    route = _route_eclaireur(environ)
    if route is not None and route.modele:
        return route.modele
    env = environ if environ is not None else os.environ
    provider = lire_provider(env)
    _, modele, _ = routeur.specs_provider(provider, env)
    return modele


def lire_url_chat(environ: dict[str, str] | None = None) -> str:
    """URL chat completions selon le provider (OpenAI-compat)."""
    route = _route_eclaireur(environ)
    if route is not None and route.url:
        return route.url
    env = environ if environ is not None else os.environ
    provider = lire_provider(env)
    _, _, url = routeur.specs_provider(provider, env)
    return url


def _nettoyer_resume(texte: str) -> str:
    brut = (texte or "").strip().strip("`").strip()
    if brut.lower().startswith("resume:") or brut.lower().startswith("résumé:"):
        brut = brut.split(":", 1)[1].strip()
    # Une seule ligne logique (espaces / retours).
    brut = " ".join(brut.split())
    if len(brut) > MAX_RESUME_CHARS:
        brut = brut[: MAX_RESUME_CHARS - 1].rstrip() + "…"
    if not brut:
        raise LlmRefuse("résumé vide")
    if not _sans_chiffre(brut):
        raise LlmRefuse(f"résumé avec chiffre refusé : {brut!r}")
    return brut


def _extraits_sources(nouvelles: list[dict], racine_depot=None) -> str:
    """Construit un prompt court à partir des nouvelles (chemins locaux)."""
    blocs: list[str] = []
    for item in nouvelles[:MAX_SOURCES_RESUME]:
        if not isinstance(item, dict):
            continue
        titre = str(item.get("titre") or "source").strip()
        chemin = str(item.get("chemin") or "").strip()
        url = item.get("url")
        entete = f"- titre: {titre}"
        if isinstance(url, str) and url.strip():
            # Pas d'hôte chiffré typique ; on omet l'URL complète pour éviter
            # d'inciter le modèle à recopier des chemins numériques.
            entete += " (source web allowlist)"
        extrait = ""
        if racine_depot is not None and chemin:
            from pathlib import Path

            cand = Path(chemin)
            if not cand.is_file():
                cand = Path(racine_depot) / chemin
            if cand.is_file():
                texte = cand.read_text(encoding="utf-8", errors="replace")
                # Sauter l'en-tête URL du dump web.
                if texte.startswith("#") and "\n\n" in texte:
                    texte = texte.split("\n\n", 2)[-1]
                extrait = " ".join(texte.split())[:MAX_EXTRAIT_SOURCE]
                # Masquer les chiffres dans l'extrait envoyé (garde-fou entrée).
                extrait = _CHIFFRE.sub(" ", extrait)
                extrait = " ".join(extrait.split())
        blocs.append(entete)
        if extrait:
            blocs.append(f"  extrait: {extrait}")
    return "\n".join(blocs) if blocs else "(aucune nouvelle)"


def _payload_chat(modele: str, nouvelles: list[dict], racine_depot=None) -> dict:
    user = (
        "Résume qualitativement ces sources inédites pour le Lecteur. "
        "Dis comment l'idée pourrait marcher (mécanisme) et quelle famille "
        "Artémis elle touche si c'est clair. Aucun chiffre. Pas de conseil "
        "d'ordre.\n\n"
        + _extraits_sources(nouvelles, racine_depot)
    )
    return {
        "model": modele,
        "temperature": 0.2,
        "max_tokens": 220,
        "messages": [
            {"role": "system", "content": _SYSTEME},
            {"role": "user", "content": user},
        ],
    }


def _appeler_chat(
    cle: str,
    corps: dict,
    *,
    url: str | None = None,
    ouvrir=None,
    timeout_s: float = TIMEOUT_S,
) -> str:
    data = json.dumps(corps).encode("utf-8")
    cible = url or URL_CHAT
    requete = urllib.request.Request(
        cible,
        data=data,
        headers={
            "Authorization": f"Bearer {cle}",
            "Content-Type": "application/json",
            "Accept": "application/json",
            "User-Agent": "kratos-eclaireur-llm/1.0",
        },
        method="POST",
    )
    lecteur = ouvrir or urllib.request.urlopen
    try:
        with lecteur(requete, timeout=timeout_s) as reponse:
            brut = reponse.read()
    except TimeoutError as exc:
        raise LlmRefuse(f"timeout ({timeout_s}s)") from exc
    except urllib.error.HTTPError as exc:
        detail = ""
        try:
            detail = exc.read().decode("utf-8", errors="replace")[:200]
        except Exception:
            detail = str(exc.reason)
        raise LlmRefuse(f"HTTP {exc.code}: {detail}") from exc
    except urllib.error.URLError as exc:
        raise LlmRefuse(f"réseau: {exc.reason}") from exc

    try:
        parsed = json.loads(brut.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise LlmRefuse("réponse JSON invalide") from exc
    if not isinstance(parsed, dict):
        raise LlmRefuse("réponse LLM : objet attendu")
    choices = parsed.get("choices")
    if not isinstance(choices, list) or not choices:
        raise LlmRefuse("réponse LLM sans choices")
    msg = choices[0]
    if not isinstance(msg, dict):
        raise LlmRefuse("choice invalide")
    message = msg.get("message") if isinstance(msg.get("message"), dict) else {}
    content = message.get("content") if isinstance(message, dict) else None
    if not isinstance(content, str):
        raise LlmRefuse("content texte manquant")
    return content


def _meta_llm(
    *,
    provider: str | None,
    cle_env: str | None,
    modele: str | None = None,
) -> dict:
    """Métadonnées câblage (noms seulement, jamais la valeur de clé)."""
    meta: dict = {}
    if isinstance(provider, str) and provider.strip():
        nom = provider.strip().lower()
        if nom in PROVIDERS:
            meta["provider"] = nom
    if isinstance(cle_env, str) and cle_env.strip():
        meta["cle_env"] = cle_env.strip()
    if isinstance(modele, str) and modele.strip():
        meta["modele"] = modele.strip()
    return meta


def valider_bloc_llm(donnees: Any) -> dict | None:
    """Normalise le bloc `llm` pour eclaireur.json ; None si absent."""
    if donnees is None:
        return None
    if not isinstance(donnees, dict):
        raise LlmRefuse("llm : objet JSON attendu")
    etat = donnees.get("etat")
    if etat not in {"skip", "ok", "erreur"}:
        raise LlmRefuse("llm.etat invalide")
    motif = donnees.get("motif")
    if not isinstance(motif, str) or not motif.strip():
        raise LlmRefuse("llm.motif requis")
    out: dict = {
        "etat": etat,
        "motif": motif.strip(),
        "resume": None,
    }
    resume = donnees.get("resume")
    if etat == "ok":
        if not isinstance(resume, str) or not resume.strip():
            raise LlmRefuse("llm.resume requis si etat=ok")
        out["resume"] = _nettoyer_resume(resume)
    elif resume is not None and resume != "":
        # Pas de faux résumé en skip/erreur.
        if isinstance(resume, str) and resume.strip():
            raise LlmRefuse("llm.resume interdit hors etat=ok")
    # provider / cle_env / modele : métadonnées de câblage, OK même en skip/erreur.
    out.update(
        _meta_llm(
            provider=donnees.get("provider") if isinstance(donnees.get("provider"), str) else None,
            cle_env=donnees.get("cle_env") if isinstance(donnees.get("cle_env"), str) else None,
            modele=donnees.get("modele") if isinstance(donnees.get("modele"), str) else None,
        )
    )
    return out


def resumer_sources(
    nouvelles: list[dict],
    *,
    racine_depot=None,
    environ: dict[str, str] | None = None,
    ouvrir=None,
    cle: str | None = None,
    modele: str | None = None,
) -> dict:
    """Résumé optionnel. Soft-skip si clé absente ; soft-erreur si API/garde-fou.

    Ne lève pas : le scan Éclaireur continue toujours (allowlist seule).
    Toujours exposer `provider` / `cle_env` (noms) même en skip — prouve le câblage.
    """
    env = environ if environ is not None else None
    route = _route_eclaireur(env)
    provider = lire_provider(env)
    if route is not None and route.cle_env:
        cle_attendue = route.cle_env
    else:
        cle_attendue, _, _ = routeur.specs_provider(provider, env or {})
    meta = _meta_llm(provider=provider, cle_env=cle_attendue)
    api_key = cle if cle is not None else lire_cle(environ)
    if not api_key:
        return {
            "etat": "skip",
            "resume": None,
            "motif": f"cle absente ({cle_attendue}) - allowlist seule",
            **meta,
        }
    if not nouvelles:
        return {
            "etat": "skip",
            "resume": None,
            "motif": "aucune nouvelle source a resumer (cle OK)",
            **meta,
        }

    nom_modele = modele if modele is not None else lire_modele(environ)
    url_chat = lire_url_chat(environ)
    meta_ok = {**meta, **_meta_llm(provider=provider, cle_env=cle_attendue, modele=nom_modele)}
    try:
        corps = _payload_chat(nom_modele, nouvelles, racine_depot)
        brut = _appeler_chat(api_key, corps, url=url_chat, ouvrir=ouvrir)
        resume = _nettoyer_resume(brut)
        if route is not None:
            motif = f"résumé LLM via routeur ({route.motif})"
        elif provider == PROVIDER_APINEX:
            motif = "résumé LLM optionnel via APInex (propose-only, flag LLM_PROVIDER)"
        else:
            motif = "résumé LLM optionnel (propose-only)"
        return {
            "etat": "ok",
            "resume": resume,
            "motif": motif,
            **meta_ok,
        }
    except LlmRefuse as exc:
        return {
            "etat": "erreur",
            "resume": None,
            "motif": f"LLM soft-fail : {exc}",
            **meta_ok,
        }
    except Exception as exc:  # filet : jamais casser l'Éclaireur
        return {
            "etat": "erreur",
            "resume": None,
            "motif": f"LLM soft-fail : {type(exc).__name__}",
            **meta_ok,
        }

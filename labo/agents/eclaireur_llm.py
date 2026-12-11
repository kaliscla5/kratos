"""Résumé LLM optionnel pour l'Éclaireur (propose-only).

Lit `XAI_API_KEY` (et optionnellement `XAI_MODEL`). Sans clé : soft-skip,
aucun faux résumé. Avec clé : un appel HTTPS à l'API xAI (compatible chat
completions). Pas d'ordre, pas de live, pas de chiffre marché inventé.
"""

from __future__ import annotations

import json
import os
import re
import urllib.error
import urllib.request
from typing import Any

ENV_CLE = "XAI_API_KEY"
ENV_MODELE = "XAI_MODEL"
MODELE_DEFAUT = "grok-4.7"
URL_CHAT = "https://api.x.ai/v1/chat/completions"
TIMEOUT_S = 30.0
MAX_RESUME_CHARS = 640
MAX_EXTRAIT_SOURCE = 900
MAX_SOURCES_RESUME = 8

_CHIFFRE = re.compile(r"\d")

_SYSTEME = (
    "Tu es l'Éclaireur Artémis : résumé qualitatif de sources de recherche "
    "papier sur l'or. Propose seulement. Interdits : prix, spreads, PnL, "
    "Sharpe, scores, pourcentages, dates chiffrées, tickers numériques, "
    "tout chiffre arabe. Français, deux ou trois phrases courtes, sans "
    "liste, sans inventer de fait absent des sources."
)


class LlmRefuse(ValueError):
    """Réponse LLM illisible ou hors garde-fous."""


def _sans_chiffre(texte: str) -> bool:
    return not _CHIFFRE.search(texte or "")


def lire_cle(environ: dict[str, str] | None = None) -> str:
    """Clé API depuis l'env ; chaîne vide = absente (soft-skip)."""
    env = environ if environ is not None else os.environ
    brut = env.get(ENV_CLE, "")
    return brut.strip() if isinstance(brut, str) else ""


def lire_modele(environ: dict[str, str] | None = None) -> str:
    env = environ if environ is not None else os.environ
    brut = env.get(ENV_MODELE, "")
    if isinstance(brut, str) and brut.strip():
        return brut.strip()
    return MODELE_DEFAUT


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
        "Aucun chiffre. Pas de conseil d'ordre.\n\n"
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
    ouvrir=None,
    timeout_s: float = TIMEOUT_S,
) -> str:
    data = json.dumps(corps).encode("utf-8")
    requete = urllib.request.Request(
        URL_CHAT,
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
    modele = donnees.get("modele")
    if isinstance(modele, str) and modele.strip() and etat == "ok":
        out["modele"] = modele.strip()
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
    """
    api_key = cle if cle is not None else lire_cle(environ)
    if not api_key:
        return {
            "etat": "skip",
            "resume": None,
            "motif": f"clé absente ({ENV_CLE}) — allowlist seule",
        }
    if not nouvelles:
        return {
            "etat": "skip",
            "resume": None,
            "motif": "aucune nouvelle source à résumer",
        }

    nom_modele = modele if modele is not None else lire_modele(environ)
    try:
        corps = _payload_chat(nom_modele, nouvelles, racine_depot)
        brut = _appeler_chat(api_key, corps, ouvrir=ouvrir)
        resume = _nettoyer_resume(brut)
        return {
            "etat": "ok",
            "resume": resume,
            "motif": "résumé LLM optionnel (propose-only)",
            "modele": nom_modele,
        }
    except LlmRefuse as exc:
        return {
            "etat": "erreur",
            "resume": None,
            "motif": f"LLM soft-fail : {exc}",
        }
    except Exception as exc:  # filet : jamais casser l'Éclaireur
        return {
            "etat": "erreur",
            "resume": None,
            "motif": f"LLM soft-fail : {type(exc).__name__}",
        }

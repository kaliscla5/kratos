"""Résumé LLM optionnel pour l'Éclaireur (propose-only).

Défaut prod : Grok via xAI (`XAI_API_KEY`, optionnel `XAI_MODEL`).
Flags (off en prod sans GO) :
- `LLM_PROVIDER=apinex` + `APINEX_API_KEY` → APInex `free/gpt-6-luna`
- `LLM_ROUTER=1` → `labo.agents.llm_routeur` (free volume si clé, sinon xAI)
- Si l'appel du provider choisi échoue et que `XAI_API_KEY` est là : un repli xAI
- `ECLAIREUR_FAITS=0` → résumé seul, pas d'extraction structurée sourcée

Sans flag / sans clé : soft-skip, aucun faux résumé.
Après scrape : résumé + faits structurés avec référence source (URL / ancre)
pour alimenter Lecteur/Faiseur — pas d'UI.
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
ENV_FAITS = "ECLAIREUR_FAITS"

PROVIDER_XAI = "xai"
PROVIDER_APINEX = "apinex"
PROVIDERS = frozenset(routeur.PROVIDERS)

MODELE_DEFAUT = "grok-4.7"
URL_CHAT = "https://api.x.ai/v1/chat/completions"
APINEX_MODELE_DEFAUT = "free/gpt-6-luna"
APINEX_BASE_DEFAUT = "https://api.apinex.bond/v1"
TIMEOUT_S = 30.0
MAX_RESUME_CHARS = 640
MAX_FAIT_CHARS = 220
MAX_FAITS = 6
MAX_EXTRAIT_SOURCE = 900
MAX_SOURCES_RESUME = 8
MAX_TOKENS_CHAT = 480

_CHIFFRE = re.compile(r"\d")
_FLAG_OFF = frozenset({"0", "false", "no", "off", "non"})
_ANCRE_SLUG = re.compile(r"[^a-z\-]+")

_SYSTEME = (
    "Tu es l'Éclaireur Artémis : résumé qualitatif de sources de recherche "
    "papier sur l'or. Propose seulement. Si une source évoque une idée de "
    "setup, relie-la clairement à une famille Artémis parmi : pause, barre, "
    "londres, newyork, orc, pullback, sweep, tjr — sans inventer de grille. "
    "Préfère barre ou un levier de risque pullback plutôt que de recloner "
    "pause déjà saturée. Ne pousse pas à densifier londres, newyork, orc, "
    "sweep ou tjr : ces familles meurent souvent dès la recherche. "
    "Interdits : prix, spreads, PnL, Sharpe, scores, pourcentages, dates "
    "chiffrées, tickers numériques, tout chiffre arabe. Français. "
    "Ne invente aucun fait absent des sources. "
    "Réponds en JSON compact uniquement, sans markdown : "
    '{"resume":"deux ou trois phrases","faits":[{"fait":"prise qualitative",'
    '"source_index":0,"ancre":"titre de section si utile"}]} '
    "source_index = index de la source listée (depuis zéro). "
    "ancre = titre de section sans chiffre, ou chaîne vide."
)

_SYSTEME_RESUME_SEUL = (
    "Tu es l'Éclaireur Artémis : résumé qualitatif de sources de recherche "
    "papier sur l'or. Propose seulement. Si une source évoque une idée de "
    "setup, relie-la clairement à une famille Artémis parmi : pause, barre, "
    "londres, newyork, orc, pullback, sweep, tjr — sans inventer de grille. "
    "Préfère barre ou un levier de risque pullback plutôt que de recloner "
    "pause. Ne pousse pas à densifier londres, newyork, orc, sweep ou tjr. "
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


def faits_actifs(environ: dict[str, str] | None = None) -> bool:
    """True sauf si `ECLAIREUR_FAITS=0|false|off` (extraction structurée off)."""
    env = environ if environ is not None else os.environ
    brut = env.get(ENV_FAITS, "")
    if isinstance(brut, str) and brut.strip().lower() in _FLAG_OFF:
        return False
    return True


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


def _nettoyer_fait(texte: str) -> str:
    brut = " ".join((texte or "").strip().split())
    if len(brut) > MAX_FAIT_CHARS:
        brut = brut[: MAX_FAIT_CHARS - 1].rstrip() + "…"
    if not brut:
        raise LlmRefuse("fait vide")
    if not _sans_chiffre(brut):
        raise LlmRefuse(f"fait avec chiffre refusé : {brut!r}")
    return brut


def _slug_ancre(titre: str) -> str:
    brut = (titre or "").strip().lower().replace(" ", "-")
    brut = _ANCRE_SLUG.sub("", brut).strip("-")
    return brut[:80]


def _titres_sections(texte: str) -> list[str]:
    titres: list[str] = []
    for ligne in (texte or "").splitlines():
        s = ligne.strip()
        if s.startswith("#"):
            cand = s.lstrip("#").strip()
            if cand and _sans_chiffre(cand):
                titres.append(cand)
    return titres


def _lire_texte_source(item: dict, racine_depot=None) -> str:
    chemin = str(item.get("chemin") or "").strip()
    if not chemin or racine_depot is None:
        return ""
    from pathlib import Path

    cand = Path(chemin)
    if not cand.is_file():
        cand = Path(racine_depot) / chemin
    if not cand.is_file():
        return ""
    texte = cand.read_text(encoding="utf-8", errors="replace")
    if texte.startswith("#") and "\n\n" in texte:
        texte = texte.split("\n\n", 2)[-1]
    return texte


def _extraits_sources(nouvelles: list[dict], racine_depot=None) -> str:
    """Construit un prompt court à partir des nouvelles (chemins locaux)."""
    blocs: list[str] = []
    for idx, item in enumerate(nouvelles[:MAX_SOURCES_RESUME]):
        if not isinstance(item, dict):
            continue
        titre = str(item.get("titre") or "source").strip()
        url = item.get("url")
        entete = f"- [{idx}] titre: {titre}"
        if isinstance(url, str) and url.strip():
            # Pas d'hôte chiffré typique ; on omet l'URL complète pour éviter
            # d'inciter le modèle à recopier des chemins numériques.
            entete += " (source web allowlist)"
        extrait = ""
        texte = _lire_texte_source(item, racine_depot)
        if texte:
            extrait = " ".join(texte.split())[:MAX_EXTRAIT_SOURCE]
            # Masquer les chiffres dans l'extrait envoyé (garde-fou entrée).
            extrait = _CHIFFRE.sub(" ", extrait)
            extrait = " ".join(extrait.split())
            sections = _titres_sections(texte)[:4]
            if sections:
                entete += " sections: " + " | ".join(sections)
        blocs.append(entete)
        if extrait:
            blocs.append(f"  extrait: {extrait}")
    return "\n".join(blocs) if blocs else "(aucune nouvelle)"


def _payload_chat(
    modele: str,
    nouvelles: list[dict],
    racine_depot=None,
    *,
    avec_faits: bool = True,
) -> dict:
    if avec_faits:
        systeme = _SYSTEME
        user = (
            "Extrais un résumé et des faits structurés pour le Lecteur/Faiseur. "
            "Chaque fait = une prise qualitative sourcée (source_index). "
            "Ancre = titre de section si dispo, sinon vide. "
            "Aucun chiffre. Pas de conseil d'ordre. JSON seul.\n\n"
            + _extraits_sources(nouvelles, racine_depot)
        )
        max_tokens = MAX_TOKENS_CHAT
    else:
        systeme = _SYSTEME_RESUME_SEUL
        user = (
            "Résume qualitativement ces sources inédites pour le Lecteur. "
            "Dis comment l'idée pourrait marcher (mécanisme) et quelle famille "
            "Artémis elle touche si c'est clair. Aucun chiffre. Pas de conseil "
            "d'ordre.\n\n"
            + _extraits_sources(nouvelles, racine_depot)
        )
        max_tokens = 220
    return {
        "model": modele,
        "temperature": 0.2,
        "max_tokens": max_tokens,
        "messages": [
            {"role": "system", "content": systeme},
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


def _parser_reponse_llm(brut: str) -> tuple[str, list[dict]]:
    """Parse JSON {resume, faits} ou repli texte → résumé seul."""
    texte = (brut or "").strip()
    if not texte:
        raise LlmRefuse("résumé vide")
    # Enlever fences markdown éventuelles.
    if texte.startswith("```"):
        lignes = texte.splitlines()
        if lignes and lignes[0].startswith("```"):
            lignes = lignes[1:]
        if lignes and lignes[-1].strip() == "```":
            lignes = lignes[:-1]
        texte = "\n".join(lignes).strip()
    try:
        obj = json.loads(texte)
    except json.JSONDecodeError:
        return _nettoyer_resume(texte), []
    if isinstance(obj, str):
        return _nettoyer_resume(obj), []
    if not isinstance(obj, dict):
        raise LlmRefuse("réponse LLM : objet ou texte attendu")
    resume_brut = obj.get("resume")
    if not isinstance(resume_brut, str):
        raise LlmRefuse("resume manquant dans JSON")
    resume = _nettoyer_resume(resume_brut)
    faits_brut = obj.get("faits")
    if faits_brut is None:
        return resume, []
    if not isinstance(faits_brut, list):
        raise LlmRefuse("faits : liste requise")
    return resume, [f for f in faits_brut if isinstance(f, dict)]


def _rattacher_sources(
    faits_brut: list[dict],
    nouvelles: list[dict],
    *,
    racine_depot=None,
) -> list[dict]:
    """Valide les faits et attache URL / chemin / ancre depuis les nouvelles."""
    propres: list[dict] = []
    for item in faits_brut[:MAX_FAITS]:
        try:
            fait = _nettoyer_fait(str(item.get("fait") or ""))
        except LlmRefuse:
            continue
        idx = item.get("source_index", 0)
        try:
            index = int(idx)
        except (TypeError, ValueError):
            index = 0
        if index < 0 or index >= len(nouvelles):
            index = 0
        source = nouvelles[index] if nouvelles else {}
        if not isinstance(source, dict):
            source = {}
        propre: dict = {"fait": fait}
        chemin = source.get("chemin")
        if isinstance(chemin, str) and chemin.strip():
            propre["chemin"] = chemin.strip()
        url = source.get("url")
        if isinstance(url, str) and url.strip().startswith("https://"):
            propre["source_url"] = url.strip()
        # Ancre : titre section fourni ou premier titre du fichier, slugifié.
        ancre_brute = item.get("ancre")
        titre_ancre = ""
        if isinstance(ancre_brute, str) and ancre_brute.strip() and _sans_chiffre(ancre_brute):
            titre_ancre = ancre_brute.strip()
        else:
            texte = _lire_texte_source(source, racine_depot)
            titres = _titres_sections(texte)
            if titres:
                titre_ancre = titres[0]
        if titre_ancre:
            slug = _slug_ancre(titre_ancre)
            if slug and _sans_chiffre(slug):
                propre["ancre"] = f"#{slug}"
                propre["ancre_titre"] = titre_ancre
        page = item.get("page")
        if isinstance(page, str) and page.strip() and _sans_chiffre(page):
            propre["page"] = page.strip()[:40]
        propres.append(propre)
    return propres


def valider_faits(donnees: Any) -> list[dict]:
    """Normalise la liste `faits` ; [] si absent / vide."""
    if donnees is None:
        return []
    if not isinstance(donnees, list):
        raise LlmRefuse("llm.faits : liste requise")
    propres: list[dict] = []
    for item in donnees[:MAX_FAITS]:
        if not isinstance(item, dict):
            raise LlmRefuse("fait invalide")
        fait = item.get("fait")
        if not isinstance(fait, str) or not fait.strip():
            raise LlmRefuse("fait.texte requis")
        propre = {"fait": _nettoyer_fait(fait)}
        for cle in ("chemin", "source_url", "ancre", "ancre_titre", "page"):
            val = item.get(cle)
            if isinstance(val, str) and val.strip():
                if cle in {"ancre", "ancre_titre", "page"} and not _sans_chiffre(val):
                    continue
                propre[cle] = val.strip()
        propres.append(propre)
    return propres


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
        "faits": [],
    }
    resume = donnees.get("resume")
    if etat == "ok":
        if not isinstance(resume, str) or not resume.strip():
            raise LlmRefuse("llm.resume requis si etat=ok")
        out["resume"] = _nettoyer_resume(resume)
        out["faits"] = valider_faits(donnees.get("faits"))
    elif resume is not None and resume != "":
        # Pas de faux résumé en skip/erreur.
        if isinstance(resume, str) and resume.strip():
            raise LlmRefuse("llm.resume interdit hors etat=ok")
    # Faits interdits hors ok (pas de faux takeaways).
    faits_hors = donnees.get("faits")
    if etat != "ok" and faits_hors not in (None, [], ()):
        if isinstance(faits_hors, list) and faits_hors:
            raise LlmRefuse("llm.faits interdit hors etat=ok")
    # provider / cle_env / modele : métadonnées de câblage, OK même en skip/erreur.
    out.update(
        _meta_llm(
            provider=donnees.get("provider") if isinstance(donnees.get("provider"), str) else None,
            cle_env=donnees.get("cle_env") if isinstance(donnees.get("cle_env"), str) else None,
            modele=donnees.get("modele") if isinstance(donnees.get("modele"), str) else None,
        )
    )
    extraction = donnees.get("extraction")
    if isinstance(extraction, str) and extraction.strip() in {"ok", "skip", "off", "vide"}:
        out["extraction"] = extraction.strip()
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
    """Résumé + faits sourcés optionnels. Soft-skip si clé / contenu absent.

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
            "faits": [],
            "extraction": "skip",
            "motif": f"cle absente ({cle_attendue}) - allowlist seule",
            **meta,
        }
    if not nouvelles:
        return {
            "etat": "skip",
            "resume": None,
            "faits": [],
            "extraction": "skip",
            "motif": "aucune nouvelle source a resumer (cle OK)",
            **meta,
        }

    nom_modele = modele if modele is not None else lire_modele(environ)
    url_chat = lire_url_chat(environ)
    meta_ok = {**meta, **_meta_llm(provider=provider, cle_env=cle_attendue, modele=nom_modele)}
    avec_faits = faits_actifs(environ)

    def _essai(cle_appel: str, modele_appel: str, url_appel: str) -> tuple[str, list, str]:
        corps = _payload_chat(
            modele_appel, nouvelles, racine_depot, avec_faits=avec_faits,
        )
        brut = _appeler_chat(cle_appel, corps, url=url_appel, ouvrir=ouvrir)
        if avec_faits:
            resume, faits_brut = _parser_reponse_llm(brut)
            faits = _rattacher_sources(faits_brut, nouvelles, racine_depot=racine_depot)
            extraction = "ok" if faits else "vide"
        else:
            resume = _nettoyer_resume(brut)
            faits = []
            extraction = "off"
        return resume, faits, extraction

    def _motif_ok(provider_ok: str, faits: list, *, repli_depuis: str | None = None) -> str:
        if repli_depuis:
            motif = f"repli xAI après échec {repli_depuis}"
        elif route is not None:
            motif = f"résumé LLM via routeur ({route.motif})"
        elif provider_ok == PROVIDER_APINEX:
            motif = "résumé LLM optionnel via APInex (propose-only, flag LLM_PROVIDER)"
        else:
            motif = "résumé LLM optionnel (propose-only)"
        if avec_faits and faits:
            motif += " + faits sourcés"
        elif avec_faits and not faits:
            motif += " (extraction vide — soft)"
        elif not avec_faits:
            motif += f" (faits off via {ENV_FAITS})"
        return motif

    def _erreur(exc: BaseException, meta_err: dict) -> dict:
        if isinstance(exc, LlmRefuse):
            motif = f"LLM soft-fail : {exc}"
        else:
            motif = f"LLM soft-fail : {type(exc).__name__}"
        return {
            "etat": "erreur",
            "resume": None,
            "faits": [],
            "extraction": "skip",
            "motif": motif,
            **meta_err,
        }

    try:
        resume, faits, extraction = _essai(api_key, nom_modele, url_chat)
        return {
            "etat": "ok",
            "resume": resume,
            "faits": faits,
            "extraction": extraction,
            "motif": _motif_ok(provider, faits),
            **meta_ok,
        }
    except (LlmRefuse, Exception) as exc:  # filet : jamais casser l'Éclaireur
        env_cles = environ if environ is not None else os.environ
        cle_xai = env_cles.get(ENV_CLE, "")
        cle_xai = cle_xai.strip() if isinstance(cle_xai, str) else ""
        if provider == PROVIDER_XAI or not cle_xai:
            return _erreur(exc, meta_ok)
        _, modele_xai, url_xai = routeur.specs_provider(PROVIDER_XAI, env_cles)
        meta_xai = {
            **meta,
            **_meta_llm(provider=PROVIDER_XAI, cle_env=ENV_CLE, modele=modele_xai),
        }
        try:
            resume, faits, extraction = _essai(cle_xai, modele_xai, url_xai)
            return {
                "etat": "ok",
                "resume": resume,
                "faits": faits,
                "extraction": extraction,
                "motif": _motif_ok(PROVIDER_XAI, faits, repli_depuis=provider),
                **meta_xai,
            }
        except (LlmRefuse, Exception) as exc_xai:
            return _erreur(exc_xai, meta_xai)


def markdown_faits(faits: list[dict]) -> str:
    """Markdown puces qualitatives (sans URL chiffrée) pour le Lecteur."""
    lignes = [
        "# Extrait Éclaireur",
        "",
        "Faits structurés sourcés (entrée allowlist). Sans chiffre. Live off.",
        "",
    ]
    for item in faits:
        if not isinstance(item, dict):
            continue
        fait = item.get("fait")
        if not isinstance(fait, str) or not fait.strip():
            continue
        if not _sans_chiffre(fait):
            continue
        lignes.append(f"- {fait.strip()}")
    lignes.append("")
    return "\n".join(lignes)

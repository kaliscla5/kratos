"""Éclaireur minimal : propose des sources inédites, saute le déjà vu.

Local par défaut. Option `--web` : fetch allowlist → HTML→texte →
`labo/agents/sources/`, puis scan. Secours Firecrawl si `FIRECRAWL_API_KEY`
(sinon fetch naïf seul). Résumé LLM **optionnel** si `XAI_API_KEY`
est défini (sinon soft-skip, allowlist seule) : résumé + faits sourcés
(URL / ancre) pour Lecteur/Faiseur. Pas d'ordre. Pas de live.
Empreintes / URLs dans `labo/sorties/registre/sources_vues.json`.

Usage :
  python -m labo.agents.eclaireur
  python -m labo.agents.eclaireur --web
"""

from __future__ import annotations

import hashlib
import json
import re
import sys
from datetime import UTC, datetime
from pathlib import Path

from labo.agents.eclaireur_llm import (
    LlmRefuse,
    markdown_faits,
    resumer_sources,
    valider_bloc_llm,
)
from labo.agents.eclaireur_web import fetcher_allowlist
from labo.juge.registre import _ecrire_atomique

RACINE_DEPOT = Path(__file__).resolve().parents[2]
DOSSIER_SOURCES = Path("labo") / "agents" / "sources"
NOM_EXTRAIT_FAITS = "extrait-eclaireur.md"
CHEMIN_ECLAIREUR = Path("labo") / "sorties" / "eclaireur.json"
CHEMIN_VUES = Path("labo") / "sorties" / "registre" / "sources_vues.json"
# Volume allowlist + notes familles : plus de sources inédites par scan (soft-skip déjà vu).
MAX_NOUVELLES = 12
_CHIFFRE = re.compile(r"\d")

CHAMPS_INTERDITS = frozenset({
    "resultat_usd", "resultat_pct", "perte_max_pct", "gagnants_pct",
    "score", "sharpe", "pnl", "prix", "spread", "bid", "ask",
    "recherche", "validation", "trades",
})


class EclaireurRefuse(ValueError):
    """Dossier vide, champs interdits, ou live/ordre."""


def _sans_chiffre(texte: str) -> bool:
    return not _CHIFFRE.search(texte or "")


def _empreinte(contenu: bytes) -> str:
    return hashlib.sha256(contenu).hexdigest()


def _lire_json(chemin: Path):
    if not chemin.is_file():
        return None
    try:
        return json.loads(chemin.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return None


def _vues(racine: Path) -> dict[str, dict]:
    """empreinte → métadonnées."""
    brut = _lire_json(racine / CHEMIN_VUES)
    if not isinstance(brut, list):
        return {}
    out: dict[str, dict] = {}
    for item in brut:
        if isinstance(item, dict) and item.get("empreinte"):
            out[str(item["empreinte"])] = item
    return out


def _titre_qualitatif(texte: str, chemin: Path) -> str:
    """Premier titre / puce sans chiffre ; sinon libellé sûr (jamais de chiffre)."""
    for brut in texte.splitlines():
        ligne = brut.strip()
        if not ligne:
            continue
        if ligne.startswith("#"):
            cand = ligne.lstrip("#").strip()
        elif ligne.startswith(("- ", "* ", "• ")):
            cand = ligne[2:].strip()
        else:
            continue
        if cand and _sans_chiffre(cand):
            return cand
    # Un stem du type « note-2 » ne doit pas faire échouer tout le scan.
    brut = chemin.stem.replace("-", " ").replace("_", " ")
    sans = _CHIFFRE.sub("", brut).strip()
    return sans or "source locale"


def lister_sources(racine: Path) -> list[Path]:
    dossier = racine / DOSSIER_SOURCES
    if not dossier.is_dir():
        return []
    return sorted(
        p for p in dossier.iterdir()
        if p.is_file() and p.suffix.lower() in {".md", ".txt"} and not p.name.startswith(".")
    )


def _ecrire_extrait_faits(
    racine: Path,
    faits: list[dict],
    *,
    horodatage: str,
    ecrire: bool = True,
) -> dict | None:
    """Écrit `extrait-eclaireur.md` (puces) pour alimenter Lecteur ; None si vide."""
    corps = markdown_faits(faits)
    # Au moins une puce qualitative.
    if "\n- " not in corps:
        return None
    dossier = racine / DOSSIER_SOURCES
    if ecrire:
        dossier.mkdir(parents=True, exist_ok=True)
    chemin = dossier / NOM_EXTRAIT_FAITS
    if ecrire:
        _ecrire_atomique(chemin, corps)
    emp = _empreinte(corps.encode("utf-8"))
    try:
        relatif = str(chemin.resolve().relative_to(racine.resolve()))
    except ValueError:
        relatif = str(DOSSIER_SOURCES / NOM_EXTRAIT_FAITS)
    return {
        "chemin": relatif,
        "titre": "Extrait Éclaireur",
        "empreinte": emp,
        "kind": "extrait_faits",
        "vu_le": horodatage,
    }


def valider_eclaireur(donnees: dict) -> dict:
    if not isinstance(donnees, dict):
        raise EclaireurRefuse("eclaireur : objet JSON attendu")
    interdits = sorted(CHAMPS_INTERDITS & set(donnees))
    if interdits:
        raise EclaireurRefuse(f"champs marché / PnL interdits : {', '.join(interdits)}")
    if donnees.get("ordre") is True:
        raise EclaireurRefuse("ordre doit rester false")
    if donnees.get("live") is True:
        raise EclaireurRefuse("live doit rester false")
    nouvelles = donnees.get("nouvelles")
    sautees = donnees.get("sautees")
    if not isinstance(nouvelles, list):
        raise EclaireurRefuse("nouvelles : liste requise")
    if not isinstance(sautees, list):
        raise EclaireurRefuse("sautees : liste requise")
    propres = []
    for item in nouvelles:
        if not isinstance(item, dict):
            raise EclaireurRefuse("nouvelle source invalide")
        chemin = item.get("chemin")
        titre = item.get("titre")
        empreinte = item.get("empreinte")
        if not isinstance(chemin, str) or not chemin.strip():
            raise EclaireurRefuse("chemin source requis")
        if not isinstance(titre, str) or not titre.strip():
            raise EclaireurRefuse("titre qualitatif requis")
        if not _sans_chiffre(titre):
            raise EclaireurRefuse(f"titre avec chiffre refusé : {titre!r}")
        if not isinstance(empreinte, str) or len(empreinte) < 16:
            raise EclaireurRefuse("empreinte manquante")
        propre = {
            "chemin": chemin.strip(),
            "titre": titre.strip(),
            "empreinte": empreinte,
        }
        url = item.get("url")
        if isinstance(url, str) and url.strip():
            propre["url"] = url.strip()
        emp_texte = item.get("empreinte_texte")
        if isinstance(emp_texte, str) and len(emp_texte) >= 16:
            propre["empreinte_texte"] = emp_texte
        kind = item.get("kind")
        if isinstance(kind, str) and kind.strip() in {"extrait_faits", "source", "web"}:
            propre["kind"] = kind.strip()
        propres.append(propre)
    motif = donnees.get("motif") or "sources locales inédites ; déjà vu sauté"
    out = {
        "role": "eclaireur",
        "dossier": donnees.get("dossier") or str(DOSSIER_SOURCES),
        "nouvelles": propres[:MAX_NOUVELLES],
        "sautees": [str(s) for s in sautees if isinstance(s, str)],
        "motif": motif,
        "horodatage": donnees.get("horodatage"),
        "ordre": False,
        "live": False,
    }
    web = donnees.get("web")
    if isinstance(web, dict):
        out["web"] = {
            "sautees": [str(s) for s in web.get("sautees", []) if isinstance(s, str)],
            "refusees": [str(s) for s in web.get("refusees", []) if isinstance(s, str)],
            "domaines": [str(d) for d in web.get("domaines", []) if isinstance(d, str)],
        }
        fc_in = web.get("firecrawl")
        if isinstance(fc_in, dict):
            fc_out: dict = {
                "etat": str(fc_in.get("etat") or "skip"),
                "cle_env": str(fc_in.get("cle_env") or "FIRECRAWL_API_KEY"),
                "actif": bool(fc_in.get("actif")),
                "utilises": int(fc_in.get("utilises") or 0),
                "erreurs": int(fc_in.get("erreurs") or 0),
            }
            motif_fc = fc_in.get("motif")
            if isinstance(motif_fc, str) and motif_fc.strip():
                fc_out["motif"] = motif_fc.strip()
            out["web"]["firecrawl"] = fc_out
    llm = donnees.get("llm")
    if llm is not None:
        try:
            bloc = valider_bloc_llm(llm)
        except LlmRefuse as exc:
            raise EclaireurRefuse(str(exc)) from exc
        if bloc is not None:
            out["llm"] = bloc
    return out


def explorer(
    *,
    racine_depot: Path | None = None,
    maintenant: datetime | None = None,
    ecrire: bool = True,
    fetch_web: bool = False,
    ouvrir_http=None,
    llm: bool = True,
    ouvrir_llm=None,
    environ_llm: dict[str, str] | None = None,
) -> dict:
    """Parcourt les sources locales (après fetch optionnel), propose les inédites.

    `llm=True` (défaut) : tente un résumé si `XAI_API_KEY` est présent ;
    sinon soft-skip. `llm=False` force l'absence de bloc LLM (tests locaux).
    """
    racine = Path(racine_depot) if racine_depot else RACINE_DEPOT
    deja = _vues(racine)
    horodatage = (maintenant or datetime.now(UTC)).astimezone(UTC).isoformat()
    rapport_web = None

    if fetch_web:
        rapport_web = fetcher_allowlist(
            racine_depot=racine,
            enregistrements_vues=deja,
            ecrire=ecrire,
            ouvrir=ouvrir_http,
            environ=environ_llm,
        )

    fichiers = lister_sources(racine)
    if not fichiers:
        raise EclaireurRefuse(
            f"aucune source dans {DOSSIER_SOURCES} — ajouter des .md / .txt "
            "locaux ou lancer avec --web (allowlist)"
        )
    nouvelles: list[dict] = []
    sautees: list[str] = []
    a_memoriser: list[dict] = []

    # Index URL déjà vues (dédup web même si empreinte change).
    urls_vues: set[str] = set()
    for meta in deja.values():
        u = meta.get("url")
        if isinstance(u, str) and u.strip():
            urls_vues.add(u.strip())

    for chemin in fichiers:
        brut = chemin.read_bytes()
        emp = _empreinte(brut)
        try:
            relatif = str(chemin.resolve().relative_to(racine.resolve()))
        except ValueError:
            relatif = str(chemin)
        if emp in deja:
            sautees.append(relatif)
            continue
        texte = brut.decode("utf-8", errors="replace")
        url_meta = None
        for ligne in texte.splitlines()[:8]:
            if ligne.startswith("URL : https://"):
                url_meta = ligne[len("URL : "):].strip()
                break
        if url_meta and url_meta in urls_vues:
            sautees.append(relatif)
            continue
        # Empreinte du corps utile (après en-tête URL) pour dédup web croisée.
        emp_texte = None
        if url_meta:
            apres = texte.split("\n\n", 2)
            corps_utile = apres[-1] if len(apres) >= 2 else texte
            emp_texte = hashlib.sha256(corps_utile.encode("utf-8")).hexdigest()
        item = {
            "chemin": relatif,
            "titre": _titre_qualitatif(texte, chemin),
            "empreinte": emp,
        }
        if url_meta:
            item["url"] = url_meta
        if emp_texte:
            item["empreinte_texte"] = emp_texte
        if len(nouvelles) < MAX_NOUVELLES:
            nouvelles.append(item)
            mem = {**item, "vu_le": horodatage}
            a_memoriser.append(mem)
            if url_meta:
                urls_vues.add(url_meta)
        else:
            # trop de nouvelles d'un coup : on ne marque pas encore les suivantes
            pass

    motif = "sources locales inédites ; déjà vu sauté"
    if fetch_web:
        motif = "fetch allowlist + sources locales ; déjà vu / URL sauté"

    payload = {
        "dossier": str(DOSSIER_SOURCES),
        "nouvelles": nouvelles,
        "sautees": sautees,
        "motif": motif,
        "horodatage": horodatage,
        "ordre": False,
        "live": False,
    }
    if rapport_web is not None:
        web_bloc: dict = {
            "sautees": list(rapport_web.get("sautees") or []),
            "refusees": list(rapport_web.get("refusees") or []),
            "domaines": list(rapport_web.get("domaines") or []),
        }
        fc_bloc = rapport_web.get("firecrawl")
        if isinstance(fc_bloc, dict):
            web_bloc["firecrawl"] = {
                "etat": str(fc_bloc.get("etat") or "skip"),
                "cle_env": str(fc_bloc.get("cle_env") or "FIRECRAWL_API_KEY"),
                "actif": bool(fc_bloc.get("actif")),
                "utilises": int(fc_bloc.get("utilises") or 0),
                "erreurs": int(fc_bloc.get("erreurs") or 0),
            }
            motif_fc = fc_bloc.get("motif")
            if isinstance(motif_fc, str) and motif_fc.strip():
                web_bloc["firecrawl"]["motif"] = motif_fc.strip()
        payload["web"] = web_bloc

    if llm:
        bloc_llm = resumer_sources(
            nouvelles,
            racine_depot=racine,
            environ=environ_llm,
            ouvrir=ouvrir_llm,
        )
        # Extrait markdown pour Lecteur : puces qualitatives (pas d'UI).
        faits = bloc_llm.get("faits") if isinstance(bloc_llm, dict) else None
        if (
            isinstance(bloc_llm, dict)
            and bloc_llm.get("etat") == "ok"
            and isinstance(faits, list)
            and faits
        ):
            extrait = _ecrire_extrait_faits(
                racine,
                faits,
                horodatage=horodatage,
                ecrire=ecrire,
            )
            if extrait is not None:
                # En tête : Lecteur / boucle voient d'abord les takeaways sourcés.
                nouvelles = [extrait, *nouvelles][:MAX_NOUVELLES]
                payload["nouvelles"] = nouvelles
                a_memoriser.append({**extrait, "vu_le": horodatage})
                motif_base = payload.get("motif") or motif
                payload["motif"] = f"{motif_base} ; faits sourcés → extrait Lecteur"
        payload["llm"] = bloc_llm

    rapport = valider_eclaireur(payload)

    if ecrire:
        _ecrire_atomique(
            racine / CHEMIN_ECLAIREUR,
            json.dumps(rapport, ensure_ascii=False, indent=2) + "\n",
        )
        if a_memoriser:
            brut_vues = _lire_json(racine / CHEMIN_VUES)
            anciennes = brut_vues if isinstance(brut_vues, list) else []
            vus = {str(x.get("empreinte")): x for x in anciennes if isinstance(x, dict)}
            for item in a_memoriser:
                vus[item["empreinte"]] = item
            liste = sorted(vus.values(), key=lambda x: str(x.get("vu_le") or ""))
            _ecrire_atomique(
                racine / CHEMIN_VUES,
                json.dumps(liste, ensure_ascii=False, indent=2) + "\n",
            )
    return rapport


def lire_eclaireur(racine_depot: Path | None = None) -> dict | None:
    racine = Path(racine_depot) if racine_depot else RACINE_DEPOT
    chemin = racine / CHEMIN_ECLAIREUR
    if not chemin.is_file():
        return None
    try:
        return valider_eclaireur(json.loads(chemin.read_text(encoding="utf-8")))
    except (json.JSONDecodeError, EclaireurRefuse):
        return None


def main(argv: list[str] | None = None) -> None:
    args = list(argv if argv is not None else sys.argv[1:])
    fetch_web = False
    if "--web" in args:
        fetch_web = True
        args = [a for a in args if a != "--web"]
    if args:
        raise SystemExit("usage : python -m labo.agents.eclaireur [--web]")
    rapport = explorer(fetch_web=fetch_web)
    from labo.console_utf8 import print_json, print_ligne

    print_json(rapport)
    print_ligne(
        "ecrit : labo/sorties/eclaireur.json - "
        "relancer `python -m labo.sorties.ecrire` pour agents.json. "
        "Pas d'autopilote merge."
    )


if __name__ == "__main__":
    main()

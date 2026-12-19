"""Matérialise proposition(s) → familles un point dans le catalogue.

Lit `proposition.json` et/ou `prochaines` (dernier_passage), écrit jusqu'à N
modules `labo/strategies/<slug>.py` (grille d'un point = params ⊕ delta).
Soft-skip si déjà présent / déjà jugé / famille inconnue / live-ordre.
Live et ordre restent false. Pas d'INTERRUPTEUR.

Pause anti-spam juge : env `KRATOS_PAUSE_MATERIALISER` ∈ {1,true,oui,on}
→ etat `pause`, aucune écriture (faiseur peut encore proposer). Actions :
défaut `0` (écrit les grilles). Re-pause : `KRATOS_PAUSE_MATERIALISER=1`.

Supporte les racines : pause*, barre*, londres*, newyork*, orc*, pullback*,
sweep*, tjr*. Pause auto = journalier seulement ; les autres gardent l'unité source.

Usage :
  python -m labo.agents.materialiser
  python -m labo.agents.materialiser --ecrire
  python -m labo.agents.materialiser --ecrire --limite 8
"""

from __future__ import annotations

import argparse
import json
import os
import re
from datetime import UTC, datetime
from pathlib import Path
from typing import Mapping

from labo.agents.faiseur import (
    PropositionRefusee,
    RACINES_STOP_DENSIFIER,
    _cle_essai,
    _deja_juge,
    _essais_deja_juges,
    construire_depuis_proche,
    densifier_autorise,
    lire_proposition,
    params_entiers_ok,
    racine_logique,
    valider_proposition,
)
from labo.juge.registre import _ecrire_atomique
from labo.strategies.catalogue import catalogue

RACINE_DEPOT = Path(__file__).resolve().parents[2]
DOSSIER_STRATEGIES = Path("labo") / "strategies"
CHEMIN_RAPPORT = Path("labo") / "sorties" / "materialisation.json"
CHEMIN_PASSAGE = Path("labo") / "sorties" / "dernier_passage.json"

# Anti-spam juge (Faiseur→materialiser→path trigger). Actions : vars défaut « 0 ».
ENV_PAUSE_MATERIALISER = "KRATOS_PAUSE_MATERIALISER"
_PAUSE_OUI = frozenset({"1", "true", "oui", "on", "yes"})
_MOTIF_PAUSE = (
    "materialiser en pause (KRATOS_PAUSE_MATERIALISER) — "
    "aucune grille ; stop spam juge / faux positifs"
)

# Débit Actions : 5–16 / run ; 16 ≈ file prochaines (ultra-proches V4 + multi-famille).
BATCH_DEFAUT = 16
# Crans candidats à essayer par entrée prochaines avant de passer à la suivante.
MAX_TENTATIVES_PAR_PROCHE = 16


def materialiser_en_pause(environ: Mapping[str, str] | None = None) -> bool:
    """True si matérialisation coupée (anti-spam juge). Absente = pas de pause locale."""
    env = os.environ if environ is None else environ
    brut = str(env.get(ENV_PAUSE_MATERIALISER, "") or "").strip().lower()
    return brut in _PAUSE_OUI


def _rapport_pause(*, batch: bool, limite: int | None = None) -> dict:
    """Rapport stable quand le flag pause est actif — zéro écriture stratégie."""
    out = {
        "etat": "pause",
        "motif": _MOTIF_PAUSE,
        "ecrits": 0,
        "prets": 0,
        "skips": 0,
        "items": [],
        "skips_detail": [],
        "chemins": [],
        "role": "materialiser",
        "batch": batch,
        "ecrit": False,
        "ordre": False,
        "live": False,
        "pause": True,
    }
    if limite is not None:
        out["limite"] = limite
    return out

# Parent Python par racine logique : (module, classe, unités auto autorisées).
PARENTS = {
    "pause": ("labo.strategies.pause", "Pause", frozenset({"1j"})),
    "barre": ("labo.strategies.barre", "Barre", frozenset({"1j", "1h", "15min"})),
    "londres": ("labo.strategies.londres", "Londres", frozenset({"15min"})),
    "newyork": ("labo.strategies.newyork", "Newyork", frozenset({"15min"})),
    "orc": ("labo.strategies.orc", "Orc", frozenset({"15min"})),
    "pullback": ("labo.strategies.pullback", "Pullback", frozenset({"15min"})),
    "sweep": ("labo.strategies.sweep", "Sweep", frozenset({"15min", "1h"})),
    "tjr": ("labo.strategies.tjr", "Tjr", frozenset({"15min"})),
}

# Idées sans chiffre (contrat cartes) — une par levier.
_IDEES = {
    "tenue": (
        "Une tenue un peu plus courte ou plus longue peut aider à tenir "
        "la perte max sans retoucher le stop."
    ),
    "pause": (
        "Une fenêtre de pause un peu différente peut limiter les entrées "
        "trop fréquentes tout en gardant le sens."
    ),
    "amplitude": (
        "Un stop un peu plus près ou plus large peut limiter la plus mauvaise "
        "descente sans trop couper les entrées."
    ),
    "fenetre": (
        "Une fenêtre un peu différente peut changer le milieu et les bords "
        "sans toucher au reste du risque."
    ),
    "objectif_r": (
        "Un objectif un peu plus près ou plus loin peut clarifier si le gain "
        "tient sans changer le filtre d'entrée."
    ),
    "objectif_r_max": (
        "Un plafond d'objectif un peu différent peut borner les sorties "
        "sans modifier le setup d'entrée."
    ),
    "breakeven_r": (
        "Un seuil de breakeven un peu différent peut protéger plus tôt "
        "ou laisser plus de place au trade."
    ),
    "ema": (
        "Une moyenne un peu plus rapide ou plus lente peut filtrer autrement "
        "le sens sans changer le range."
    ),
    "swing": (
        "Un swing un peu plus court ou plus long peut changer la sensibilité "
        "du balayage sans toucher à l'objectif."
    ),
    "buffer_atr": (
        "Un buffer ATR un peu différent peut serrer ou élargir le stop "
        "autour du pullback."
    ),
    "impulsion": (
        "Un seuil d'impulsion un peu différent peut filtrer les fausses "
        "cassures sans changer la cible."
    ),
}
_IDEE_DEFAUT = (
    "Une variante contrôlée d'un seul levier peut clarifier si la perte max "
    "tient sans changer le reste de la grille."
)


class MaterialisationRefusee(ValueError):
    """Proposition absente, live/ordre, famille inconnue, ou conflit catalogue."""


def _slug_valeur(valeur) -> str:
    if isinstance(valeur, float) and not valeur.is_integer():
        return str(valeur).replace(".", "p")
    if isinstance(valeur, float) and valeur.is_integer():
        return str(int(valeur))
    return str(valeur).replace(".", "p")


def _nom_variante(strategie_id: str, delta: dict) -> str:
    """Nom module/classe stable : pausegain + tenue=3 → pausegaintenue3."""
    base = strategie_id.rsplit("-", 1)[0] if "-" in strategie_id else strategie_id
    base = re.sub(r"[^a-z0-9]", "", base.lower())
    if not delta:
        return f"{base}point"
    cle, val = next(iter(delta.items()))
    cle = re.sub(r"[^a-z0-9]", "", str(cle).lower())
    return f"{base}{cle}{_slug_valeur(val)}"


def _params_finaux(proposition: dict) -> dict:
    params = dict(proposition.get("params") or {})
    params.update(dict(proposition.get("delta_grille") or {}))
    return params


def _grille_un_point(params: dict) -> dict[str, list]:
    grille: dict[str, list] = {}
    for cle in sorted(params):
        val = params[cle]
        if isinstance(val, bool) or not isinstance(val, (int, float)):
            raise MaterialisationRefusee(f"paramètre non numérique refusé : {cle}")
        if isinstance(val, float) and val.is_integer() and cle in (
            "pause", "tenue", "fenetre", "ema", "heure_sortie", "swing",
            "mss_barres", "atr", "corps_ref", "haut_ref",
            "ema_lente", "ema_rapide", "ema_pullback",
        ):
            val = int(val)
        grille[cle] = [val]
    if not grille:
        raise MaterialisationRefusee("grille vide")
    return grille


def _norm_param(valeur):
    if isinstance(valeur, bool):
        return valeur
    if isinstance(valeur, (int, float)):
        return float(valeur)
    return valeur


def _params_deja_materialises(strategie_id: str, params: dict) -> bool:
    """True si un point cousin (même racine) du catalogue a exactement ces params."""
    from itertools import product

    cible = tuple(sorted((k, _norm_param(v)) for k, v in params.items()))
    racine = racine_logique(strategie_id)
    for s in catalogue():
        if racine_logique(s.id) != racine:
            continue
        cles = sorted(s.grille)
        for valeurs in product(*(s.grille[k] for k in cles)):
            autre = dict(zip(cles, valeurs))
            if tuple(sorted((k, _norm_param(v)) for k, v in autre.items())) == cible:
                return True
    return False


def _fichier_existe(racine: Path, nom: str) -> bool:
    return (racine / DOSSIER_STRATEGIES / f"{nom}.py").is_file()


def _idee(delta: dict) -> str:
    if not delta:
        return _IDEE_DEFAUT
    cle = next(iter(delta))
    return _IDEES.get(str(cle), _IDEE_DEFAUT)


def _repr_grille(grille: dict[str, list]) -> str:
    parts = []
    for k, vals in grille.items():
        inner = ", ".join(repr(v) for v in vals)
        parts.append(f'"{k}": [{inner}]')
    return "{" + ", ".join(parts) + "}"


def _source_python(
    *,
    nom: str,
    unite: str,
    grille: dict[str, list],
    delta: dict,
    proposition: dict,
    module: str,
    parent: str,
) -> str:
    classe = nom[:1].upper() + nom[1:]
    if delta:
        cle, val = next(iter(delta.items()))
        levier = f"un levier ({cle}={val})"
    else:
        levier = "grille d'un point"
    idee = _idee(delta)
    if any(ch.isdigit() for ch in idee):
        raise MaterialisationRefusee("idée générée contient un chiffre")
    motif = (proposition.get("motif") or "").replace("\n", " ").strip()
    doc_motif = motif[:160] if motif else "proposition Faiseur"
    return f'''"""Variante contrôlée auto : {levier}.

Source : labo/sorties/proposition.json — {doc_motif}
# déclenche le juge (concurrency cancel-in-progress)
"""

from {module} import {parent}


class {classe}({parent}):
    description = (
        "Variante {parent} générée depuis une proposition Faiseur : "
        "grille d'un point, un seul levier, live éteint."
    )
    idee = (
        "{idee}"
    )
    unites = ("{unite}",)
    grille = {_repr_grille(grille)}

    def __init__(self, unite: str):
        super().__init__(unite)
        if unite != "{unite}":
            raise ValueError(f"{nom} ne lit que '{unite}', reçu : {{unite}}")
        self.id = "{nom}-{unite}"
'''


def preparer(
    racine_depot: Path | None = None,
    *,
    proposition: dict | None = None,
) -> dict:
    """Calcule la matérialisation sans écrire. Soft-skip → etat skip."""
    racine = Path(racine_depot) if racine_depot else RACINE_DEPOT
    if proposition is None:
        proposition = lire_proposition(racine)
    if not proposition:
        return {
            "etat": "skip",
            "motif": "proposition absente ou invalide",
            "ecrit": False,
            "ordre": False,
            "live": False,
        }
    try:
        prop = valider_proposition(proposition)
    except PropositionRefusee as err:
        return {
            "etat": "skip",
            "motif": f"proposition refusée : {err}",
            "ecrit": False,
            "ordre": False,
            "live": False,
        }
    if prop.get("live") is True or prop.get("ordre") is True:
        raise MaterialisationRefusee("live/ordre doivent rester false")

    sid = prop.get("strategie_id") or ""
    racine_fam = racine_logique(sid)
    parent_info = PARENTS.get(racine_fam)
    if not parent_info:
        return {
            "etat": "skip",
            "motif": f"famille non supportée pour auto-variante : {sid}",
            "strategie_id": sid,
            "ecrit": False,
            "ordre": False,
            "live": False,
        }
    module, parent, unites_ok = parent_info

    unite = sid.rsplit("-", 1)[-1] if "-" in sid else next(iter(unites_ok))
    if unite not in unites_ok:
        return {
            "etat": "skip",
            "motif": f"unité non supportée pour auto-variante {racine_fam} : {unite}",
            "strategie_id": sid,
            "ecrit": False,
            "ordre": False,
            "live": False,
        }

    delta = dict(prop.get("delta_grille") or {})
    params = _params_finaux(prop)
    if not params_entiers_ok(sid, params):
        return {
            "etat": "skip",
            "motif": f"paramètre non entier refusé : {params}",
            "strategie_id": sid,
            "params": params,
            "ecrit": False,
            "ordre": False,
            "live": False,
        }
    if _params_deja_materialises(sid, params):
        return {
            "etat": "skip",
            "motif": f"params déjà dans le catalogue : {params}",
            "strategie_id": sid,
            "params": params,
            "ecrit": False,
            "ordre": False,
            "live": False,
        }

    # Saute aussi le déjà jugé (cousins même logique).
    passage = None
    chemin_passage = racine / "labo" / "sorties" / "dernier_passage.json"
    if chemin_passage.is_file():
        try:
            passage = json.loads(chemin_passage.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            passage = None
    deja = _essais_deja_juges(racine, passage if isinstance(passage, dict) else None)
    if _deja_juge(sid, params, deja):
        return {
            "etat": "skip",
            "motif": f"déjà jugé (ou cousin {racine_fam}*) : {params}",
            "strategie_id": sid,
            "params": params,
            "ecrit": False,
            "ordre": False,
            "live": False,
        }

    nom = _nom_variante(sid, delta)
    if _fichier_existe(racine, nom):
        return {
            "etat": "skip",
            "motif": f"fichier déjà présent : {DOSSIER_STRATEGIES / (nom + '.py')}",
            "nom": nom,
            "strategie_id": f"{nom}-{unite}",
            "params": params,
            "ecrit": False,
            "ordre": False,
            "live": False,
        }

    grille = _grille_un_point(params)
    source = _source_python(
        nom=nom,
        unite=unite,
        grille=grille,
        delta=delta,
        proposition=prop,
        module=module,
        parent=parent,
    )
    return {
        "etat": "pret",
        "nom": nom,
        "classe": nom[:1].upper() + nom[1:],
        "strategie_id": f"{nom}-{unite}",
        "famille_source": sid,
        "racine": racine_fam,
        "parent": parent,
        "unite": unite,
        "params": params,
        "delta_grille": delta,
        "grille": grille,
        "chemin": str(DOSSIER_STRATEGIES / f"{nom}.py"),
        "source": source,
        "motif": prop.get("motif") or "",
        "ecrit": False,
        "ordre": False,
        "live": False,
    }


def _ecrire_module(racine: Path, rapport: dict) -> dict:
    """Écrit le .py stratégie + marque le rapport comme écrit."""
    chemin = racine / rapport["chemin"]
    chemin.parent.mkdir(parents=True, exist_ok=True)
    tmp = chemin.with_suffix(".py.tmp")
    tmp.write_text(rapport["source"], encoding="utf-8")
    tmp.replace(chemin)
    out = dict(rapport)
    out["ecrit"] = True
    out["etat"] = "ecrit"
    return out


def _sans_source(rapport: dict) -> dict:
    return {k: v for k, v in rapport.items() if k != "source"}


def _marquer_deja(deja: set[tuple], proposition: dict) -> None:
    """Anti-doublon batch : le point (params ⊕ delta) ne sera plus re-proposé."""
    sid = proposition.get("strategie_id") or ""
    params = _params_finaux(proposition)
    deja.add(_cle_essai(sid, params))


def materialiser(
    racine_depot: Path | None = None,
    *,
    maintenant: datetime | None = None,
    ecrire: bool = True,
    proposition: dict | None = None,
    environ: Mapping[str, str] | None = None,
) -> dict:
    """Prépare puis, si `--ecrire` / ecrire=True, écrit le module stratégie."""
    racine = Path(racine_depot) if racine_depot else RACINE_DEPOT
    horodatage = (maintenant or datetime.now(UTC)).astimezone(UTC).isoformat()
    if materialiser_en_pause(environ):
        rapport = _rapport_pause(batch=False)
        rapport["horodatage"] = horodatage
        if ecrire:
            _ecrire_atomique(
                racine / CHEMIN_RAPPORT,
                json.dumps(rapport, ensure_ascii=False, indent=2) + "\n",
            )
        return rapport
    rapport = preparer(racine, proposition=proposition)
    rapport["horodatage"] = horodatage
    rapport["role"] = "materialiser"
    rapport["batch"] = False
    if rapport.get("etat") != "pret" or not ecrire:
        if ecrire and rapport.get("etat") == "skip":
            _ecrire_atomique(
                racine / CHEMIN_RAPPORT,
                json.dumps(_sans_source(rapport), ensure_ascii=False, indent=2) + "\n",
            )
        return rapport

    rapport = _ecrire_module(racine, rapport)
    _ecrire_atomique(
        racine / CHEMIN_RAPPORT,
        json.dumps(_sans_source(rapport), ensure_ascii=False, indent=2) + "\n",
    )
    return rapport


def _lire_passage(racine: Path) -> dict | None:
    chemin = racine / CHEMIN_PASSAGE
    if not chemin.is_file():
        return None
    try:
        brut = json.loads(chemin.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return None
    return brut if isinstance(brut, dict) else None


def _essayer_proposition(
    racine: Path,
    proposition: dict,
    *,
    ecrire: bool,
    deja: set[tuple],
    noms_reserves: set[str],
) -> dict:
    """Prépare / écrit une prop ; marque toujours le point dans `deja` (anti-boucle)."""
    _marquer_deja(deja, proposition)
    rapport = preparer(racine, proposition=proposition)
    nom = rapport.get("nom")
    if (
        rapport.get("etat") == "pret"
        and isinstance(nom, str)
        and nom in noms_reserves
    ):
        return {
            "etat": "skip",
            "motif": f"slug déjà réservé dans ce batch : {nom}",
            "nom": nom,
            "strategie_id": rapport.get("strategie_id"),
            "params": rapport.get("params"),
            "ecrit": False,
            "ordre": False,
            "live": False,
        }
    if rapport.get("etat") == "pret" and ecrire:
        rapport = _ecrire_module(racine, rapport)
    if rapport.get("etat") in ("pret", "ecrit") and isinstance(nom, str):
        noms_reserves.add(nom)
    return rapport


def materialiser_batch(
    racine_depot: Path | None = None,
    *,
    limite: int = BATCH_DEFAUT,
    maintenant: datetime | None = None,
    ecrire: bool = True,
    environ: Mapping[str, str] | None = None,
) -> dict:
    """Matérialise jusqu'à `limite` points inédits (proposition + prochaines).

    Boucle rejet → juge : proposition.json courante, puis chaque entrée de
    `prochaines` (jetee / hasard-gardee / retenue, toutes racines). Pour une
    même prochaine, enchaîne les crans candidats jusqu'à un écrit ou épuisement.
    Anti-doublon : déjà jugé, catalogue, fichier, slug batch, points marqués.
    Pause (`KRATOS_PAUSE_MATERIALISER`) : aucun fichier, etat `pause`.
    """
    racine = Path(racine_depot) if racine_depot else RACINE_DEPOT
    maintenant = maintenant or datetime.now(UTC)
    limite = max(0, int(limite))
    if materialiser_en_pause(environ):
        rapport = _rapport_pause(batch=True, limite=limite)
        rapport["horodatage"] = maintenant.astimezone(UTC).isoformat()
        if ecrire:
            _ecrire_atomique(
                racine / CHEMIN_RAPPORT,
                json.dumps(rapport, ensure_ascii=False, indent=2) + "\n",
            )
        return rapport
    passage = _lire_passage(racine)
    deja = _essais_deja_juges(racine, passage)
    noms_reserves: set[str] = set()
    ecrits: list[dict] = []
    prets: list[dict] = []
    skips: list[dict] = []

    def _prendre(rapport: dict) -> bool:
        """True si on a rempli un slot (écrit ou prêt dry-run)."""
        slim = _sans_source(rapport)
        if rapport.get("etat") == "ecrit":
            ecrits.append(slim)
            return True
        if rapport.get("etat") == "pret":
            prets.append(slim)
            return True
        skips.append({
            "etat": "skip",
            "motif": rapport.get("motif") or "",
            "strategie_id": rapport.get("strategie_id"),
            "params": rapport.get("params"),
        })
        return False

    # 1) Proposition Faiseur courante (si présente et encore autorisée).
    prop_courante = lire_proposition(racine)
    if prop_courante and len(ecrits) + len(prets) < limite:
        sid_prop = prop_courante.get("strategie_id") or ""
        if densifier_autorise(sid_prop, prop_courante.get("delta_grille") or {}):
            if not _deja_juge(
                sid_prop,
                _params_finaux(prop_courante),
                deja,
            ):
                _prendre(_essayer_proposition(
                    racine, prop_courante, ecrire=ecrire, deja=deja,
                    noms_reserves=noms_reserves,
                ))
        else:
            skips.append({
                "etat": "skip",
                "motif": f"densifier stoppé (famille en perte / levier hors risque) : {sid_prop}",
                "strategie_id": sid_prop,
                "params": prop_courante.get("params"),
            })

    # 2) File prochaines — pause inédite, pullback risque, barre.
    #    Stop densifier sweep / tjr / orc / londres / newyork (recherche en perte).
    prochaines = (passage or {}).get("prochaines") or []
    for proche in prochaines:
        if len(ecrits) + len(prets) >= limite:
            break
        if not isinstance(proche, dict):
            continue
        sid_proche = proche.get("strategie_id") or ""
        if racine_logique(sid_proche) in RACINES_STOP_DENSIFIER:
            skips.append({
                "etat": "skip",
                "motif": f"densifier stoppé (recherche en perte) : {sid_proche}",
                "strategie_id": sid_proche,
            })
            continue
        for _ in range(MAX_TENTATIVES_PAR_PROCHE):
            if len(ecrits) + len(prets) >= limite:
                break
            try:
                prop = construire_depuis_proche(
                    proche,
                    horodatage_passage=(passage or {}).get("horodatage"),
                    maintenant=maintenant,
                    deja_juges=deja,
                )
            except PropositionRefusee as err:
                skips.append({
                    "etat": "skip",
                    "motif": str(err),
                    "strategie_id": proche.get("strategie_id"),
                })
                break
            if not densifier_autorise(
                prop.get("strategie_id") or "",
                prop.get("delta_grille") or {},
            ):
                _marquer_deja(deja, prop)
                skips.append({
                    "etat": "skip",
                    "motif": (
                        "levier hors risque pullback / densifier stoppé : "
                        f"{prop.get('strategie_id')}"
                    ),
                    "strategie_id": prop.get("strategie_id"),
                    "params": prop.get("params"),
                })
                continue
            slot = _prendre(_essayer_proposition(
                racine, prop, ecrire=ecrire, deja=deja,
                noms_reserves=noms_reserves,
            ))
            if slot:
                # Une réussite par entrée prochaines → diversité multi-famille.
                break

    horodatage = maintenant.astimezone(UTC).isoformat()
    n_ok = len(ecrits) if ecrire else len(prets)
    if ecrire and ecrits:
        etat = "ecrit"
        motif = f"{len(ecrits)} stratégie(s) matérialisée(s) (limite {limite})"
    elif not ecrire and prets:
        etat = "pret"
        motif = f"{len(prets)} stratégie(s) prêtes dry-run (limite {limite})"
    else:
        etat = "skip"
        motif = (
            f"aucune inédite (limite {limite}, "
            f"{len(skips)} skip(s), prochaines={len(prochaines)})"
        )

    rapport = {
        "etat": etat,
        "motif": motif,
        "limite": limite,
        "ecrits": len(ecrits),
        "prets": len(prets),
        "skips": len(skips),
        "items": ecrits if ecrire else prets,
        "skips_detail": skips[:20],
        "chemins": [i.get("chemin") for i in (ecrits if ecrire else prets) if i.get("chemin")],
        "horodatage": horodatage,
        "role": "materialiser",
        "batch": True,
        "ecrit": bool(ecrits) if ecrire else False,
        "ordre": False,
        "live": False,
    }
    if ecrire:
        _ecrire_atomique(
            racine / CHEMIN_RAPPORT,
            json.dumps(rapport, ensure_ascii=False, indent=2) + "\n",
        )
    return rapport


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(
        description=(
            "Matérialise proposition.json + prochaines → stratégies un point "
            f"(batch multi-familles, défaut {BATCH_DEFAUT}/run)"
        )
    )
    parser.add_argument(
        "--ecrire",
        action="store_true",
        help="Écrit les fichiers stratégie (sinon dry-run)",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Alias inverse de --ecrire (défaut : dry-run si pas --ecrire)",
    )
    parser.add_argument(
        "--limite",
        type=int,
        default=BATCH_DEFAUT,
        metavar="N",
        help=f"Max stratégies / run (défaut {BATCH_DEFAUT}, fourchette utile 5–15)",
    )
    parser.add_argument(
        "--une",
        action="store_true",
        help="Mode legacy : une seule proposition.json (ignore prochaines)",
    )
    args = parser.parse_args(argv)
    ecrire = bool(args.ecrire) and not args.dry_run
    if args.une:
        rapport = materialiser(ecrire=ecrire)
        affichable = _sans_source(rapport)
    else:
        rapport = materialiser_batch(ecrire=ecrire, limite=args.limite)
        affichable = rapport
    from labo.console_utf8 import print_json, print_ligne

    print_json(affichable)
    if rapport.get("etat") == "ecrit":
        n = rapport.get("ecrits") or 1
        chemins = rapport.get("chemins") or ([rapport.get("chemin")] if rapport.get("chemin") else [])
        print_ligne(
            f"ecrit : {n} fichier(s) - {', '.join(str(c) for c in chemins[:8])} - "
            "publier labo/strategies/** declenche juge.yml. Live off."
        )
    elif rapport.get("etat") == "pret":
        print_ligne(
            f"pret dry-run : {rapport.get('prets') or 1} - "
            "relancer avec --ecrire pour ecrire."
        )
    elif rapport.get("etat") == "pause":
        print_ligne(f"pause : {rapport.get('motif')}")
    else:
        print_ligne(f"skip : {rapport.get('motif')}")


if __name__ == "__main__":
    main()

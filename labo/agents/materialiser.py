"""Matérialise `proposition.json` → famille un point dans le catalogue.

Lit la proposition Faiseur, écrit un module `labo/strategies/<slug>.py`
(grille d'un point = params ⊕ delta), soft-skip si déjà présent / famille
inconnue / live-ordre. Live et ordre restent false. Pas d'INTERRUPTEUR.

Supporte les racines : pause*, barre*, londres*, newyork*, orc*, pullback*,
sweep*, tjr*. Pause auto = journalier seulement ; les autres gardent l'unité source.

Usage :
  python -m labo.agents.materialiser
  python -m labo.agents.materialiser --ecrire
"""

from __future__ import annotations

import argparse
import json
import re
from datetime import UTC, datetime
from pathlib import Path

from labo.agents.faiseur import (
    PropositionRefusee,
    _deja_juge,
    _essais_deja_juges,
    lire_proposition,
    racine_logique,
    valider_proposition,
)
from labo.juge.registre import _ecrire_atomique
from labo.strategies.catalogue import catalogue

RACINE_DEPOT = Path(__file__).resolve().parents[2]
DOSSIER_STRATEGIES = Path("labo") / "strategies"
CHEMIN_RAPPORT = Path("labo") / "sorties" / "materialisation.json"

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


def materialiser(
    racine_depot: Path | None = None,
    *,
    maintenant: datetime | None = None,
    ecrire: bool = True,
    proposition: dict | None = None,
) -> dict:
    """Prépare puis, si `--ecrire` / ecrire=True, écrit le module stratégie."""
    racine = Path(racine_depot) if racine_depot else RACINE_DEPOT
    rapport = preparer(racine, proposition=proposition)
    rapport["horodatage"] = (maintenant or datetime.now(UTC)).astimezone(UTC).isoformat()
    rapport["role"] = "materialiser"
    if rapport.get("etat") != "pret" or not ecrire:
        if ecrire and rapport.get("etat") == "skip":
            _ecrire_atomique(
                racine / CHEMIN_RAPPORT,
                json.dumps({k: v for k, v in rapport.items() if k != "source"},
                           ensure_ascii=False, indent=2) + "\n",
            )
        return rapport

    chemin = racine / rapport["chemin"]
    chemin.parent.mkdir(parents=True, exist_ok=True)
    # Fichier stratégie : écriture directe (source Python, pas JSON atomique).
    tmp = chemin.with_suffix(".py.tmp")
    tmp.write_text(rapport["source"], encoding="utf-8")
    tmp.replace(chemin)
    rapport["ecrit"] = True
    rapport["etat"] = "ecrit"
    publier = {k: v for k, v in rapport.items() if k != "source"}
    _ecrire_atomique(
        racine / CHEMIN_RAPPORT,
        json.dumps(publier, ensure_ascii=False, indent=2) + "\n",
    )
    return rapport


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(
        description="Matérialise proposition.json → stratégie un point (multi-familles)"
    )
    parser.add_argument(
        "--ecrire",
        action="store_true",
        help="Écrit le fichier stratégie (sinon dry-run)",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Alias inverse de --ecrire (défaut : dry-run si pas --ecrire)",
    )
    args = parser.parse_args(argv)
    ecrire = bool(args.ecrire) and not args.dry_run
    rapport = materialiser(ecrire=ecrire)
    affichable = {k: v for k, v in rapport.items() if k != "source"}
    print(json.dumps(affichable, ensure_ascii=False, indent=2))
    if rapport.get("etat") == "ecrit":
        print(
            f"écrit : {rapport['chemin']} — "
            "publier labo/strategies/** déclenche juge.yml. Live off."
        )
    elif rapport.get("etat") == "pret":
        print("prêt (dry-run) — relancer avec --ecrire pour écrire.")
    else:
        print(f"skip : {rapport.get('motif')}")


if __name__ == "__main__":
    main()

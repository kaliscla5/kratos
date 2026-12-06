"""Faiseur minimal : une seule proposition depuis `prochaines[0]`.

Lit le contrat + `dernier_passage.json`, écrit `labo/sorties/proposition.json`.
Règles dures : une hypothèse, `ordre`/`live` à false, aucun champ PnL inventé.
Pas de LLM. Pas d'autopilote merge. Le juge reste la seule porte.

Usage : `python -m labo.agents`  ou  `python -m labo.agents.faiseur`
"""

from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path

from labo.juge.registre import _ecrire_atomique

RACINE_DEPOT = Path(__file__).resolve().parents[2]
CONTRAT = Path("labo") / "strategies" / "CONTRAT.md"
CHEMIN_PROPOSITION = Path("labo") / "sorties" / "proposition.json"

# Champs de marché / résultat : interdits dans une proposition (le juge les calcule).
CHAMPS_INTERDITS = frozenset({
    "resultat_usd", "resultat_pct", "perte_max_pct", "gagnants_pct",
    "score", "part_de_hasard", "sharpe", "pnl", "gain_usd", "dd_exces_pct",
    "trades", "recherche", "validation", "coffre", "courbe", "equity",
    "spread", "prix", "bid", "ask",
})

# Paliers connus (famille pause) pour un levier unique sans inventer de chiffre marché.
PALIERS = {
    "amplitude": [0.5, 1.0, 1.5],
    "pause": [3, 5, 10, 20],
    "tenue": [3, 8, 13],
}


class PropositionRefusee(ValueError):
    """Proposition invalide : live/ordre, PnL inventé, ou file vide."""


def _lire(chemin: Path) -> dict | list | None:
    return json.loads(chemin.read_text(encoding="utf-8")) if chemin.exists() else None


def _famille(strategie_id: str) -> str:
    return strategie_id.rsplit("-", 1)[0] if "-" in strategie_id else strategie_id


def _cran_inferieur(cle: str, valeur):
    paliers = PALIERS.get(cle)
    if not paliers:
        return None
    inferieurs = [p for p in paliers if p < valeur]
    return inferieurs[-1] if inferieurs else None


def _cran_superieur(cle: str, valeur):
    paliers = PALIERS.get(cle)
    if not paliers:
        return None
    superieurs = [p for p in paliers if p > valeur]
    return superieurs[0] if superieurs else None


def _delta_un_levier(params: dict | None, suggestion: str) -> dict:
    """Un seul levier, dérivé de la suggestion — jamais un panier, jamais un PnL."""
    params = dict(params or {})
    texte = (suggestion or "").lower()
    if not params:
        return {}

    # Perte max / stop plus près → resserrer d'abord ; « moins de trades » seul → pause plus longue.
    if "perte max" in texte or "stop plus près" in texte:
        for cle in ("amplitude", "tenue", "pause"):
            if cle not in params:
                continue
            nouveau = _cran_inferieur(cle, params[cle])
            if nouveau is not None:
                return {cle: nouveau}

    if "moins de trades" in texte and "pause" in params:
        suivant = _cran_superieur("pause", params["pause"])
        if suivant is not None:
            return {"pause": suivant}

    for cle, val in params.items():
        if isinstance(val, bool) or not isinstance(val, (int, float)):
            continue
        if cle in PALIERS:
            nouveau = _cran_inferieur(cle, val)
            if nouveau is not None:
                return {cle: nouveau}
        if isinstance(val, int) and val > 1:
            return {cle: val - 1}
        if isinstance(val, float) and val > 0:
            return {cle: round(val / 2, 4)}
    # Aucun cran numérique : le motif suffit ; delta vide = « reprendre params, un levier à choisir ».
    return {}


def valider_proposition(donnees: dict) -> dict:
    """Refuse live/ordre, champs PnL, panier d'hypothèses. Renvoie une copie nettoyée."""
    if not isinstance(donnees, dict):
        raise PropositionRefusee("proposition : objet JSON attendu")
    interdits = sorted(CHAMPS_INTERDITS & set(donnees))
    if interdits:
        raise PropositionRefusee(f"champs PnL / marché interdits : {', '.join(interdits)}")
    if donnees.get("ordre") is True:
        raise PropositionRefusee("ordre doit rester false")
    if donnees.get("live") is True:
        raise PropositionRefusee("live doit rester false")
    if not (donnees.get("strategie_id") or donnees.get("famille")):
        raise PropositionRefusee("strategie_id ou famille requis")
    delta = donnees.get("delta_grille")
    if delta is not None and not isinstance(delta, dict):
        raise PropositionRefusee("delta_grille : un seul objet (un levier), pas une liste")
    if isinstance(delta, dict) and len(delta) > 1:
        raise PropositionRefusee("une seule hypothèse : un seul levier dans delta_grille")
    for sous in (donnees.get("params"), delta):
        if isinstance(sous, dict):
            touches = sorted(CHAMPS_INTERDITS & set(sous))
            if touches:
                raise PropositionRefusee(f"champs interdits dans params/delta : {', '.join(touches)}")
    propre = {
        "strategie_id": donnees.get("strategie_id"),
        "famille": donnees.get("famille") or (
            _famille(donnees["strategie_id"]) if donnees.get("strategie_id") else None
        ),
        "params": dict(donnees["params"]) if isinstance(donnees.get("params"), dict) else {},
        "delta_grille": dict(delta) if isinstance(delta, dict) else {},
        "motif": donnees.get("motif") or "",
        "motif_source": donnees.get("motif_source") or "",
        "source_horodatage_passage": donnees.get("source_horodatage_passage"),
        "horodatage": donnees.get("horodatage"),
        "identite_source": donnees.get("identite_source"),
        "role": "faiseur",
        "ordre": False,
        "live": False,
    }
    return propre


def construire_depuis_proche(proche: dict, *, horodatage_passage: str | None, maintenant: datetime) -> dict:
    """Traduit `prochaines[0]` en une proposition unique."""
    if not isinstance(proche, dict):
        raise PropositionRefusee("proche invalide")
    sid = proche.get("strategie_id")
    if not sid:
        raise PropositionRefusee("prochaines[0] sans strategie_id")
    suggestion = proche.get("suggestion") or proche.get("motif") or ""
    brut = {
        "strategie_id": sid,
        "famille": _famille(sid),
        "params": dict(proche.get("params") or {}),
        "delta_grille": _delta_un_levier(proche.get("params"), suggestion),
        "motif": suggestion,
        "motif_source": proche.get("motif") or "",
        "source_horodatage_passage": horodatage_passage,
        "horodatage": maintenant.astimezone(UTC).isoformat(),
        "identite_source": proche.get("identite"),
        "ordre": False,
        "live": False,
    }
    return valider_proposition(brut)


def proposer(
    racine_depot: Path | None = None,
    *,
    maintenant: datetime | None = None,
    ecrire: bool = True,
) -> dict:
    """Lit contrat + dernier_passage / prochaines, écrit une proposition.json."""
    racine = Path(racine_depot) if racine_depot else RACINE_DEPOT
    contrat = racine / CONTRAT
    if not contrat.is_file():
        raise PropositionRefusee(f"contrat manquant : {CONTRAT}")

    passage = _lire(racine / "labo" / "sorties" / "dernier_passage.json")
    if not isinstance(passage, dict):
        raise PropositionRefusee("dernier_passage.json absent ou illisible")

    prochaines = passage.get("prochaines") or []
    if not prochaines:
        labo = passage.get("labo_utile") or {}
        if labo.get("prochaine_hypothese"):
            raise PropositionRefusee(
                "prochaines vide — labo_utile a une hypothèse textuelle, "
                "mais le Faiseur exige prochaines[0] structuré"
            )
        raise PropositionRefusee("prochaines vide : rien à proposer")

    proposition = construire_depuis_proche(
        prochaines[0],
        horodatage_passage=passage.get("horodatage"),
        maintenant=maintenant or datetime.now(UTC),
    )
    if ecrire:
        chemin = racine / CHEMIN_PROPOSITION
        _ecrire_atomique(chemin, json.dumps(proposition, ensure_ascii=False, indent=2) + "\n")
    return proposition


def lire_proposition(racine_depot: Path | None = None) -> dict | None:
    """Charge et valide `proposition.json` ; None si absent ou invalide."""
    racine = Path(racine_depot) if racine_depot else RACINE_DEPOT
    brut = _lire(racine / CHEMIN_PROPOSITION)
    if not isinstance(brut, dict):
        return None
    try:
        return valider_proposition(brut)
    except PropositionRefusee:
        return None


def main() -> None:
    prop = proposer()
    print(json.dumps(prop, ensure_ascii=False, indent=2))
    print(
        "écrit : labo/sorties/proposition.json — "
        "relancer `python -m labo.sorties.ecrire` pour agents.json (proposition_prete). "
        "Pas d'autopilote merge."
    )


if __name__ == "__main__":
    main()

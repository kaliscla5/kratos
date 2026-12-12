"""Suit en papier la stratégie confirmée, avec le moteur du juge, séance après séance.

Kalis a dit oui à « Suivre pausegain-1j en papier » : le journal rejoue donc la stratégie jugée,
dans son unité (1j), avec `simuler_detail` — mêmes règles et mêmes coûts que le juge :
décision à la clôture **close**, exécution à l'ouverture suivante au bid/ask, stop lu sur le haut
et le bas (y compris la séance courante dès que des minutes existent), spread, glissement,
frais de nuit et d'ouverture, taille au risque du compte.

Aucune entrée n'est décidée avant l'ouverture du journal (`ouvert_le`). Les lignes déjà écrites ne
sont jamais réécrites : on n'ajoute que les entrées et sorties nouvelles.

Les lignes de l'ancien suivi 1h (stop non lu, sans coûts, prix de clôture) sont gardées à part,
dans `archive_1h`, et ne comptent plus dans le résultat.

Aucun ordre broker. Interrupteur réel inchangé.
"""

from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pandas as pd

from labo.donnees.calendrier import charger_calendrier
from labo.donnees.stockage import lire
from labo.donnees.unites import reechantillonner, seance_courante_1j
from labo.juge.registre import _ecrire_atomique
from labo.moteur.couts import Couts
from labo.moteur.execution import simuler_detail
from labo.robot.garde_fou import DemandeOrdre, GardeFouRefuse, Limites, verifier
from labo.robot.ordre_reel import OrdreReelEteint, tenter_ordre
from labo.strategies.catalogue import catalogue

RACINE = Path(__file__).resolve().parents[2]
JOURNAL = RACINE / "labo" / "papier" / "journal.json"
# Unité du journal : celle de la stratégie jugée (pausegain-1j lit le journalier).
UNITE_PAPIER = "1j"
# Historique lu avant l'instant présent : la stratégie a besoin de ses bougies de référence.
HISTORIQUE_JOURS = 120

MOTIF_ARCHIVE_1H = (
    "Ancien suivi sur bougies 1h, abandonné le 2026-12-06 : le stop n'était pas lu (un trade stoppé "
    "s'affichait en gain), l'entrée se faisait au prix de clôture du signal, sans spread ni frais, "
    "et l'unité n'était pas celle de la stratégie jugée (1j). Gardé pour mémoire, hors résultat."
)


def _lire(chemin: Path) -> dict | None:
    return json.loads(chemin.read_text(encoding="utf-8")) if chemin.exists() else None


def _iso(ts) -> str:
    t = pd.Timestamp(ts)
    if t.tzinfo is None:
        t = t.tz_localize("UTC")
    return t.tz_convert("UTC").isoformat()


def _minutes(racine: Path, maintenant: datetime) -> pd.DataFrame:
    debut = maintenant - timedelta(days=HISTORIQUE_JOURS)
    return lire(Path(racine) / "donnees", "tradelocker", debut, maintenant)


def _bougies_fermees(racine: Path, maintenant: datetime, unite: str = UNITE_PAPIER) -> pd.DataFrame:
    """Bougies déjà fermées de l'unité demandée, depuis les minutes TradeLocker stockées."""
    minutes = _minutes(racine, maintenant)
    if minutes.empty:
        return minutes
    return reechantillonner(minutes, unite, charger_calendrier())


def _bougies_papier(racine: Path, maintenant: datetime) -> tuple[pd.DataFrame, int | None]:
    """Bougies 1j closes + séance courante (minutes réelles) pour fills/stops.

    Retourne `(bougies, decisions_jusqua_index)` : la stratégie ne décide que sur les
    closes ; la dernière barre peut être la séance en cours (pas encore close).
    """
    minutes = _minutes(racine, maintenant)
    if minutes.empty:
        return minutes, None
    cal = charger_calendrier()
    fermees = reechantillonner(minutes, UNITE_PAPIER, cal)
    courante = seance_courante_1j(minutes, cal)
    if courante.empty:
        return fermees, None if fermees.empty else len(fermees) - 1
    if fermees.empty:
        # Séance commencée seulement : fills/stops possibles, aucune décision de clôture.
        return courante, -1
    bougies = pd.concat([fermees, courante], ignore_index=True)
    return bougies, len(fermees) - 1


def _couts(racine: Path) -> Couts:
    """Les coûts du juge : la sonde si elle mesure, sinon couts.json. Un coût inconnu arrête."""
    sonde = _lire(Path(racine) / "labo" / "sorties" / "sonde.json") or {}
    return Couts.depuis_sonde(sonde, Path(racine) / "labo" / "moteur" / "couts.json")


def _strategie(strategie_id: str):
    for strategie in catalogue():
        if strategie.id == strategie_id:
            return strategie
    raise SystemExit(f"stratégie suivie introuvable dans le catalogue : {strategie_id}")


def _garde(sens: int, prix: float, stop: float, onces: float, compte: float, risque: float) -> tuple[str, str]:
    """(garde_fou, motif de l'ordre) : le garde-fou contrôle la demande, l'interrupteur la refuse."""
    demande = DemandeOrdre(symbole="XAUUSD", sens=sens, prix_ref=prix, stop=stop, onces=onces, live=False)
    try:
        propre = verifier(demande, Limites(risque_max_par_trade=risque, live_autorise=False), compte=compte)
    except GardeFouRefuse as exc:
        return f"refusé : {exc}", "pas de demande : garde-fou"
    try:
        tenter_ordre({"symbole": propre.symbole, "sens": propre.sens, "stop": propre.stop,
                      "onces": propre.onces, "live": False})
    except OrdreReelEteint as exc:
        return "ok", str(exc)
    return "ok", "interrupteur non respecté"


def _base(evenement: str, bougie_t: str, entree_t: str, maintenant: datetime) -> dict:
    return {
        "evenement": evenement,
        "unite": UNITE_PAPIER,
        "bougie_t": bougie_t,
        "entree_t": entree_t,
        "mode": "papier",
        "live": False,
        "horodatage": maintenant.astimezone(UTC).isoformat(),
    }


def _ligne_entree(entree_t, sens, prix, stop, onces, compte_avant, risque, maintenant) -> dict:
    sens, prix, stop, onces, compte_avant = int(sens), float(prix), float(stop), float(onces), float(compte_avant)
    garde, motif = _garde(sens, prix, stop, onces, compte_avant, risque)
    ligne = {
        **_base("entree", _iso(entree_t), _iso(entree_t), maintenant),
        "sens": sens,
        "prix_ref": round(prix, 2),
        "prix_entree": round(prix, 2),
        "stop": round(stop, 2),
        "onces": round(onces, 4),
        "compte_avant": round(compte_avant, 2),
        "garde_fou": garde,
        "ordre_reel": {"statut": "refusé", "motif": motif},
    }
    if garde != "ok":
        ligne["note"] = (
            "Trade compté comme au juge (taille calculée à la clôture de décision) ; "
            "le garde-fou du robot aurait refusé cette demande."
        )
    return ligne


def _ligne_sortie(trade, maintenant) -> dict:
    return {
        **_base("sortie", _iso(trade.sortie_t), _iso(trade.entree_t), maintenant),
        "sens": int(trade.sens),
        "prix_ref": round(float(trade.prix_sortie), 2),
        "prix_entree": round(float(trade.prix_entree), 2),
        "stop": round(float(trade.stop), 2) if trade.stop is not None else None,
        "onces": round(float(trade.onces), 4),
        "couts_usd": round(float(trade.couts_usd), 2),
        "resultat_usd": round(float(trade.resultat_usd), 2),
        "motif_sortie": trade.sortie,
        "etat": "ferme",
        "garde_fou": "ok",
        "ordre_reel": {"statut": "refusé", "motif": "interrupteur éteint : aucun ordre envoyé"},
    }


def _archiver_1h(journal: dict) -> bool:
    """Met de côté les lignes de l'ancien suivi 1h ; True si le journal a changé."""
    if journal.get("unite_papier") in (None, UNITE_PAPIER) and not any(
        ligne.get("unite") not in (None, UNITE_PAPIER) for ligne in journal.get("lignes") or []
    ):
        return False
    anciennes = [ligne for ligne in journal.get("lignes") or [] if ligne.get("unite") != UNITE_PAPIER]
    journal["archive_1h"] = {
        "motif": MOTIF_ARCHIVE_1H,
        "lignes": (journal.get("archive_1h") or {}).get("lignes", []) + anciennes,
        "position": journal.get("position") if journal.get("unite_papier") != UNITE_PAPIER else None,
    }
    journal["lignes"] = [ligne for ligne in journal.get("lignes") or [] if ligne.get("unite") == UNITE_PAPIER]
    journal["position"] = None
    journal.pop("lot_onces", None)
    journal.pop("derniere_bougie_traitee", None)
    journal["unite_papier"] = UNITE_PAPIER
    return True


def _latent_brut(sens: int, prix_entree: float, prix_mark: float, onces: float) -> float:
    return round(float(sens) * (float(prix_mark) - float(prix_entree)) * float(onces), 2)


def suivre(
    racine: Path | None = None,
    maintenant: datetime | None = None,
    journal_chemin: Path | None = None,
    prix_mark: float | None = None,
) -> dict:
    """Rejoue la stratégie suivie avec le moteur et ajoute au journal les entrées et sorties nouvelles.

    `prix_mark` (spot / labo) met à jour le latent de la position ouverte pour que le
    dashboard voie les mouvements sans attendre une nouvelle close 1j.
    """
    root = Path(racine) if racine else RACINE
    chemin = Path(journal_chemin) if journal_chemin else root / "labo" / "papier" / "journal.json"
    journal = _lire(chemin)
    if not journal or journal.get("etat") != "ouvert":
        return {"etat": "ignore", "motif": "journal fermé ou absent"}
    if journal.get("ordre_reel") or journal.get("live"):
        raise SystemExit("journal live/ordre_reel allumé : arrêt")

    now = (maintenant or datetime.now(UTC)).astimezone(UTC)
    change = _archiver_1h(journal)

    bougies, decisions_jusqua = _bougies_papier(root, now)
    if bougies.empty:
        if change:
            _ecrire_atomique(chemin, json.dumps(journal, ensure_ascii=False, indent=2) + "\n")
        return {"etat": "sans_bougie", "unite": UNITE_PAPIER, "lignes_ajoutees": 0}

    params = journal.get("params")
    if not params:
        raise SystemExit("journal sans paramètres : la stratégie suivie n'est pas définie")
    compte = float(journal.get("compte_usd", 10_000))
    risque = float(journal.get("risque_par_trade", 0.01))
    debut = pd.Timestamp(journal.get("ouvert_le") or now.date().isoformat(), tz="UTC")
    detail = simuler_detail(
        bougies, _strategie(journal["strategie_id"]), params, _couts(root), compte, risque,
        debut=debut, fermer_en_fin=False, decisions_jusqua_index=decisions_jusqua,
    )

    lignes = list(journal.get("lignes") or [])
    entrees = {ligne.get("entree_t") or ligne.get("bougie_t") for ligne in lignes if ligne.get("evenement") == "entree"}
    sorties = {ligne.get("entree_t") for ligne in lignes if ligne.get("evenement") == "sortie"}
    ajoutees = 0
    for trade in detail.trades:
        cle = _iso(trade.entree_t)
        if cle not in entrees:
            lignes.append(_ligne_entree(trade.entree_t, trade.sens, trade.prix_entree, trade.stop,
                                        trade.onces, trade.compte_avant, risque, now))
            entrees.add(cle)
            ajoutees += 1
        if cle not in sorties:
            lignes.append(_ligne_sortie(trade, now))
            sorties.add(cle)
            ajoutees += 1

    position = None
    if detail.position is not None:
        p = detail.position
        cle = _iso(p.entree_t)
        if cle not in entrees:
            lignes.append(_ligne_entree(p.entree_t, p.sens, p.prix_entree, p.stop, p.onces,
                                        p.compte_avant, risque, now))
            ajoutees += 1
        position = {
            "sens": int(p.sens),
            "prix_entree": round(float(p.prix_entree), 2),
            "stop": round(float(p.stop), 2),
            "bougie_entree": cle,
            "unite": UNITE_PAPIER,
            "onces": round(float(p.onces), 4),
        }
    attente = None
    if detail.en_attente is not None:
        attente = {"sens": int(detail.en_attente.sens), "stop": round(float(detail.en_attente.stop), 2),
                   "texte": "entrée décidée à la dernière clôture, exécutée à l'ouverture suivante"}

    derniere = _iso(bougies["t"].iloc[-1])
    n_fermees = (decisions_jusqua + 1) if decisions_jusqua is not None and decisions_jusqua >= 0 else 0
    derniere_fermee = _iso(bougies["t"].iloc[n_fermees - 1]) if n_fermees else None
    seance_ouverte = bool(decisions_jusqua is not None and decisions_jusqua < len(bougies) - 1)

    # Mark latent : spot/labo passé par le robot, sinon clôture de la séance courante.
    mark = float(prix_mark) if prix_mark is not None else None
    if mark is None and seance_ouverte and not bougies.empty:
        try:
            mark = float(bougies["c"].iloc[-1])
        except (TypeError, ValueError):
            mark = None
    if position is not None and mark is not None:
        position["prix_mark"] = round(mark, 2)
        position["resultat_latent_usd"] = _latent_brut(
            position["sens"], position["prix_entree"], mark, position["onces"]
        )
        position["mark_horodatage"] = now.isoformat()

    avant = (journal.get("derniere_bougie_traitee"), journal.get("position"), journal.get("en_attente"))
    journal["lignes"] = lignes
    journal["position"] = position
    journal["en_attente"] = attente
    journal["unite_papier"] = UNITE_PAPIER
    journal["derniere_bougie_traitee"] = derniere
    journal["derniere_bougie_fermee"] = derniere_fermee
    journal["seance_courante"] = derniere if seance_ouverte else None
    journal["note"] = (
        f"Journal ouvert. {journal['strategie_id']} rejouée par le moteur du juge sur les bougies "
        f"{UNITE_PAPIER} : décisions sur closes seulement, fills/stops aussi sur la séance courante "
        "(minutes réelles). Coûts du juge (spread, glissement, frais de nuit et d'ouverture). "
        "Mode papier. Live verrouillé. Aucun ordre réel."
    )
    if ajoutees or change or avant != (derniere, position, attente):
        chemin.parent.mkdir(parents=True, exist_ok=True)
        _ecrire_atomique(chemin, json.dumps(journal, ensure_ascii=False, indent=2) + "\n")
    return {
        "etat": "mis_a_jour" if ajoutees else "a_jour",
        "unite": UNITE_PAPIER,
        "lignes_ajoutees": ajoutees,
        "derniere_bougie_traitee": derniere,
        "derniere_bougie_dispo": derniere,
        "derniere_bougie_fermee": derniere_fermee,
        "seance_courante": derniere if seance_ouverte else None,
        "position": position,
        "motif": None if ajoutees else (
            f"aucune entrée ni sortie nouvelle jusqu'à la bougie {derniere}"
            + (" (séance courante, décisions sur closes)" if seance_ouverte else "")
        ),
    }


def main() -> None:
    print(json.dumps(suivre(), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()

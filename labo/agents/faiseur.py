"""Faiseur : proposition(s) depuis les rejets juge (`prochaines`).

Lit le contrat + `dernier_passage.json` (+ registre pour sauter le déjà jugé),
écrit `labo/sorties/proposition.json` (une tête de file).
`generer_propositions` produit jusqu'à N deltas ciblés (DD / hasard / trades)
sans rejouer les cousins déjà jugés — consommé par le materialiser batch (#68).

Règles dures : une hypothèse par prop, `ordre`/`live` à false, aucun champ PnL inventé.
Pas de LLM. Pas d'autopilote merge. Le juge reste la seule porte.
Pas de mi-palier non entier (swing / atr / ema / heure). Pas de densifier
sweep / tjr / orc / londres / newyork tant que la recherche est en perte.
Pullback : leviers de risque seulement. Pause : cran vraiment inédit.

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
CHEMIN_VERDICTS = Path("labo") / "sorties" / "registre" / "verdicts.json"

# Champs de marché / résultat : interdits dans une proposition (le juge les calcule).
CHAMPS_INTERDITS = frozenset({
    "resultat_usd", "resultat_pct", "perte_max_pct", "gagnants_pct",
    "score", "part_de_hasard", "sharpe", "pnl", "gain_usd", "dd_exces_pct",
    "trades", "recherche", "validation", "coffre", "courbe", "equity",
    "spread", "prix", "bid", "ask",
})

# Paliers catalogue (toutes familles) — un levier unique, pas de chiffre marché inventé.
# Amplitude / pause / tenue densifiés autour du quasi-miss V4 (pausegain amp 1.8 → DD 9,3 %).
# Serrage amp < 1.5 sur pause*-1j reste « mort » (skip resserrer) ; élargir amp reste ouvert.
PALIERS = {
    "amplitude": [0.5, 1.0, 1.5, 1.6, 1.7, 1.8, 1.85, 1.9, 1.95, 2.0, 2.1, 2.2],
    "pause": [3, 4, 5, 10, 20],
    "tenue": [3, 4, 5, 6, 7, 8, 13],
    "fenetre": [5, 10, 20, 40, 60],
    "objectif_r": [1.0, 1.5, 2.0, 2.5, 3.0],
    "objectif_r_max": [1.0, 1.5, 2.0, 2.5, 3.0],
    "ema": [50, 100, 150, 200, 250],
    "breakeven_r": [0.5, 0.75, 1.0, 1.5],
    "swing": [3, 5, 8, 13],
    "mss_barres": [5, 8, 13],
    "buffer_atr": [0.3, 0.5, 0.8, 1.0],
    "cap_atr": [1.5, 2.0, 2.5, 3.0],
    "impulsion": [1.0, 1.5, 2.0],
    "corps_ref": [10, 20, 30],
    "haut_ref": [10, 20, 30],
    "heure_sortie": [20, 21, 22, 23],
    "ema_lente": [100, 150, 200, 250],
    "ema_rapide": [21, 34, 50, 55],
    "ema_pullback": [8, 13, 21, 34],
    "atr": [7, 14, 21],
}

# Familles racines (cousins materialiser / déjà jugé).
RACINES_LOGIQUES = (
    "pause", "barre", "londres", "newyork", "orc", "pullback", "sweep", "tjr",
)

# Depuis le 16/12 : densifier ces racines = grilles jetées (recherche en perte).
# Pause saturée : seulement un cran vraiment inédit. Pullback : leviers de risque.
RACINES_STOP_DENSIFIER = frozenset({"sweep", "tjr", "orc", "londres", "newyork"})
LEVIERS_PULLBACK_RISQUE = frozenset({"buffer_atr", "cap_atr", "atr"})

# Clés que la famille lit avec `type(val) is int` (mi-palier 6.5 / 21.5 = plantage juge).
PARAMS_ENTIERS_PAR_RACINE = {
    "pause": frozenset(),  # pause / tenue peuvent être .5 (ex. 3.5 / 5.5)
    "barre": frozenset({"fenetre"}),  # tenue 3.5 déjà vue ; fenêtre = slice
    "londres": frozenset({"ema", "heure_sortie"}),
    "newyork": frozenset({"ema", "heure_sortie"}),
    "orc": frozenset({"ema", "heure_sortie"}),
    "pullback": frozenset({
        "ema_lente", "ema_rapide", "ema_pullback", "atr", "swing",
    }),
    "sweep": frozenset({"corps_ref", "haut_ref"}),
    "tjr": frozenset({"swing", "mss_barres", "heure_sortie"}),
}

# Après serrage amplitude 1j (crans morts / skip jugée) : prioriser tenue puis pause.
LEVIERS_AVANT_AMPLITUDE = ("tenue", "pause")
# Hors pause : prioriser leviers de risque / objectif avant filtres lourds.
LEVIERS_PRIORITAIRES = (
    "tenue", "pause", "objectif_r", "objectif_r_max", "breakeven_r",
    "fenetre", "buffer_atr", "swing",
)


class PropositionRefusee(ValueError):
    """Proposition invalide : live/ordre, PnL inventé, ou file vide."""


class FileEpuisee(PropositionRefusee):
    """Aucun levier inédit : succès soft CLI, comme la boucle. Pas une proposition inventée."""


def est_refus_file_epuisee(err: BaseException) -> bool:
    """True seulement si le refus est une file sans levier inédit."""
    if isinstance(err, FileEpuisee):
        return True
    msg = str(err)
    return "aucun levier inédit" in msg or "aucune hypothèse inédite" in msg


def _lire(chemin: Path) -> dict | list | None:
    return json.loads(chemin.read_text(encoding="utf-8")) if chemin.exists() else None


def _famille(strategie_id: str) -> str:
    return strategie_id.rsplit("-", 1)[0] if "-" in strategie_id else strategie_id


def _amp_morte_1j(strategie_id: str) -> bool:
    """Serrage amp < paliers hauts déjà exploré sur pause*-1j.

    Ne bloque que le *resserrage* (crans vers le bas). Élargir l'amplitude reste
    autorisé : sur pausegain, amp 1.6 → 1.8 a baissé le DD (10,1 % → 9,3 %),
    donc 1.9 / 2.0 / 2.2 sont le levier champion V4 — pas un rejeu des morts.
    """
    return strategie_id.startswith("pause") and strategie_id.endswith("-1j")


def _norm_val(valeur):
    if isinstance(valeur, bool):
        return valeur
    if isinstance(valeur, (int, float)):
        return float(valeur)
    return valeur


def _cle_essai(strategie_id: str, params: dict | None) -> tuple:
    """Identité logique d'un essai (stratégie + params), sans empreinte fichier."""
    return (
        strategie_id,
        tuple(sorted((k, _norm_val(v)) for k, v in (params or {}).items())),
    )


def _essais_deja_juges(racine: Path, passage: dict | None) -> set[tuple]:
    """Points (strategie_id, params) déjà vus dans le passage ou le registre cumulatif."""
    vus: set[tuple] = set()
    for v in (passage or {}).get("verdicts") or []:
        if not isinstance(v, dict) or not v.get("strategie_id"):
            continue
        vus.add(_cle_essai(v["strategie_id"], v.get("params")))
    registre = _lire(racine / CHEMIN_VERDICTS)
    if isinstance(registre, list):
        for v in registre:
            if not isinstance(v, dict) or not v.get("strategie_id"):
                continue
            vus.add(_cle_essai(v["strategie_id"], v.get("params")))
    return vus


def _logique_pause(strategie_id: str) -> bool:
    """pause / pausegain / pausegaincran / pausestop / … / pausetenue : même decider Pause."""
    return strategie_id.startswith("pause")


def racine_logique(strategie_id: str) -> str:
    """Racine de cousins (même decider) : pause*, barre*, londres*, …"""
    fam = _famille(strategie_id)
    if fam.startswith("pause"):
        return "pause"
    for base in sorted(RACINES_LOGIQUES, key=len, reverse=True):
        if base == "pause":
            continue
        if fam == base or fam.startswith(base):
            return base
    return fam


def _est_entier(valeur) -> bool:
    if isinstance(valeur, bool) or not isinstance(valeur, (int, float)):
        return False
    return float(valeur).is_integer()


def params_entiers_ok(strategie_id: str, params: dict | None) -> bool:
    """False si un paramètre entier de la famille n'est pas un int (ex. swing=6.5)."""
    racine = racine_logique(strategie_id or "")
    cles = PARAMS_ENTIERS_PAR_RACINE.get(racine, frozenset())
    for cle in cles:
        if cle not in (params or {}):
            continue
        if not _est_entier((params or {}).get(cle)):
            return False
    return True


def _coerce_entier(strategie_id: str, cle: str, valeur):
    """Garde un int pour les clés entières ; None si mi-palier non entier."""
    racine = racine_logique(strategie_id or "")
    if cle not in PARAMS_ENTIERS_PAR_RACINE.get(racine, frozenset()):
        return valeur
    if not _est_entier(valeur):
        return None
    return int(valeur)


def _point_deja_ecrit(racine: Path | None, strategie_id: str, params: dict, delta: dict) -> bool:
    """True si le slug variante ou le catalogue a déjà ce point (évite proposition morte)."""
    if racine is None:
        return False
    from labo.agents.materialiser import (
        DOSSIER_STRATEGIES,
        _nom_variante,
        _params_deja_materialises,
    )

    if _params_deja_materialises(strategie_id, params):
        return True
    nom = _nom_variante(strategie_id, delta or {})
    return (Path(racine) / DOSSIER_STRATEGIES / f"{nom}.py").is_file()


def densifier_autorise(strategie_id: str, delta: dict | None = None) -> bool:
    """Auto Faiseur / batch : pas de clones des familles en perte recherche.

    Pause : cran inédit seulement (appelant saute le déjà jugé / catalogue).
    Pullback : uniquement leviers de risque (DD), pas de micro-pas d'objectif_r.
    """
    racine = racine_logique(strategie_id or "")
    if racine in RACINES_STOP_DENSIFIER:
        return False
    if racine == "pullback":
        if not isinstance(delta, dict) or not delta:
            return False
        return next(iter(delta)) in LEVIERS_PULLBACK_RISQUE
    return True


def _meme_logique(a: str, b: str) -> bool:
    return racine_logique(a) == racine_logique(b)


def _deja_juge(strategie_id: str, params: dict, deja: set[tuple]) -> bool:
    """True si cet essai (ou un cousin même logique aux mêmes params) a déjà été jugé."""
    if _cle_essai(strategie_id, params) in deja:
        return True
    cible = _cle_essai(strategie_id, params)[1]
    return any(
        _meme_logique(strategie_id, autre) and autres_params == cible
        for autre, autres_params in deja
    )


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


def _crans_superieurs(cle: str, valeur) -> list:
    """Tous les paliers catalogue strictement au-dessus (pas seulement le suivant)."""
    paliers = PALIERS.get(cle)
    if not paliers:
        return []
    return [p for p in paliers if p > valeur]


def _ajouter_delta(
    candidats: list[dict],
    delta: dict,
    *,
    strategie_id: str | None = None,
) -> None:
    if not delta:
        return
    propre = dict(delta)
    if strategie_id:
        cle, val = next(iter(propre.items()))
        coerce = _coerce_entier(strategie_id, cle, val)
        if coerce is None:
            return
        propre = {cle: coerce}
    if propre not in candidats:
        candidats.append(propre)


# Leviers à faire varier en premier après un rejet « part de hasard » (diversifier le profil).
LEVIERS_HASARD = (
    "objectif_r", "objectif_r_max", "breakeven_r", "fenetre",
    "ema", "ema_lente", "ema_rapide", "ema_pullback", "swing", "mss_barres",
)


def _candidats_delta(
    params: dict | None,
    suggestion: str,
    *,
    strategie_id: str | None = None,
    motif_source: str | None = None,
) -> list[dict]:
    """Deltas à un levier, du plus fin au cran catalogue — jamais un panier.

    Cible selon le rejet V4 : DD (perte max), trades, hasard.
    """
    params = dict(params or {})
    suggestion_l = (suggestion or "").lower()
    motif_l = (motif_source or "").lower()
    # Motif juge d'abord (autorité) : évite que « stop… ou moins de trades » (suggestion DD)
    # soit pris pour un rejet trades.
    texte = f"{motif_l} {suggestion_l}".strip()
    candidats: list[dict] = []
    if not params:
        return candidats
    skip_amp = bool(strategie_id and _amp_morte_1j(strategie_id))
    rejet_hasard = "part de hasard" in motif_l or (
        "hasard" in suggestion_l and "part de hasard" not in motif_l and "perte max" not in motif_l
    )
    rejet_trades = (
        ("moins de" in motif_l and "trades" in motif_l)
        or (
            "assouplir" in suggestion_l
            and "trades" in suggestion_l
            and "perte max" not in motif_l
            and "part de hasard" not in motif_l
        )
    )
    rejet_dd = (
        "perte max" in motif_l
        or "perte max" in suggestion_l
        or ("stop plus près" in suggestion_l and not rejet_trades and not rejet_hasard)
    )

    def crans_resserrer(cle: str) -> None:
        if cle not in params:
            return
        # pause*-1j : ne pas rejouer le serrage amp déjà mort (< 1.5 exploré).
        if cle == "amplitude" and skip_amp:
            return
        courant = params[cle]
        if not isinstance(courant, (int, float)) or isinstance(courant, bool):
            return
        if cle in PALIERS:
            inf = _cran_inferieur(cle, courant)
            if inf is not None:
                # Pas fins avant le milieu catalogue (ex. 1.5 → 1.4 puis 1.25 puis 1.0).
                if cle == "amplitude":
                    v = round(float(courant) - 0.1, 2)
                    while v > float(inf) + 1e-9:
                        _ajouter_delta(candidats, {cle: v}, strategie_id=strategie_id)
                        v = round(v - 0.1, 2)
                milieu = round((float(courant) + float(inf)) / 2, 4)
                if milieu not in (float(courant), float(inf)):
                    _ajouter_delta(candidats, {cle: milieu}, strategie_id=strategie_id)
                _ajouter_delta(candidats, {cle: inf}, strategie_id=strategie_id)
        elif isinstance(courant, int) and courant > 1:
            _ajouter_delta(candidats, {cle: courant - 1}, strategie_id=strategie_id)
        elif isinstance(courant, float) and courant > 0:
            _ajouter_delta(
                candidats, {cle: round(courant / 2, 4)}, strategie_id=strategie_id,
            )

    def crans_elargir(cle: str) -> None:
        """Crans catalogue au-dessus — y compris amplitude sur pause*-1j (levier V4)."""
        if cle not in params or cle not in PALIERS:
            return
        for suivant in _crans_superieurs(cle, params[cle]):
            _ajouter_delta(candidats, {cle: suivant}, strategie_id=strategie_id)

    leviers_resserrer = list(LEVIERS_AVANT_AMPLITUDE)
    if not skip_amp:
        leviers_resserrer.append("amplitude")

    if rejet_dd:
        # Tenue / pause avant amplitude serrée ; élargir amp = levier DD pausegain V4.
        for cle in leviers_resserrer:
            crans_resserrer(cle)
        if strategie_id and _logique_pause(strategie_id):
            crans_elargir("amplitude")

    if rejet_trades:
        if strategie_id and _logique_pause(strategie_id):
            # Pause : plus d'entrées = amplitude plus large OU pause plus courte.
            # (pause plus longue diminue les trades — à éviter en premier.)
            crans_elargir("amplitude")
            crans_resserrer("pause")
            for cle in ("fenetre", "swing", "tenue"):
                crans_elargir(cle)
            # Secours si plus de cran court : pause plus longue (autre profil).
            crans_elargir("pause")
        else:
            # Autres familles : assouplir filtre (fenetre / swing / …).
            for cle in ("pause", "amplitude", "fenetre", "swing", "tenue"):
                crans_elargir(cle)

    if rejet_hasard:
        # Diversifier le profil (objectif / filtres), pas seulement resserrer le stop.
        for cle in LEVIERS_HASARD:
            if cle not in params:
                continue
            crans_elargir(cle)
            crans_resserrer(cle)

    # Compléter avec d'autres leviers numériques (toujours un seul à la fois).
    # Ordre : leviers prioritaires → reste (amplitude en dernier, sauf amp morte 1j).
    cles = list(params)
    if rejet_hasard:
        priorite = [c for c in LEVIERS_HASARD if c in params]
        priorite += [c for c in LEVIERS_PRIORITAIRES if c in params and c not in priorite]
    else:
        priorite = [c for c in LEVIERS_PRIORITAIRES if c in params]
    reste = [
        c for c in cles
        if c not in priorite and not (c == "amplitude" and skip_amp)
    ]
    for cle in priorite + reste:
        val = params[cle]
        if isinstance(val, bool) or not isinstance(val, (int, float)):
            continue
        crans_resserrer(cle)
        if cle in PALIERS:
            for suivant in _crans_superieurs(cle, val):
                _ajouter_delta(candidats, {cle: suivant}, strategie_id=strategie_id)

    # Priorité levier selon le type de rejet.
    ordonnes: list[dict] = []
    vus_delta: set[tuple] = set()

    def _prend(filtre) -> None:
        for d in candidats:
            cle = next(iter(d))
            if not filtre(cle):
                continue
            marque = tuple(sorted(d.items()))
            if marque in vus_delta:
                continue
            vus_delta.add(marque)
            ordonnes.append(d)

    if rejet_hasard:
        ordre_prio = list(LEVIERS_HASARD) + list(LEVIERS_PRIORITAIRES)
    elif rejet_trades:
        if strategie_id and _logique_pause(strategie_id):
            # Amplitude élargie d'abord (plus d'entrées), puis pause plus courte.
            ordre_prio = ["amplitude", "pause", "fenetre", "swing", "tenue"] + [
                c for c in LEVIERS_PRIORITAIRES
                if c not in ("amplitude", "pause", "fenetre", "swing", "tenue")
            ]
        else:
            ordre_prio = ["pause", "fenetre", "swing", "tenue"] + [
                c for c in LEVIERS_PRIORITAIRES if c not in ("pause", "fenetre", "swing", "tenue")
            ]
    elif rejet_dd and strategie_id and _logique_pause(strategie_id):
        # DD pausegain : si amp déjà ≥ 1.6 (zone quasi-miss) et un cran
        # supérieur existe, prioriser l'élargissement (1.8 → 1.9 → 2.0).
        # Sous 1.6 : tenue/pause d'abord (exploration historique catalogue).
        amp = params.get("amplitude")
        peut_elargir_amp = (
            isinstance(amp, (int, float))
            and not isinstance(amp, bool)
            and float(amp) >= 1.6 - 1e-9
            and bool(_crans_superieurs("amplitude", amp))
        )
        if peut_elargir_amp:
            ordre_prio = ["amplitude", "tenue", "pause"] + [
                c for c in LEVIERS_PRIORITAIRES if c not in ("amplitude", "tenue", "pause")
            ]
        else:
            ordre_prio = ["tenue", "pause", "amplitude"] + [
                c for c in LEVIERS_PRIORITAIRES if c not in ("tenue", "pause", "amplitude")
            ]
    else:
        ordre_prio = list(LEVIERS_PRIORITAIRES)
    vus_nom: set[str] = set()
    for nom in ordre_prio:
        if nom in vus_nom:
            continue
        vus_nom.add(nom)
        _prend(lambda c, n=nom: c == n)
    _prend(lambda c: c not in vus_nom and c != "amplitude")
    # Élargir amp reste candidat même si le serrage pause*-1j est mort.
    _prend(lambda c: c == "amplitude")
    if strategie_id:
        ordonnes = [
            d for d in ordonnes
            if params_entiers_ok(strategie_id, _appliquer_delta(params, d))
        ]
        if racine_logique(strategie_id) == "pullback":
            # Diagnostic : baisser le DD (buffer / cap / atr), pas densifier objectif_r.
            risques = [d for d in ordonnes if next(iter(d)) in LEVIERS_PULLBACK_RISQUE]
            if risques:
                ordonnes = risques
    return ordonnes


def _appliquer_delta(params: dict, delta: dict) -> dict:
    out = dict(params)
    out.update(delta)
    return out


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


def construire_depuis_proche(
    proche: dict,
    *,
    horodatage_passage: str | None,
    maintenant: datetime,
    deja_juges: set[tuple] | None = None,
) -> dict:
    """Traduit un élément de `prochaines` en une proposition inédite (un levier)."""
    if not isinstance(proche, dict):
        raise PropositionRefusee("proche invalide")
    sid = proche.get("strategie_id")
    if not sid:
        raise PropositionRefusee("proche sans strategie_id")
    params = dict(proche.get("params") or {})
    suggestion = proche.get("suggestion") or proche.get("motif") or ""
    motif_source = proche.get("motif") or ""
    deja = deja_juges or set()

    for delta in _candidats_delta(
        params, suggestion, strategie_id=sid, motif_source=motif_source,
    ):
        proposes = _appliquer_delta(params, delta)
        if not params_entiers_ok(sid, proposes):
            continue
        if _deja_juge(sid, proposes, deja):
            continue
        motif = suggestion
        if delta:
            cle, val = next(iter(delta.items()))
            motif = f"{suggestion} — levier {cle}={val} (saute le déjà jugé)."
        brut = {
            "strategie_id": sid,
            "famille": _famille(sid),
            "params": params,
            "delta_grille": delta,
            "motif": motif,
            "motif_source": motif_source,
            "source_horodatage_passage": horodatage_passage,
            "horodatage": maintenant.astimezone(UTC).isoformat(),
            "identite_source": proche.get("identite"),
            "ordre": False,
            "live": False,
        }
        return valider_proposition(brut)

    raise FileEpuisee(
        f"aucun levier inédit pour {sid} {params} — tous les crans candidats déjà jugés"
    )


def generer_propositions(
    prochaines: list,
    *,
    horodatage_passage: str | None,
    maintenant: datetime,
    deja_juges: set[tuple] | None = None,
    limite: int = 12,
    max_par_proche: int = 16,
    racine_depot: Path | None = None,
) -> list[dict]:
    """Boucle rejet → props : jusqu'à `limite` deltas ciblés, sans cousins déjà jugés.

    Parcourt la file `prochaines` (jetee / hasard / retenue). Pour chaque entrée,
    enchaîne les crans candidats jusqu'à un inédit, puis passe à la suivante
    (diversité multi-famille). Marque chaque point retenu dans `deja_juges`.
    """
    deja = set(deja_juges or set())
    out: list[dict] = []
    limite = max(0, int(limite))
    for proche in prochaines or []:
        if len(out) >= limite:
            break
        if not isinstance(proche, dict):
            continue
        sid_proche = proche.get("strategie_id") or ""
        racine_proche = racine_logique(sid_proche)
        if racine_proche in RACINES_STOP_DENSIFIER:
            continue
        # Ultra-proches pause (note ≥ 0,9) : encore quelques crans inédits.
        # Pullback / autres : un cran, pour ne pas densifier une famille en perte.
        try:
            note = float(proche.get("note") or 0)
        except (TypeError, ValueError):
            note = 0.0
        if racine_proche == "pause" and note >= 0.9:
            quota = 3
        else:
            quota = 1
        pris = 0
        for _ in range(max(1, int(max_par_proche))):
            if len(out) >= limite or pris >= quota:
                break
            try:
                prop = construire_depuis_proche(
                    proche,
                    horodatage_passage=horodatage_passage,
                    maintenant=maintenant,
                    deja_juges=deja,
                )
            except PropositionRefusee:
                break
            params_finaux = _appliquer_delta(
                dict(prop.get("params") or {}),
                dict(prop.get("delta_grille") or {}),
            )
            deja.add(_cle_essai(prop.get("strategie_id") or "", params_finaux))
            if not densifier_autorise(
                prop.get("strategie_id") or "",
                prop.get("delta_grille") or {},
            ):
                continue
            if not params_entiers_ok(prop.get("strategie_id") or "", params_finaux):
                continue
            if _point_deja_ecrit(
                racine_depot,
                prop.get("strategie_id") or "",
                params_finaux,
                prop.get("delta_grille") or {},
            ):
                continue
            out.append(prop)
            pris += 1
    return out


def proposer(
    racine_depot: Path | None = None,
    *,
    maintenant: datetime | None = None,
    ecrire: bool = True,
) -> dict:
    """Lit contrat + dernier_passage / prochaines (+ registre), écrit une proposition.json."""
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
        raise FileEpuisee("prochaines vide : rien à proposer")

    deja = _essais_deja_juges(racine, passage)
    maintenant = maintenant or datetime.now(UTC)
    lot = generer_propositions(
        prochaines,
        horodatage_passage=passage.get("horodatage"),
        maintenant=maintenant,
        deja_juges=deja,
        limite=1,
        racine_depot=racine,
    )
    if not lot:
        # Détail utile : pourquoi chaque proche a échoué.
        erreurs: list[str] = []
        for proche in prochaines:
            try:
                construire_depuis_proche(
                    proche,
                    horodatage_passage=passage.get("horodatage"),
                    maintenant=maintenant,
                    deja_juges=deja,
                )
            except PropositionRefusee as err:
                erreurs.append(str(err))
        raise FileEpuisee(
            "aucune hypothèse inédite dans prochaines — " + " ; ".join(erreurs[:3])
        )
    proposition = lot[0]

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
    from labo.console_utf8 import print_json, print_ligne

    try:
        prop = proposer()
    except PropositionRefusee as err:
        # Aligné sur la boucle : file épuisée = succès soft. Contrat / live / ordre restent durs.
        if est_refus_file_epuisee(err):
            print_ligne(f"faiseur soft-skip : {err}")
            print_ligne(
                "faiseur OK - pas de nouvelle proposition inedite "
                "(deja juge / file epuisee). Pas d'ordre, pas de merge."
            )
            return
        raise
    print_json(prop)
    print_ligne(
        "ecrit : labo/sorties/proposition.json - "
        "relancer `python -m labo.sorties.ecrire` pour agents.json (proposition_prete). "
        "Pas d'autopilote merge."
    )


if __name__ == "__main__":
    main()

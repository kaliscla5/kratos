"""Simulation pessimiste de l'exécution d'une stratégie (spec § 5.4).

- décision à la clôture de t, exécution à l'ouverture de t+1 ;
- achat au ask, vente au bid : demi-spread = le plus large du modèle horaire (heure UTC) et de la
  cotation connue (à l'ouverture : celle de la clôture précédente ; dans la bougie : la sienne) ;
  une cotation absente, nulle ou inversée est ignorée ;
- glissement contre soi à chaque exécution ;
- stop et objectif lus sur le haut et le bas de la bougie, côté du prix de sortie ;
  les deux touchés dans la même bougie : le stop ;
- stop franchi dès l'ouverture : sortie à l'ouverture, si c'est pire que le stop ;
  vrai aussi pour la bougie d'entrée : on entre puis on sort aussitôt, avec la perte ;
- frais de nuit à chaque bascule de New York passée en position ;
- frais d'ouverture (commission) prélevés une fois par trade ;
- un objectif du mauvais côté est refusé comme un stop du mauvais côté ;
- une sortie à la clôture (stop, objectif, ou fin de données) est datée de la fin de la bougie,
  pour compter une bascule tombée à l'intérieur de cette bougie ; une sortie à l'ouverture reste datée de l'ouverture ;
- une position à la fois ; position ouverte en fin de données fermée à la dernière clôture ;
- taille : risque × compte du moment / (distance au stop + coûts aller-retour par once, frais compris),
  distance mesurée depuis la clôture de décision ;
- si l'entrée porte `breakeven_a_r`, dès qu'une bougie a touché ce multiple du risque depuis le
  prix d'entrée, le stop passe au prix d'entrée pour les bougies suivantes.

`simuler_detail` rend en plus la position encore ouverte et l'entrée en attente, sans les fermer :
le journal papier s'en sert. Avec `debut`, seule une bougie qui clôt après cet instant peut décider une entrée
(la stratégie voit quand même tout l'historique). Par défaut, le comportement est celui de `simuler`.
"""

import math
from dataclasses import dataclass

import pandas as pd

from labo.moteur.couts import Couts
from labo.strategies.base import SORTIE, Entree, Strategie, StrategieSansStop

FUSEAU_NY = "America/New_York"


@dataclass
class Trade:
    entree_t: pd.Timestamp
    sortie_t: pd.Timestamp
    sens: int
    prix_entree: float
    prix_sortie: float
    onces: float
    couts_usd: float  # spread + glissement + frais de nuit, en USD (positif = coût)
    resultat_usd: float  # net de tous les coûts
    compte_avant: float
    stop: float | None = None  # stop à l'entrée
    sortie: str = ""  # "stop", "objectif", "strategie" ou "fin_de_donnees"


@dataclass
class PositionOuverte:
    entree_t: pd.Timestamp
    sens: int
    prix_entree: float
    onces: float
    stop: float
    compte_avant: float


@dataclass
class Detail:
    trades: list[Trade]
    position: PositionOuverte | None  # seulement si fermer_en_fin=False
    en_attente: Entree | None  # entrée décidée à la dernière clôture, pas encore exécutée


@dataclass
class _Position:
    entree: Entree
    entree_t: pd.Timestamp
    prix_entree: float
    onces: float
    demi_spread_entree: float
    compte_avant: float
    breakeven_fait: bool = False
    stop_initial: float | None = None


def _demi_spread_cote(bougie) -> float:
    """Demi-spread de la cotation de clôture, 0 si elle est absente, nulle ou inversée."""
    if bougie is None:
        return 0.0
    ecart = bougie.ask_c - bougie.bid_c
    return ecart / 2 if pd.notna(ecart) and ecart > 0 else 0.0


def _demi_spread(t: pd.Timestamp, cotation, couts: Couts) -> float:
    """Le plus large du modèle horaire à l'instant t et de la cotation donnée."""
    return max(couts.demi_spread(t), _demi_spread_cote(cotation))


def _verifier_stop(entree: Entree, reference: float) -> None:
    if entree.stop is None or not math.isfinite(entree.stop):
        raise StrategieSansStop(f"entrée sans stop valable : {entree.stop}")
    if entree.objectif is not None and not math.isfinite(entree.objectif):
        raise StrategieSansStop(f"objectif non valable : {entree.objectif}")
    if entree.sens not in (1, -1):
        raise ValueError(f"sens inconnu : {entree.sens}")
    if entree.sens * (reference - entree.stop) <= 0:
        raise StrategieSansStop(f"stop {entree.stop} du mauvais côté ou à distance nulle de {reference}")
    if entree.objectif is not None and entree.sens * (entree.objectif - reference) <= 0:
        raise StrategieSansStop(f"objectif {entree.objectif} du mauvais côté ou à distance nulle de {reference}")


def _pas_serie(bougies: pd.DataFrame) -> pd.Timedelta:
    """Durée d'une bougie : le plus petit écart positif. Un trou est plus long, il ne compte pas.

    Une seule bougie : la durée est inconnue, le calcul s'arrête.
    """
    ecarts = bougies["t"].diff().dropna()
    positifs = ecarts[ecarts > pd.Timedelta(0)]
    if positifs.empty:
        raise SystemExit("durée de bougie inconnue : une seule bougie, le calcul s'arrête")
    return positifs.min()


def _bascules(debut: pd.Timestamp, fin: pd.Timestamp, heure_ny: str) -> int:
    """Nombre de passages de l'heure de bascule de New York dans ]debut, fin]."""
    if fin <= debut:
        return 0
    h, m = (int(x) for x in heure_ny.split(":"))
    jours = pd.date_range(debut.tz_convert(FUSEAU_NY).date(), fin.tz_convert(FUSEAU_NY).date(), freq="D")
    instants = [pd.Timestamp(j.year, j.month, j.day, h, m, tz=FUSEAU_NY) for j in jours]
    return sum(debut < b <= fin for b in instants)


def _cloture(t: pd.Timestamp, pas: pd.Timedelta | None) -> pd.Timestamp:
    """Fin de la bougie qui ouvre à t (son ouverture si la durée est inconnue)."""
    return t + pas if pas is not None else t


def _armer_breakeven(pos: _Position, bougie) -> None:
    """Si le cours a fait le multiple demandé depuis l'entrée, stop au prix d'entrée dès la bougie suivante."""
    e = pos.entree
    if e.breakeven_a_r is None or pos.breakeven_fait:
        return
    if e.breakeven_a_r <= 0 or not math.isfinite(e.breakeven_a_r):
        raise ValueError(f"breakeven_a_r non valable : {e.breakeven_a_r}")
    risque = e.sens * (pos.prix_entree - e.stop)
    if risque <= 0:
        return
    seuil = pos.prix_entree + e.sens * e.breakeven_a_r * risque
    atteint = bougie.h >= seuil if e.sens == 1 else bougie.l <= seuil
    if not atteint:
        return
    pos.entree = Entree(e.sens, pos.prix_entree, e.objectif, e.breakeven_a_r)
    pos.breakeven_fait = True


def _sortie_stop_objectif(
    pos: _Position, bougie, ds: float, ds_ouverture: float, g: float
) -> tuple[float, float, bool, str] | None:
    """(prix de sortie, demi-spread payé, sortie à l'ouverture, motif) si stop ou objectif touché.

    `ds` sert dans la bougie ; `ds_ouverture` sert si l'ouverture a déjà franchi le stop.
    """
    e = pos.entree
    if e.sens == 1:  # on sort au bid
        if bougie.o - ds_ouverture <= e.stop:
            return bougie.o - ds_ouverture - g, ds_ouverture, True, "stop"
        if bougie.l - ds <= e.stop:
            return e.stop - g, ds, False, "stop"
        if e.objectif is not None and bougie.h - ds >= e.objectif:
            return e.objectif - g, ds, False, "objectif"
    else:  # on sort au ask
        if bougie.o + ds_ouverture >= e.stop:
            return bougie.o + ds_ouverture + g, ds_ouverture, True, "stop"
        if bougie.h + ds >= e.stop:
            return e.stop + g, ds, False, "stop"
        if e.objectif is not None and bougie.l + ds <= e.objectif:
            return e.objectif + g, ds, False, "objectif"
    return None


def simuler(
    bougies: pd.DataFrame,
    strategie: Strategie,
    params: dict,
    couts: Couts,
    compte_initial: float = 10_000,
    risque: float = 0.01,
) -> list[Trade]:
    return simuler_detail(bougies, strategie, params, couts, compte_initial, risque).trades


def simuler_detail(
    bougies: pd.DataFrame,
    strategie: Strategie,
    params: dict,
    couts: Couts,
    compte_initial: float = 10_000,
    risque: float = 0.01,
    *,
    debut: pd.Timestamp | None = None,
    fermer_en_fin: bool = True,
    decisions_jusqua_index: int | None = None,
) -> Detail:
    """`decisions_jusqua_index` : dernier index où la stratégie décide (clôture close).

    Au-delà : fills (entrée/sortie en attente) et stops seulement — pour le papier
    qui ajoute la séance 1j courante sans décider sur une clôture inventée.
    """
    bougies = bougies.reset_index(drop=True)
    pas = _pas_serie(bougies) if len(bougies) >= 2 else None
    g = couts.glissement
    frais = couts.frais_ouverture
    compte = compte_initial
    trades: list[Trade] = []
    position: _Position | None = None
    en_attente = None  # Entree ou SORTIE décidée à la clôture précédente
    distance = 0.0  # distance au stop depuis la clôture de décision

    def fermer(t: pd.Timestamp, prix: float, ds_sortie: float, motif: str) -> None:
        nonlocal compte, position
        p = position
        sens = p.entree.sens
        nuits = _bascules(p.entree_t, t, couts.heure_bascule_ny)
        swap = nuits * p.onces * (couts.swap_long if sens == 1 else couts.swap_court)
        commission = p.onces * frais
        couts_usd = p.onces * (p.demi_spread_entree + ds_sortie + 2 * g) + commission - swap
        resultat = sens * (prix - p.prix_entree) * p.onces + swap - commission
        trades.append(Trade(
            p.entree_t, t, sens, p.prix_entree, prix, p.onces, couts_usd, resultat, p.compte_avant,
            p.stop_initial, motif,
        ))
        compte += resultat
        position = None

    precedente = None
    for i, bougie in enumerate(bougies.itertuples(index=False)):
        ds_ouverture = _demi_spread(bougie.t, precedente, couts)  # seule cotation connue à l'ouverture
        ds = _demi_spread(bougie.t, bougie, couts)

        if en_attente == SORTIE and position is not None:
            fermer(bougie.t, bougie.o - position.entree.sens * (ds_ouverture + g), ds_ouverture, "strategie")
        elif isinstance(en_attente, Entree) and position is None:
            e = en_attente
            prix = bougie.o + e.sens * (ds_ouverture + g)
            onces = risque * compte / (distance + ds_ouverture + 2 * g + frais)
            position = _Position(e, bougie.t, prix, onces, ds_ouverture, compte, stop_initial=e.stop)
        en_attente = None

        if position is not None:
            sortie = _sortie_stop_objectif(position, bougie, ds, ds_ouverture, g)
            if sortie is not None:
                prix, ds_sortie, a_l_ouverture, motif = sortie
                if a_l_ouverture:
                    quand = bougie.t
                elif pas is None:
                    raise SystemExit("durée de bougie inconnue : une seule bougie, le calcul s'arrête")
                else:
                    quand = bougie.t + pas
                fermer(quand, prix, ds_sortie, motif)
            else:
                _armer_breakeven(position, bougie)

        decision = None
        if decisions_jusqua_index is None or i <= decisions_jusqua_index:
            decision = strategie.decider(
                bougies.iloc[: i + 1], params, position.entree.sens if position else 0
            )
        if isinstance(decision, Entree):
            _verifier_stop(decision, bougie.c)
            if position is None and (debut is None or _cloture(bougie.t, pas) > debut):
                en_attente = decision
                distance = decision.sens * (bougie.c - decision.stop)
        elif decision == SORTIE:
            if position is not None:
                en_attente = SORTIE
        elif decision is not None:
            raise ValueError(f"décision inconnue : {decision!r}")
        precedente = bougie

    attente = en_attente if isinstance(en_attente, Entree) else None
    if position is not None and not fermer_en_fin:
        p = position
        ouverte = PositionOuverte(p.entree_t, p.entree.sens, p.prix_entree, p.onces, p.entree.stop, p.compte_avant)
        return Detail(trades, ouverte, attente)
    if position is not None:
        derniere = bougies.iloc[-1]
        ds = _demi_spread(derniere.t, derniere, couts)
        if pas is None:
            raise SystemExit("durée de bougie inconnue : une seule bougie, le calcul s'arrête")
        fermer(derniere.t + pas, derniere.c - position.entree.sens * (ds + g), ds, "fin_de_donnees")
    return Detail(trades, None, attente)

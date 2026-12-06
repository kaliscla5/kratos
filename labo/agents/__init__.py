"""Agents chercheurs (étape 4) : l'IA propose, le code juge.

Premier branchement = Faiseur minimal. Pas de LLM, pas d'ordre, pas de live.
"""

from labo.agents.faiseur import proposer, valider_proposition

__all__ = ["proposer", "valider_proposition"]

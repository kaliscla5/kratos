"""Agents chercheurs (étape 4) : l'IA propose, le code juge.

Faiseur + Lecteur + Résumeur. Pas de LLM, pas d'ordre, pas de live.
"""

from labo.agents.faiseur import proposer, valider_proposition
from labo.agents.lecteur import lire, valider_lecture
from labo.agents.resumeur import resumer, valider_resume

__all__ = [
    "proposer",
    "valider_proposition",
    "lire",
    "valider_lecture",
    "resumer",
    "valider_resume",
]

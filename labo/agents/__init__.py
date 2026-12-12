"""Agents chercheurs (étape 4) : l'IA propose, le code juge.

Éclaireur + Lecteur + Résumeur + Faiseur (+ boucle).
LLM Éclaireur optionnel (XAI_API_KEY ; free via flags LLM_ROUTER / LLM_PROVIDER).
Pas d'ordre, pas de live.
"""

from labo.agents.boucle import enchainer
from labo.agents.eclaireur import explorer, valider_eclaireur
from labo.agents.faiseur import proposer, valider_proposition
from labo.agents.lecteur import lire, valider_lecture
from labo.agents.materialiser import materialiser, materialiser_batch
from labo.agents.resumeur import resumer, valider_resume

__all__ = [
    "enchainer",
    "explorer",
    "valider_eclaireur",
    "proposer",
    "valider_proposition",
    "lire",
    "valider_lecture",
    "materialiser",
    "materialiser_batch",
    "resumer",
    "valider_resume",
]

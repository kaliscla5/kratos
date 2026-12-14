"""Stdout UTF-8 + JSON ASCII-safe pour Actions Windows (cp1252).

Régression : juge #43 (`≤` dans champion) et Agents (`→` dans motifs LLM /
prints) plantent sous console cp1252 au `print(json.dumps(...))`.

Les fichiers JSON restent UTF-8 sur disque ; seul le print Actions est sécurisé.
"""

from __future__ import annotations

import json
import sys
from typing import Any


def forcer_stdout_utf8() -> None:
    """Force stdout UTF-8 si le runtime le permet (Python 3.7+ reconfigure)."""
    reconf = getattr(sys.stdout, "reconfigure", None)
    if callable(reconf):
        try:
            reconf(encoding="utf-8", errors="replace")
        except Exception:
            pass


def ascii_console(texte: str) -> str:
    """Remplace les glyphes hors cp1252 fréquents dans les messages console."""
    return (
        (texte or "")
        .replace("→", "->")
        .replace("←", "<-")
        .replace("≤", "<=")
        .replace("≥", ">=")
        .replace("≠", "!=")
        .replace("—", "-")
        .replace("–", "-")
        .replace("’", "'")
        .replace("‘", "'")
        .replace("“", '"')
        .replace("”", '"')
    )


def dumps_console(donnees: Any, *, indent: int = 2) -> str:
    """JSON pour print Actions : escapes Unicode (`\\u2192`), encodable cp1252."""
    return json.dumps(donnees, ensure_ascii=True, indent=indent)


def print_json(donnees: Any, *, indent: int = 2) -> None:
    """Print JSON sans planter sous Windows cp1252."""
    forcer_stdout_utf8()
    print(dumps_console(donnees, indent=indent))


def print_ligne(texte: str) -> None:
    """Print d'un message statut ASCII-safe."""
    forcer_stdout_utf8()
    print(ascii_console(texte))

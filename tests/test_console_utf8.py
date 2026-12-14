"""Console UTF-8 / ASCII-safe — régression cp1252 (juge #43, Agents →)."""

from __future__ import annotations

from labo.console_utf8 import ascii_console, dumps_console, forcer_stdout_utf8, print_json


def test_ascii_console_remplace_fleches_et_seuil():
    brut = "quota free → apinex · DD ≤ 9 % — fin"
    out = ascii_console(brut)
    assert "→" not in out and "≤" not in out and "—" not in out
    assert "->" in out and "<=" in out
    out.encode("cp1252")


def test_dumps_console_escapable_cp1252():
    payload = {
        "motif": "eclaireur : quota free → apinex",
        "regle": "DD ≤ 9 %",
        "live": False,
    }
    brut = dumps_console(payload)
    brut.encode("cp1252")
    assert "\\u2192" in brut or "->" in brut
    assert "\\u2264" in brut or "<=" in brut


def test_print_json_ne_plante_pas(capsys):
    forcer_stdout_utf8()
    print_json({"motif": "a → b ≤ c", "etat": "skip"})
    captured = capsys.readouterr().out
    captured.encode("cp1252")
    assert "skip" in captured

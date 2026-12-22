"""Auflagen zählen: Wann kam Holz in den Ofen? Nur Statistik, die Regelung liest davon nichts.

Holz kommt nur durch die Tür, je Öffnung zählt höchstens eine Auflage. Drei Belege:
- „temperatur“: Nach dem Schließen steigt das Abgas in ANSTIEG_FRIST_S um ANSTIEG_K über den Wert VOR dem Öffnen
  und mindestens auf t_glut + ABSTAND_GLUT_K. Der Wert vor dem Öffnen zählt, weil die offene Tür das Abgas kühlt:
  Der Rückprall allein ist kein Holz. So zählt auch ein Feuer, das den Abbrand nie erreicht.
- „abbrand“: Anheizen → Abbrand nach offener Tür, etwa Briketts, die langsam steigen.
- „nachlegen“: Nachlegen im Abbrand, ohne Anheizen (Issue #4).

Kurz nach einer Auflage ist eine Öffnung Schüren (SPERRE_S). Wurde beim Anheizen gebucht und geht die Tür im selben
Anheizen bis ZURECHTLEGEN_S nach ihrem Schließen wieder auf, wird nur Holz zurechtgelegt. Später kann es neues Holz
sein: Dann braucht auch der Übergang zum Abbrand den Anstieg um ANSTIEG_K über den Wert vor dieser Öffnung.
Ohne Türkontakt zählt jeder Übergang, wie bisher.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

from kern.signale import t_gueltig
from kern.typen import ABBRAND, ANHEIZEN, TUER_OFFEN, Parameter

SPERRE_S = 600.0            # Tür öffnen so kurz nach einer Auflage ist Schüren, kein Nachlegen
ANSTIEG_K = 20.0
ANSTIEG_FRIST_S = 1200.0    # ab dem Schließen der Tür
ABSTAND_GLUT_K = 10.0
ZURECHTLEGEN_S = 1800.0    # ab dem Schließen der Tür der gebuchten Auflage

TEMPERATUR = "temperatur"
BEI_ABBRAND = "abbrand"
NACHLEGEN = "nachlegen"


@dataclass
class AuflageStand:
    # Nach dem Start gilt die Tür als geöffnet: Ein Neustart mitten im Anheizen verliert keine Auflage.
    erlaubt: bool = True                # seit der letzten Auflage war die Tür offen (außerhalb der Sperre)
    letzte: Optional[float] = None      # Zeit der letzten Auflage, ab hier läuft die Sperre
    anheiz_um: Optional[float] = None   # über die Temperatur gebucht, das Anheizen dieser Auflage läuft noch
    anheiz_zu: Optional[float] = None   # Tür zu bei dieser Auflage, gilt nur zusammen mit anheiz_um
    spaet: bool = False                 # nach ZURECHTLEGEN_S wieder geöffnet, B braucht jetzt den Anstieg
    angestiegen: bool = False           # seit dem Schließen mindestens t_vor + ANSTIEG_K
    offen: bool = False
    zurechtlegen: bool = False          # diese Öffnung gehört zur schon gebuchten Auflage
    phase: Optional[str] = None         # Phase des vorigen Laufs
    t_zuletzt: Optional[float] = None   # letzter gültiger Messwert bei geschlossener Tür
    t_vor: Optional[float] = None       # derselbe zum Zeitpunkt des Öffnens
    zu_seit: Optional[float] = None     # Tür zu, der Temperaturbeleg steht noch aus


def tuer_merken(s: AuflageStand, jetzt: float, tuer_offen: Optional[bool]) -> None:
    """Folgt der Tür. None (Kontakt unbekannt) ist weder offen noch zu."""
    if tuer_offen is None:
        return
    if tuer_offen:
        if not s.offen:
            im_anheizen = s.anheiz_um is not None and s.phase == ANHEIZEN
            s.zurechtlegen = im_anheizen and jetzt - s.anheiz_zu <= ZURECHTLEGEN_S
            s.spaet, s.angestiegen = im_anheizen and not s.zurechtlegen, False
            s.t_vor, s.zu_seit = s.t_zuletzt, None
        if not s.zurechtlegen and (s.letzte is None or jetzt - s.letzte >= SPERRE_S):
            s.erlaubt = True
    elif s.offen:
        s.zu_seit = jetzt
    s.offen = bool(tuer_offen)


def _buchen(s: AuflageStand, jetzt: float, beleg: str) -> str:
    s.erlaubt, s.letzte, s.zu_seit, s.anheiz_um, s.spaet = False, jetzt, None, None, False
    return beleg


def schritt(s: AuflageStand, p: Parameter, jetzt: float, t: Optional[float], tuer_offen: Optional[bool],
            phase: str, uebergang: Optional[tuple], nachgelegt: bool, mit_kontakt: bool = True) -> Optional[str]:
    """Ein Lauf des führenden Regelstands. Liefert den Beleg, wenn jetzt eine Auflage zählt, sonst None.

    phase und uebergang sind das Ergebnis des Laufs, nachgelegt: Rückkehr in den Abbrand nach Nachlegen.
    """
    if mit_kontakt:
        tuer_merken(s, jetzt, tuer_offen)
    erlaubt = s.erlaubt or not mit_kontakt
    beleg = None
    if s.spaet and not s.offen and s.t_vor is not None and t_gueltig(t) and t >= s.t_vor + ANSTIEG_K:
        s.angestiegen = True
    if nachgelegt and erlaubt:
        beleg = _buchen(s, jetzt, NACHLEGEN)
    elif uebergang == (ANHEIZEN, ABBRAND):
        if erlaubt and not (mit_kontakt and s.spaet and not s.angestiegen):
            beleg = _buchen(s, jetzt, BEI_ABBRAND)
        elif s.anheiz_um is not None:
            # Für dieses Anheizen schon gebucht: Die Sperre läuft ab Abbrandbeginn, sonst zählte frühes Schüren.
            # erlaubt aus: Schüren kurz danach zählt nicht. Der Anstieg der späten Öffnung (spaet) zählt weiter.
            s.letzte, s.anheiz_um, s.erlaubt = jetzt, None, False
    if mit_kontakt and s.zu_seit is not None and not s.offen:
        if jetzt - s.zu_seit > ANSTIEG_FRIST_S:
            s.zu_seit = None
        elif ((s.erlaubt or s.spaet) and s.t_vor is not None and t_gueltig(t)
              and t >= max(s.t_vor + ANSTIEG_K, p.t_glut + ABSTAND_GLUT_K)):
            zu = s.zu_seit
            beleg = _buchen(s, jetzt, TEMPERATUR)
            if phase == ANHEIZEN:
                s.anheiz_um, s.anheiz_zu = jetzt, zu
    if not s.offen:
        if t_gueltig(t):
            s.t_zuletzt = t
        if phase not in (ANHEIZEN, TUER_OFFEN):
            s.anheiz_um = None
    s.phase = phase
    return beleg

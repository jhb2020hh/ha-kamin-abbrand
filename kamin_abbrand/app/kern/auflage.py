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

Öffnungen aus dem Abbrand (mit Holz) zählen allein am Anstieg, egal wie lang die Tür offen war:
- Die Auflage zählt, sobald T in ANSTIEG_FRIST_S nach dem Schließen T_vor + ANSTIEG_K erreicht. Die Sperre gilt nicht.
- Stieg T schon vor dem Öffnen (mehr als STIEG_K in VORLAUF_S), zählt nichts.
- Geht die Tür höchstens GRUPPE_S nach dem Schließen wieder auf, ist es dieselbe Gruppe: T_vor und „stieg schon“ der
  ersten Öffnung bleiben, die Frist läuft ab dem letzten Schließen, höchstens eine Auflage je Gruppe.
- Kehrte die Steuerung in den Abbrand zurück, ist der Beleg „nachlegen“, sonst „temperatur“ oder „abbrand“ (auch der
  nur mit dem Anstieg). Glut vor dem Anstieg beendet die Gruppe ohne Auflage.
Briketts steigen langsam, für sie zählt das Nachlegen im Abbrand sofort. Die Gruppe wird nicht gespeichert: Ein
Neustart zwischen Tür und Anstieg kann diese eine Auflage verlieren, aber nie doppelt buchen.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional

from kern.signale import t_gueltig
from kern.typen import (ABBRAND, ABKUEHLEN, ANHEIZEN, ANHEIZFEHLER, BRIKETTS, GLUT, HOLZ, STANDBY, TUER_OFFEN,
                        Parameter)

SPERRE_S = 600.0            # Tür öffnen so kurz nach einer Auflage ist Schüren, kein Nachlegen
ANSTIEG_K = 20.0
ANSTIEG_FRIST_S = 1200.0    # ab dem Schließen der Tür
ABSTAND_GLUT_K = 10.0
ZURECHTLEGEN_S = 1800.0     # ab dem Schließen der Tür der gebuchten Auflage
GRUPPE_S = 300.0            # Öffnungen aus dem Abbrand: so bald wieder auf, gehört es zusammen
VORLAUF_S = 300.0           # „stieg schon“: T vor dem Öffnen gegen T so lange davor
STIEG_K = 10.0
_VERLAUF_S, _VERLAUF_RASTER_S = 600.0, 20.0
_FEUER_AUS = (GLUT, ABKUEHLEN, STANDBY, ANHEIZFEHLER)

TEMPERATUR = "temperatur"
BEI_ABBRAND = "abbrand"
NACHLEGEN = "nachlegen"
ZUGABE = "briketts"         # Briketts zur Glut dazugelegt (kern/zugabe.py), keine Auflage Holz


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
    holz_zu: Optional[float] = None     # letztes Schließen einer Tür, deren Auflage noch gebucht werden kann
    holz_um: Optional[float] = None     # zur letzten Auflage: Da kam das Holz hinein (für die Marke im Verlauf)
    zurechtlegen: bool = False          # diese Öffnung gehört zur schon gebuchten Auflage
    phase: Optional[str] = None         # Phase des vorigen Laufs
    t_zuletzt: Optional[float] = None   # letzter gültiger Messwert bei geschlossener Tür
    t_vor: Optional[float] = None       # derselbe zum Zeitpunkt des Öffnens
    zu_seit: Optional[float] = None     # Tür zu, der Temperaturbeleg steht noch aus
    verlauf: list = field(default_factory=list)     # (Zeit, T) bei geschlossener Tür, die letzten 10 min
    gruppe: bool = False                # Öffnung aus dem Abbrand, sie zählt nur über _gruppe_pruefen
    gruppe_zu: Optional[float] = None   # letztes Schließen der Gruppe
    gruppe_stieg: bool = False          # T stieg schon vor dem Öffnen
    gruppe_gebucht: bool = False
    zurueck: Optional[bool] = None      # nach dem Schließen wieder Abbrand (None: noch offen)
    letzter_beleg: Optional[str] = None  # Beleg der letzten Auflage, zum Umbuchen auf eine Zugabe


def steht_aus(s: AuflageStand) -> bool:
    """Eine Öffnung aus dem Abbrand wartet noch auf den Anstieg."""
    return s.gruppe and not s.gruppe_gebucht


def _stieg_schon(s: AuflageStand, jetzt: float) -> bool:
    """Ohne Wert von etwa VORLAUF_S vorher gilt „stieg nicht“."""
    frueher = [t for um, t in s.verlauf if jetzt - VORLAUF_S - 120 <= um <= jetzt - VORLAUF_S]
    return bool(frueher) and s.t_zuletzt is not None and s.t_zuletzt - frueher[-1] > STIEG_K


def tuer_merken(s: AuflageStand, jetzt: float, tuer_offen: Optional[bool], brennstoff: str = HOLZ) -> None:
    """Folgt der Tür. None (Kontakt unbekannt) ist weder offen noch zu."""
    if tuer_offen is None:
        return
    if tuer_offen:
        if not s.offen:
            if not (s.gruppe and s.gruppe_zu is not None and jetzt - s.gruppe_zu <= GRUPPE_S):
                s.gruppe = s.phase == ABBRAND and brennstoff != BRIKETTS
                if s.gruppe:
                    s.t_vor, s.gruppe_stieg = s.t_zuletzt, _stieg_schon(s, jetzt)
                    s.gruppe_gebucht, s.angestiegen = False, False
        if brennstoff == BRIKETTS:
            s.gruppe = False
        if s.gruppe:
            s.erlaubt, s.zu_seit, s.zurechtlegen, s.spaet = False, None, False, False
            s.offen = True
            return
        if not s.offen:
            im_anheizen = s.anheiz_um is not None and s.phase == ANHEIZEN
            s.zurechtlegen = im_anheizen and jetzt - s.anheiz_zu <= ZURECHTLEGEN_S
            s.spaet, s.angestiegen = im_anheizen and not s.zurechtlegen, False
            s.t_vor, s.zu_seit = s.t_zuletzt, None
        if not s.zurechtlegen and (s.letzte is None or jetzt - s.letzte >= SPERRE_S):
            s.erlaubt = True
    elif s.offen:
        if s.gruppe:
            s.gruppe_zu, s.zurueck = jetzt, None
        else:
            s.zu_seit = jetzt
            if s.erlaubt and not s.zurechtlegen:
                s.holz_zu = jetzt
    s.offen = bool(tuer_offen)


def _buchen(s: AuflageStand, jetzt: float, beleg: str, holz_um: Optional[float]) -> str:
    """holz_um: Schließen der Tür dieser Auflage, ohne bekanntes Schließen die Zeit der Buchung."""
    s.holz_um, s.holz_zu = holz_um if holz_um is not None else jetzt, None
    s.letzter_beleg = beleg
    s.erlaubt, s.letzte, s.zu_seit, s.anheiz_um, s.spaet = False, jetzt, None, None, False
    return beleg


def _gruppe_pruefen(s: AuflageStand, p: Parameter, jetzt: float, t: Optional[float], phase: str,
                    uebergang: Optional[tuple]) -> Optional[str]:
    """Öffnung aus dem Abbrand: Es zählt der Anstieg, nicht die Dauer der Öffnung."""
    if s.zurueck is None:
        if phase == TUER_OFFEN:
            return None
        s.zurueck = phase == ABBRAND
    if s.gruppe_gebucht:
        return None
    frist_um = jetzt - s.gruppe_zu > ANSTIEG_FRIST_S
    if (s.zurueck and (frist_um or phase in _FEUER_AUS)) or (frist_um and phase != ANHEIZEN):
        s.gruppe = False
        return None
    steigt = (not s.gruppe_stieg and s.t_vor is not None and t_gueltig(t) and t >= s.t_vor + ANSTIEG_K)
    s.angestiegen = s.angestiegen or steigt
    beleg = None
    if s.zurueck:
        beleg = NACHLEGEN if steigt else None
    elif uebergang == (ANHEIZEN, ABBRAND) and s.angestiegen:
        beleg = BEI_ABBRAND
    elif steigt and not frist_um and t >= p.t_glut + ABSTAND_GLUT_K:
        beleg = TEMPERATUR
    if beleg is None:
        return None
    s.gruppe_gebucht = True
    _buchen(s, jetzt, beleg, s.gruppe_zu)
    if phase == ANHEIZEN:
        s.anheiz_um, s.anheiz_zu = jetzt, s.gruppe_zu
    return beleg


def schritt(s: AuflageStand, p: Parameter, jetzt: float, t: Optional[float], tuer_offen: Optional[bool],
            phase: str, uebergang: Optional[tuple], nachgelegt: bool, mit_kontakt: bool = True,
            brennstoff: str = HOLZ, zugabe: Optional[str] = None,
            zugabe_um: Optional[float] = None) -> Optional[str]:
    """Ein Lauf des führenden Regelstands. Liefert den Beleg, wenn jetzt eine Auflage zählt, sonst None.

    phase und uebergang sind das Ergebnis des Laufs, nachgelegt: Rückkehr in den Abbrand nach Nachlegen.
    """
    if mit_kontakt:
        tuer_merken(s, jetzt, tuer_offen, brennstoff)
    if zugabe is not None:
        # Diese Türöffnung gehört zur Zugabe: Sie zählt nie als Holz. Die Sperre (letzte) bleibt, wie sie ist.
        s.gruppe = s.erlaubt = s.spaet = s.zurechtlegen = s.angestiegen = False
        s.zu_seit = s.holz_zu = s.anheiz_um = None
        _merken(s, jetzt, t, phase)
        if zugabe != "neu":
            return None
        s.holz_um = zugabe_um if zugabe_um is not None else jetzt
        return ZUGABE
    erlaubt = s.erlaubt or not mit_kontakt
    beleg = None
    if s.spaet and not s.offen and s.t_vor is not None and t_gueltig(t) and t >= s.t_vor + ANSTIEG_K:
        s.angestiegen = True
    if nachgelegt and erlaubt:
        beleg = _buchen(s, jetzt, NACHLEGEN, s.holz_zu)
    elif uebergang == (ANHEIZEN, ABBRAND):
        if erlaubt and not (mit_kontakt and s.spaet and not s.angestiegen):
            beleg = _buchen(s, jetzt, BEI_ABBRAND, s.holz_zu)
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
            beleg = _buchen(s, jetzt, TEMPERATUR, zu)
            if phase == ANHEIZEN:
                s.anheiz_um, s.anheiz_zu = jetzt, zu
    if mit_kontakt and s.gruppe and not s.offen and s.gruppe_zu is not None:
        beleg = _gruppe_pruefen(s, p, jetzt, t, phase, uebergang) or beleg
    _merken(s, jetzt, t, phase)
    return beleg


def _merken(s: AuflageStand, jetzt: float, t: Optional[float], phase: str) -> None:
    """Für den nächsten Lauf: Werte bei geschlossener Tür und die Phase."""
    if not s.offen:
        if t_gueltig(t):
            s.t_zuletzt = t
            if not s.verlauf or jetzt - s.verlauf[-1][0] >= _VERLAUF_RASTER_S:
                s.verlauf = [x for x in s.verlauf if jetzt - x[0] <= _VERLAUF_S] + [(jetzt, t)]
        if phase not in (ANHEIZEN, TUER_OFFEN):
            s.anheiz_um = None
    s.phase = phase

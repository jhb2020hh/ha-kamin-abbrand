"""Lernen aus dem Maximum der Auflage.

Ab 0.8.0 führt `ziel` den Regler im Abbrand (kern.signale.ziel_wirksam, Parameter `ziel_je_auflage`),
und `spitze_vorbei` begrenzt dort die Klappe (kern.signale.klappe_hoechstens, Parameter `klappe_nach_spitze`).
`holz_ende` und `klappe_ende` sind reine Aufzeichnung: Sie erreichen weder Regler noch Phasen noch Klappe.

Je Auflage (Tür zu bis zur nächsten Türöffnung) entstehen zwei Aussagen:
1. `ziel`: Blieb die Spitze unter dem eingestellten Ziel, ist das Ziel unerreichbar, und der Regler öffnet die Klappe
   immer weiter. Vorschlag: ZIEL_ANTEIL der eigenen Spitze über T_RAUM. Er liegt nie über dem eingestellten Ziel und
   beginnt mit jeder Auflage neu. Über Auflagen fortgeschrieben zöge er sich selbst nach unten.
2. `holz_ende`: Die Temperatur fällt, obwohl die Klappe öffnet, also geht das Holz aus. Fällt sie bei schließender
   Klappe, war es der Regler. `klappe_ende` ist die Stellung in diesem Moment, weiter müsste sie nicht öffnen.

Bezug ist T_RAUM, nicht 0 °C: Ein Fühler, der einen festen Anteil zu wenig zeigt, ändert den Anteil an der Spitze dann nicht.
Die Grenzen sind an 282 Auflagen vom 15.11.–21.12.2026 abgestimmt (auswertung/lernen.py).
Vorbild und Grenzen: openspec/changes/lernen-aus-maximum. Nur Standardbibliothek, keine Uhr, kein I/O.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional

from kern.signale import klappe_hoechstens, t_gueltig
from kern.typen import ABBRAND, ANHEIZEN, AUSBRAND, BRIKETTS, STANDBY, Eingaben, Parameter

T_RAUM = 20.0
ZIEL_ANTEIL = 0.9
SPITZE_VORBEI_K = 8.0       # so weit unter der Spitze …
SPITZE_VORBEI_S = 60.0      # … und so lange, dann gilt sie als vorbei
FENSTER_S = 240.0           # Trend von Temperatur und Klappe
RAND_S = 60.0               # Mittel am Anfang und am Ende des Fensters
MAX_LUECKE_S = 60.0
FRUEHESTENS_S = 480.0       # die Anheizspitze und ihr Einschwingen sind dann vorbei
FALLEN_K_MIN = 2.0
OEFFNEN_PROZENT = 2.0       # im Fenster, oder die Klappe steht schon ganz offen
UNTER_BEZUG_K = 20.0        # unter min(Spitze, Ziel)
HALTEN_S = 60.0


@dataclass
class Lernstand:
    seit: Optional[float] = None            # Beginn der Auflage (Tür zu)
    spitze: Optional[float] = None
    spitze_vorbei: bool = False
    ziel: Optional[float] = None            # None = Spitze noch nicht vorbei
    holz_ende: Optional[float] = None       # Zeitpunkt
    klappe_ende: Optional[int] = None
    ausbrand: Optional[float] = None        # Beginn des Ausbrands nach der geltenden Regel, zum Vergleich
    tuer_seit: Optional[float] = None
    _unter_seit: Optional[float] = None
    _ende_seit: Optional[float] = None
    _phase: Optional[str] = None
    _fenster: list[tuple[float, float, float]] = field(default_factory=list)


def _neu(l: Lernstand, jetzt: Optional[float]) -> None:
    phase = l._phase
    l.__init__(seit=jetzt)
    l._phase = phase


def _trend(fenster: list[tuple[float, float, float]]) -> Optional[tuple[float, float]]:
    """(K/min, Klappenänderung in %) über das Fenster, None solange es nicht voll ist."""
    if not fenster or fenster[-1][0] - fenster[0][0] < FENSTER_S - 15:
        return None
    a, b = fenster[0][0] + RAND_S, fenster[-1][0] - RAND_S
    vorn, hinten = [p for p in fenster if p[0] <= a], [p for p in fenster if p[0] >= b]
    mittel = lambda teil, i: sum(p[i] for p in teil) / len(teil)
    minuten = (mittel(hinten, 0) - mittel(vorn, 0)) / 60
    return (mittel(hinten, 1) - mittel(vorn, 1)) / minuten, mittel(hinten, 2) - mittel(vorn, 2)


def _tuer(l: Lernstand, e: Eingaben, p: Parameter, phase: str, zugabe: bool = False) -> bool:
    """Grenzen der Auflage. True, solange nichts zu rechnen ist."""
    if e.tuer_offen:
        l.tuer_seit = e.jetzt if l.tuer_seit is None else l.tuer_seit
        l._fenster.clear()
        l._ende_seit = None
        return True
    if l.tuer_seit is not None:
        # Kurz geschaut oder Briketts zur Glut dazugelegt: dieselbe Auflage läuft weiter.
        if (e.jetzt - l.tuer_seit >= p.tuer_nachlegen_min_s and not zugabe) or l.seit is None:
            _neu(l, e.jetzt)
        l.tuer_seit = None
    if phase == ANHEIZEN and (l.ausbrand is not None or (
            not e.tuerkontakt_vorhanden and l._phase not in (ANHEIZEN, None) and l.seit is not None)):
        # Nach dem Ausbrand wird auch bei kurz geöffneter Tür nachgelegt, ohne Türkontakt zeigt es nur die Phase.
        _neu(l, e.jetzt)
    if phase == STANDBY:
        if l.seit is not None:
            _neu(l, None)
        return True
    if l.seit is None:
        if phase != ANHEIZEN:
            return True         # Neustart mitten in der Auflage: Die Spitze ist unbekannt, erst die nächste zählt.
        _neu(l, e.jetzt)
    return False


def beobachten(l: Lernstand, e: Eingaben, p: Parameter, phase: str, klappe: float,
               gestellt: bool = True, zugabe: bool = False) -> None:
    """Ein Lauf des Regelstands „neu“, nach dem Regler. Ändert nur `l`.

    gestellt=False: Die App hält die Klappe nicht, ihr Soll sagt dann nichts über das Feuer.
    """
    ruht = _tuer(l, e, p, phase, zugabe)
    vorher, l._phase = l._phase, phase
    if ruht or not t_gueltig(e.t) or e.brennstoff == BRIKETTS:
        return
    t, jetzt = e.t, e.jetzt
    if phase == AUSBRAND and vorher != AUSBRAND and l.ausbrand is None:
        l.ausbrand = jetzt
    if phase not in (ANHEIZEN, ABBRAND):
        l._fenster.clear()
        l._ende_seit = None
        return
    if l.spitze is None or t > l.spitze:
        # Eine neue Spitze: Die alte war nur eine Delle, etwa im Anheizen.
        l.spitze, l._unter_seit, l.spitze_vorbei, l.ziel = t, None, False, None
    elif t > l.spitze - SPITZE_VORBEI_K:
        l._unter_seit = None
    elif l._unter_seit is None:
        l._unter_seit = jetzt
    elif jetzt - l._unter_seit >= SPITZE_VORBEI_S:
        l.spitze_vorbei = True
    if l.spitze_vorbei:
        l.ziel = min(p.t_ziel, T_RAUM + ZIEL_ANTEIL * (l.spitze - T_RAUM)) if l.spitze < p.t_ziel else p.t_ziel
    if l._fenster and jetzt - l._fenster[-1][0] > MAX_LUECKE_S:
        l._fenster.clear()
        l._ende_seit = None
    if phase != ABBRAND or e.handbetrieb or not gestellt:
        # Von Hand gestellt sagt die Klappe nichts über den Regler.
        l._fenster.clear()
        l._ende_seit = None
        return
    l._fenster.append((jetzt, t, float(klappe)))
    while l._fenster[0][0] < jetzt - FENSTER_S:
        l._fenster.pop(0)
    if l.holz_ende is not None:
        return
    trend = _trend(l._fenster)
    faellt = (trend is not None and jetzt - l.seit >= FRUEHESTENS_S and trend[0] <= -FALLEN_K_MIN
              and (trend[1] >= OEFFNEN_PROZENT or (klappe >= klappe_hoechstens(p, l.spitze_vorbei, e.restholz) - 1 and trend[1] >= 0))
              and t <= min(l.spitze, p.t_ziel) - UNTER_BEZUG_K)
    if not faellt:
        l._ende_seit = None
    elif l._ende_seit is None:
        l._ende_seit = jetzt
    elif jetzt - l._ende_seit >= HALTEN_S:
        l.holz_ende, l.klappe_ende = jetzt, int(klappe)


def werte(l: Lernstand) -> dict:
    """Für Verlauf und Anzeige. Nur, was schon feststeht."""
    if l.seit is None:
        return {}
    aus = {"lern_spitze": l.spitze, "lern_ziel": l.ziel,
           "lern_holz_ende": l.holz_ende, "lern_klappe_ende": l.klappe_ende}
    return {name: wert for name, wert in aus.items() if wert is not None}

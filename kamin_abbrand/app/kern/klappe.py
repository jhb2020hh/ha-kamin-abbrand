"""Klappen-Sollstellung: das Template `klappe` der Automation.

Phase, phase_seit, T-Phasenstart, I-Anteil und
klappe_soll stammen aus dem dann aktuellen Zustand, alles andere aus `Werte`.
"""
from __future__ import annotations

import math

from kern.regler import klappe_minimum
from kern.signale import Werte, frist_seit, runde, sp_phase
from kern.typen import (ABBRAND, ABKUEHLEN, ANHEIZEN, ANHEIZFEHLER, AUSBRAND, GLUT,
                        STANDBY, STOERUNG, TUER_OFFEN, WARTUNG, Eingaben, Zustand)


def _anheizen(z: Zustand, w: Werte) -> float:
    if w.brikett:
        # Briketts zünden nur mit viel Luft über (REKORD: Luft kurz ganz öffnen; Oranier Kap. 8.3/8.4).
        return 100
    tr = z.t_phasenstart
    if tr < w.abk:                      # Kaltstart: keine Glut vor dem Anheizen
        return w.kkalt
    if tr < w.glut or w.t < w.glut:
        return 100
    if tr >= w.tstart:
        return w.kfeuer
    return 100 + (w.kfeuer - 100) * (tr - w.glut) / max(w.tstart - w.glut, 1)


def _abbrand(z: Zustand, w: Werte, sp: float, schliessen: float, basis: float) -> float:
    km = klappe_minimum(w, sp)
    k = min(max(z.i_anteil + w.kp * (w.ziel - w.t) - w.kd * w.g, km), w.kmax)
    return max(k, basis - schliessen)


def _abkuehlen(w: Werte, sp: float) -> float:
    if sp < 60:
        return 100
    if w.t_ok and w.t >= w.abk:
        return w.kglut
    return w.kglut * max(1 - (sp - 60) / 1200, 0)


# Ab 0.8.0 (nur Regelstand neu): In der Glut und beim Abkühlen danach nie darunter, solange T >= t_glut_schliessen.
KLAPPE_GLUT_WARM = 20
GLUT_WARM_ABSTAND_K = 5  # erst so weit darüber gelten die 20 % wieder, sonst pendelte die Klappe an der Grenze
GLUT_STUFE = 5          # % je Stufe der Glut-Rampe, damit der Antrieb selten fährt


def _ausbrand_neu(w: Werte, basis: float, dt: float) -> float:
    """Von der Stellung beim Eintritt langsam auf klappe_ausbrand, von darunter sofort dorthin."""
    k = max(basis - w.ausbrand_rate * dt / 60, w.kausbrand)
    if w.brikett:
        k = max(k, w.kmin)
    if w.zugabe:
        k = max(k, w.kmin_brikett)
    return min(k, w.kmax)


def _glut_rampe(e: Eingaben, z: Zustand, w: Werte) -> float:
    """Linear von glut_start auf klappe_glut, aufgerundet auf GLUT_STUFE."""
    anteil = 1.0 if w.glut_dauer <= 0 else min(max((e.jetzt - z.glut_seit) / w.glut_dauer, 0), 1)
    k = z.glut_start - (z.glut_start - w.kglut) * anteil
    stufe = GLUT_STUFE * math.ceil(k / GLUT_STUFE - 1e-9)
    return max(min(stufe, z.glut_start), w.kglut)


def _glut_neu(e: Eingaben, z: Zustand, w: Werte, sp: float) -> float:
    """Glut: die Rampe. Abkühlen danach: bis sie fertig ist, der höhere Wert aus Rampe und bisherigem."""
    if z.phase == GLUT:
        k = _glut_rampe(e, z, w)
    else:
        k = _abkuehlen(w, sp)
        if e.jetzt - z.glut_seit < w.glut_dauer:
            k = max(k, _glut_rampe(e, z, w))
    if w.t_ok:
        z.glut_warm = w.t >= w.t_glut_zu + (GLUT_WARM_ABSTAND_K if z.glut_warm is False else 0)
    if not w.t_ok or z.glut_warm:
        k = max(k, KLAPPE_GLUT_WARM)
    return k


def _restholz(z: Zustand, w: Werte, k: float) -> float:
    """„Holz liegt noch drin“: Untergrenze, damit das Scheit nicht schwelt. Die Grenzen für Übertemperatur und
    heißes Wasser gehen vor."""
    p = z.phase
    if not (p in (AUSBRAND, GLUT, ABKUEHLEN, STANDBY, ANHEIZFEHLER) or (p == ABBRAND and w.t_ok and w.t < w.ziel)):
        return k
    unten = w.krestholz
    if p in (ABBRAND, AUSBRAND):
        unten = min(unten, w.kmax)
    if w.twt > w.twmax - 5:
        unten = min(unten, w.kwasser)
    return max(k, unten)


def _phasenwert(z: Zustand, w: Werte, sp: float, schliessen: float, basis: float) -> float:
    p = z.phase
    if p == STANDBY:
        return 0
    if p in (TUER_OFFEN, STOERUNG):
        return 100
    if p == ANHEIZEN:
        return _anheizen(z, w)
    if p == ABBRAND:
        return _abbrand(z, w, sp, schliessen, basis)
    if p == AUSBRAND:
        return min(max(z.klappe_soll, 60), w.kmax)
    if p == GLUT:
        return w.kglut
    if p == ABKUEHLEN:
        return _abkuehlen(w, sp)
    if p == ANHEIZFEHLER:
        return 100 * max(1 - sp / 5400, 0)
    if p == WARTUNG:
        return w.kwart
    return 100     # unbekannte Phase: Startwert des Namespace


def soll_berechnen(e: Eingaben, z: Zustand, w: Werte) -> int:
    return runde(soll_roh(e, z, w))


def soll_neu(e: Eingaben, z: Zustand, w: Werte, dt: float) -> int:
    """Regelstand neu: Schließrate nach Zeit, Soll ungerundet weitergeführt."""
    basis = z.klappe_soll if z.klappe_genau is None else z.klappe_genau
    if z.phase == GLUT and z.glut_seit is None:
        # Gesicherter Zustand ohne Rampe (frühere Version): sie beginnt jetzt.
        z.glut_start, z.glut_seit = min(basis, w.kausbrand), float(int(e.jetzt))
    k = soll_roh(e, z, w, schliessen=w.krate * dt / 30, basis=basis, neu=True, dt=dt)
    z.klappe_genau = k
    return runde(k)


def soll_roh(e: Eingaben, z: Zustand, w: Werte, schliessen: float | None = None,
             basis: float | None = None, neu: bool = False, dt: float = 30) -> float:
    p = z.phase
    sp = sp_phase(e.jetzt, frist_seit(z))
    basis = z.klappe_soll if basis is None else basis
    if neu and p == AUSBRAND:
        k = _ausbrand_neu(w, basis, dt)
    elif neu and p in (GLUT, ABKUEHLEN) and z.glut_seit is not None:
        k = _glut_neu(e, z, w, sp)
    else:
        k = _phasenwert(z, w, sp, w.krate if schliessen is None else schliessen, basis)
    if e.handbetrieb and p != WARTUNG:
        k = w.kman
    elif neu and e.restholz:
        k = _restholz(z, w, k)
    # Live deckelt auch in Störung. Friert T über der Grenze ein, bliebe die Klappe bei 25 %,
    # obwohl die Störung sie öffnen soll und der Wert nicht mehr stimmt.
    if w.t_ok and w.t > w.uebert and p != WARTUNG and not (neu and p == STOERUNG):
        k = min(k, w.kuebert)
    wasser_zu_heiss = ((w.twt > w.twmax and w.t >= w.glut + 40)
                       or (w.twt > w.twmax - 5 and z.klappe_soll <= w.kwasser
                           and w.t >= w.glut + 20))
    if wasser_zu_heiss and p in (ABBRAND, AUSBRAND) and not e.handbetrieb:
        k = min(k, w.kwasser)
    # Nie im Betrieb ganz zu: Glut oder Feuer brauchen Luft, auch wenn eine Rampe auf 0 % läuft.
    if (neu and p in (STANDBY, ABKUEHLEN, ANHEIZFEHLER) and not e.handbetrieb
            and ((w.t_ok and w.t >= w.abk) or w.twt_anstieg >= w.feuer_anstieg)):
        k = max(k, w.kglut)
    # Brikett-Nachlauf: Braunkohle glüht bis zu 9 h und bildet ohne Luft viel CO (BAFU 2020, Tab. 14/15).
    # Die Temperatur zeigt das Ende nicht an, deshalb gilt die Untergrenze bis kalt UND Nachlauf vorbei.
    if neu and w.nachlauf and p in (GLUT, ABKUEHLEN, ANHEIZFEHLER, STANDBY) and not e.handbetrieb:
        k = max(k, w.kglut_brikett)
    return min(max(k, 0), 100)


def soll_schreiben(z: Zustand, klappe: int) -> None:
    """Geschrieben wird nur bei anderem int-Wert, wie im letzten `if` der Automation."""
    if klappe != int(z.klappe_soll):
        z.klappe_soll = klappe

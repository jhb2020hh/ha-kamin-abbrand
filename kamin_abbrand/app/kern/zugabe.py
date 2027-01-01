"""Briketts zur Glut dazulegen (nur Regelstand neu): keine neue Auflage, der laufende Ablauf geht weiter.

Der Knopf kündigt die Zugabe an, die nächste Türöffnung gehört dann dazu. Wann etwas als eingelegt gilt:
die Tür geht zu, nachträglich nach dem Schließen, ohne Türkontakt sofort, oder die Ankündigung läuft ab
(sichere Seite wegen Kohlenmonoxid). Die Übergänge selbst stehen in kern/phasen.py.
"""
from __future__ import annotations

from dataclasses import replace
from typing import Optional

from kern.signale import t_gueltig
from kern.typen import (ABBRAND, ABKUEHLEN, ANHEIZEN, ANHEIZFEHLER, AUSBRAND, GLUT, STANDBY, STOERUNG, TUER_OFFEN,
                        WARTUNG, Eingaben, Parameter, TuerStand, Zustand)

SCHARF_S = 900              # so lange gilt die nächste Türöffnung als Zugabe
NACHSCHLAG_S = 120          # nach dem Schließen noch einmal auf: gehört dazu
RUECKWIRKEND_S = 300        # im Abbrand so lange nach dem Schließen noch nachträglich
SCHONFRIST_S = 300          # kalte Türluft: kein Abstieg in Ausbrand, Glut oder Anheizfehler
RUHE_S = 3600               # so lange ohne neue Türöffnung kein Anheizen
RUHE_OHNE_KONTAKT_S = 1200

NEU_EINGELEGT = "neu"       # Ergebnis.zugabe: jetzt eingelegt, einmal buchen
STILL = "still"             # Tür gehört dazu, schon gebucht

_OHNE_SCHNAPPSCHUSS = (GLUT, ABKUEHLEN, STANDBY, STOERUNG, ANHEIZFEHLER, WARTUNG)


def moeglich(z: Zustand, jetzt: float) -> bool:
    return z.phase in (ABBRAND, AUSBRAND) or (z.phase in (TUER_OFFEN, ANHEIZEN) and z.zugabe_tuer is not None)


def druecken(z: Zustand, jetzt: float) -> None:
    """Ankündigen. Nach dem Einlegen ist es eine weitere Zugabe, die frühere bleibt gemerkt."""
    z.zugabe_vorher = z.zugabe_vorher or (z.zugabe_aktiv and z.zugabe_drin)
    z.zugabe_aktiv, z.zugabe_drin = True, False
    z.zugabe_scharf_bis = jetzt + SCHARF_S


def loesen(z: Zustand) -> bool:
    """Nur solange nichts eingelegt ist. Danach nicht mehr, wegen Kohlenmonoxid."""
    if not z.zugabe_aktiv or z.zugabe_drin:
        return False
    if z.zugabe_vorher:
        z.zugabe_drin, z.zugabe_vorher = True, False
    else:
        z.zugabe_aktiv, z.zugabe_zu = False, None
    z.zugabe_scharf_bis = None
    return True


def angekuendigt(z: Zustand, um: float) -> bool:
    return z.zugabe_aktiv and z.zugabe_scharf_bis is not None and um <= z.zugabe_scharf_bis


def einlegen(z: Zustand, zu: float) -> str:
    """Gilt ab jetzt als eingelegt. zu: Schließen der Tür dieser Zugabe. Liefert, ob zu buchen ist."""
    art = STILL if z.zugabe_drin else NEU_EINGELEGT
    z.zugabe_aktiv, z.zugabe_drin, z.zugabe_vorher, z.zugabe_zu = True, True, False, zu
    return art


def zuruecksetzen(z: Zustand) -> None:
    z.zugabe_aktiv = z.zugabe_drin = z.zugabe_vorher = False
    z.zugabe_scharf_bis = z.zugabe_zu = z.zugabe_tuer = None


def schonfrist(z: Zustand, jetzt: float) -> bool:
    return z.zugabe_aktiv and z.zugabe_zu is not None and jetzt - z.zugabe_zu < SCHONFRIST_S


def anheizen_gesperrt(z: Zustand, e: Eingaben) -> bool:
    """Die Briketts flammen auf: Ohne neue Türöffnung ist das kein Nachlegen."""
    if not z.zugabe_aktiv or z.zugabe_zu is None:
        return False
    if z.letzte_tuer is not None and z.letzte_tuer > z.zugabe_zu:
        return False
    mit_kontakt = e.tuerkontakt_vorhanden and e.tuer_offen is not None      # None: Kontakt meldet nichts
    return e.jetzt - z.zugabe_zu < (RUHE_S if mit_kontakt else RUHE_OHNE_KONTAKT_S)


def parameter(p: Parameter) -> Parameter:
    """Solange Briketts dabei sind, gilt für Glut und Abkühlen der größere Wert aus Holz und Briketts."""
    return replace(p, klappe_glut=max(p.klappe_glut, p.klappe_glut_brikett),
                   glut_max_dauer=max(p.glut_max_dauer, p.glut_max_dauer_brikett),
                   abkuehlen_max_dauer=max(p.abkuehlen_max_dauer, p.abkuehlen_max_dauer_brikett))


def schnappschuss(z: Zustand, jetzt: float) -> Optional[TuerStand]:
    """Vor dem Öffnen der Tür: Was gilt danach wieder? Im Anheizen direkt danach bleibt der alte Stand."""
    if z.phase in (ABBRAND, AUSBRAND):
        return TuerStand(z.phase, z.phase_seit, z.t_maximum, z.t_phasenstart, z.i_anteil, z.nachgelegt_seit,
                         z.nachlegen_anzahl, float(int(jetzt)))
    if z.phase == ANHEIZEN and z.zugabe_tuer is not None:
        return replace(z.zugabe_tuer, zu=None)
    return None


def vor_den_regeln(e: Eingaben, z: Zustand) -> Optional[str]:
    """Ohne Türkontakt gilt das Drücken als Einlegen, sonst spätestens der Ablauf der Ankündigung."""
    if not z.zugabe_aktiv or z.zugabe_drin:
        return None
    if not e.tuerkontakt_vorhanden:
        return einlegen(z, e.jetzt)
    bis = z.zugabe_scharf_bis
    if bis is None or e.jetzt <= bis or e.tuer_offen:
        return None
    if z.phase == TUER_OFFEN and z.phase_seit <= bis:
        return None     # rechtzeitig geöffnet: Das Schließen zählt
    return einlegen(z, e.jetzt)


def nach_den_regeln(e: Eingaben, z: Zustand, p: Parameter, alt: str, auf: float, uebergang: Optional[tuple],
                    art: Optional[str]) -> Optional[str]:
    """Tür zu ohne Wiederherstellung (Ofen zu kalt, kein Schnappschuss) zählt trotzdem; Schnappschuss führen.

    alt und auf: Phase und Phasenbeginn vor den Regeln."""
    s = z.zugabe_tuer
    if art is None and e.tuer_offen is False:
        if alt == TUER_OFFEN and z.phase != TUER_OFFEN and angekuendigt(z, auf):
            art = einlegen(z, e.jetzt)
            z.zugabe_scharf_bis = e.jetzt + NACHSCHLAG_S
        elif (z.phase == ANHEIZEN and s is not None and s.zu is not None and z.zugabe_aktiv
              and not z.zugabe_drin and not (t_gueltig(e.t) and e.t >= p.t_abkuehlen)):
            art = einlegen(z, s.zu)
    if s is None:
        return art
    links_anheizen = uebergang is not None and uebergang[0] == ANHEIZEN and uebergang[1] != TUER_OFFEN
    if z.phase in _OHNE_SCHNAPPSCHUSS or links_anheizen:
        z.zugabe_tuer = None
    elif s.zu is None and z.phase != TUER_OFFEN and not e.tuer_offen:
        z.zugabe_tuer = replace(s, zu=e.jetzt)
    elif z.phase in (ABBRAND, AUSBRAND) and s.zu is not None and e.jetzt - s.zu > RUECKWIRKEND_S:
        z.zugabe_tuer = None
    return art

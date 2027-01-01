"""Phasenregeln: der `choose`-Block der Automation und das Script phase_setzen.

Die Regeln stehen in der Reihenfolge der Automation, die erste passende gewinnt.
Bedingungen sehen nur die Variablen vom Laufbeginn; das reicht, weil sich vor der
Auswahl kein Helfer ändert.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Callable, Optional

from kern import zugabe
from kern.regler import i_start
from kern.signale import fuehler_eigen, T_DECKEL, Werte, runde, t_oder_null
from kern.typen import (ABBRAND, ABKUEHLEN, AKTION_SNIFFER_RESTART, AKTION_WARTUNG_AUS,
                        ANHEIZEN, ANHEIZFEHLER, AUSBRAND, GLUT, QUITTIEREN, SENSOR_WEG, SIGNAL_FRISCH,
                        SIGNAL_STUMM, STANDBY, STOERUNG, TUER_OFFEN, WARTUNG, WARTUNG_AN, Eingaben, Meldung,
                        Parameter, Zustand)

TITEL = "🔥 Kamin"
TITEL_STOERUNG = "🔥 Kamin – Störung"
TITEL_ANHEIZFEHLER = "🔥 Kamin – Anheizfehler"


@dataclass
class Lauf:
    """Alles, was ein Lauf liest und sammelt."""
    e: Eingaben
    p: Parameter
    z: Zustand
    w: Werte
    regel: Optional[str] = None
    uebergang: Optional[tuple[str, str]] = None
    meldungen: list[Meldung] = field(default_factory=list)
    aktionen: list[str] = field(default_factory=list)
    gestoppt: bool = False
    neu: bool = False                   # Regelstand neu
    signal: str = SIGNAL_FRISCH
    zugabe: Optional[str] = None        # wie Ergebnis.zugabe

    def push(self, titel: str, text: str) -> None:
        self.meldungen.append(Meldung(titel, text))


@dataclass(frozen=True)
class Regel:
    alias: str
    bedingung: Callable[[Lauf], bool]
    aktion: Callable[[Lauf], None]


def phase_setzen(lauf: Lauf, phase: str) -> None:
    """Script kamin_abbrand_phase_setzen. alt und t_vorher gelten zu seinem Start."""
    z, e = lauf.z, lauf.e
    alt = z.phase
    t_vorher = z.t_phasenstart
    t_jetzt = min(t_oder_null(e.t), T_DECKEL)

    z.phase = phase
    z.phase_seit = float(int(e.jetzt))
    z.t_tief = t_jetzt
    # Live schreibt ohne Messwert 0 und verliert damit die Herkunftstemperatur.
    if not (lauf.neu and not lauf.w.t_ok):
        z.t_maximum = t_jetzt
        # Türöffnen ist kein Nachlegen: Startfall = T vor dem ersten Öffnen.
        if (alt, phase) in ((TUER_OFFEN, ANHEIZEN), (ANHEIZEN, TUER_OFFEN)):
            z.t_phasenstart = t_vorher
        elif alt == STANDBY and phase == ANHEIZEN:
            z.t_phasenstart = min(t_jetzt, t_vorher)
        else:
            z.t_phasenstart = t_jetzt
    if phase == ABBRAND and alt != ABBRAND:
        z.i_anteil = i_start(t_vorher, lauf.p)
    # Nachlegen im Abbrand (Issue #4): Ein neuer Abbrand beginnt ohne Nachlegen; der Merker
    # „Tür aus Abbrand“ gilt nur, solange die Tür offen ist. _zurueck_in_abbrand stellt danach her.
    if phase == ABBRAND:
        z.nachgelegt_seit, z.nachlegen_anzahl = None, 0
    if phase != TUER_OFFEN:
        z.tuer_aus_abbrand, z.abbrand_seit = False, None
    if lauf.neu:
        _glut_rampe_merken(lauf, alt, phase)
    lauf.uebergang = (alt, phase)


def _glut_rampe_merken(lauf: Lauf, alt: str, phase: str) -> None:
    """Jeder Eintritt in Glut startet die Rampe neu. Beim Abkühlen danach läuft sie weiter, sonst endet sie."""
    z = lauf.z
    if phase == GLUT:
        stellung = z.klappe_soll if z.klappe_genau is None else z.klappe_genau
        z.glut_start = min(stellung, lauf.p.klappe_ausbrand)
        z.glut_seit, z.glut_warm = float(int(lauf.e.jetzt)), None
    elif (alt, phase) != (GLUT, ABKUEHLEN):
        z.glut_start = z.glut_seit = z.glut_warm = None


def regeln_anwenden(regeln: tuple[Regel, ...], lauf: Lauf) -> None:
    """Ein Übergang je Lauf: die erste Regel mit erfüllter Bedingung, dann Schluss."""
    for regel in regeln:
        if regel.bedingung(lauf):
            lauf.regel = regel.alias
            regel.aktion(lauf)
            return


def maximum_nachfuehren(lauf: Lauf) -> None:
    """Prüft die neue Phase und das dann aktuelle t_maximum."""
    z, w = lauf.z, lauf.w
    if z.phase in (ANHEIZEN, ABBRAND) and w.t_ok and w.t > z.t_maximum:
        z.t_maximum = min(w.t, T_DECKEL)


def wasserbegrenzung(lauf: Lauf) -> None:
    """Prüft die neue Phase, vergleicht aber mit der alten Variable tmax."""
    z, w = lauf.z, lauf.w
    if z.phase == ABBRAND and w.t_ok and w.twt > w.twmax - 5 and abs(w.t - w.tmax) >= 1:
        z.t_maximum = min(w.t, T_DECKEL)


# ---------- Aktionen ----------

def _nach(phase: str) -> Callable[[Lauf], None]:
    return lambda lauf: phase_setzen(lauf, phase)


def _stoerung_fuehler(lauf: Lauf) -> None:
    phase_setzen(lauf, STOERUNG)
    lauf.push(TITEL_STOERUNG, "Kein Messwert vom LEDA LUC seit 60 s. Zuluftklappe wird geöffnet.")


def _wartung_ablehnen(lauf: Lauf) -> None:
    lauf.aktionen.append(AKTION_WARTUNG_AUS)
    lauf.push(TITEL, f"Wartung abgelehnt: Ofen ist noch warm ({runde(lauf.w.t)} °C). "
                     "Reinigung nur bei kaltem Ofen.")
    lauf.gestoppt = True


def _feuer_in_wartung(lauf: Lauf) -> None:
    lauf.aktionen.append(AKTION_WARTUNG_AUS)
    phase_setzen(lauf, ANHEIZEN)
    lauf.push(TITEL, "Feuer erkannt – Wartung beendet, Klappe offen (Anheizen).")


def _wartung_timeout(lauf: Lauf) -> None:
    lauf.aktionen.append(AKTION_WARTUNG_AUS)
    phase_setzen(lauf, STANDBY)
    lauf.push(TITEL, "Wartungsmodus nach Timeout automatisch beendet.")


def _wartung_beendet(lauf: Lauf) -> None:
    w = lauf.w
    phase_setzen(lauf, ANHEIZEN if (w.t_ok and w.t > w.kalt) else STANDBY)


def _stopp(lauf: Lauf) -> None:
    lauf.gestoppt = True


def _stoerung_pruefen(lauf: Lauf) -> None:
    w = lauf.w
    if w.t_alter < 60:
        phase_setzen(lauf, ANHEIZEN if w.t > w.kalt else STANDBY)
        lauf.push(TITEL, f"LUC-Messwerte wieder da ({runde(w.t)} °C).")


def _eingefroren(lauf: Lauf) -> None:
    w = lauf.w
    phase_setzen(lauf, STOERUNG)
    lauf.push(TITEL_STOERUNG,
              f"LUC-Messwert seit {runde(w.t_alter / 60)} min unverändert ({runde(w.t)} °C), "
              f"T.WT {runde(w.twt, 1)} °C ({runde(w.twt_anstieg, 1)} K in 10 min). "
              "Zuluftklappe wird geöffnet, CAN-Sniffer wird neu gestartet.")
    lauf.aktionen.append(AKTION_SNIFFER_RESTART)


def _ohne_feuer_zurueck(lauf: Lauf) -> None:
    w = lauf.w
    if w.tref < w.kalt and w.t < w.kalt:
        ziel = STANDBY
    elif w.t >= w.glut:
        ziel = AUSBRAND
    elif w.t >= w.abk:
        ziel = GLUT
    else:
        ziel = ABKUEHLEN
    phase_setzen(lauf, ziel)


def _anheiz_timeout(lauf: Lauf) -> None:
    w = lauf.w
    phase_setzen(lauf, ANHEIZFEHLER)
    if w.brikett:
        lauf.push(TITEL_ANHEIZFEHLER,
                  f"Briketts zünden nicht: Abbrandtemperatur ({runde(w.tstart)} °C) nicht erreicht, "
                  f"aktuell {runde(w.t)} °C. Grundglut prüfen, Automatikregler auf 2 Uhr? "
                  f"Die Klappe bleibt mindestens auf {runde(w.kglut_brikett)} %.")
        return
    lauf.push(TITEL_ANHEIZFEHLER,
              f"Abbrandtemperatur ({runde(w.tstart)} °C) nicht erreicht, "
              f"aktuell {runde(w.t)} °C. Feuer prüfen.")


def _zusammengefallen(lauf: Lauf) -> None:
    w = lauf.w
    phase_setzen(lauf, ANHEIZFEHLER)
    if w.brikett:
        lauf.push(TITEL_ANHEIZFEHLER,
                  f"Abbrand nach {runde(w.s_frist / 60)} min zusammengefallen ({runde(w.t)} °C) – "
                  "die Briketts sind nicht richtig angegangen. Grundglut prüfen, "
                  f"die Klappe bleibt mindestens auf {runde(w.kglut_brikett)} %.")
        return
    lauf.push(TITEL_ANHEIZFEHLER,
              f"Feuer nach {runde(w.s_frist / 60)} min zusammengefallen ({runde(w.t)} °C) – "
              "die Scheite brennen nicht richtig (zu feucht/zu dick?). "
              "Klappe offen, Feuer prüfen.")


def _nach_glut(lauf: Lauf) -> None:
    w = lauf.w
    phase_setzen(lauf, GLUT)
    if w.puffer_u >= w.puffer_voll:
        text = (f"🪵 Glutphase ({runde(w.t)} °C) – Puffer fast voll "
                f"(unten {runde(w.puffer_u)} °C): besser NICHT nachlegen, "
                "die Wärme kann nicht mehr abgegeben werden.")
    elif lauf.z.zugabe_aktiv:
        text = f"🪵 Glutphase ({runde(w.t)} °C) – die Briketts halten die Glut. Nachlegen geht trotzdem jederzeit."
    elif w.brikett:
        text = (f"🪵 Glutphase ({runde(w.t)} °C) – jetzt nachlegen, falls gewünscht: "
                "höchstens 2,12 kg (etwa 4 Briketts) quer auf die Grundglut (Arena Aqua 2.0).")
    else:
        text = (f"🪵 Glutphase ({runde(w.t)} °C) – jetzt nachlegen, falls gewünscht: "
                "2 Scheite quer, zusammen ca. 1,9 kg (Arena Aqua 2.0, Nennleistung).")
    lauf.push(TITEL, text)


def _nach_ausbrand(lauf: Lauf) -> None:
    w = lauf.w
    phase_setzen(lauf, AUSBRAND)
    lauf.z.t_maximum = min(w.tmax, w.ziel)


# ---------- Regeln ----------

def _in(lauf: Lauf, phase: str) -> bool:
    return lauf.w.phase == phase


def _kein_feuer(lauf: Lauf) -> bool:
    w = lauf.w
    return (_in(lauf, ANHEIZEN) and w.s >= w.fenster and w.t < w.tstart and w.g < w.gstart
            and w.twt_anstieg < w.feuer_anstieg
            and (w.tmax < w.tref + w.anstieg
                 or (w.tref >= w.kalt and w.tmax3 <= w.tmax - w.abfall / 2)))


def _eingefroren_erkannt(lauf: Lauf) -> bool:
    w = lauf.w
    return (w.phase not in (WARTUNG, STOERUNG) and w.t_ok and w.t_alter > w.fuehler_to
            and (w.phase in (ABBRAND, AUSBRAND) or w.twt_anstieg >= w.feuer_anstieg))


REGELN_PARITAET: tuple[Regel, ...] = (
    Regel("Fühler/LUC ausgefallen → Störung",
          lambda l: l.e.ausloeser == SENSOR_WEG and not l.e.wartung,
          _stoerung_fuehler),
    Regel("Wartung bei heißem Ofen abgelehnt",
          lambda l: l.e.ausloeser == WARTUNG_AN and l.w.t_ok and l.w.t > l.w.kalt,
          _wartung_ablehnen),
    Regel("Wartung beginnen",
          lambda l: l.e.wartung and not _in(l, WARTUNG),
          _nach(WARTUNG)),
    Regel("Feuer trotz Wartung → Wartung beenden, Anheizen",
          lambda l: (l.e.wartung and _in(l, WARTUNG) and l.w.t_ok
                     and (l.w.t > l.w.kalt or l.w.g >= l.w.gstart)),
          _feuer_in_wartung),
    Regel("Wartung Timeout",
          lambda l: l.e.wartung and _in(l, WARTUNG) and l.w.s >= l.w.wart_to,
          _wartung_timeout),
    Regel("Wartung beendet",
          lambda l: not l.e.wartung and _in(l, WARTUNG),
          _wartung_beendet),
    Regel("Kein Messwert → Phase halten",
          lambda l: not l.w.t_ok,
          _stopp),
    Regel("Störung: erst bei frischem Messwert beenden, sonst halten",
          lambda l: _in(l, STOERUNG),
          _stoerung_pruefen),
    Regel("Messwert eingefroren → Störung",
          _eingefroren_erkannt,
          _eingefroren),
    Regel("Tür auf → Klappe auf",
          lambda l: l.w.tuer_offen and l.w.phase not in (TUER_OFFEN, WARTUNG),
          _nach(TUER_OFFEN)),
    Regel("Standby → Anheizen (Temperaturanstieg)",
          lambda l: _in(l, STANDBY) and (l.w.g >= l.w.gstart or l.w.t >= l.w.glut),
          _nach(ANHEIZEN)),
    Regel("Tür zu → Anheizen",
          lambda l: _in(l, TUER_OFFEN) and l.w.tuer_offen is False,
          _nach(ANHEIZEN)),
    Regel("Anheizen → Abbrand",
          lambda l: (_in(l, ANHEIZEN) and l.w.t >= l.w.tstart
                     and (l.w.s >= l.w.anh_min_eff
                          or (l.w.t >= l.w.ziel and l.w.s >= l.w.ziel_min_s))
                     # Kaltstart hält Anheizen bis T Kaltstart-Ende, Notbremse Timeout
                     and (l.w.tref >= l.w.abk or l.w.t >= l.w.t_kalt_ende
                          or l.w.s >= l.w.anh_to)),
          _nach(ABBRAND)),
    Regel("Anheizen ohne echtes Feuer (Tür nur geöffnet / Glut nur aufgeflammt / nur gereinigt)"
          " → still zurück, kalter Ofen direkt Standby",
          _kein_feuer,
          _ohne_feuer_zurueck),
    Regel("Anheizen Timeout → Anheizfehler",
          lambda l: _in(l, ANHEIZEN) and l.w.s >= l.w.anh_to and l.w.t < l.w.tstart,
          _anheiz_timeout),
    Regel("Abbrand bricht nach < 15 min zusammen → Anheizfehler",
          lambda l: _in(l, ABBRAND) and l.w.t < l.w.glut and l.w.s < 900,
          _zusammengefallen),
    Regel("Abbrand → Glut (Temperatur unter Glutschwelle)",
          lambda l: _in(l, ABBRAND) and l.w.t < l.w.glut and l.w.twt <= l.w.twmax - 5,
          _nach_glut),
    Regel("Abbrand → Ausbrand (nach ≥ 15 min, 3 min ≥ Abfall unter min(Maximum, Ziel))",
          lambda l: (_in(l, ABBRAND) and l.w.s >= 900
                     and l.w.tmax3 <= min(l.w.tmax, l.w.ziel) - l.w.abfall
                     and l.w.twt <= l.w.twmax - 5),
          _nach_ausbrand),
    Regel("Ausbrand → Anheizen (Nachlegen erkannt)",
          lambda l: _in(l, AUSBRAND) and l.w.g >= l.w.gstart,
          _nach(ANHEIZEN)),
    Regel("Ausbrand → Glut",
          lambda l: _in(l, AUSBRAND) and l.w.t < l.w.glut and l.w.twt <= l.w.twmax - 5,
          _nach_glut),
    Regel("Glut → Anheizen (Nachlegen erkannt)",
          lambda l: _in(l, GLUT) and l.w.g >= l.w.gstart,
          _nach(ANHEIZEN)),
    Regel("Glut → Abkühlen",
          lambda l: _in(l, GLUT) and (l.w.t < l.w.abk or l.w.s >= l.w.glut_max),
          _nach(ABKUEHLEN)),
    Regel("Abkühlen → Anheizen (Nachlegen erkannt)",
          lambda l: (_in(l, ABKUEHLEN) and l.w.s >= 180 and l.w.g >= l.w.gstart
                     and l.w.t > l.w.kalt),
          _nach(ANHEIZEN)),
    Regel("Abkühlen → Standby (kalt oder Höchstdauer)",
          lambda l: (_in(l, ABKUEHLEN)
                     and ((l.w.s >= 1260 and l.w.t < l.w.abk) or l.w.s >= l.w.abk_max)),
          _nach(STANDBY)),
    Regel("Anheizfehler → Anheizen (Temperaturanstieg)",
          lambda l: _in(l, ANHEIZFEHLER) and l.w.g >= l.w.gstart,
          _nach(ANHEIZEN)),
    Regel("Anheizfehler → Standby (nach 90 min)",
          lambda l: _in(l, ANHEIZFEHLER) and l.w.s >= 5400,
          _nach(STANDBY)),
)


# ---------- Regelstand neu: dieselbe Liste mit gezielten Abweichungen ----------

# Phantom-Auflagen 01.11. (173 → 188 °C) und 02.11. (191 → 204 °C): Flammen flackerten im
# Ausbrand auf, Tür blieb zu, Gradient ≥ 3. Der Anstieg blieb unter dem Startanstieg von 20 K.
TUER_FENSTER_S = 300


def _nachlegen_belegt(lauf: Lauf) -> bool:
    """Gradient allein reicht nicht: Tür kurz zuvor offen oder deutlicher Anstieg.

    Ohne Türkontakt bleibt es beim Gradienten. Der Anstieg als zweiter Weg stellt sicher,
    dass ein defekter Kontakt echtes Nachlegen nicht in der Glut-Klappe von 10 % erstickt.
    """
    e, z, w = lauf.e, lauf.z, lauf.w
    if not e.tuerkontakt_vorhanden:
        return True
    if z.letzte_tuer is not None and e.jetzt - z.letzte_tuer <= TUER_FENSTER_S:
        return True
    return z.t_tief is not None and w.t - z.t_tief >= w.anstieg


def _stumm_erkannt(lauf: Lauf) -> bool:
    w = lauf.w
    return (w.phase not in (WARTUNG, STOERUNG) and w.t_ok and lauf.signal == SIGNAL_STUMM
            and (w.phase in (ANHEIZEN, ABBRAND, AUSBRAND) or w.twt_anstieg >= w.feuer_anstieg))


def _quelle(lauf: Lauf) -> str:
    return "Abgasfühler" if fuehler_eigen(lauf.p) else "LEDA LUC"


def _stoerung_pruefen_neu(lauf: Lauf) -> None:
    w = lauf.w
    if lauf.signal == SIGNAL_FRISCH:
        phase_setzen(lauf, ANHEIZEN if w.t > w.kalt else STANDBY)
        lauf.push(TITEL, f"{'Abgaswerte' if fuehler_eigen(lauf.p) else 'LUC-Messwerte'} wieder da ({runde(w.t)} °C).")


# Was mit der Klappe geschieht, sagt die Anbindung: Bei ausgeschalteter Regelung bewegt sich hier nichts.
def _stoerung_fuehler_neu(lauf: Lauf) -> None:
    phase_setzen(lauf, STOERUNG)
    lauf.push(TITEL_STOERUNG, f"Kein Messwert vom {_quelle(lauf)} seit {runde(lauf.p.fuehler_ausfall)} s.")


def _eingefroren_neu(lauf: Lauf) -> None:
    if lauf.e.fuehler_defekt:
        w = lauf.w
        phase_setzen(lauf, STOERUNG)
        lauf.push(TITEL_STOERUNG,
                  f"Der Abgasfühler meldet einen Defekt (letzter Wert {runde(w.t)} °C), etwa ein offenes "
                  f"Thermoelement.")
        lauf.aktionen.append(AKTION_SNIFFER_RESTART)
        return
    if not fuehler_eigen(lauf.p):
        _eingefroren(lauf)
        return
    w = lauf.w
    phase_setzen(lauf, STOERUNG)
    lauf.push(TITEL_STOERUNG,
              f"Abgasfühler seit {runde(w.t_alter)} s ohne Meldung ({runde(w.t)} °C), "
              f"T.WT {runde(w.twt, 1)} °C ({runde(w.twt_anstieg, 1)} K in 10 min).")
    lauf.aktionen.append(AKTION_SNIFFER_RESTART)


FEHLER_PHASEN = (STOERUNG, ANHEIZFEHLER)


def _quittieren(lauf: Lauf) -> None:
    """Fehler von Hand bestätigt: zurück in die Phase, die zum Ofen passt, kalt also Standby.

    Eine Fühlerstörung lässt sich nur quittieren, wenn der Fühler wieder frische Werte liefert.
    Sonst bleibt die Phase und mit ihr die offene Klappe.
    """
    w = lauf.w
    if w.phase == STOERUNG and lauf.signal == SIGNAL_STUMM:
        lauf.push(TITEL, "Quittieren nicht möglich: Der Abgasfühler liefert noch keine frischen Werte. "
                         "Die Klappe bleibt offen.")
        return
    alt = w.phase
    if alt == STOERUNG:
        phase_setzen(lauf, ANHEIZEN if w.t > w.kalt else STANDBY)
    else:
        _ohne_feuer_zurueck(lauf)
    lauf.push(TITEL, f"{alt} quittiert ({runde(w.t)} °C), weiter mit {lauf.z.phase}.")


# ---------- Nachlegen im Abbrand (Issue #4) ----------

def _tuer_auf_neu(lauf: Lauf) -> None:
    """Wie „Tür auf“, merkt sich aber einen laufenden Abbrand, um nach dem Schließen ohne Anheizen
    dorthin zurückzukehren. Das Abbrand-Maximum bleibt für den Fall, dass nur geschaut wurde."""
    z = lauf.z
    aus_abbrand = lauf.w.phase == ABBRAND
    seit, tmax = z.phase_seit, z.t_maximum
    stand = zugabe.schnappschuss(z, lauf.e.jetzt)
    phase_setzen(lauf, TUER_OFFEN)
    z.zugabe_tuer = stand
    if aus_abbrand:
        z.tuer_aus_abbrand, z.abbrand_seit, z.t_maximum = True, seit, tmax


def _zurueck_in_abbrand_moeglich(lauf: Lauf) -> bool:
    w = lauf.w
    return (_in(lauf, TUER_OFFEN) and w.tuer_offen is False and lauf.z.tuer_aus_abbrand
            and w.t_ok and w.t >= w.tstart)


def _zurueck_in_abbrand(lauf: Lauf) -> None:
    """Abbrand läuft weiter: Phasenbeginn und I-Anteil bleiben. Nach einer Öffnung ab
    tuer_nachlegen_min_s gilt das als Nachlegen, die Fristen des Abbrands beginnen neu."""
    z, e, w, p = lauf.z, lauf.e, lauf.w, lauf.p
    offen_s = w.s
    seit = z.abbrand_seit if z.abbrand_seit is not None else z.phase_seit
    i, tmax, n_seit, anzahl = z.i_anteil, z.t_maximum, z.nachgelegt_seit, z.nachlegen_anzahl
    phase_setzen(lauf, ABBRAND)
    z.phase_seit, z.i_anteil = seit, i
    if offen_s >= p.tuer_nachlegen_min_s:
        z.nachgelegt_seit, z.nachlegen_anzahl = float(int(e.jetzt)), anzahl + 1
    else:
        z.nachgelegt_seit, z.nachlegen_anzahl, z.t_maximum = n_seit, anzahl, tmax


ZURUECK_IN_ABBRAND = "Tür zu → zurück in Abbrand (Nachlegen im Abbrand)"

# ---------- Briketts zur Glut dazulegen (kern/zugabe.py) ----------

ZUGABE_LAEUFT_WEITER = "Tür zu → Briketts dazugelegt, Ablauf läuft weiter"
ZUGABE_NACHTRAEGLICH = "Briketts nachträglich gemeldet → Ablauf läuft weiter"


def _warm_genug(lauf: Lauf) -> bool:
    w = lauf.w
    return w.t_ok and w.t >= w.abk and lauf.z.zugabe_tuer is not None


def _zugabe_tuer_zu(lauf: Lauf) -> bool:
    z, w = lauf.z, lauf.w
    return (_in(lauf, TUER_OFFEN) and w.tuer_offen is False and _warm_genug(lauf)
            and zugabe.angekuendigt(z, z.phase_seit))


def _zugabe_spaeter(lauf: Lauf) -> bool:
    """Erst nach dem Schließen gedrückt: im Anheizen sofort, im Abbrand nur kurz danach."""
    z, w, s = lauf.z, lauf.w, lauf.z.zugabe_tuer
    if not (z.zugabe_aktiv and not z.zugabe_drin and _warm_genug(lauf) and w.tuer_offen is not True
            and s.zu is not None):
        return False
    return _in(lauf, ANHEIZEN) or (_in(lauf, ABBRAND) and lauf.e.jetzt - s.zu <= zugabe.RUECKWIRKEND_S)


def _wiederherstellen(lauf: Lauf) -> None:
    """Zurück in den Stand vor dem Öffnen, als wäre die Tür nicht offen gewesen."""
    z, s = lauf.z, lauf.z.zugabe_tuer
    phase_setzen(lauf, s.phase)
    z.phase_seit, z.i_anteil = s.phase_seit, s.i_anteil
    z.t_maximum = max(s.t_maximum, min(lauf.w.t, T_DECKEL))
    z.t_phasenstart = s.t_phasenstart
    z.nachgelegt_seit, z.nachlegen_anzahl = s.nachgelegt_seit, s.nachlegen_anzahl
    z.zugabe_tuer = None        # verbraucht: Eine weitere Zugabe braucht eine neue Türöffnung


def _zugabe_einlegen(lauf: Lauf) -> None:
    jetzt = lauf.e.jetzt
    _wiederherstellen(lauf)
    lauf.zugabe = lauf.zugabe or zugabe.einlegen(lauf.z, jetzt)
    lauf.z.zugabe_scharf_bis = jetzt + zugabe.NACHSCHLAG_S


def _zugabe_nachtragen(lauf: Lauf) -> None:
    zu = lauf.z.zugabe_tuer.zu
    _wiederherstellen(lauf)
    lauf.zugabe = lauf.zugabe or zugabe.einlegen(lauf.z, zu)


def nachlegen_im_abbrand(z: Zustand, jetzt: float) -> bool:
    """True direkt nach einer Rückkehr, die als Nachlegen zählt (nicht nur kurz geschaut)."""
    return z.nachgelegt_seit is not None and z.nachgelegt_seit >= int(jetzt)


def _regeln_neu() -> tuple[Regel, ...]:
    ersetzt = {
        "Störung: erst bei frischem Messwert beenden, sonst halten":
            lambda r: Regel(r.alias, r.bedingung, _stoerung_pruefen_neu),
        "Messwert eingefroren → Störung":
            lambda r: Regel(r.alias, _stumm_erkannt, _eingefroren_neu),
        "Fühler/LUC ausgefallen → Störung":
            lambda r: Regel(r.alias, r.bedingung, _stoerung_fuehler_neu),
        "Ausbrand → Anheizen (Nachlegen erkannt)":
            lambda r: Regel(r.alias, lambda l: (r.bedingung(l) and _nachlegen_belegt(l)
                                                and not zugabe.anheizen_gesperrt(l.z, l.e)), r.aktion),
        "Glut → Anheizen (Nachlegen erkannt)":
            lambda r: Regel(r.alias, lambda l: (r.bedingung(l) and _nachlegen_belegt(l)
                                                and not zugabe.anheizen_gesperrt(l.z, l.e)), r.aktion),
        "Abkühlen → Anheizen (Nachlegen erkannt)":
            lambda r: Regel(r.alias, lambda l: r.bedingung(l) and not zugabe.anheizen_gesperrt(l.z, l.e), r.aktion),
        "Abbrand → Glut (Temperatur unter Glutschwelle)":
            lambda r: Regel(r.alias, lambda l: r.bedingung(l) and not zugabe.schonfrist(l.z, l.e.jetzt), r.aktion),
        "Ausbrand → Glut":
            lambda r: Regel(r.alias, lambda l: r.bedingung(l) and not zugabe.schonfrist(l.z, l.e.jetzt), r.aktion),
        "Tür auf → Klappe auf":
            lambda r: Regel(r.alias, r.bedingung, _tuer_auf_neu),
        # Fristen ab dem letzten Nachlegen im Abbrand (ohne Nachlegen gleich s)
        "Abbrand → Ausbrand (nach ≥ 15 min, 3 min ≥ Abfall unter min(Maximum, Ziel))":
            lambda r: Regel(r.alias, lambda l: (_in(l, ABBRAND) and l.w.s_frist >= 900
                                                and not zugabe.schonfrist(l.z, l.e.jetzt)
                                                and l.w.tmax3 <= min(l.w.tmax, l.w.ziel) - l.w.abfall
                                                and l.w.twt <= l.w.twmax - 5), r.aktion),
        "Abbrand bricht nach < 15 min zusammen → Anheizfehler":
            lambda r: Regel(r.alias, lambda l: (_in(l, ABBRAND) and l.w.t < l.w.glut and l.w.s_frist < 900
                                                and not zugabe.schonfrist(l.z, l.e.jetzt)), r.aktion),
    }
    regeln = [ersetzt[r.alias](r) if r.alias in ersetzt else r for r in REGELN_PARITAET]
    # Briketts brauchen länger zum Überzünden. Der stille Rücksprung würde sie mit der Glut-Klappe
    # ersticken; bei ihnen meldet stattdessen der Anheiz-Timeout einen Anheizfehler.
    regeln = [Regel(r.alias, lambda l, r=r: r.bedingung(l) and l.signal != SIGNAL_STUMM and not l.w.brikett,
                    r.aktion)
              if r.bedingung is _kein_feuer else r for r in regeln]
    # Die Tür muss auch ohne Messwert wirken: Klappe auf, wenn jemand die Tür öffnet.
    tuer = next(r for r in regeln if r.alias == "Tür auf → Klappe auf")
    regeln.remove(tuer)
    stopp = next(i for i, r in enumerate(regeln) if r.alias == "Kein Messwert → Phase halten")
    regeln.insert(stopp, tuer)
    # Nachlegen im Abbrand: vor „Tür zu → Anheizen“, nur mit Messwert ab T Abbrandstart.
    tuer_zu = next(i for i, r in enumerate(regeln) if r.alias == "Tür zu → Anheizen")
    regeln.insert(tuer_zu, Regel(ZURUECK_IN_ABBRAND, _zurueck_in_abbrand_moeglich, _zurueck_in_abbrand))
    # Die Zugabe geht vor: Sie stellt den Stand vor dem Öffnen wieder her, auch aus dem Ausbrand.
    stelle = next(i for i, r in enumerate(regeln) if r.alias == ZURUECK_IN_ABBRAND)
    regeln[stelle:stelle] = [Regel(ZUGABE_LAEUFT_WEITER, _zugabe_tuer_zu, _zugabe_einlegen),
                             Regel(ZUGABE_NACHTRAEGLICH, _zugabe_spaeter, _zugabe_nachtragen)]
    # Das Feuer kommt doch noch, aber zu langsam für den Gradienten: Sonst schlösse die Klappe weiter.
    standby = next(i for i, r in enumerate(regeln) if r.alias == "Anheizfehler → Standby (nach 90 min)")
    regeln.insert(standby, Regel("Anheizfehler → Anheizen (Abbrandtemperatur erreicht)",
                                 lambda l: _in(l, ANHEIZFEHLER) and l.w.t_ok and l.w.t >= l.w.tstart,
                                 _nach(ANHEIZEN)))
    # Quittieren braucht einen Messwert, deshalb direkt hinter „Kein Messwert → Phase halten“.
    stopp = next(i for i, r in enumerate(regeln) if r.alias == "Kein Messwert → Phase halten")
    regeln.insert(stopp + 1, Regel("Fehler quittiert → passende Phase",
                                   lambda l: l.e.ausloeser == QUITTIEREN and l.w.phase in FEHLER_PHASEN,
                                   _quittieren))
    return tuple(regeln)


REGELN_NEU = _regeln_neu()

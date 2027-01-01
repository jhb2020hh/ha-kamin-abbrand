"""Bedingungen für den Betrieb und der gesicherte Zustand. Entschieden wird nur hier, auf dem Server."""
from __future__ import annotations

import dataclasses
import json
import logging
import math
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Optional

from anbindung.eingaenge import als_zahl
from anbindung.einstellungen import atomar_schreiben
from kern.signale import CAN_STUMM_S, T_DECKEL, fuehler_eigen
from kern.typen import ABBRAND, AUSBRAND, NEU, PHASEN, TuerStand, Zustand

log = logging.getLogger(__name__)

ZUSTAND_GUELTIG_S = 600.0
NEU_FRISCH_MIN_S = 60.0
_WEG = ("unavailable", "unknown")
_T_UNTEN = -40.0


@dataclass(frozen=True)
class Punkt:
    schluessel: str
    text: str
    hart: bool = True      # Hart wirkt sofort, sonst erst nach der Karenz (siehe main.BEDINGUNG_KARENZ_S)
    stoert: bool = True    # False: nur ein Hinweis, die App regelt weiter

    def als_dict(self) -> dict:
        return {"schluessel": self.schluessel, "text": self.text}


def offene_punkte(app: Any, jetzt: float, start: bool = False) -> list[Punkt]:
    """Leer heißt: Betrieb erlaubt. Liest nur, ändert nichts.

    `start`: Prüfung vor dem Wechsel auf Betrieb. Eine eingeschaltete konkurrierende Automation zählt dann nicht,
    die App schaltet sie beim Wechsel selbst aus (main.App.betrieb_anfordern). Im laufenden Betrieb muss sie aus sein."""
    s = app.speicher
    if s is None:
        return [Punkt("einstellungen", "Die Einstellungen der App fehlen.")]
    offen: list[Punkt] = []
    rollen = s.rollen
    ein = app.eingaenge

    if not s.anlagenprofil.klappe_motorisiert:
        offen.append(Punkt("motorisiert", "Unter Anlage ist keine motorisierte Klappe eingetragen."))
    klappe = rollen.get("ausgang_klappe")
    if not klappe:
        offen.append(Punkt("klappe", "„Klappe Soll“ ist nicht zugewiesen."))
    elif (eintrag := ein.eintrag(klappe)) is None or eintrag.zustand in _WEG:
        offen.append(Punkt("klappe_erreichbar", "Die Klappe ist in Home Assistant nicht erreichbar.", hart=False))

    if not rollen.get("abgas"):
        offen.append(Punkt("abgas", "Der Abgasfühler ist nicht zugewiesen."))
    elif not abgas_frisch(app, rollen["abgas"], jetzt):
        offen.append(Punkt("abgas_frisch", "Der Abgasfühler liefert keinen frischen, plausiblen Wert.", hart=False))

    if not app.client.verbunden:
        offen.append(Punkt("verbunden", "Keine Verbindung zu Home Assistant.", hart=False))

    if not neu_liefert(app, jetzt):
        offen.append(Punkt("neu", "Der Regelstand „neu“ liefert noch keine Ergebnisse.", hart=False))

    automation = rollen.get("konkurrierende_automation")
    if automation:
        wert = ein.wert(automation)
        if wert == "on" and not start:
            offen.append(Punkt("automation", "Die konkurrierende Automation ist eingeschaltet und ließ sich nicht "
                                             "wieder ausschalten. Die App versucht es weiter und überschreibt deren "
                                             "Klappenstellung.", stoert=False))
        elif wert not in ("on", "off"):
            offen.append(Punkt("automation", "Der Zustand der konkurrierenden Automation ist nicht lesbar. "
                                             "Sie muss aus sein, damit sie die Klappe nicht überschreibt.", hart=False, stoert=False))

    if not rollen.get("ausgang_heartbeat") and not s.ohne_watchdog_bestaetigt:
        offen.append(Punkt("watchdog", "Watchdog zuweisen oder bestätigen, dass die Klappe bei einem Ausfall nicht schließen kann."))
    if not s.bestaetigt:
        offen.append(Punkt("bestaetigung", "Bestätigung fehlt: CO-Melder, Hersteller oder Schornsteinfeger, eigene Verantwortung."))
    return offen


def abgas_frisch(app: Any, eid: str, jetzt: float) -> bool:
    """Plausibler Wert, und der Fühler lebt.

    HA schickt über state_changed nur Wertänderungen. Steht die Abgastemperatur still (Glut, 71 °C über 10 min),
    sieht die App keine Meldung, obwohl der Fühler sendet. Ist ein CAN-Alter zugewiesen, entscheidet es deshalb
    wie im Kern (kern.signale.signal_bewerten): Datenpakete kommen an, also ist der stehende Wert echt."""
    eintrag = app.eingaenge.eintrag(eid)
    t = app.eingaenge.temperatur_c(eid)
    if eintrag is None or t is None or not _T_UNTEN <= t <= T_DECKEL:
        return False
    fehler = app.eingaenge.ent.abgas_fehler
    if fehler and app.eingaenge.wert(fehler) == "on":
        return False            # Der Fühler meldet selbst einen Defekt, der Wert steht nur noch.
    if jetzt - eintrag.gemeldet <= app.parameter_neu.fuehler_timeout:
        return True
    # Ein eigener Fühler meldet regelmäßig; das CAN-Alter des LUC sagt über ihn nichts.
    return not fuehler_eigen(app.parameter_neu) and _can_lebt(app, jetzt)


def _can_lebt(app: Any, jetzt: float) -> bool:
    """CAN-Alter klein und selbst frisch gemeldet. Es ändert sich bei laufendem Bus alle paar Sekunden,
    ein eingefrorener Wert zählt also nicht."""
    can = app.eingaenge.ent.can_alter
    eintrag = app.eingaenge.eintrag(can) if can else None
    alter = als_zahl(eintrag.zustand) if eintrag else None
    if alter is None or alter > CAN_STUMM_S:
        return False
    return jetzt - eintrag.gemeldet <= CAN_STUMM_S


def neu_liefert(app: Any, jetzt: float) -> bool:
    stand = app.letzte.get(NEU)
    if NEU not in app.steuerungen or NEU in app._fehler or stand is None:
        return False
    return jetzt - stand[1] <= max(NEU_FRISCH_MIN_S, 3 * app._takte[NEU])


# ---- Gesicherter Zustand ----------------------------------------------------

def _zahl_echt(wert: Any) -> bool:
    return isinstance(wert, (int, float)) and not isinstance(wert, bool) and math.isfinite(wert)


def _tuer_stand(roh: Any) -> Optional[TuerStand]:
    """Der Stand vor dem Öffnen der Tür. Unvollständig oder verdorben zählt er nicht."""
    try:
        stand = TuerStand(**roh)
    except TypeError:
        return None
    zahlen = (stand.phase_seit, stand.t_maximum, stand.t_phasenstart, stand.i_anteil, stand.nachlegen_anzahl, stand.auf)
    frei = (stand.nachgelegt_seit, stand.zu)
    if (stand.phase not in (ABBRAND, AUSBRAND) or not all(map(_zahl_echt, zahlen))
            or not all(w is None or _zahl_echt(w) for w in frei)):
        return None
    return stand

_PFLICHTFELDER = {"phase", "phase_seit", "t_maximum", "t_phasenstart", "i_anteil", "klappe_soll"}
_FELDER = {f.name for f in dataclasses.fields(Zustand)}


def zustand_sichern(pfad: Path, zustand: Zustand, jetzt: float) -> None:
    """Atomar, ein Plattenfehler wird nur geloggt."""
    try:
        atomar_schreiben(pfad, {"zeit": jetzt, "zustand": dataclasses.asdict(zustand)})
    except OSError as fehler:
        log.error("Zustand nicht gesichert: %r", fehler)


def zustand_laden(pfad: Path, jetzt: float, gueltig_s: float = ZUSTAND_GUELTIG_S) -> Optional[Zustand]:
    """Nur ein vollständiger, plausibler und junger Zustand gilt, sonst None."""
    try:
        with open(pfad, encoding="utf-8") as datei:
            daten = json.load(datei)
        zeit = float(daten["zeit"])
        roh = daten["zustand"]
        if not isinstance(roh, dict) or not _PFLICHTFELDER <= set(roh) or roh["phase"] not in PHASEN:
            return None
        if not math.isfinite(zeit) or not 0 <= jetzt - zeit <= gueltig_s:
            return None
        zustand = Zustand(**{k: v for k, v in roh.items() if k in _FELDER})
        zustand.zugabe_tuer = _tuer_stand(zustand.zugabe_tuer)
        zahlen = [zustand.phase_seit, zustand.t_maximum, zustand.t_phasenstart, zustand.i_anteil, zustand.klappe_soll]
        if not all(isinstance(z, (int, float)) and not isinstance(z, bool) and math.isfinite(z) for z in zahlen):
            return None
        if not 0 <= zustand.klappe_soll <= 100:
            return None
        return zustand
    except FileNotFoundError:
        return None
    except (OSError, ValueError, TypeError, KeyError, AttributeError) as fehler:
        log.warning("Gesicherter Zustand nicht lesbar: %r", fehler)
        return None

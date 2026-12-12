"""Schutz vor schlechten Abgaswerten: überbrücken, mit dem Wasser vergleichen, Versatz korrigieren.

Drei Aufgaben, alle ohne Home Assistant prüfbar:
1. `Messwertschutz` überbrückt kurze Ausfälle und erkennt einen Fühler, der dem Wasser widerspricht.
2. `Fuehlerpruefung` misst bei kaltem Ofen den Versatz gegen den Wärmetauscher und korrigiert ihn.
3. Sie vergleicht je Abbrand Abgastemperatur und Wasserleistung und meldet eine schleichende Drift.

Die Grenzen stammen aus vier Wochen Betrieb (13.11.–12.12.2026, 240 Abbrände): Kalt lag der Fühler
2,0–2,8 K unter dem Wärmetauscher, bei warmem Wasser nie mehr als 14 K darunter.
"""
from __future__ import annotations

import dataclasses
import json
import logging
import math
from collections import deque
from pathlib import Path
from statistics import median
from typing import Any, Optional

from anbindung.einstellungen import atomar_schreiben
from kern.signale import t_gueltig, twt_plausibel
from kern.typen import ABBRAND, Eingaben

log = logging.getLogger(__name__)

# ---- Überbrücken ----
HALTEN_S = 180.0            # so lange gilt bei einem Ausfall der letzte gute Wert
HALTEN_ALTER_S = 61.0       # Signal „still“, weder frisch noch stumm
# ---- Widerspruch zum Wasser ----
WIDERSPRUCH_S = 180.0       # so lange muss er bestehen, dann ist es eine Störung
T_UNTER_WASSER_K = 25.0     # Abgas so weit unter dem Wärmetauscher kommt nicht vor (gemessen höchstens 14 K)
TWT_WARM = 45.0
EBEN_HEISS_S = 1200.0       # so schnell kühlt kein Ofen aus: 160 → 60 °C dauert gemessen weit über 30 min
KW_WARM = 1.5
T_OHNE_FEUER = 80.0         # darunter hält die Steuerung den Ofen für aus
FEUER_ANSTIEG_K = 5.0       # Wärmetauscher in 10 min
FEUER_KW = 3.0
T_HEISS = 160.0             # Abgas heiß, Wasser bleibt kalt: der Fühler hängt fest oder misst zu hoch
TWT_KALT = 40.0
HEISS_OHNE_WASSER_S = 2700.0

ZU_KALT = "zu_kalt"
FEUER_AM_WASSER = "feuer_am_wasser"
ZU_HEISS = "zu_heiss"


class Messwertschutz:
    def __init__(self) -> None:
        self._gut: Optional[tuple[float, float]] = None     # (Zeit, Wert)
        self._defekt_seit: Optional[float] = None
        self._verdacht_seit: Optional[float] = None
        self._heiss_seit: Optional[float] = None
        self._zuletzt_heiss: Optional[float] = None
        self.verdacht: Optional[str] = None
        self.ueberbrueckt = False

    def vergessen(self) -> None:
        """Nach einer langen Lücke oder einem Fühlertausch."""
        self.__init__()

    def pruefen(self, e: Eingaben, kw: Optional[float], korrektur: float = 0.0) -> Eingaben:
        """Eingaben für den Regelkern. `e` ist roh, die Rückgabe überbrückt und korrigiert."""
        self.ueberbrueckt = False
        if e.fuehler_defekt:
            # Ein Wackler am Thermoelement meldet sich für Sekunden. Der Fühler sendet so lange nichts,
            # sein letzter Wert bleibt stehen.
            if self._defekt_seit is None:
                self._defekt_seit = e.jetzt
            if e.jetzt - self._defekt_seit < HALTEN_S:
                e = self._halten(dataclasses.replace(e, fuehler_defekt=False))
        else:
            self._defekt_seit = None
            if t_gueltig(e.t):
                self._gut = (e.jetzt, e.t)
            else:
                e = self._halten(e)
        self._vergleichen(e, kw)
        if korrektur and t_gueltig(e.t):
            e = dataclasses.replace(e, t=e.t + korrektur,
                                    tmax3=None if e.tmax3 is None else e.tmax3 + korrektur)
        return e

    def _halten(self, e: Eingaben) -> Eingaben:
        if self._gut is None or not 0 <= e.jetzt - self._gut[0] < HALTEN_S:
            return e
        self.ueberbrueckt = True
        return dataclasses.replace(e, t=self._gut[1], t_alter_s=min(e.t_alter_s, HALTEN_ALTER_S))

    def _vergleichen(self, e: Eingaben, kw: Optional[float]) -> None:
        twt = twt_plausibel(e.twt_roh)
        neu = None
        if t_gueltig(e.t) and twt > 0:
            if e.t >= T_HEISS:
                self._zuletzt_heiss = e.jetzt
            # Nur mit einem Anzeichen für Feuer: Ein auskühlender Ofen am warmen Puffer ist keine Störung.
            feuer = ((self._zuletzt_heiss is not None and e.jetzt - self._zuletzt_heiss <= EBEN_HEISS_S)
                     or (kw or 0.0) >= KW_WARM)
            if twt >= TWT_WARM and e.t < twt - T_UNTER_WASSER_K and (feuer or self.verdacht == ZU_KALT):
                neu = ZU_KALT
            elif e.t < T_OHNE_FEUER and (e.twt_anstieg >= FEUER_ANSTIEG_K or (kw or 0.0) >= FEUER_KW):
                neu = FEUER_AM_WASSER
            heiss = e.t >= T_HEISS and twt < TWT_KALT and not e.tuer_offen
            if not heiss:
                self._heiss_seit = None
            elif self._heiss_seit is None:
                self._heiss_seit = e.jetzt
            if neu is None and heiss and e.jetzt - self._heiss_seit >= HEISS_OHNE_WASSER_S:
                neu = ZU_HEISS
        # Wechselt nur die Art des Widerspruchs, läuft die Zeit weiter.
        if neu is None:
            self._verdacht_seit = None
        elif self._verdacht_seit is None:
            self._verdacht_seit = e.jetzt
        self.verdacht = neu

    def widerspruch(self, jetzt: float) -> bool:
        return self._verdacht_seit is not None and jetzt - self._verdacht_seit >= WIDERSPRUCH_S

    @property
    def feuer_moeglich(self) -> bool:
        """Der Fühler meldet kalt, das Wasser widerspricht: Die Klappe darf jetzt nicht zugehen."""
        return self.verdacht in (ZU_KALT, FEUER_AM_WASSER)

    def grund(self, e: Eingaben) -> str:
        twt = twt_plausibel(e.twt_roh)
        if self.verdacht == ZU_HEISS:
            return (f"Der Abgasfühler meldet {e.t:.0f} °C, der Wärmetauscher bleibt aber bei {twt:.0f} °C. "
                    "Der Fühler misst wohl falsch.")
        return (f"Der Abgasfühler meldet nur {e.t:.0f} °C, am Wärmetauscher ({twt:.0f} °C) ist aber Feuer zu sehen. "
                "Sitzt der Fühler noch richtig im Abgasrohr?")


# ---- Versatz und Drift -----------------------------------------------------

KALT_RUHE_S = 6 * 3600.0        # so lange keine Tür, keine Wärme
KALT_STABIL_S = 1800.0
KALT_ABSTAND_S = 6 * 3600.0     # höchstens eine Probe in dieser Zeit
KALT_TWT = (5.0, 33.0)
KALT_GRADIENT = 0.3             # K/min
REFERENZ_PROBEN = 3
REFERENZ_MAX_K = 10.0           # ein guter Fühler liegt kalt so nah am Wärmetauscher
KORREKTUR_AB_K = 4.0
KORREKTUR_MAX_K = 20.0          # mehr wird nicht gerechnet, dann stimmt etwas am Einbau nicht

ABBRAND_MIN_S = 900.0
ABBRAND_MIN_KW = 1.5
DRIFT_REFERENZ = 20             # Abbrände für den Bezug
DRIFT_FENSTER = 10              # Abbrände für den heutigen Stand
DRIFT_GRENZEN = (0.70, 1.40)    # gemessen schwankte der Mittelwert zwischen 0,79 und 1,09

PROBEN_MAX = 60

LERNT, OK, KORRIGIERT, AUFFAELLIG = "lernt", "ok", "korrigiert", "auffaellig"


class Fuehlerpruefung:
    """Gelerntes übersteht Neustarts. Ein getauschter Fühler (andere Entität) beginnt von vorn."""

    def __init__(self, pfad: Optional[Path]) -> None:
        self._pfad = pfad
        self._neu_beginnen(None)
        self._laden()
        self._unruhig_bis: Optional[float] = None
        self._kalt_seit: Optional[float] = None
        self._diffs: deque[float] = deque(maxlen=2000)
        self._abbrand: list[tuple[float, float]] = []
        self._abbrand_seit: Optional[float] = None
        self._gemeldet: set[str] = set()

    # ---- Speicher ----

    def _neu_beginnen(self, kennung: Optional[str]) -> None:
        self.kennung = kennung
        self.kalt: list[list[float]] = []           # [Zeit, Abgas − Wärmetauscher]
        self.referenz: Optional[float] = None
        self.abbraende: list[list[float]] = []      # [Zeit, °C je kW]
        self.drift_referenz: Optional[float] = None

    def _laden(self) -> None:
        if self._pfad is None:
            return
        try:
            d = json.loads(self._pfad.read_text(encoding="utf-8"))
            zahl = lambda x: None if x is None else float(x)
            paare = lambda liste: [[float(a), float(b)] for a, b in liste][-PROBEN_MAX:]
            kennung, kalt, ref = d["kennung"], paare(d["kalt"]), zahl(d["referenz"])
            abbraende, drift = paare(d["abbraende"]), zahl(d["drift_referenz"])
            werte = [x for p in kalt + abbraende for x in p] + [x for x in (ref, drift) if x is not None]
            if not all(map(math.isfinite, werte)) or (drift is not None and drift <= 0):
                raise ValueError("unplausibler Inhalt")
        except FileNotFoundError:
            return
        except (OSError, ValueError, TypeError, KeyError, AttributeError) as fehler:
            log.warning("Fühlerprüfung nicht lesbar, sie lernt neu: %r", fehler)
            return
        self.kennung, self.kalt, self.referenz = kennung, kalt, ref
        self.abbraende, self.drift_referenz = abbraende, drift

    def _sichern(self) -> None:
        if self._pfad is None:
            return
        try:
            atomar_schreiben(self._pfad, {
                "kennung": self.kennung, "kalt": self.kalt, "referenz": self.referenz,
                "abbraende": self.abbraende, "drift_referenz": self.drift_referenz})
        except OSError as fehler:
            log.error("Fühlerprüfung nicht gesichert: %r", fehler)

    def zuweisung(self, abgas: Optional[str], twt: Optional[str]) -> None:
        kennung = f"{abgas}|{twt}"
        if kennung != self.kennung:
            self._neu_beginnen(kennung)

    def zuruecksetzen(self) -> None:
        """Von Hand, nach einem Tausch oder Umbau des Fühlers."""
        self._neu_beginnen(self.kennung)
        self._kalt_seit = None
        self._abbrand, self._abbrand_seit = [], None
        self._gemeldet.clear()
        self._sichern()

    # ---- Messen ----

    def schritt(self, e: Eingaben, kw: Optional[float], phase: str) -> None:
        """Mit den rohen Eingaben, bei jedem Takt."""
        self._kaltprobe(e, kw)
        self._abbrand_verfolgen(e, kw, phase)

    def _kaltprobe(self, e: Eingaben, kw: Optional[float]) -> None:
        twt = twt_plausibel(e.twt_roh)
        if self._unruhig_bis is None:
            # Nach dem Start ist nicht bekannt, wann zuletzt Feuer war.
            self._unruhig_bis = e.jetzt + KALT_RUHE_S
        if e.tuer_offen or (kw or 0.0) > 0.2 or twt > KALT_TWT[1] + 10 or e.twt_anstieg >= 1.0:
            self._unruhig_bis = e.jetzt + KALT_RUHE_S
        # Die Höhe von T zählt bewusst nicht: Auch ein Fühler, der kalt 120 °C meldet, soll auffallen.
        ruhig = (e.jetzt >= self._unruhig_bis and t_gueltig(e.t) and not e.fuehler_defekt
                 and KALT_TWT[0] <= twt <= KALT_TWT[1] and abs(e.g) <= KALT_GRADIENT)
        if not ruhig:
            self._kalt_seit = None
            self._diffs.clear()
            return
        if self._kalt_seit is None:
            self._kalt_seit = e.jetzt
        self._diffs.append(e.t - twt)
        if e.jetzt - self._kalt_seit < KALT_STABIL_S:
            return
        if self.kalt and e.jetzt - self.kalt[-1][0] < KALT_ABSTAND_S:
            return
        self.kalt = (self.kalt + [[e.jetzt, round(median(self._diffs), 2)]])[-PROBEN_MAX:]
        if self.referenz is None and len(self.kalt) >= REFERENZ_PROBEN:
            wert = median(d for _, d in self.kalt[-REFERENZ_PROBEN:])
            if abs(wert) <= REFERENZ_MAX_K:
                self.referenz = round(wert, 2)
                log.info("Fühlerprüfung: Bezug gelernt, kalt %.1f K gegen den Wärmetauscher", wert)
        self._sichern()

    def _abbrand_verfolgen(self, e: Eingaben, kw: Optional[float], phase: str) -> None:
        if phase == ABBRAND and kw is not None:
            if self._abbrand_seit is None:
                self._abbrand_seit = e.jetzt
            if t_gueltig(e.t) and not e.tuer_offen:
                self._abbrand.append((e.t, kw))
            return
        if phase == ABBRAND or self._abbrand_seit is None:
            return
        dauer, proben = e.jetzt - self._abbrand_seit, self._abbrand
        self._abbrand_seit, self._abbrand = None, []
        if dauer < ABBRAND_MIN_S or len(proben) < 60:
            return
        kw_mittel = sum(k for _, k in proben) / len(proben)
        if kw_mittel < ABBRAND_MIN_KW:
            return
        wert = sum(t for t, _ in proben) / len(proben) / kw_mittel
        self.abbraende = (self.abbraende + [[e.jetzt, round(wert, 2)]])[-PROBEN_MAX:]
        if self.drift_referenz is None and len(self.abbraende) >= DRIFT_REFERENZ:
            self.drift_referenz = round(median(w for _, w in self.abbraende[-DRIFT_REFERENZ:]), 2)
        self._sichern()

    # ---- Ergebnis ----

    @property
    def versatz(self) -> Optional[float]:
        """Abweichung vom gelernten Bezug in K, positiv: der Fühler misst zu hoch. Der Median aus drei
        Proben verhindert, dass eine einzelne ungewöhnliche Nacht etwas verstellt."""
        if len(self.kalt) < REFERENZ_PROBEN:
            return None
        return round(median(d for _, d in self.kalt[-REFERENZ_PROBEN:]) - (self.referenz or 0.0), 1)

    @property
    def zustand(self) -> str:
        v = self.versatz
        if v is None:
            return LERNT
        if self.referenz is None or abs(v) > KORREKTUR_MAX_K:
            return AUFFAELLIG
        return KORRIGIERT if abs(v) >= KORREKTUR_AB_K else OK

    @property
    def korrektur(self) -> float:
        """Wird zum Messwert addiert."""
        return -self.versatz if self.zustand == KORRIGIERT else 0.0

    @property
    def drift(self) -> Optional[float]:
        """Heutiges Verhältnis °C je kW zum Bezug. 1,0 heißt unverändert, kleiner: der Fühler misst zu wenig."""
        if self.drift_referenz is None or len(self.abbraende) < DRIFT_REFERENZ + DRIFT_FENSTER // 2:
            return None
        return round(median(w for _, w in self.abbraende[-DRIFT_FENSTER:]) / self.drift_referenz, 2)

    def hinweise(self) -> list[tuple[str, str]]:
        """(Schlüssel, Text) für alles, wo der Nutzer handeln muss."""
        texte = []
        if self.zustand == AUFFAELLIG:
            texte.append(("versatz", f"Bei kaltem Ofen liegt der Abgasfühler {abs(self.versatz):.0f} K "
                                     f"{'über' if self.versatz > 0 else 'unter'} dem erwarteten Wert. "
                                     "Das lässt sich nicht mehr korrigieren. Bitte Fühler, Anschluss und Sitz prüfen."))
        d = self.drift
        if d is not None and d < DRIFT_GRENZEN[0]:
            texte.append(("drift", f"Der Abgasfühler zeigt bei gleicher Wasserleistung {(1 - d) * 100:.0f} % weniger als "
                                   "früher. Er ist wohl verrußt oder verrutscht. Bitte reinigen und den Sitz prüfen."))
        elif d is not None and d > DRIFT_GRENZEN[1]:
            texte.append(("drift", f"Bei gleicher Abgastemperatur kommt deutlich weniger Wärme im Wasser an als früher "
                                   f"({(d - 1) * 100:.0f} % mehr °C je kW). Wärmetauscher reinigen, dann den Fühler prüfen."))
        return texte

    def neue_hinweise(self) -> list[str]:
        """Jeder Hinweis einmal, erst nach dem Verschwinden wieder."""
        offen = dict(self.hinweise())
        self._gemeldet &= set(offen)
        neu = [t for k, t in offen.items() if k not in self._gemeldet]
        self._gemeldet |= set(offen)
        return neu

    def zeigen(self) -> dict[str, Any]:
        return {
            "zustand": self.zustand, "versatz": self.versatz, "korrektur": round(self.korrektur, 1),
            "referenz": self.referenz, "proben": len(self.kalt), "proben_noetig": REFERENZ_PROBEN,
            "letzte_probe": self.kalt[-1][0] if self.kalt else None,
            "drift": self.drift, "abbraende": len(self.abbraende),
            "abbraende_noetig": DRIFT_REFERENZ + DRIFT_FENSTER // 2,
            "hinweise": [t for _, t in self.hinweise()],
        }

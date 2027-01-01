"""Das Zeilenformat des Verlaufs. Nur Standardbibliothek, auch von auswertung/vergleich.py genutzt.

Ab 0.6.0 steht in einer Zeile nur, was nicht ohnehin klar ist:

    {"z": Zeit, "r": Regelstand, "e": Eingaben, "s": Zustand des Reglers, "a": Ergebnis, "l": live, "x": Anzeige}

- Die Feldnamen innerhalb der Teile sind die der Datentypen, ein neues Feld ist damit von selbst dabei.
- Ein fehlendes Feld hat den Wert aus VORGABEN, steht es dort nicht, ist es None.
- "l" enthält nur Abweichungen vom Zustand des Reglers. Fehlt "l", gab es keinen Live-Zustand.
- Bei kaltem, ruhigem Ofen gibt es nur alle RUHE_S eine Zeile oder wenn sich etwas ändert (Ruhefilter).

`entfalten` stellt die Form bis 0.5.7 wieder her: {"regelstand", "eingaben", "ergebnis", "live", "anzeige"}.
"""
from __future__ import annotations

import gzip
import json
import math
import zlib
from pathlib import Path
from typing import Any, Iterable, Iterator, Optional

# Fest, nicht aus den Datentypen gelesen: Ändert sich dort eine Vorgabe, bleiben alte Zeilen richtig.
VORGABEN: dict[str, dict[str, Any]] = {
    "e": {"tuer_offen": False, "wartung": False, "handbetrieb": False, "ausloeser": "tick",
          "tuerkontakt_vorhanden": True, "brennstoff": "Holz", "fuehler_defekt": False, "restholz": False,
          "spitze_vorbei": False},
    "s": {"daempfung": 1, "sw_richtung": 0, "sw_wellen": [], "tuer_aus_abbrand": False, "nachlegen_anzahl": 0,
          "zugabe_aktiv": False, "zugabe_drin": False, "zugabe_vorher": False},
    "a": {"meldungen": [], "aktionen": [], "signal": "frisch"},
}
STELLEN = {"daempfung": 4, "t_alter_s": 0, "dp_alter_s": 0, "can_alter_s": 0}

RUHE_S = 300.0              # Abstand der Zeilen bei kaltem Ofen
RUHE_T_MAX = 80.0           # °C, darüber ist der Ofen nicht kalt, auch wenn der Regler Standby meint
RUHE_TWT_ANSTIEG = 3.0      # K in 10 min, wie feuer_twt_anstieg: Das Wasser wird warm, jemand heizt an
STANDBY = "Standby"
# Ab dieser Änderung gegenüber der letzten Zeile schreibt der Ruhefilter doch, sonst bei jeder Änderung.
TOTBAND = {"t": 1.0, "t_roh": 1.0, "twt": 1.0, "klappe_ist": 2.0, "druck": 5.0, "leistung_kw": 0.5, "pumpe": 5.0}


# ---- Zeile ------------------------------------------------------------

def _runden(name: str, wert: Any) -> Any:
    if isinstance(wert, float):
        if not math.isfinite(wert):
            return None
        wert = round(wert, STELLEN.get(name, 2))
        return int(wert) if wert == int(wert) else wert
    if isinstance(wert, (list, tuple)):
        return [_runden(name, w) for w in wert]
    return wert


def _teil(art: str, werte: dict) -> dict:
    vorgaben = VORGABEN.get(art, {})
    aus = {}
    for name, wert in werte.items():
        wert = _runden(name, wert)
        if name in vorgaben:
            if wert != vorgaben[name]:
                aus[name] = wert
        elif wert is not None:
            aus[name] = wert
    return aus


def verdichten(zeile: dict) -> dict:
    """Form bis 0.5.7 → kompakte Zeile."""
    ein = dict(zeile["eingaben"])
    jetzt = ein.pop("jetzt")
    kompakt: dict[str, Any] = {"z": round(jetzt, 2), "r": zeile["regelstand"], "e": _teil("e", ein)}
    ergebnis, zustand = zeile.get("ergebnis"), {}
    if ergebnis:
        zustand = {n: _runden(n, w) for n, w in ergebnis["zustand"].items()}
        kurz = _teil("s", zustand)
        # Was der Regler in jedem Lauf gleich setzt: Uhrzeit des Laufs, ungerundetes Soll, gewählter Brennstoff.
        if zustand.get("letzter_lauf") is not None and abs(zustand["letzter_lauf"] - jetzt) < 1:
            kurz["letzter_lauf"] = 0
        if zustand.get("klappe_genau") is not None and zustand["klappe_genau"] == zustand.get("klappe_soll"):
            kurz["klappe_genau"] = "="
        kompakt["s"] = kurz
        rest = {n: w for n, w in ergebnis.items() if n != "zustand"}
        if rest.get("klappe") == zustand.get("klappe_soll"):
            del rest["klappe"]
        kompakt["a"] = _teil("a", rest)
    if zeile.get("fehler") is not None:
        kompakt["fehler"] = zeile["fehler"]
    if zeile.get("live"):
        live = {n: _runden(n, w) for n, w in zeile["live"].items()}
        kompakt["l"] = {n: w for n, w in live.items() if n not in zustand or zustand[n] != w}
    if zeile.get("anzeige"):
        anzeige = zeile["anzeige"]
        kompakt["x"] = _teil("x", anzeige)
        if "t_roh" in anzeige and anzeige["t_roh"] is None:
            kompakt["x"]["t_roh"] = None    # Der Fühler meldet nichts, der Regler überbrückt gerade.
    return kompakt


LIVE_FELDER = ("phase", "phase_seit", "klappe_soll", "i_anteil", "t_maximum", "t_phasenstart")


def entfalten(zeile: dict) -> dict:
    """Kompakte Zeile → Form bis 0.5.7. Eine Zeile in dieser Form bleibt, wie sie ist."""
    if "eingaben" in zeile:
        return zeile
    jetzt = zeile["z"]
    voll: dict[str, Any] = {"regelstand": zeile["r"],
                            "eingaben": {"jetzt": jetzt, "t": None, **VORGABEN["e"], **zeile.get("e", {})},
                            "ergebnis": None}
    zustand: dict[str, Any] = {}
    if "s" in zeile:
        zustand = {**VORGABEN["s"], **zeile["s"]}
        if zustand.get("letzter_lauf") == 0:
            zustand["letzter_lauf"] = jetzt
        if zustand.get("klappe_genau") == "=":
            zustand["klappe_genau"] = zustand.get("klappe_soll")
        voll["ergebnis"] = {"klappe": zustand.get("klappe_soll"), "regel": None, "uebergang": None,
                            **VORGABEN["a"], **zeile.get("a", {}), "zustand": zustand}
    if "fehler" in zeile:
        voll["fehler"] = zeile["fehler"]
    if "l" in zeile:
        voll["live"] = {n: zustand.get(n) for n in LIVE_FELDER} | zeile["l"]
    if "x" in zeile:
        voll["anzeige"] = zeile["x"]
    return voll


def als_text(kompakt: dict) -> str:
    return json.dumps(kompakt, ensure_ascii=False, separators=(",", ":"), default=str) + "\n"


# ---- Auswahl ----------------------------------------------------------

class Ruhefilter:
    """Bei Feuer jede Zeile. Ist der Ofen kalt und ändert sich nichts, nur alle RUHE_S eine.

    Ändert sich etwas, kommt die zuletzt ausgelassene Zeile mit: Sonst zöge die Grafik vom letzten
    ruhigen Punkt eine Schräge über bis zu fünf Minuten, und der Zustand vor dem Ereignis fehlte."""

    def __init__(self) -> None:
        self._letzte: dict[str, tuple[float, dict]] = {}
        self._ausgelassen: dict[str, dict] = {}

    @staticmethod
    def ruhig(zeile: dict) -> bool:
        ein, ergebnis = zeile["eingaben"], zeile.get("ergebnis") or {}
        if (zeile.get("anzeige") or {}).get("auflage_um") is not None:
            return False        # Die Zeile trägt die Marke einer Auflage.
        if zeile.get("fehler") or ein.get("ausloeser", "tick") != "tick" or ein.get("tuer_offen"):
            return False
        if ergebnis.get("uebergang") or ergebnis.get("meldungen") or ergebnis.get("aktionen") or ergebnis.get("regel"):
            return False
        phasen = {(ergebnis.get("zustand") or {}).get("phase"), (zeile.get("live") or {}).get("phase")} - {None}
        return (phasen == {STANDBY} and (ein.get("t") is None or ein["t"] < RUHE_T_MAX)
                and (ein.get("twt_anstieg") or 0) < RUHE_TWT_ANSTIEG)

    @staticmethod
    def _werte(zeile: dict) -> dict:
        ein, anzeige = zeile["eingaben"], zeile.get("anzeige") or {}
        ergebnis, live = zeile.get("ergebnis") or {}, zeile.get("live") or {}
        zustand = ergebnis.get("zustand") or {}
        return {"t": ein.get("t"), "twt": ein.get("twt_roh"),
                **{n: ein.get(n) for n in ("tuer_offen", "wartung", "handbetrieb", "brennstoff", "fuehler_defekt",
                                          "restholz")},
                "lief": bool(ergebnis), "signal": ergebnis.get("signal"), "klappe": ergebnis.get("klappe"),
                "seit": zustand.get("phase_seit"), "live_klappe": live.get("klappe_soll"), "live_seit": live.get("phase_seit"),
                **{n: anzeige.get(n) for n in ("t_roh", "ziel", "klappe_ist", "druck", "leistung_kw", "pumpe", "betrieb")}}

    @staticmethod
    def _anders(alt: dict, neu: dict) -> bool:
        for name, wert in neu.items():
            vorher = alt.get(name)
            if wert == vorher:
                continue
            if name in TOTBAND and isinstance(wert, (int, float)) and isinstance(vorher, (int, float)):
                if abs(wert - vorher) < TOTBAND[name]:
                    continue
            return True
        return False

    def ausgelassene(self) -> list[dict]:
        """Die jüngste nicht geschriebene Zeile je Regelstand: der Stand von jetzt."""
        return list(self._ausgelassen.values())

    def auswaehlen(self, zeile: dict) -> list[dict]:
        """Was jetzt zu schreiben ist: nichts, diese Zeile, oder die vorige und diese."""
        stand, jetzt = zeile["regelstand"], zeile["eingaben"]["jetzt"]
        letzte, werte = self._letzte.get(stand), self._werte(zeile)
        ruhig = self.ruhig(zeile)
        # Ein Rücksprung der Uhr (abs) zählt wie eine lange Pause.
        faellig = letzte is None or abs(jetzt - letzte[0]) >= RUHE_S - 1
        anders = letzte is not None and self._anders(letzte[1], werte)
        if ruhig and not faellig and not anders:
            self._ausgelassen[stand] = zeile
            return []
        vorige = self._ausgelassen.pop(stand, None)
        self._letzte[stand] = (jetzt, werte)
        return [zeile] if vorige is None or (ruhig and not anders) else [vorige, zeile]


# ---- Dateien lesen ------------------------------------------------------

def oeffnen(pfad: Path) -> Any:
    """Textdatei, gepackt oder nicht. Kaputte Zeichen fallen erst beim Lesen der Zeile auf."""
    if pfad.name.endswith(".gz"):
        return gzip.open(pfad, "rt", encoding="utf-8", errors="replace")
    return open(pfad, encoding="utf-8", errors="replace")


def texte(datei: Iterable[str]) -> Iterator[str]:
    """Zeilen bis zum Ende oder bis zur Stelle, ab der eine gepackte Datei unlesbar ist."""
    try:
        yield from datei
    except (OSError, EOFError, zlib.error):
        return


def lesen(text: str) -> Optional[dict]:
    """Eine Zeile in kompakter oder alter Form, None bei einer kaputten (abgeschnittenen) Zeile."""
    try:
        zeile = json.loads(text)
        zeit = zeile["z"] if "z" in zeile else zeile["eingaben"]["jetzt"]
        zeile["r" if "z" in zeile else "regelstand"]
    except (ValueError, KeyError, TypeError, RecursionError):
        return None
    return zeile if isinstance(zeit, (int, float)) and math.isfinite(zeit) else None


# ---- Umwandeln ----------------------------------------------------------

PAAR_S = 2.5


class Umwandler:
    """Zeilen bis 0.5.7, in der Reihenfolge der Datei → Zeilen im neuen Umfang (noch nicht verdichtet).

    Führte die App, entfällt der Nachbau der Automation (`paritaet`). Er hat damals den unkorrigierten Messwert
    für die Grafik geliefert: Weicht er ab (Versatzkorrektur ab 0.5.7), steht er danach als t_roh in der Zeile."""

    def __init__(self) -> None:
        self._filter = Ruhefilter()
        self._paritaet: Optional[dict] = None       # wartet auf die Zeile von neu zum selben Takt
        self._neu: Optional[dict] = None
        self._abstand = 0.0                         # roh minus korrigiert, aus den letzten Paaren
        self._abstand_vorher = 0.0

    def _paar(self, paritaet: dict, neu: dict) -> bool:
        p, n = paritaet["eingaben"], neu["eingaben"]
        if abs(p["jetzt"] - n["jetzt"]) > PAAR_S:
            return False
        if p.get("t") is not None and n.get("t") is not None:
            # Zwei Paare müssen übereinstimmen: Zwischen den beiden Läufen kann ein neuer Messwert gekommen sein.
            abstand = p["t"] - n["t"]
            if abs(abstand - self._abstand_vorher) < 0.1:
                self._abstand = abstand
            self._abstand_vorher = abstand
        return True

    def zeile(self, zeile: dict) -> list[dict]:
        aus: list[dict] = []
        if zeile["regelstand"] == "paritaet" and (zeile.get("anzeige") or {}).get("betrieb"):
            if self._neu is None or not self._paar(zeile, self._neu):
                aus, self._paritaet = self.ende(), zeile
            return aus
        if zeile["regelstand"] == "neu":
            if self._paritaet is not None and self._paar(self._paritaet, zeile):
                self._paritaet = None
            aus = self.ende()
            self._neu = zeile
            t = zeile["eingaben"].get("t")
            if abs(self._abstand) > 0.05 and t is not None and (zeile.get("anzeige") or {}).get("betrieb"):
                zeile = zeile | {"anzeige": zeile["anzeige"] | {"t_roh": t + self._abstand}}
        return aus + self._filter.auswaehlen(zeile)

    def ende(self) -> list[dict]:
        """`neu` hat zu diesem Takt nicht gerechnet (Schonfrist): Dann bleibt die Zeile von `paritaet`."""
        offen, self._paritaet = self._paritaet, None
        return [] if offen is None else self._filter.auswaehlen(offen)

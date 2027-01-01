"""Der Verlauf auf der Platte: schreiben, aufbewahren, lesen.

Dateien je Tag, Format siehe verlauf_format.py:

    verlauf-TAG.kompakt.jsonl   der laufende Tag, wird alle paar Minuten ergänzt
    verlauf-TAG.jsonl.gz        ein fertiger Tag, gepackt
    verlauf-TAG.jsonl           Bestand bis 0.5.7, wird im Hintergrund umgewandelt

`schreiben` rechnet nur die Zeile aus und legt sie in den Speicher. Alles, was die Platte anfasst, macht ein
eigener Thread: Eine langsame oder volle Platte hält so keinen Regellauf auf.
"""
from __future__ import annotations

import gzip
import json
import logging
import os
import re
import threading
import time
import weakref
from bisect import bisect_left
from dataclasses import asdict
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any, Callable, Iterator, Optional

from anbindung.verlauf_format import (LIVE_FELDER, Ruhefilter, Umwandler, als_text, entfalten, lesen, oeffnen,
                                      texte, verdichten)
from kern.autotune import Probe
from kern.typen import Eingaben, Ergebnis, Zustand

log = logging.getLogger(__name__)

AUFBEWAHRUNG_TAGE = 30
MAX_MB = 25.0                   # Obergrenze über alle Tage, der älteste geht zuerst
TAG_MAX_MB = 15.0               # Ein Tag allein, auch bei Dauerfehlern. Üblich sind 2 bis 4 MB bis zum Packen.
SICHERN_S = 180.0               # So viel geht bei einem Absturz höchstens verloren
SICHERN_WICHTIG_S = 30.0        # Übergang, Fehler, Meldung: gleich, aber nicht öfter als so
GRENZE_PRUEFEN_S = 3600.0
NEUER_VERSUCH_S = 3600.0        # nach einem Fehler beim Packen oder Umwandeln
MAX_ZEILEN_IM_SPEICHER = 4000   # gut fünf Stunden Feuer, wenn die Platte nichts annimmt
FEHLERTEXT_MAX = 500
# Packen und Umwandeln laufen in Häppchen, damit die Ereignisschleife den GIL bekommt: etwa ein Fünftel Last.
HAPPEN_S = 0.004
PAUSE_S = 0.016

_MUSTER = re.compile(r"verlauf-(\d{4}-\d{2}-\d{2})(\.jsonl|\.kompakt\.jsonl|\.jsonl\.gz)")
ALT, KOMPAKT, GEPACKT = ".jsonl", ".kompakt.jsonl", ".jsonl.gz"

# Wer liest, öffnet seine Dateien unter diesem Schloss. Der Tausch gepackt gegen ungepackt läuft darunter,
# damit niemand dazwischen beide oder keine sieht.
_TAUSCH = threading.Lock()
# Das Lesen kennt nur den Ordner, braucht aber auch die Zeilen, die noch nicht auf der Platte sind.
_SCHREIBER: "weakref.WeakValueDictionary[str, Verlauf]" = weakref.WeakValueDictionary()


class _Abbruch(Exception):
    """Die App wird beendet. Was noch nicht getauscht ist, bleibt wie es war."""


def _pfad(ordner: Path, tag: date, art: str) -> Path:
    return ordner / f"verlauf-{tag.isoformat()}{art}"


def _bestand(ordner: Path) -> list[tuple[date, str, Path]]:
    """Alle eigenen Dateien, älteste zuerst. Fremde Namen bleiben außen vor."""
    aus = []
    for pfad in ordner.glob("verlauf-*"):
        treffer = _MUSTER.fullmatch(pfad.name)
        try:
            if treffer:
                aus.append((date.fromisoformat(treffer.group(1)), treffer.group(2), pfad))
        except ValueError:
            continue
    return sorted(aus)


def _groesse(pfad: Path) -> int:
    try:
        return pfad.stat().st_size
    except OSError:
        return 0


def verlauf_mb(ordner: Path) -> float:
    """Belegter Platz über alle Dateien des Ordners, auch Änderungsprotokoll und halb Fertiges."""
    try:
        return sum(_groesse(p) for p in Path(ordner).iterdir()) / 1e6
    except OSError:
        return 0.0


class Verlauf:
    """Nimmt jeden Lauf entgegen und bewahrt ihn 30 Tage auf, höchstens `max_mb`."""

    def __init__(self, ordner: Path, aufbewahrung_tage: int = AUFBEWAHRUNG_TAGE, max_mb: float = MAX_MB,
                 uhr: Callable[[], float] = time.time) -> None:
        self._ordner = Path(ordner)
        self._aufbewahrung_tage = aufbewahrung_tage
        self._max_bytes = max_mb * 1e6
        self._uhr = uhr
        self._filter = Ruhefilter()
        self._schloss = threading.Lock()            # nur für die Listen, nie während eines Zugriffs auf die Platte
        self._zeilen: list[tuple[date, str]] = []
        self._unterwegs: list[tuple[date, str]] = []
        self._faellig: Optional[float] = None       # time.monotonic, unabhängig von der Uhrzeit
        self._gesichert = float("-inf")
        self._platte = threading.Lock()             # ein Schreiber zur Zeit
        self._wecker = threading.Event()
        self._ende = threading.Event()
        self._thread: Optional[threading.Thread] = None
        self._gemeldet: set[str] = set()
        self.schreibvorgaenge = 0
        _SCHREIBER[os.path.abspath(self._ordner)] = self

    # ---- Aus der Regelung ---------------------------------------------

    def schreiben(
        self,
        regelstand: str,
        eingaben: Eingaben,
        ergebnis: Optional[Ergebnis] = None,
        fehler: Optional[str] = None,
        live: Optional[Zustand] = None,
        anzeige: Optional[dict] = None,
    ) -> None:
        """Wirft nie und fasst die Platte nicht an.

        live ist der wirkliche Zustand in diesem Moment: die Helfer der Automation, solange sie führt, sonst
        der eigene mit der gesendeten Klappe. anzeige sind zusätzliche Messwerte für die Verlaufsgrafik.
        """
        try:
            zeile: dict[str, Any] = {
                "regelstand": regelstand,
                "eingaben": asdict(eingaben),
                "ergebnis": asdict(ergebnis) if ergebnis is not None else None,
            }
            if fehler is not None:
                zeile["fehler"] = fehler[:FEHLERTEXT_MAX]
            if live is not None:
                zeile["live"] = {feld: getattr(live, feld) for feld in LIVE_FELDER}
            if anzeige:
                zeile["anzeige"] = dict(anzeige)
            wichtig = fehler is not None or bool(ergebnis and (ergebnis.uebergang or ergebnis.meldungen))
            with self._schloss:
                self._ablegen(self._filter.auswaehlen(zeile), wichtig)
        except Exception:
            self._melden("Zeile", "Verlaufszeile nicht erfasst")

    def _ablegen(self, zeilen: list[dict], wichtig: bool) -> None:
        for zeile in zeilen:
            tag = datetime.fromtimestamp(zeile["eingaben"]["jetzt"]).date()
            self._zeilen.append((tag, als_text(verdichten(zeile))))
        if not zeilen:
            return
        del self._zeilen[:-MAX_ZEILEN_IM_SPEICHER]
        jetzt = time.monotonic()
        faellig = max(jetzt, self._gesichert + SICHERN_WICHTIG_S) if wichtig else jetzt + SICHERN_S
        if self._faellig is None or faellig < self._faellig:
            self._faellig = faellig
        if wichtig:
            self._wecker.set()

    def aenderung(self, zeit: float, was: str, alt: Any, neu: Any) -> None:
        """Jede Änderung an Reglerwerten und Zuweisungen, mit Zeitstempel. Eigene Datei,
        damit die Auswertung des Vergleichs nur Läufe sieht."""
        zeile = {"zeit": zeit, "was": was, "alt": alt, "neu": neu}
        try:
            self._ordner.mkdir(parents=True, exist_ok=True)
            with open(self._ordner / "aenderungen.jsonl", "a", encoding="utf-8") as datei:
                datei.write(json.dumps(zeile, ensure_ascii=False, default=str) + "\n")
        except OSError as fehler:
            log.error("Änderung nicht protokolliert: %r", fehler)

    def ungesichert(self) -> list[str]:
        """Für das Lesen: was noch nicht auf der Platte ist, und der Stand von jetzt bei kaltem Ofen."""
        with self._schloss:
            aus = [text for _, text in self._unterwegs + self._zeilen]
            return aus + [als_text(verdichten(z)) for z in self._filter.ausgelassene()]

    # ---- Thread --------------------------------------------------------

    def starten(self) -> None:
        if self._thread is not None:
            return
        self._ende.clear()
        self._thread = threading.Thread(target=self._arbeiten, name="verlauf", daemon=True)
        self._thread.start()

    def schliessen(self, timeout_s: float = 3.0) -> None:
        """Beim Beenden: Umwandlung abbrechen, den Rest schreiben."""
        self._ende.set()
        self._wecker.set()
        if self._thread is not None:
            self._thread.join(timeout_s)
            if self._thread.is_alive():
                log.error("Verlauf nicht rechtzeitig beendet, die letzten Minuten fehlen")
                return
            self._thread = None
        with self._schloss:
            self._ablegen([z for z in self._filter.ausgelassene()], False)
            self._filter = Ruhefilter()
        self.sichern()

    def _arbeiten(self) -> None:
        gepflegt: Optional[date] = None
        wieder = grenze = 0.0
        while not self._ende.is_set():
            try:
                self._sichern_wenn_faellig()
                heute = datetime.fromtimestamp(self._uhr()).date()
                if heute != gepflegt and time.monotonic() >= wieder:
                    if self.pflegen():
                        gepflegt = heute
                    else:
                        wieder = time.monotonic() + NEUER_VERSUCH_S
                elif time.monotonic() >= grenze:
                    grenze = time.monotonic() + GRENZE_PRUEFEN_S
                    self._obergrenze(heute)
            except _Abbruch:
                return
            except Exception:
                wieder = time.monotonic() + NEUER_VERSUCH_S
                self._melden("Thread", "Verlauf: Fehler im Hintergrund, es geht weiter")
                self._ende.wait(1.0)
            self._wecker.wait(self._wartezeit())
            self._wecker.clear()

    def _wartezeit(self) -> float:
        with self._schloss:
            rest = 30.0 if self._faellig is None else self._faellig - time.monotonic()
        return min(max(rest, 0.05), 30.0)

    def _sichern_wenn_faellig(self) -> None:
        with self._schloss:
            faellig = self._faellig is not None and time.monotonic() >= self._faellig
        if faellig:
            self.sichern()

    def _atmen(self) -> None:
        """Pause im Packen und Umwandeln. Neue Zeilen kommen auch dabei rechtzeitig auf die Platte."""
        if self._ende.wait(PAUSE_S):
            raise _Abbruch
        self._sichern_wenn_faellig()

    def _melden(self, schluessel: str, text: str) -> None:
        """Einmal mit Ablauf, bis es wieder geht. Sonst schriebe ein Dauerfehler alle 5 s ins Log."""
        if schluessel not in self._gemeldet:
            self._gemeldet.add(schluessel)
            log.exception(text)

    # ---- Platte --------------------------------------------------------

    def sichern(self) -> bool:
        """Was im Speicher liegt, an die Tagesdatei anhängen. Bei einem Fehler bleibt es im Speicher."""
        with self._platte:
            with self._schloss:
                self._unterwegs, self._zeilen = self._zeilen, []
                self._faellig = None
                self._gesichert = time.monotonic()
                offen = list(self._unterwegs)
            try:
                for tag in sorted({tag for tag, _ in offen}):
                    self._anhaengen(tag, [text for t, text in offen if t == tag])
                    offen = [(t, text) for t, text in offen if t != tag]
                self._gemeldet.discard("Platte")
            except Exception:
                self._melden("Platte", "Verlauf nicht geschrieben, die Zeilen bleiben vorerst im Speicher")
            with self._schloss:
                self._unterwegs = []
                if offen:
                    self._zeilen = (offen + self._zeilen)[-MAX_ZEILEN_IM_SPEICHER:]
                    self._faellig = time.monotonic() + SICHERN_S
            return not offen

    def _anhaengen(self, tag: date, zeilen: list[str]) -> None:
        self._ordner.mkdir(parents=True, exist_ok=True)
        with open(_pfad(self._ordner, tag, KOMPAKT), "ab+", buffering=0) as datei:
            ende = datei.seek(0, os.SEEK_END)
            if ende > TAG_MAX_MB * 1e6:
                if "Tag" not in self._gemeldet:
                    self._gemeldet.add("Tag")
                    log.error("Verlauf %s ist über %.0f MB groß, bis Mitternacht kommt nichts mehr dazu", tag, TAG_MAX_MB)
                return
            daten = "".join(zeilen).encode("utf-8", "replace")
            if ende:
                datei.seek(ende - 1)
                if datei.read(1) != b"\n":      # nach einem Absturz mitten in der Zeile
                    daten = b"\n" + daten
            try:
                while daten:
                    daten = daten[datei.write(daten):]
                self.schreibvorgaenge += 1
            except OSError:
                # Volle Platte: keine halbe Zeile stehen lassen, sie kommt beim nächsten Versuch ganz.
                try:
                    datei.truncate(ende)
                except OSError:
                    pass
                raise

    def pflegen(self) -> bool:
        """Fertige Tage packen, Bestand umwandeln, Altes löschen. True, wenn nichts offen geblieben ist.

        Der jüngste Tag zuerst: Den brauchen Grafik und Auto-Tune. Jeder Schritt ist wiederholbar."""
        if not self._ordner.is_dir():
            return True
        self.sichern()
        for rest in self._ordner.glob("verlauf-*.tmp"):     # abgebrochener Lauf
            rest.unlink(missing_ok=True)
        heute = datetime.fromtimestamp(self._uhr()).date()
        self._gemeldet.discard("Tag")
        self._alte_loeschen(heute)
        bestand = _bestand(self._ordner)
        tage = {tag for tag, art, _ in bestand if art == ALT or (art == KOMPAKT and tag != heute)}
        umwandeln = [pfad for _, art, pfad in bestand if art == ALT]
        beginn, vorher, offen = time.monotonic(), sum(map(_groesse, umwandeln)), 0
        if umwandeln:
            log.info("Verlauf: %d Dateien aus der Zeit vor 0.6.0 (%.0f MB) werden im Hintergrund umgewandelt",
                     len(umwandeln), vorher / 1e6)
        for tag in sorted(tage, reverse=True):
            try:
                self._packen(tag, heute)
            except _Abbruch:
                raise
            except Exception:
                offen += 1
                log.exception("Verlauf vom %s nicht gepackt, die bisherige Datei bleibt", tag)
        if umwandeln:
            log.info("Verlauf: Umwandlung nach %.0f s beendet, %d Tage offen, belegt sind jetzt %.1f MB",
                     time.monotonic() - beginn, offen, verlauf_mb(self._ordner))
        self._obergrenze(heute)
        return not offen

    def _packen(self, tag: date, heute: date) -> None:
        """Alles zu einem Tag in eine gepackte Datei. Die Quellen gehen erst, wenn sie fertig an ihrem Platz ist.

        Gleiche Zeilen zählen einmal: Bricht es zwischen Tauschen und Löschen ab, ergibt der nächste Lauf dasselbe.
        """
        ziel = _pfad(self._ordner, tag, GEPACKT)
        # An die laufende Datei wird noch angehängt, sie kommt nach Mitternacht dazu.
        quellen = [p for art in (ALT, KOMPAKT) if not (art == KOMPAKT and tag == heute)
                   and (p := _pfad(self._ordner, tag, art)).exists()]
        if not quellen:
            return
        zeilen: dict[str, float] = {}
        for pfad in ([ziel] if ziel.exists() else []) + quellen:
            for zeit, text in self._zeilen_kompakt(pfad):
                zeilen[text] = zeit
        if not zeilen:
            log.warning("%s enthält keine lesbare Zeile und bleibt liegen", quellen[0].name)
            return
        sortiert = sorted(zeilen, key=zeilen.__getitem__)
        tmp = ziel.with_name(ziel.name + ".tmp")
        try:
            with open(tmp, "wb") as roh:
                with gzip.GzipFile(filename="", mode="wb", fileobj=roh, compresslevel=6, mtime=0) as datei:
                    for i in range(0, len(sortiert), 500):
                        datei.write("".join(sortiert[i:i + 500]).encode("utf-8", "replace"))
                        self._atmen()
                roh.flush()
                os.fsync(roh.fileno())
            with gzip.open(tmp, "rb") as datei:         # Prüfsumme, bevor das Original geht
                while datei.read(1 << 18):
                    pass
            with _TAUSCH:
                os.replace(tmp, ziel)
                self._ordner_sichern()
                for pfad in quellen:
                    pfad.unlink(missing_ok=True)
        finally:
            tmp.unlink(missing_ok=True)

    def _zeilen_kompakt(self, pfad: Path) -> Iterator[tuple[float, str]]:
        umwandler = Umwandler()
        beginn = time.perf_counter()
        with oeffnen(pfad) as datei:
            for text in texte(datei):
                zeile = lesen(text)
                if zeile is None:
                    continue
                if "z" in zeile:
                    yield zeile["z"], text if text.endswith("\n") else text + "\n"
                else:
                    try:
                        neue = [verdichten(z) for z in umwandler.zeile(zeile)]
                    except (KeyError, TypeError, ValueError, AttributeError):
                        continue        # gültiges JSON, aber keine Zeile des Verlaufs
                    for neu in neue:
                        yield neu["z"], als_text(neu)
                if time.perf_counter() - beginn > HAPPEN_S:
                    self._atmen()
                    beginn = time.perf_counter()
        for neu in map(verdichten, umwandler.ende()):
            yield neu["z"], als_text(neu)

    def _ordner_sichern(self) -> None:
        try:
            nummer = os.open(self._ordner, os.O_RDONLY)
        except OSError:
            return
        try:
            os.fsync(nummer)
        except OSError:
            pass
        finally:
            os.close(nummer)

    def _loeschen(self, pfad: Path, grund: str) -> None:
        try:
            pfad.unlink(missing_ok=True)
            log.info("Verlauf %s gelöscht, %s", pfad.name, grund)
        except OSError as fehler:
            log.error("Verlauf %s nicht gelöscht: %r", pfad.name, fehler)

    def _alte_loeschen(self, heute: date) -> None:
        bestand = _bestand(self._ordner)
        andere = [tag for tag, _, _ in bestand if tag != heute]
        frist = timedelta(days=self._aufbewahrung_tage)
        if andere and heute - max(andere) > frist:
            # Springt die Uhr weit vor, wäre sonst mit einem Schlag alles zu alt. Nach einer echten langen
            # Pause räumt der nächste Tag auf.
            log.warning("Der letzte Verlauf ist vom %s, heute wird nichts gelöscht", max(andere))
            return
        for tag, _, pfad in bestand:
            if tag < heute - frist:
                self._loeschen(pfad, f"älter als {self._aufbewahrung_tage} Tage")

    def _obergrenze(self, heute: date) -> None:
        """Ältester Tag zuerst, der laufende nie. Noch nicht umgewandelter Bestand zählt nicht: Er wird gleich
        um ein Vielfaches kleiner und fällt spätestens nach der Aufbewahrungsfrist weg."""
        bestand = [(tag, pfad, _groesse(pfad)) for tag, art, pfad in _bestand(self._ordner) if art != ALT]
        summe = sum(groesse for _, _, groesse in bestand)
        for tag, pfad, groesse in bestand:
            if summe <= self._max_bytes:
                return
            if tag != heute:
                self._loeschen(pfad, f"der Verlauf ist auf {self._max_bytes / 1e6:.0f} MB begrenzt")
                summe -= groesse


# ---- Lesen ----------------------------------------------------------

NACHBAU_ABSTAND_S = 6.0     # Gibt es in der Nähe eine Zeile von neu, sagt die von paritaet zur Grafik nichts Neues
RASTER_S = 30.0             # Takt der Proben für Auto-Tune


def _zeit_vorab(text: str) -> Optional[float]:
    """Die Zeit einer kompakten Zeile, ohne sie ganz zu zerlegen."""
    if not text.startswith('{"z":'):
        return None
    try:
        return float(text[5:text.index(",", 5, 40)])
    except ValueError:
        return None


def _marke_umziehen(von: dict, nach: dict) -> None:
    """Die Marke einer Auflage geht mit einer ausgelassenen Zeile nicht verloren."""
    anzeige = von.get("anzeige") or {}
    if anzeige.get("auflage_um") is not None:
        nach["anzeige"] = {**(nach.get("anzeige") or {}), "auflage_um": anzeige["auflage_um"],
                           "auflage_art": anzeige.get("auflage_art")}


def _tag_lesen(dateien: list[tuple[str, Any]], puffer: list[str], von: float, bis: float) -> list[dict]:
    gesehen: dict[tuple[float, str], dict] = {}
    for art, quelle in dateien + [(KOMPAKT, puffer)]:
        for text in texte(quelle):
            if art == ALT:
                # Bestand: paritaet im 30-s-Takt genügt, der Textvergleich spart das Zerlegen der übrigen.
                if '"regelstand": "paritaet"' not in text[:40]:
                    continue
            elif (zeit := _zeit_vorab(text)) is not None and not von <= zeit <= bis:
                continue
            roh = lesen(text)
            if roh is None:
                continue
            try:
                zeile = entfalten(roh)
            except (TypeError, AttributeError):
                continue        # gültiges JSON, aber keine Zeile des Verlaufs
            jetzt = zeile["eingaben"]["jetzt"]
            if von <= jetzt <= bis and (zeile.get("live") or zeile.get("ergebnis")):
                erste = gesehen.setdefault((round(jetzt, 2), zeile["regelstand"]), zeile)
                if erste is not zeile:
                    _marke_umziehen(zeile, erste)   # zwei Läufe in denselben 10 ms
    neu = sorted(zeit for zeit, stand in gesehen if stand != "paritaet")

    def eigenstaendig(zeit: float) -> bool:
        i = bisect_left(neu, zeit - NACHBAU_ABSTAND_S)
        return i == len(neu) or neu[i] > zeit + NACHBAU_ABSTAND_S

    wahl = {k: gesehen[k] for k in sorted(gesehen) if k[1] != "paritaet" or eigenstaendig(k[0])}
    for k, zeile in gesehen.items():
        anzeige = zeile.get("anzeige") or {}
        if k in wahl or anzeige.get("auflage_um") is None:
            continue
        # Führt paritaet, steht die Marke dort: Sie zieht in die nächste Zeile um, die bleibt.
        naechste = wahl[min(wahl, key=lambda n: abs(n[0] - k[0]))]
        _marke_umziehen(zeile, naechste)
    return list(wahl.values())


def _zeilen(ordner: Path, von: float, bis: float) -> Iterator[dict]:
    """Je Zeitpunkt eine Zeile in der Form bis 0.5.7, der Reihe nach. Tag für Tag, das hält den Speicher klein."""
    ordner = Path(ordner)
    schreiber = _SCHREIBER.get(os.path.abspath(ordner))
    # Erst der Puffer, dann die Dateien: Was dazwischen geschrieben wird, käme doppelt und nicht gar nicht.
    puffer = schreiber.ungesichert() if schreiber is not None else []
    tag, letzter = date.fromtimestamp(von), date.fromtimestamp(bis)
    while tag <= letzter:
        dateien: list[tuple[str, Any]] = []
        with _TAUSCH:
            for art in (GEPACKT, KOMPAKT, ALT):
                try:
                    dateien.append((art, oeffnen(_pfad(ordner, tag, art))))
                except OSError:
                    continue
        anfang = datetime.combine(tag, datetime.min.time()).timestamp()
        morgen = datetime.combine(tag + timedelta(days=1), datetime.min.time()).timestamp()
        try:
            zeilen = _tag_lesen(dateien, puffer, max(von, anfang), min(bis, morgen - 0.001))
        finally:
            for _, datei in dateien:
                datei.close()
        yield from zeilen
        tag += timedelta(days=1)


def _t_roh(zeile: dict) -> Optional[float]:
    """Was der Fühler gemeldet hat. Der Regler rechnet bei Versatz oder kurzem Ausfall mit einem anderen Wert."""
    anzeige = zeile.get("anzeige") or {}
    return anzeige["t_roh"] if "t_roh" in anzeige else zeile["eingaben"].get("t")


SPITZEN_AB = {"t": 2.0, "klappe": 2.0, "klappe_ist": 4.0, "twt": 1.0, "zug": 3.0, "leistung": 0.5, "pumpe": 5.0}


def _ausduennen(d: dict[str, list], max_punkte: int) -> list[int]:
    """Welche Punkte bleiben: Anfang und Ende, jeder Phasenwechsel mit dem Punkt davor und je Zeitabschnitt
    der erste sowie Höchst- und Tiefstwert jeder Reihe, die sich darin nennenswert bewegt."""
    n = len(d["zeit"])
    if n <= max_punkte:
        return list(range(n))
    fest = {0, n - 1}
    for i in range(1, n):
        if d["phase"][i] != d["phase"][i - 1]:
            fest |= {i - 1, i}
    beginn, dauer = d["zeit"][0], max(d["zeit"][-1] - d["zeit"][0], 1.0)
    abschnitte = max_punkte
    while True:
        wahl, i = set(fest), 0
        while i < n:
            nummer, j = int((d["zeit"][i] - beginn) / dauer * abschnitte), i
            while j < n and int((d["zeit"][j] - beginn) / dauer * abschnitte) == nummer:
                j += 1
            wahl.add(i)
            for reihe, ab in SPITZEN_AB.items():
                werte = [k for k in range(i, j) if d[reihe][k] is not None]
                if werte:
                    tief, hoch = min(werte, key=d[reihe].__getitem__), max(werte, key=d[reihe].__getitem__)
                    if d[reihe][hoch] - d[reihe][tief] >= ab:
                        wahl |= {tief, hoch}
            i = j
        if len(wahl) <= max_punkte or abschnitte <= 20:
            return sorted(wahl)
        abschnitte = min(int(abschnitte * max_punkte / len(wahl)), abschnitte - 1)


TUER_LUECKE_S = 120.0       # Bei offener Tür kommt jeder Lauf in den Verlauf, so lange Pausen sind Lücken


def _tuer_merken(tueren: list[list[float]], offen: bool, jetzt: float, war_offen: Optional[float]) -> Optional[float]:
    """Führt die Liste [von, bis] fort. Liefert die Zeit der letzten Zeile mit offener Tür, solange sie offen ist."""
    weiter = war_offen is not None and jetzt - war_offen <= TUER_LUECKE_S
    if weiter:
        tueren[-1][1] = jetzt       # auch die erste Zeile mit geschlossener Tür: Bis dahin war sie offen.
    elif offen:
        tueren.append([jetzt, jetzt])
    return jetzt if offen else None


def verlauf_lesen(ordner: Path, stunden: float, jetzt: Optional[float] = None, max_punkte: int = 720,
                  mit_zug: bool = True) -> dict:
    """Spalten statt Objekte, die Grafik braucht nur Reihen. Die Abstände der Punkte sind ungleich.

    Ohne zugewiesenen Kaminzug (`mit_zug`) fehlt die Spalte `zug` ganz. `tueren` ([von, bis]) und `auflagen`
    ({zeit, art}) sind Ereignisse aus allen Zeilen, das Ausdünnen der Spalten nimmt ihnen nichts."""
    jetzt = time.time() if jetzt is None else jetzt
    d: dict[str, list] = {"zeit": [], "t": [], "ziel": [], "twt": [], "klappe": [], "klappe_ist": [],
                          "zug": [], "leistung": [], "pumpe": [], "phase": []}
    tueren: list[list[float]] = []
    auflagen: list[dict] = []
    offen_um: Optional[float] = None
    for zeile in _zeilen(ordner, jetzt - stunden * 3600.0, jetzt):
        live = zeile.get("live") or {}
        lauf = (zeile.get("ergebnis") or {}).get("zustand") or {}
        anzeige = zeile.get("anzeige") or {}
        d["zeit"].append(zeile["eingaben"]["jetzt"])
        d["t"].append(_t_roh(zeile))
        d["ziel"].append(anzeige.get("ziel"))
        d["twt"].append(zeile["eingaben"].get("twt_roh"))
        d["klappe"].append(live.get("klappe_soll", lauf.get("klappe_soll")))
        d["klappe_ist"].append(anzeige.get("klappe_ist"))
        d["zug"].append(anzeige.get("druck") if mit_zug else None)
        d["leistung"].append(anzeige.get("leistung_kw"))
        d["pumpe"].append(anzeige.get("pumpe"))
        d["phase"].append(live.get("phase", lauf.get("phase")))
        offen_um = _tuer_merken(tueren, bool(zeile["eingaben"].get("tuer_offen")), zeile["eingaben"]["jetzt"], offen_um)
        if anzeige.get("auflage_um") is not None:
            auflagen.append({"zeit": anzeige["auflage_um"], "art": anzeige.get("auflage_art")})
    wahl = _ausduennen(d, max_punkte)
    spalten = {name: [reihe[i] for i in wahl] for name, reihe in d.items() if mit_zug or name != "zug"}
    return {**spalten, "tueren": tueren, "auflagen": auflagen}


REGLER_FELDER = ("regler_verstaerkung", "regler_nachstellzeit", "regler_vorhaltung")


def regler_zeitraeume(ordner: Path, jetzt: float) -> list[tuple[float, float]]:
    """Zeiträume, in denen die aktuellen Reglerwerte die Klappe geführt haben: Betrieb seit der letzten Änderung.

    Im Lauschen stellt die Automation in HA die Klappe mit ihren eigenen Werten, das zählt nicht."""
    try:
        with open(ordner / "aenderungen.jsonl", encoding="utf-8") as datei:
            zeilen = [json.loads(z) for z in datei if z.strip()]
    except (OSError, ValueError):
        return []
    seit = max((float(z["zeit"]) for z in zeilen if z.get("was") in REGLER_FELDER), default=0.0)
    raeume: list[tuple[float, float]] = []
    beginn: Optional[float] = None
    for z in sorted(zeilen, key=lambda z: float(z.get("zeit", 0))):
        if z.get("was") != "modus":
            continue
        if z.get("neu") == "betrieb":
            beginn = float(z["zeit"])
        elif beginn is not None:
            raeume.append((beginn, float(z["zeit"])))
            beginn = None
    if beginn is not None:
        raeume.append((beginn, jetzt))
    return [(max(von, seit), bis) for von, bis in raeume if bis > seit]


def _proben(ordner: Path, von: float, bis: float) -> Iterator[tuple[Probe, Optional[bool]]]:
    """Proben im 30-s-Takt und ob die App dabei geführt hat (None: vor 0.4.6 nicht vermerkt).

    Nur die Stellung der echten Klappe zeigt, wie der Ofen antwortet, also `live`."""
    letztes = None
    for zeile in _zeilen(ordner, von, bis):
        live, ein, t = zeile.get("live"), zeile["eingaben"], _t_roh(zeile)
        if not live or t is None or ein.get("ausloeser") != "tick" or ein["jetzt"] // RASTER_S == letztes:
            continue
        letztes = ein["jetzt"] // RASTER_S
        yield (Probe(ein["jetzt"], live["klappe_soll"], t, live["phase"], bool(ein.get("tuer_offen"))),
               (zeile.get("anzeige") or {}).get("betrieb"))


def proben_lesen(ordner: Path, tage: float = 7.0, jetzt: Optional[float] = None) -> list[Probe]:
    jetzt = time.time() if jetzt is None else jetzt
    return [probe for probe, _ in _proben(ordner, jetzt - tage * 86400.0, jetzt)]


def regler_proben(ordner: Path, jetzt: float, tage: float = 7.0) -> list[Probe]:
    """Proben, in denen die aktuellen Reglerwerte der App die Klappe geführt haben.

    Ab 0.4.6 steht der Modus in jeder Zeile, für ältere Zeilen gelten die Zeiträume aus dem Änderungsprotokoll."""
    raeume = regler_zeitraeume(ordner, jetzt)
    try:
        with open(ordner / "aenderungen.jsonl", encoding="utf-8") as datei:
            seit = max((float(z["zeit"]) for z in map(json.loads, filter(str.strip, datei))
                        if z.get("was") in REGLER_FELDER), default=0.0)
    except (OSError, ValueError, KeyError, TypeError):
        seit = 0.0
    return [probe for probe, betrieb in _proben(ordner, max(jetzt - tage * 86400.0, seit), jetzt)
            if (any(von <= probe.zeit <= bis for von, bis in raeume) if betrieb is None else betrieb)]


def aenderungen_lesen(ordner: Path, anzahl: int = 15) -> list[dict]:
    try:
        with open(ordner / "aenderungen.jsonl", encoding="utf-8") as datei:
            zeilen = datei.readlines()[-anzahl:]
    except OSError:
        return []
    ergebnis = []
    for text in reversed(zeilen):
        try:
            ergebnis.append(json.loads(text))
        except ValueError:
            continue
    return ergebnis

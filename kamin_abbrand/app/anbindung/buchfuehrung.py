"""Buchführung der Kosten: Auflagen, Zähler und Tageszeilen in /config/wirtschaft.json.

Die Rechnung steht in kern/wirtschaft.py. Hier wird gezählt und gespeichert:

- Eine Auflage ist der Übergang Anheizen → Abbrand des führenden Regelstands, mit Türkontakt nur
  nach offener Tür (siehe main.py).
- Zähler werden bei jedem Takt gelesen. Fällt ein Stand, beginnt ein neuer Bezug ohne Buchung.
  Fehlt der Wert (unavailable), wird der Takt übersprungen. Kommt er am selben Tag wieder, wird
  der Zuwachs gebucht: Der Zähler hat ihn gezählt. Liegt Mitternacht in einer Lücke von mehr als
  einer Stunde, beginnt ein neuer Bezug, denn der Zuwachs lässt sich keinem Tag zuordnen.
- Der Wärmezähler gilt für einen Tag nur als Messung, wenn er ihn ganz gesehen hat. Fehlt ein Stück
  (`waerme_luecke`) oder war er zu lange nicht lesbar (`waerme_s`), wird die Wärme aus dem Holz geschätzt.
- Geld wird zum Preis des Tages gebucht. Spätere Preisänderungen berühren abgeschlossene Tage nie.
- Unter „holz“ stehen Holzart, Feuchte, Grundlage der Holzkosten und die Kalibrierung durch Wiegen.
"""
from __future__ import annotations

import json
import logging
from dataclasses import dataclass, field, replace
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any, Callable, Optional

from anbindung.anlagenprofil import HOLZ_ART, Anlagenprofil
from anbindung.eingaenge import als_zahl
from anbindung.einstellungen import EinstellungsFehler, atomar_schreiben
from kern import holz, wirtschaft
from kern.typen import BRIKETTS, HOLZ

log = logging.getLogger(__name__)

SPEICHER_INTERVALL_S = 300.0
MAX_TAKT_S = 120.0          # Längere Abstände zählen nicht als erfasste Zeit
MAX_LUECKE_S = 3600.0       # Über Mitternacht hinweg beginnt ein Zähler danach neu
WIEGEN_STAND_MAX_S = 300.0  # Älter darf der letzte Zählerstand beim Starten und Beenden einer Wiegung nicht sein
VERSION = 1

# name: (minimum, maximum, Titel). Leer lassen ist erlaubt und heißt „nicht angegeben“.
EINSTELLUNGEN: dict[str, tuple[float, float, str]] = {
    "investition": (0.0, 10_000_000.0, "Investition"),
    "laufende_kosten_jahr": (0.0, 1_000_000.0, "Laufende Kosten je Jahr"),
    "brikett_kg_je_auflage": (0.1, 50.0, "Briketts je Auflage"),
    "brikett_kg_zugabe": (0.1, 50.0, "Briketts je Zugabe zur Glut"),
    "brikett_eur_je_kg": (0.0, 100.0, "Brikettpreis je kg"),
    "jahreswaerme_kwh": (0.0, 1_000_000.0, "Erwartete Kaminwärme je Jahr"),
    "referenz_a": (0.0, 100_000.0, "Referenz a"),
    "referenz_b": (0.0, 10_000.0, "Referenz b"),
    "referenz_sockel": (0.0, 100_000.0, "Referenz Sockel"),
    "raum_wasser_verhaeltnis": (0.0, 5.0, "Verhältnis Raum- zu Wasserwärme"),
    "aufstellraum_anteil": (0.0, 1.0, "Anteil Aufstellraum"),
}
VORGABEN = {"raum_wasser_verhaeltnis": wirtschaft.VORGABE_RAUM_WASSER, "aufstellraum_anteil": wirtschaft.VORGABE_AUFSTELLRAUM,
            "brikett_kg_je_auflage": wirtschaft.BRIKETT_KG_JE_AUFLAGE,
            "brikett_kg_zugabe": wirtschaft.BRIKETT_KG_ZUGABE}
SALDO: dict[str, tuple[float, float, str]] = {
    "kaminwaerme_kwh": (0.0, 10_000_000.0, "Kaminwärme"),
    "holz_kg": (0.0, 10_000_000.0, "Holz"),
    "holz_eur": (0.0, 10_000_000.0, "Holzkosten"),
    "einsparung_eur": (0.0, 10_000_000.0, "Einsparung"),
    "einsparung_kwh": (0.0, 10_000_000.0, "Eingesparte Energie"),
    "auflagen": (0.0, 1_000_000.0, "Auflagen"),
}
HOLZ_QUELLEN = ("auflagen", "waerme")
HOLZ_FELDER = ("art", "feuchte", "quelle")
_KEINE_WIEGUNG = "Es läuft keine Wiegung."


@dataclass
class Messung:
    """Was ein Takt an Zählern und Temperatur liefert. Stände in kWh, `None` heißt kein gültiger Wert."""
    waerme_kwh: Optional[float] = None
    energie_kwh: dict[str, Optional[float]] = field(default_factory=dict)
    t_aussen: Optional[float] = None
    waerme_quelle: Optional[str] = None     # Entität des Wärmezählers, ein Wechsel beginnt einen neuen Bezug


def _zahl(roh: Any, minimum: float, maximum: float, titel: str) -> Optional[float]:
    if roh is None or roh == "":
        return None
    zahl = als_zahl(roh)
    if isinstance(roh, bool) or zahl is None:
        raise EinstellungsFehler(f"{titel}: Bitte eine Zahl eingeben.")
    if not minimum <= zahl <= maximum:
        raise EinstellungsFehler(f"{titel}: Erlaubt sind {minimum:g} bis {maximum:g}.")
    return zahl


def _geladen(roh: Any, minimum: float = 0.0, maximum: float = float("inf")) -> Optional[float]:
    """Gespeicherte Zahl im Bereich, sonst None."""
    if isinstance(roh, (bool, str)):
        return None
    try:
        zahl = als_zahl(roh)
    except OverflowError:
        return None
    return zahl if zahl is not None and minimum <= zahl <= maximum else None


def _wiegung_laden(roh: Any) -> Optional[dict]:
    if not isinstance(roh, dict):
        return None
    seit, kwh, auflagen = _geladen(roh.get("seit")), _geladen(roh.get("kwh")), _geladen(roh.get("auflagen"))
    if seit is None or kwh is None:
        return None
    grund, zaehler = roh.get("ungueltig"), roh.get("zaehler")
    return {"seit": seit, "kwh": kwh, "auflagen": int(auflagen or 0),
            "ungueltig": grund if isinstance(grund, str) and grund else None,
            "zaehler": zaehler if isinstance(zaehler, str) else None}


def _letzte_laden(roh: Any) -> Optional[dict]:
    if not isinstance(roh, dict):
        return None
    werte = {n: _geladen(roh.get(n)) for n in ("seit", "bis", "kwh", "kg", "auflagen", "wasseranteil")}
    if None in werte.values():
        return None
    return werte | {"auflagen": int(werte["auflagen"])}


def _holz_laden(roh: Any) -> dict:
    """Jeder Wert einzeln: Was fehlt oder kaputt ist, wird zur Vorgabe."""
    roh = roh if isinstance(roh, dict) else {}
    art, quelle = roh.get("art"), roh.get("quelle")
    return {"art": art if isinstance(art, str) and art in holz.ARTEN else None,
            "feuchte": _geladen(roh.get("feuchte"), 0.0, 100.0),
            "quelle": quelle if quelle in HOLZ_QUELLEN else "auflagen",
            "wasseranteil": _geladen(roh.get("wasseranteil"), holz.ANTEIL_MIN, holz.ANTEIL_MAX),
            "wiegung": _wiegung_laden(roh.get("wiegung")),
            "letzte_wiegung": _letzte_laden(roh.get("letzte_wiegung"))}


def _neue_zeile() -> dict:
    return {"auflagen": 0, "holz_kg": 0.0, "holz_eur": 0.0, "brikett_auflagen": 0, "brikett_kg": 0.0,
            "brikett_eur": 0.0, "waerme_holz_kwh": 0.0, "waerme_zaehler_kwh": None,
            "verbrauch_kwh": None, "t_summe": 0.0, "t_s": 0.0, "s": 0.0, "laufend_eur": 0.0, "ohne_menge": False,
            "waerme_s": 0.0, "waerme_luecke": False, "final": False}


class Buchfuehrung:
    def __init__(self, pfad: Path, uhr: Callable[[], float]) -> None:
        self.pfad = Path(pfad)
        self._uhr = uhr
        self.einstellungen: dict[str, float] = {}
        self.saldo: dict[str, float] = {}
        self.tage: dict[str, dict] = {}
        self.zaehler: dict[str, dict] = {}
        self.letzte_zeit: Optional[float] = None
        self.holz: dict = _holz_laden(None)
        self._gespeichert = 0.0
        self._laden()

    # ---- Datei ----------------------------------------------------------

    def _laden(self) -> None:
        try:
            with open(self.pfad, encoding="utf-8") as datei:
                daten = json.load(datei)
            if not isinstance(daten, dict):
                raise ValueError("kein Objekt")
        except FileNotFoundError:
            return
        except (OSError, ValueError) as fehler:
            # Die Datei nicht überschreiben: Sie enthält vielleicht noch Brauchbares.
            sicherung = self.pfad.with_suffix(".defekt")
            log.error("%s nicht lesbar (%r), sie wird nach %s verschoben", self.pfad, fehler, sicherung.name)
            try:
                self.pfad.replace(sicherung)
            except OSError:
                pass
            return
        self.einstellungen = {k: z for k, v in (daten.get("einstellungen") or {}).items()
                              if k in EINSTELLUNGEN and (z := als_zahl(v)) is not None}
        self.saldo = {k: z for k, v in (daten.get("saldo") or {}).items() if k in SALDO and (z := als_zahl(v)) is not None}
        self.tage = {k: v for k, v in (daten.get("tage") or {}).items() if isinstance(v, dict) and _datum(k)}
        self.zaehler = {k: v for k, v in (daten.get("zaehler") or {}).items()
                        if isinstance(v, dict) and als_zahl(v.get("stand")) is not None and als_zahl(v.get("zeit")) is not None}
        self.letzte_zeit = als_zahl(daten.get("letzte_zeit"))
        self.holz = _holz_laden(daten.get("holz"))
        for zeile in self.tage.values():
            # Zeilen von vor 0.4.2 kennen die Abdeckung nicht. Sie gelten wie bisher als ganz erfasst.
            zeile.setdefault("waerme_s", zeile.get("s", 0.0) if zeile.get("waerme_zaehler_kwh") is not None else 0.0)
            for name, vorgabe in _neue_zeile().items():
                zeile.setdefault(name, vorgabe)
                if isinstance(vorgabe, bool) or (vorgabe is None and zeile[name] is None):
                    continue
                if _geladen(zeile[name], float("-inf")) is None:
                    zeile[name] = vorgabe       # Ein kaputter Wert darf die Auswertung nicht aufhalten
            for name in ("holz_kg_kosten", "holz_eur_kosten"):
                if name in zeile:
                    zeile[name] = _geladen(zeile[name])

    def sichern(self, erzwingen: bool = False) -> None:
        jetzt = self._uhr()
        if not erzwingen and jetzt - self._gespeichert < SPEICHER_INTERVALL_S:
            return
        self._gespeichert = jetzt
        try:
            atomar_schreiben(self.pfad, {"version": VERSION, "einstellungen": self.einstellungen, "saldo": self.saldo,
                                         "tage": self.tage, "zaehler": self.zaehler, "letzte_zeit": self.letzte_zeit,
                                         "holz": self.holz})
        except OSError as fehler:
            log.error("Buchführung nicht gespeichert: %r", fehler)

    # ---- Einstellungen ----------------------------------------------------

    def wert(self, name: str) -> Optional[float]:
        return self.einstellungen.get(name, VORGABEN.get(name))

    def einstellungen_setzen(self, roh: Any) -> None:
        """Nimmt nur bekannte Felder. Ein leeres Feld nimmt den Wert zurück. Alles oder nichts."""
        if not isinstance(roh, dict):
            raise EinstellungsFehler("Die Einstellungen sind ungültig.")
        neu = dict(self.einstellungen)
        for name, wert in roh.items():
            if name not in EINSTELLUNGEN:
                raise EinstellungsFehler(f"Unbekannte Einstellung: {name}")
            zahl = _zahl(wert, *EINSTELLUNGEN[name][:2], EINSTELLUNGEN[name][2])
            if zahl is None:
                neu.pop(name, None)
            else:
                neu[name] = zahl
        self.einstellungen = neu
        self.sichern(True)

    def saldo_setzen(self, roh: Any) -> None:
        if not isinstance(roh, dict):
            raise EinstellungsFehler("Der Eröffnungssaldo ist ungültig.")
        neu = {}
        for name, (minimum, maximum, titel) in SALDO.items():
            zahl = _zahl(roh.get(name), minimum, maximum, titel)
            if zahl:
                neu[name] = zahl
        unbekannt = set(roh) - set(SALDO)
        if unbekannt:
            raise EinstellungsFehler(f"Unbekannte Angabe: {sorted(unbekannt)[0]}")
        self.saldo = neu
        self.sichern(True)

    def wirksames_profil(self, profil: Anlagenprofil) -> Anlagenprofil:
        """Bei gewählter Holzart gilt ihr Heizwert, das Gewicht je rm nur ohne Angabe unter Anlage.
        Das gespeicherte Profil bleibt unberührt."""
        art, feuchte = self.holz["art"], self.holz["feuchte"]
        if art is None:
            return profil
        ersatz = {"heizwert": holz.heizwert(art, feuchte)}
        if (gewicht := holz.kg_je_rm(art, feuchte)) is not None:
            if profil.holz.kg_je_rm is None:
                ersatz["kg_je_rm"] = gewicht
            if profil.holz.kg_je_srm is None:       # geschüttet im selben Verhältnis wie bei den Vorgaben
                ersatz["kg_je_srm"] = gewicht * HOLZ_ART.kg_je_srm / HOLZ_ART.kg_je_rm
        return replace(profil, holz=replace(profil.holz, **ersatz))

    def konfiguration(self, profil: Anlagenprofil) -> wirtschaft.Konfiguration:
        return wirtschaft.konfiguration_aus(self.wirksames_profil(profil), {n: self.wert(n) for n in EINSTELLUNGEN},
                                            self.holz["quelle"], self.holz["wasseranteil"])

    # ---- Holz und Wiegung ----------------------------------------------------

    def _holz_aendern(self, jetzt: float, profil: Anlagenprofil, neu: dict) -> None:
        """Erst alte Tage mit dem bisherigen Stand abschließen, dann ändern: Die Änderung gilt ab heute."""
        tag = _tag(jetzt)
        self._abschliessen(self.konfiguration(profil), tag)
        self.holz = self.holz | neu
        self._vorlaeufig(tag, self.konfiguration(profil))
        self.sichern(True)

    def holz_setzen(self, roh: Any, jetzt: float, profil: Anlagenprofil) -> None:
        """Holzart, Feuchte und Grundlage der Kosten. Fehlende Felder bleiben, leer nimmt zurück. Alles oder nichts."""
        if not isinstance(roh, dict):
            raise EinstellungsFehler("Die Angaben zum Holz sind ungültig.")
        unbekannt = set(roh) - set(HOLZ_FELDER)
        if unbekannt:
            raise EinstellungsFehler(f"Unbekannte Angabe: {sorted(unbekannt)[0]}")
        neu = {}
        if "art" in roh:
            art = None if roh["art"] in (None, "") else roh["art"]
            if art is not None and not (isinstance(art, str) and art in holz.ARTEN):
                raise EinstellungsFehler("Diese Holzart gibt es nicht.")
            neu["art"] = art
        if "feuchte" in roh:
            neu["feuchte"] = _zahl(roh["feuchte"], 0.0, 100.0, "Holzfeuchte")
        if "quelle" in roh:
            if roh["quelle"] not in HOLZ_QUELLEN:
                raise EinstellungsFehler("Die Holzkosten kommen aus den Auflagen oder aus der Wärme.")
            neu["quelle"] = roh["quelle"]
        self._holz_aendern(jetzt, profil, neu)

    def wiegung_starten(self, jetzt: float, zaehler: Optional[str] = None) -> None:
        if self.holz["wiegung"] is not None:
            raise EinstellungsFehler("Es läuft schon eine Wiegung.")
        if "waerme" not in self.zaehler:
            raise EinstellungsFehler("Der Wärmemengenzähler hat noch keinen gültigen Stand geliefert.")
        self._stand_frisch(jetzt)
        self.holz["wiegung"] = {"seit": jetzt, "kwh": 0.0, "auflagen": 0, "ungueltig": None, "zaehler": zaehler}
        self.sichern(True)

    def _stand_frisch(self, jetzt: float) -> None:
        """Mit einem alten Stand fehlte der Wiegung Wärme oder sie bekäme fremde dazu."""
        z = self.zaehler.get("waerme")
        if z is None or jetzt - z["zeit"] > WIEGEN_STAND_MAX_S:
            raise EinstellungsFehler("Der Wärmemengenzähler ist gerade nicht lesbar. Bitte später noch einmal versuchen.")

    def wiegung_zaehler_pruefen(self, zaehler: Optional[str]) -> None:
        """Ein neu zugewiesener Zähler macht die laufende Wiegung ungültig."""
        w = self.holz["wiegung"]
        if w is not None and w.get("zaehler") != zaehler:
            self._wiegung_ungueltig("Der Wärmezähler wurde neu zugewiesen.")

    def _wiegung_ungueltig(self, grund: str) -> None:
        w = self.holz["wiegung"]
        if w is not None and w["ungueltig"] is None:
            w["ungueltig"] = grund
            self.sichern(True)

    def wiegung_beenden(self, roh_kg: Any, jetzt: float, profil: Anlagenprofil) -> None:
        """Legt den Wasseranteil fest. Bei Ablehnung läuft die Wiegung weiter und der alte Wert bleibt."""
        w = self.holz["wiegung"]
        if w is None:
            raise EinstellungsFehler(_KEINE_WIEGUNG)
        if w["ungueltig"]:
            raise EinstellungsFehler(f"{w['ungueltig']} Die Wiegung lässt sich nur abbrechen.")
        kg = _zahl(roh_kg, holz.WIEGEN_MIN_KG, holz.WIEGEN_MAX_KG, "Gewogenes Holz in kg")
        if kg is None:
            raise EinstellungsFehler("Bitte das gewogene Holz in kg eingeben.")
        self._stand_frisch(jetzt)
        if w["kwh"] < holz.WIEGEN_MIN_KWH:
            bisher = f"{w['kwh']:.1f}".replace(".", ",")
            raise EinstellungsFehler(f"Bisher kamen erst {bisher} kWh im Wasser an, nötig sind {holz.WIEGEN_MIN_KWH:g} kWh.")
        anteil = holz.wiegung_anteil(w["kwh"], kg, self.konfiguration(profil).holz_heizwert)
        if anteil is None or not holz.ANTEIL_MIN <= anteil <= holz.ANTEIL_MAX:
            raise EinstellungsFehler(
                f"Danach kämen {(anteil or 0.0) * 100:.0f} % der Holzenergie im Wasser an, möglich sind "
                f"{holz.ANTEIL_MIN * 100:.0f} bis {holz.ANTEIL_MAX * 100:.0f} %. Bitte das Gewicht prüfen.")
        letzte = {"seit": w["seit"], "bis": jetzt, "kwh": w["kwh"], "kg": kg, "auflagen": w["auflagen"],
                  "wasseranteil": anteil}
        self._holz_aendern(jetzt, profil, {"wasseranteil": anteil, "wiegung": None, "letzte_wiegung": letzte})

    def wiegung_abbrechen(self) -> None:
        if self.holz["wiegung"] is None:
            raise EinstellungsFehler(_KEINE_WIEGUNG)
        self.holz["wiegung"] = None
        self.sichern(True)

    def wiegung_verwerfen(self, jetzt: float, profil: Anlagenprofil) -> None:
        """Kalibrierung löschen, es gilt wieder die Vorgabe."""
        self._holz_aendern(jetzt, profil, {"wasseranteil": None, "letzte_wiegung": None})

    # ---- Tage -------------------------------------------------------------

    def _zeile(self, tag: str, k: wirtschaft.Konfiguration) -> dict:
        zeile = self.tage.get(tag)
        if zeile is None:
            zeile = self.tage[tag] = _neue_zeile()
            zeile["laufend_eur"] = k.laufende_kosten_jahr / 365.0   # zum Preis des Tages
        return zeile

    def _abschliessen(self, k: wirtschaft.Konfiguration, heute: str) -> None:
        """Jeder Tag vor heute wird einmal endgültig bewertet und danach nie mehr angefasst."""
        for tag, zeile in self.tage.items():
            if tag < heute and not zeile.get("final"):
                z = self.zaehler.get("waerme")
                if z is not None and _tag(z["zeit"]) == tag and _tagesende(tag) - z["zeit"] > MAX_LUECKE_S:
                    zeile["waerme_luecke"] = True   # Der Zähler fehlt seit dem Abend: Dem Tag fehlt sein Ende
                zeile |= wirtschaft.tag_auswerten(zeile, k, True)
                zeile["final"] = True

    def _vorlaeufig(self, tag: str, k: wirtschaft.Konfiguration) -> None:
        zeile = self.tage.get(tag)
        if zeile is not None and not zeile.get("final"):
            zeile |= wirtschaft.tag_auswerten(zeile, k, False)

    def auflage(self, jetzt: float, delta: int, profil: Anlagenprofil, brennstoff: str = HOLZ) -> None:
        """+1 für eine erkannte oder nachgetragene Auflage, −1 für eine Korrektur. Heute, nie unter 0.

        `auflagen` zählt alle Auflagen, `brikett_auflagen` davon die mit Briketts. Holz und Briketts haben
        eigene Mengen, Preise und Heizwerte. Die geschätzte Wärme (`waerme_holz_kwh`) enthält beide."""
        k = self.konfiguration(profil)
        tag = _tag(jetzt)
        zeile = self._zeile(tag, k)
        w = self.holz["wiegung"]
        if delta > 0:
            self._buchen_auflage(zeile, k, brennstoff)
            if w is not None:
                w["auflagen"] += 1
                if brennstoff == BRIKETTS:
                    self._wiegung_ungueltig("Während der Wiegung wurden Briketts aufgelegt.")
        elif zeile["auflagen"] > 0:
            if w is not None:
                w["auflagen"] = max(w["auflagen"] - 1, 0)
            n = zeile["auflagen"]
            rest = (n - 1) / n      # Anteilig zurücknehmen: Auch eine geänderte kg-Angabe bleibt stimmig
            zeile["auflagen"] = n - 1
            for name in ("holz_kg", "holz_eur", "waerme_holz_kwh", "brikett_kg", "brikett_eur"):
                if name in zeile:
                    zeile[name] *= rest
            if zeile.get("brikett_auflagen"):
                zeile["brikett_auflagen"] = round(zeile["brikett_auflagen"] * rest)
        self._vorlaeufig(tag, k)
        self.sichern(True)

    def zugabe(self, jetzt: float, profil: Anlagenprofil, holz_um: Optional[float] = None) -> None:
        """Briketts zur Glut dazugelegt: eine Auflage mit der kleinen Brikett-Menge.

        holz_um: Dieselbe Türöffnung ist schon als Holz gebucht, zu dieser Zeit. Dann wird umgebucht."""
        k = self.konfiguration(profil)
        k = replace(k, brikett_kg_je_auflage=k.brikett_kg_zugabe)
        if holz_um is not None and self._umbuchen(holz_um, BRIKETTS, k):
            return
        tag = _tag(jetzt)
        zeile = self._zeile(tag, k)
        self._buchen_auflage(zeile, k, BRIKETTS)
        if self.holz["wiegung"] is not None:
            self.holz["wiegung"]["auflagen"] += 1
            self._wiegung_ungueltig("Während der Wiegung wurden Briketts aufgelegt.")
        self._vorlaeufig(tag, k)
        self.sichern(True)

    def umbuchen(self, jetzt: float, nach: str, profil: Anlagenprofil) -> bool:
        """Die letzte Auflage von heute bekommt einen anderen Brennstoff (umgestellt im laufenden Abbrand)."""
        return self._umbuchen(jetzt, nach, self.konfiguration(profil))

    def _umbuchen(self, jetzt: float, nach: str, k: wirtschaft.Konfiguration) -> bool:
        """Eine Auflage des Tages von `jetzt` wechselt den Brennstoff. Bei Briketts gilt deren Menge aus `k`."""
        tag = _tag(jetzt)
        zeile = self.tage.get(tag)
        if zeile is None or zeile.get("auflagen", 0) < 1:
            return False
        briketts = zeile.get("brikett_auflagen", 0)
        if nach == BRIKETTS and briketts >= zeile["auflagen"]:
            return False
        if nach == HOLZ and briketts < 1:
            return False
        von = HOLZ if nach == BRIKETTS else BRIKETTS
        self._buchen_auflage(zeile, k, von, -1)
        self._buchen_auflage(zeile, k, nach)
        if nach == BRIKETTS:
            self._wiegung_ungueltig("Während der Wiegung wurde eine Auflage auf Briketts umgebucht.")
        if zeile.get("final"):      # Kurz nach Mitternacht: Der Tag ist schon abgeschlossen, sein Ergebnis nicht mehr richtig
            zeile |= wirtschaft.tag_auswerten(zeile, k, True)
        self._vorlaeufig(tag, k)
        self.sichern(True)
        return True

    @staticmethod
    def _buchen_auflage(zeile: dict, k: wirtschaft.Konfiguration, brennstoff: str, vorzeichen: int = 1) -> None:
        """Eine Auflage dazu (+1) oder genau eine mit ihren Mengen wieder weg (−1, nur beim Umbuchen)."""
        zeile["auflagen"] += vorzeichen
        if brennstoff == BRIKETTS:
            kg = k.brikett_kg_je_auflage
            zeile["brikett_auflagen"] = zeile.get("brikett_auflagen", 0) + vorzeichen
            zeile["brikett_kg"] = max(zeile.get("brikett_kg", 0.0) + vorzeichen * kg, 0.0)
            preis = 0.0 if k.brikett_eur_je_kg is None else kg * k.brikett_eur_je_kg
            zeile["brikett_eur"] = max(zeile.get("brikett_eur", 0.0) + vorzeichen * preis, 0.0)
            waerme = wirtschaft.nutzwaerme_aus_holz(kg, k.brikett_heizwert, k.holz_nutzungsgrad)
        elif k.kg_je_auflage is None:
            if vorzeichen > 0:
                zeile["ohne_menge"] = True
            return
        else:
            kg = k.kg_je_auflage
            zeile["holz_kg"] = max(zeile["holz_kg"] + vorzeichen * kg, 0.0)
            preis = 0.0 if k.holz_eur_je_kg is None else kg * k.holz_eur_je_kg
            zeile["holz_eur"] = max(zeile["holz_eur"] + vorzeichen * preis, 0.0)
            waerme = wirtschaft.nutzwaerme_aus_holz(kg, k.holz_heizwert, k.holz_nutzungsgrad)
        zeile["waerme_holz_kwh"] = max(zeile["waerme_holz_kwh"] + vorzeichen * waerme, 0.0)

    def tick(self, jetzt: float, messung: Messung, profil: Anlagenprofil) -> None:
        """Ein Takt: Zähler lesen, Zeit und Außentemperatur erfassen, den Tag vorläufig bewerten."""
        k = self.konfiguration(profil)
        tag = _tag(jetzt)
        vorher = self.zaehler.get("waerme")
        if vorher is not None and messung.waerme_quelle and vorher.get("quelle") not in (None, messung.waerme_quelle):
            del self.zaehler["waerme"]      # Ein anderer Zähler: Sein Stand ist kein Zuwachs
            vorher = None
        delta, luecke = self._delta("waerme", messung.waerme_kwh, jetzt)
        if messung.waerme_kwh is not None and messung.waerme_quelle:
            self.zaehler["waerme"]["quelle"] = messung.waerme_quelle
        if luecke and vorher is not None and (alt := self.tage.get(_tag(vorher["zeit"]))) is not None and not alt.get("final"):
            alt["waerme_luecke"] = True     # vor dem Abschließen: Dem alten Tag fehlt sein Ende
        self._abschliessen(k, tag)
        zeile = self._zeile(tag, k)
        dt = 0.0 if self.letzte_zeit is None else min(max(jetzt - self.letzte_zeit, 0.0), MAX_TAKT_S)
        self.letzte_zeit = jetzt
        zeile["s"] += dt
        if messung.t_aussen is not None and dt > 0:
            zeile["t_summe"] += messung.t_aussen * dt
            zeile["t_s"] += dt
        if messung.waerme_kwh is not None:
            zeile["waerme_s"] += dt
        if luecke:
            zeile["waerme_luecke"] = True
        if delta is not None:
            zeile["waerme_zaehler_kwh"] = (zeile["waerme_zaehler_kwh"] or 0.0) + delta
        w = self.holz["wiegung"]
        if w is not None and w["ungueltig"] is None:
            if delta is not None:
                w["kwh"] += delta
            elif messung.waerme_kwh is not None and (vorher is None or messung.waerme_kwh != vorher["stand"]):
                # Stand der Zähler in der Pause still, fehlt keine Wärme.
                self._wiegung_ungueltig("Der Wärmezähler wurde neu zugewiesen." if vorher is None
                                        else "Der Wärmezähler ist zurückgesprungen." if messung.waerme_kwh < vorher["stand"]
                                        else "Über Mitternacht fehlt ein Stück Zählung.")
        deltas = [d for key, stand in messung.energie_kwh.items() if (d := self._delta(f"energie:{key}", stand, jetzt)[0]) is not None]
        if deltas:
            zeile["verbrauch_kwh"] = (zeile["verbrauch_kwh"] or 0.0) + sum(deltas)
        self._vorlaeufig(tag, k)
        self.sichern()

    def _delta(self, schluessel: str, stand: Optional[float], jetzt: float) -> tuple[Optional[float], bool]:
        """(Zuwachs seit dem letzten gültigen Stand, Lücke). Ohne Wert oder bei neuem Bezug ist der Zuwachs None.

        Lücke heißt: Den Tagen fehlt Energie, die der Zähler gezählt hat. Das ist so nach einer langen
        Pause über Mitternacht, in der sich der Stand bewegt hat.
        """
        if stand is None:
            return None, False
        alt = self.zaehler.get(schluessel)
        self.zaehler[schluessel] = {"stand": stand, "zeit": jetzt}
        if alt is None or stand < alt["stand"]:
            return None, False
        if jetzt - alt["zeit"] > MAX_LUECKE_S and _tag(alt["zeit"]) != _tag(jetzt):
            return None, stand != alt["stand"]
        return stand - alt["stand"], False

    def verwaiste_zaehler_entfernen(self, aktiv: set[str]) -> None:
        """Ein Zähler, der nicht mehr zugewiesen ist, beginnt bei erneuter Zuweisung neu."""
        for schluessel in [s for s in self.zaehler if s not in aktiv]:
            del self.zaehler[schluessel]

    # ---- Auswertung -------------------------------------------------------

    def zeilen(self, profil: Anlagenprofil, bis: Optional[str] = None) -> list[dict]:
        """Tage aufsteigend, jede Zeile mit Datum. Der heutige Tag ist vorläufig bewertet."""
        k = self.konfiguration(profil)
        self._abschliessen(k, bis or _tag(self._uhr()))
        return [{"tag": tag, **zeile} for tag, zeile in sorted(self.tage.items())]

    def amortisation(self, profil: Anlagenprofil) -> dict:
        return wirtschaft.amortisation(self.zeilen(profil), self.saldo, self.wert("investition"), self.wert("jahreswaerme_kwh"),
                                       self.wert("laufende_kosten_jahr") or 0.0)

    def referenz_vorschlag(self, profil: Anlagenprofil) -> wirtschaft.ReferenzVorschlag:
        """Aus eigenen, vollständig erfassten Tagen ohne Feuer."""
        tage = []
        for zeile in self.zeilen(profil):
            t = wirtschaft.mittel_t_aussen(zeile)
            if (zeile["final"] and (zeile.get("kaminwaerme_kwh") or 0.0) < wirtschaft.KAMINTAG_KWH and t is not None
                    and zeile.get("verbrauch_kwh") is not None and zeile.get("s", 0.0) >= wirtschaft.ABDECKUNG_VOLLER_TAG_S):
                tage.append((t, zeile["verbrauch_kwh"]))
        return wirtschaft.referenz_lernen(tage)

    def referenz_uebernehmen(self, profil: Anlagenprofil) -> wirtschaft.ReferenzVorschlag:
        vorschlag = self.referenz_vorschlag(profil)
        if not vorschlag.ok:
            raise EinstellungsFehler("Es liegt kein gültiger Vorschlag vor. " + vorschlag.grund)
        self.einstellungen_setzen({"referenz_a": vorschlag.a, "referenz_b": vorschlag.b, "referenz_sockel": vorschlag.sockel})
        return vorschlag


def _tag(zeit: float) -> str:
    return datetime.fromtimestamp(zeit).date().isoformat()


def _tagesende(tag: str) -> float:
    return (datetime.fromisoformat(tag) + timedelta(days=1)).timestamp()


def _datum(text: str) -> Optional[date]:
    try:
        return date.fromisoformat(text)
    except (TypeError, ValueError):
        return None

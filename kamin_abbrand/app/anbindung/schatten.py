"""Ausgabe der App: Schattensensoren in HA. Der Verlauf auf der Platte steht in verlauf.py."""
from __future__ import annotations

import asyncio
import logging
from datetime import datetime
from typing import Any, Awaitable, Callable, Optional

import aiohttp

from anbindung.verlauf import Verlauf  # noqa: F401  (bisheriger Importweg)
from kern.typen import NEU, PARITAET, Ergebnis

log = logging.getLogger(__name__)

SCHREIB_INTERVALL_S = 60.0

STATUS_ID = "sensor.kamin_app_status"
STATUS_START = "start"
STATUS_WARTET = "wartet"
STATUS_OK = "ok"
STATUS_FEHLER = "fehler"
STATUS_GESTOPPT = "gestoppt"

_KUERZEL = {PARITAET: "p", NEU: "n"}
_NAME = {PARITAET: "Parität", NEU: "Neu"}

Schreiber = Callable[[str, str, Optional[dict]], Awaitable[None]]


class Schatten:
    """Schreibt nur bei Änderung oder wenn der letzte Schreibvorgang 60 s zurückliegt."""

    def __init__(self, schreiber: Schreiber, intervall_s: float = SCHREIB_INTERVALL_S) -> None:
        self._schreiber = schreiber
        self._intervall_s = intervall_s
        self._geschrieben: dict[str, tuple[str, float]] = {}

    def vergessen(self) -> None:
        """Nach einem Neustart von HA fehlen die Zustände, also alles neu schreiben."""
        self._geschrieben.clear()

    async def _setzen(self, eid: str, wert: str, attribute: dict, jetzt: float) -> None:
        letzter = self._geschrieben.get(eid)
        if letzter and letzter[0] == wert and jetzt - letzter[1] < self._intervall_s:
            return
        try:
            await self._schreiber(eid, wert, attribute)
        except (aiohttp.ClientError, OSError, asyncio.TimeoutError) as fehler:
            # Kein Eintrag im Merker: Der nächste Lauf versucht es erneut.
            log.warning("%s nicht geschrieben: %r", eid, fehler)
            return
        self._geschrieben[eid] = (wert, jetzt)

    async def ergebnis(self, regelstand: str, ergebnis: Ergebnis, jetzt: float) -> None:
        kuerzel, name = _KUERZEL[regelstand], _NAME[regelstand]
        zustand = ergebnis.zustand
        werte: tuple[tuple[str, str, dict], ...] = (
            ("phase", zustand.phase, {"icon": "mdi:fireplace"}),
            ("klappe_soll", str(ergebnis.klappe), {"unit_of_measurement": "%"}),
            ("i_anteil", f"{zustand.i_anteil:.2f}", {"unit_of_measurement": "%"}),
            ("signal", ergebnis.signal, {}),
        )
        await asyncio.gather(*(
            self._setzen(
                f"sensor.kamin_app_{kuerzel}_{feld}", wert,
                {"friendly_name": f"Kamin App {name} {feld}", **attribute}, jetzt,
            )
            for feld, wert, attribute in werte
        ))

    async def ruht(self, regelstand: str, jetzt: float) -> None:
        """Der Regelstand rechnet gerade nicht. Der letzte Wert stünde sonst bis zum Neustart von HA da."""
        kuerzel, name = _KUERZEL[regelstand], _NAME[regelstand]
        for feld in ("phase", "klappe_soll", "i_anteil", "signal"):
            await self._setzen(f"sensor.kamin_app_{kuerzel}_{feld}", "unavailable",
                               {"friendly_name": f"Kamin App {name} {feld}"}, jetzt)

    async def reinigung(self, status: Any, letzte_reinigung: Optional[float], jetzt: float) -> None:
        """ok/faellig, bei luftgeführtem Ofen oder Intervall 0 aus."""
        wert = "aus" if not status.aktiv else ("faellig" if status.faellig else "ok")
        attribute: dict[str, Any] = {"friendly_name": "Kamin App Wärmetauscher reinigen", "icon": "mdi:broom"}
        if status.aktiv:
            attribute |= {
                "reststunden": round(status.rest_h, 1), "intervall_stunden": status.intervall_h,
                "gefahrene_stunden": round(status.gefahren_h, 1),
                "letzte_reinigung": (datetime.fromtimestamp(letzte_reinigung).astimezone().isoformat(timespec="seconds")
                                     if letzte_reinigung else None),
            }
        await self._setzen("sensor.kamin_app_wt_reinigung", wert, attribute, jetzt)
        # Eigener Sensor für die Restlaufzeit: Ein Zahlenwert lässt sich in Home Assistant anzeigen und auswerten.
        await self._setzen("sensor.kamin_app_wt_reinigung_rest", f"{status.rest_h:.1f}" if status.aktiv else "unknown", {
            "friendly_name": "Kamin App Wärmetauscher Restlaufzeit", "icon": "mdi:timer-sand", "unit_of_measurement": "h",
            "device_class": "duration", "state_class": "measurement"}, jetzt)

    async def wasser(self, ergebnis: Any, jetzt: float) -> None:
        """ok/hinweis/warnung/alarm, bei luftgeführtem Ofen „aus“. Die Texte stehen als Attribut."""
        attribute: dict[str, Any] = {"friendly_name": "Kamin App Wasser Status", "icon": "mdi:water-thermometer"}
        if ergebnis is not None:
            attribute["texte"] = ergebnis.texte
        await self._setzen("sensor.kamin_app_wasser_status", "aus" if ergebnis is None else ergebnis.stufe, attribute, jetzt)

    async def amortisation(self, daten: Optional[dict], jetzt: float) -> None:
        """Prozent der Investition, die der Ofen eingespielt hat. Netto, Rest und Art als Attribute."""
        if daten is None:
            return
        prozent = daten.get("prozent")
        attribute: dict[str, Any] = {
            "friendly_name": "Kamin App Amortisation", "icon": "mdi:cash-check", "unit_of_measurement": "%",
            "status": daten["status"], "art": daten["art"], "netto": _runden(daten.get("netto_eur")),
            "rest": _runden(daten.get("rest_eur")), "prognose_jahre": _runden(daten.get("prognose_jahre"), 1),
            "waehrung": daten.get("waehrung")}
        await self._setzen("sensor.kamin_app_amortisation", "unknown" if prozent is None else f"{prozent:.1f}", attribute, jetzt)

    async def status(self, wert: str, jetzt: float, **attribute: Any) -> None:
        await self._setzen(
            STATUS_ID, wert, {"friendly_name": "Kamin App Status", **attribute}, jetzt
        )


def _runden(wert: Optional[float], stellen: int = 2) -> Optional[float]:
    return None if wert is None else round(wert, stellen)

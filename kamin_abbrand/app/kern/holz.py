"""Holz aus der Wasserwärme: Heizwert, Gewicht je Raummeter und die Rückrechnung der Menge. Rein, ohne HA, Uhr und I/O.

Quelle der Stoffwerte: LWF-Merkblatt 12 (2024).
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

LAUB_HU0, NADEL_HU0 = 5.0, 5.2      # kWh/kg trocken
VERDAMPFUNG = 0.68                  # kWh je kg Wasser im Holz
FEUCHTE_VORGABE = 18.0              # % Holzfeuchte (u), so zeigen es Messgeräte an
FEUCHTE_MAX_ERLAUBT = 25.0          # darüber warnt die Seite (1. BImSchV)

# Prüfgrenzen der Wiegung
WIEGEN_MIN_KG, WIEGEN_MAX_KG = 5.0, 5000.0
WIEGEN_MIN_KWH = 8.0
ANTEIL_MIN, ANTEIL_MAX = 0.20, 0.80


@dataclass(frozen=True)
class Holzart:
    titel: str
    hu0: float
    raumdichte: Optional[float] = None      # kg Trockenmasse je Festmeter, None: Mischung


ARTEN: dict[str, Holzart] = {
    "buche": Holzart("Buche, Esche, Ahorn, Hainbuche", LAUB_HU0, 558.0),
    "eiche": Holzart("Eiche", LAUB_HU0, 571.0),
    "birke": Holzart("Birke", LAUB_HU0, 526.0),
    "pappel": Holzart("Pappel", LAUB_HU0, 353.0),
    "kiefer": Holzart("Kiefer", NADEL_HU0, 431.0),
    "fichte": Holzart("Fichte", NADEL_HU0, 379.0),
    "laub": Holzart("Laubholz gemischt", LAUB_HU0),
    "nadel": Holzart("Nadelholz gemischt", NADEL_HU0),
}


def wassergehalt(feuchte: float) -> float:
    """w = u / (100 + u) als Bruch."""
    return feuchte / (100.0 + feuchte)


def heizwert(art: str, feuchte: Optional[float] = None) -> float:
    """Hu in kWh/kg des feuchten Holzes."""
    w = wassergehalt(FEUCHTE_VORGABE if feuchte is None else feuchte)
    return ARTEN[art].hu0 * (1.0 - w) - VERDAMPFUNG * w


def kg_je_rm(art: str, feuchte: Optional[float] = None) -> Optional[float]:
    """Gewicht je Raummeter, None bei Mischungen ohne Raumdichte."""
    dichte = ARTEN[art].raumdichte
    if dichte is None:
        return None
    return 0.7 * dichte / (1.0 - wassergehalt(FEUCHTE_VORGABE if feuchte is None else feuchte))


def wasseranteil_vorgabe(nutzungsgrad: float, raum_wasser: float) -> float:
    """Anteil der Holzenergie, der im Wasser ankommt."""
    return nutzungsgrad / (1.0 + raum_wasser)


def holz_kg(qw_kwh: float, brikett_kg: float, brikett_heizwert: float, hu: float, anteil: float) -> Optional[float]:
    """Holzmenge aus der Wasserwärme. Die Wärme der Briketts geht vorher ab."""
    je_kg = hu * anteil
    if je_kg <= 0:
        return None
    return max(qw_kwh - brikett_kg * brikett_heizwert * anteil, 0.0) / je_kg


def wiegung_anteil(qw_kwh: float, kg: float, hu: float) -> Optional[float]:
    """Wasseranteil aus gewogenem Holz. Der Heizwert steckt mit drin."""
    return qw_kwh / (kg * hu) if kg > 0 and hu > 0 else None

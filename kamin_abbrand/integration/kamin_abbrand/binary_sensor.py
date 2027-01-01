"""Zustände."""
from __future__ import annotations

from homeassistant.components.binary_sensor import BinarySensorDeviceClass, BinarySensorEntity

from .koordinator import KaminEntitaet

_LISTE = (
    ("tuer_offen", "Tür offen", BinarySensorDeviceClass.DOOR),
    ("feuer", "Feuer", BinarySensorDeviceClass.HEAT),
    ("stoerung", "Störung", BinarySensorDeviceClass.PROBLEM),
    ("nachlegen_empfohlen", "Nachlegen empfohlen", None),
    ("fuehler_stumm", "Fühler stumm", BinarySensorDeviceClass.PROBLEM),
    ("beobachtung", "Nur Anzeige", None),
    ("ausgaenge_zugewiesen", "Ausgänge zugewiesen", None),
)


async def async_setup_entry(hass, entry, async_add_entities) -> None:
    async_add_entities([KaminBinaer(entry.runtime_data, *e) for e in _LISTE] + [BrikettsImFeuer(entry.runtime_data)])


class KaminBinaer(KaminEntitaet, BinarySensorEntity):
    def __init__(self, k, schluessel, name, klasse) -> None:
        super().__init__(k, schluessel, name)
        self._attr_device_class = klasse

    @property
    def is_on(self):
        return self.coordinator.data.get(self.schluessel)


class BrikettsImFeuer(KaminEntitaet, BinarySensorEntity):
    """An, sobald die Briketts als eingelegt gelten. Nur vorgemerkt zählt noch nicht."""
    _attr_icon = "mdi:fire"

    def __init__(self, k) -> None:
        super().__init__(k, "briketts_im_feuer", "Briketts im Feuer")

    @property
    def available(self) -> bool:
        return super().available and isinstance(self.coordinator.data.get("zugabe"), dict)

    @property
    def is_on(self):
        zugabe = self.coordinator.data.get("zugabe") or {}
        return bool(zugabe.get("aktiv") and zugabe.get("drin"))

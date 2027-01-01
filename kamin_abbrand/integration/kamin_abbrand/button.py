"""Knöpfe. Die App nennt den Grund, wenn einer gerade gesperrt ist."""
from __future__ import annotations

from homeassistant.components.button import ButtonEntity

from .koordinator import KaminEntitaet

_LISTE = (("autotune_verlauf", "Auto-Tune aus Verlauf"), ("autotune_aktiv", "Auto-Tune aktiv"), ("fuehler_neustart", "Fühler-Neustart"),
          ("quittieren", "Fehler quittieren"), ("briketts_dazu", "Briketts zur Glut dazulegen"))


async def async_setup_entry(hass, entry, async_add_entities) -> None:
    async_add_entities(KaminKnopf(entry.runtime_data, *e) for e in _LISTE)


# Knöpfe, die es erst gibt, wenn die App den passenden Wert meldet (ältere Apps kennen den Befehl nicht).
_BRAUCHT = {"briketts_dazu": "zugabe"}


class KaminKnopf(KaminEntitaet, ButtonEntity):
    @property
    def available(self) -> bool:
        schluessel = _BRAUCHT.get(self.schluessel)
        return super().available and (schluessel is None or schluessel in self.coordinator.data)

    async def async_press(self) -> None:
        await self.coordinator.befehl(self.schluessel)

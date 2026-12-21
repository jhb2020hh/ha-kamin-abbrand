"""Lernen aus dem Maximum in der App: steht im Verlauf, berührt die Klappe nie."""
import asyncio

import pytest

from anbindung.verlauf_format import entfalten, lesen
from fake_ha import FakeHa, warte_auf
from kern import lernen
from kern.typen import NEU
from stub_kern import StubFabrik
from test_app import anlage_setzen, betriebs_app, gesicherter_zustand, klappenbefehle


def kaputt(*args, **kwargs):
    raise RuntimeError("absichtlich")


@pytest.mark.parametrize("fehler", [False, True])
def test_klappe_wird_mit_und_trotz_lernen_gestellt(tmp_path, monkeypatch, fehler):
    if fehler:
        monkeypatch.setattr(lernen, "beobachten", kaputt)

    async def ablauf():
        async with FakeHa() as ha:
            anlage_setzen(ha)
            gesicherter_zustand(tmp_path, 10)
            fabrik = StubFabrik()
            async with betriebs_app(ha, tmp_path, fabrik) as app:
                await warte_auf(lambda: len(klappenbefehle(ha)) >= 2)
                assert app.im_betrieb and app.stoerung is None
                assert klappenbefehle(ha)[-1][1]["position"] == app.letzte[NEU][0].klappe
                assert any("Lernen fehlgeschlagen" in m["text"] for m in app.meldungen) == fehler

    asyncio.run(ablauf())


def test_gelernte_werte_stehen_nur_bei_neu_im_verlauf(tmp_path):
    async def ablauf():
        async with FakeHa() as ha:
            anlage_setzen(ha)
            gesicherter_zustand(tmp_path, 10)
            async with betriebs_app(ha, tmp_path, StubFabrik()) as app:
                app.lernstand = lernen.Lernstand(seit=1.0, spitze=201.5, ziel=183.4)
                vorher = len(klappenbefehle(ha))
                await warte_auf(lambda: len(klappenbefehle(ha)) >= vorher + 2)      # geschrieben wird beim Beenden

    asyncio.run(ablauf())
    zeilen = [entfalten(lesen(t)) for p in tmp_path.glob("verlauf-*.jsonl") for t in p.read_text().splitlines()]
    mit = [z for z in zeilen if "lern_ziel" in (z.get("anzeige") or {})]
    assert mit and all(z["regelstand"] == NEU for z in mit)
    assert mit[0]["anzeige"]["lern_ziel"] == 183.4

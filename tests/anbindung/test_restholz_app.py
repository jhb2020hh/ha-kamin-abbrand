"""„Holz liegt noch drin“ und das Ziel je Auflage in der App: Knopf, Speichern, Neustart, Enden."""
import asyncio
import json

import pytest

from anbindung import ansicht
from anbindung.einstellungen import EinstellungsFehler, Speicher
from anbindung.verlauf_format import entfalten, lesen
from fake_ha import FakeHa, warte_auf
from kern import auflage, lernen
from kern.typen import ABBRAND, ANHEIZEN, NEU, PARITAET, STANDBY, TUER_OFFEN, Ergebnis
from test_app import anlage_setzen, betrieb_speicher, betriebs_app, gesicherter_zustand
from testdaten import ENTITAETEN as E


class Skript:
    """Meldet, was die Prüfung in `lage` vorgibt."""
    def __init__(self, zustand, regelstand, lage):
        self.zustand, self.regelstand, self.lage, self.laeufe = zustand, regelstand, lage, []

    def schritt(self, eingaben):
        self.laeufe.append(eingaben)
        self.zustand.phase = self.lage["phase"]
        return Ergebnis(zustand=self.zustand, klappe=50, uebergang=self.lage.get("uebergang"),
                        ziel=self.lage.get("ziel") if self.regelstand == NEU else None)


def fabrik(lage, gebaut=None):
    def bauen(parameter, zustand, regelstand, takt_s):
        s = Skript(zustand, regelstand, lage)
        if gebaut is not None:
            gebaut[regelstand] = s
        return s
    return bauen


def lauf_mit(pruefung, tmp_path, lage=None, modus="betrieb", abgas="165"):
    lage = {"phase": ABBRAND} if lage is None else lage
    gebaut = {}

    async def ablauf():
        async with FakeHa() as ha:
            anlage_setzen(ha, abgas)
            gesicherter_zustand(tmp_path, 10)
            async with betriebs_app(ha, tmp_path, fabrik(lage, gebaut),
                                    speicher=betrieb_speicher(tmp_path, modus)) as app:
                await warte_auf(lambda: NEU in gebaut and gebaut[NEU].laeufe)
                await pruefung(app, ha, gebaut, lage)

    asyncio.run(ablauf())


async def laeufe(gebaut, anzahl=3):
    ziel = len(gebaut[NEU].laeufe) + anzahl
    await warte_auf(lambda: len(gebaut[NEU].laeufe) >= ziel)


def aenderungen(tmp_path):
    pfad = tmp_path / "aenderungen.jsonl"
    zeilen = pfad.read_text().splitlines() if pfad.exists() else []
    return [(z["alt"], z["neu"]) for z in map(json.loads, zeilen) if z["was"] == "restholz"]


def test_merker_wird_gespeichert_und_alte_einstellungen_laden(tmp_path):
    s = Speicher(tmp_path / "e.json")
    assert s.restholz is False
    s.restholz_setzen(True)
    assert Speicher(tmp_path / "e.json").restholz is True
    daten = json.loads((tmp_path / "e.json").read_text())
    del daten["restholz"]                       # Stand aus 0.7.2
    (tmp_path / "e.json").write_text(json.dumps(daten))
    assert Speicher(tmp_path / "e.json").restholz is False


def test_neue_parameter_haben_grenzen(tmp_path):
    s = Speicher(tmp_path / "e.json")
    for name, gut, schlecht in (("klappe_ausbrand", 45, 5), ("ausbrand_rate", 2, 0), ("glut_schliessdauer", 60, 500),
                                ("t_glut_schliessen", 110, 20), ("klappe_restholz", 70, 10),
                                ("ziel_je_auflage", 0, 0.5), ("klappe_nach_spitze", 70, 20)):
        assert s.parameter_setzen(name, gut) == gut
        with pytest.raises(EinstellungsFehler):
            s.parameter_setzen(name, schlecht)


def test_knopf_geht_an_den_kern_ueberlebt_den_neustart_und_steht_im_protokoll(tmp_path):
    async def p(app, ha, gebaut, lage):
        app.restholz_setzen(True)
        await laeufe(gebaut)
        assert gebaut[NEU].laeufe[-1].restholz is True
        assert all(not e.restholz for e in gebaut[PARITAET].laeufe)
        assert Speicher(tmp_path / "e.json").restholz is True

    lauf_mit(p, tmp_path)
    assert aenderungen(tmp_path) == [(False, True)]

    async def nach_neustart(app, ha, gebaut, lage):
        await laeufe(gebaut)
        assert app.restholz and gebaut[NEU].laeufe[-1].restholz is True
        app.restholz_setzen(False)
        await laeufe(gebaut)
        assert gebaut[NEU].laeufe[-1].restholz is False

    lauf_mit(nach_neustart, tmp_path)
    assert aenderungen(tmp_path) == [(False, True), (True, False)]
    zeilen = [entfalten(lesen(t)) for f in tmp_path.glob("verlauf-*.jsonl") for t in f.read_text().splitlines()]
    assert {z["eingaben"]["restholz"] for z in zeilen if z["regelstand"] == NEU} == {True, False}


def test_einschalten_nur_bei_eingeschalteter_regelung(tmp_path):
    async def p(app, ha, gebaut, lage):
        with pytest.raises(EinstellungsFehler):
            app.restholz_setzen(True)
        assert not app.restholz
        app.restholz_setzen(False)

    lauf_mit(p, tmp_path, modus="lauschen")


def test_endet_beim_uebergang_vom_anheizen_in_den_abbrand(tmp_path):
    async def p(app, ha, gebaut, lage):
        app.restholz_setzen(True)
        await laeufe(gebaut)
        assert app.restholz
        lage["uebergang"] = (ANHEIZEN, ABBRAND)
        await warte_auf(lambda: not app.restholz)

    lauf_mit(p, tmp_path)


def test_endet_mit_der_naechsten_auflage(tmp_path, monkeypatch):
    belege = []
    monkeypatch.setattr(auflage, "schritt", lambda *a, **k: belege.pop() if belege else None)

    async def p(app, ha, gebaut, lage):
        app.restholz_setzen(True)
        await laeufe(gebaut)
        assert app.restholz
        belege.append(auflage.TEMPERATUR)
        await warte_auf(lambda: not app.restholz)

    lauf_mit(p, tmp_path)


def test_endet_im_standby_erst_wenn_der_ofen_kalt_ist(tmp_path):
    async def p(app, ha, gebaut, lage):
        app.restholz_setzen(True)
        await laeufe(gebaut)
        assert app.restholz                             # Standby, aber noch 165 °C
        await ha.aendern(E.abgas, "30")
        await warte_auf(lambda: not app.restholz)

    lauf_mit(p, tmp_path, lage={"phase": STANDBY})


def test_tuer_allein_beendet_nicht(tmp_path):
    async def p(app, ha, gebaut, lage):
        app.restholz_setzen(True)
        lage["phase"] = TUER_OFFEN
        await ha.aendern(E.tuer, "on")
        await laeufe(gebaut, 5)
        await ha.aendern(E.tuer, "off")
        await laeufe(gebaut, 5)
        assert app.restholz

    lauf_mit(p, tmp_path)


def test_ziel_der_auflage_kommt_aus_dem_lernstand_und_steht_im_verlauf(tmp_path):
    async def p(app, ha, gebaut, lage):
        await laeufe(gebaut)
        assert gebaut[NEU].laeufe[-1].ziel_auflage is None
        assert gebaut[NEU].laeufe[-1].spitze_vorbei is False
        app.lernstand = lernen.Lernstand(seit=1.0, spitze=201.5, spitze_vorbei=True, ziel=183.35)
        await laeufe(gebaut)
        assert gebaut[NEU].laeufe[-1].ziel_auflage == 183.35
        assert gebaut[NEU].laeufe[-1].spitze_vorbei is True
        assert not any(e.spitze_vorbei for e in gebaut[PARITAET].laeufe)
        assert all(e.ziel_auflage is None for e in gebaut[PARITAET].laeufe)

    lauf_mit(p, tmp_path, lage={"phase": ABBRAND, "ziel": 183.35})
    zeilen = [entfalten(lesen(t)) for f in tmp_path.glob("verlauf-*.jsonl") for t in f.read_text().splitlines()]
    assert any(z["anzeige"]["ziel"] == 183.35 for z in zeilen if z["regelstand"] == NEU)


def test_status_zeigt_das_wirksame_ziel_neben_dem_eingestellten(tmp_path):
    async def p(app, ha, gebaut, lage):
        await laeufe(gebaut)
        s = ansicht.status(app)
        assert s["ziel_wirksam"] == 183.4 and s["ziel"] == app.parameter_neu.t_ziel != 183.4

    lauf_mit(p, tmp_path, lage={"phase": ABBRAND, "ziel": 183.4})

"""Briketts zur Glut dazulegen in der App (Knopf, API, Buchung, Neustart) und die zugehörigen Fehlerbehebungen."""
import asyncio
import json
import time
from datetime import date

import pytest

from anbindung import ansicht, verlauf
from anbindung.ableitung import Ableitung
from anbindung.buchfuehrung import Buchfuehrung
from anbindung.einstellungen import EinstellungsFehler, Speicher
from anbindung.ha_client import VerbindungWeg
from anbindung.main import App, steuerung_aus_kern
from fake_ha import TOKEN, FakeHa, warte_auf
from kern import auflage
from kern.typen import ABBRAND, AUSBRAND, BRIKETTS, GLUT, HOLZ, NEU, TUER_OFFEN
from test_app import anlage_setzen, betrieb_speicher, betriebs_app, gesicherter_zustand
from test_web import bereit_machen, einschalten, mit_web
from testdaten import ENTITAETEN as E


def mit_app(pruefung, tmp_path, vorbereiten=None, zustand=True, abgas="230"):
    async def ablauf():
        async with FakeHa() as ha:
            anlage_setzen(ha, abgas)
            if zustand:
                gesicherter_zustand(tmp_path, 10)
            speicher = betrieb_speicher(tmp_path)
            if vorbereiten:
                vorbereiten(speicher)
            async with betriebs_app(ha, tmp_path, steuerung_aus_kern, speicher=speicher) as app:
                await warte_auf(lambda: NEU in app.letzte and app.im_betrieb)
                await pruefung(app, ha)

    asyncio.run(ablauf())


def phase(app):
    return app.steuerungen[NEU].zustand.phase


async def tuer(app, ha, offen):
    await ha.aendern(E.tuer, "on" if offen else "off")
    await warte_auf(lambda: (phase(app) == TUER_OFFEN) is offen)
    await asyncio.sleep(0.05)      # der Verlauf hält Zeilen nur in 10-ms-Schritten auseinander


def heute(app):
    return app.buchfuehrung.tage.get(date.today().isoformat(), {})


def test_knopf_tuer_buchung_marke_und_neustart(tmp_path):
    async def p(app, ha):
        seit = app.steuerungen[NEU].zustand.phase_seit
        app.briketts_dazu(True)
        assert app.speicher.zugabe["aktiv"] and not app.speicher.zugabe["drin"]
        s = ansicht.status(app)["zugabe"]
        assert s["moeglich"] and s["aktiv"] and not s["drin"] and s["scharf_bis"] > time.time() and s["klappe"] == 25
        await tuer(app, ha, True)
        await tuer(app, ha, False)
        await warte_auf(lambda: heute(app).get("auflagen") == 1)
        z = app.steuerungen[NEU].zustand
        assert z.phase == ABBRAND and z.phase_seit == seit and z.zugabe_drin
        zeile = heute(app)
        assert zeile["brikett_auflagen"] == 1 and zeile["brikett_kg"] == pytest.approx(1.06) and zeile["holz_kg"] == 0
        s = ansicht.status(app)["zugabe"]
        assert s["drin"] and s["scharf_bis"] is None and s["seit"] == z.zugabe_zu
        with pytest.raises(EinstellungsFehler, match="Kohlenmonoxid"):
            app.briketts_dazu(False)
        await asyncio.sleep(0.1)
        assert heute(app)["auflagen"] == 1

    mit_app(p, tmp_path)
    assert Speicher(tmp_path / "e.json").zugabe["drin"] is True
    # Direkt aus der Datei: Beim Lesen fallen Zeilen aus denselben 10 ms zusammen, im 20-ms-Takt des Tests möglich.
    marken = [zeile["x"]["auflage_art"] for datei in tmp_path.glob("verlauf-*.jsonl")
              for zeile in map(json.loads, datei.read_text().splitlines()) if "auflage_um" in zeile.get("x", {})]
    assert marken == ["briketts"]

    async def nach_neustart(app, ha):
        assert ansicht.status(app)["zugabe"]["drin"] and app.steuerungen[NEU].zustand.zugabe_aktiv
        await asyncio.sleep(0.1)
        assert heute(app)["auflagen"] == 1

    mit_app(nach_neustart, tmp_path, zustand=False)


def test_angekuendigt_ueberlebt_den_neustart_ohne_gesicherten_zustand(tmp_path):
    async def p(app, ha):
        app.briketts_dazu(True)
        await asyncio.sleep(0.05)
    mit_app(p, tmp_path)

    async def nach_neustart(app, ha):
        z = app.steuerungen[NEU].zustand
        await warte_auf(lambda: z.zugabe_aktiv and not z.zugabe_drin and z.zugabe_scharf_bis is not None)
    mit_app(nach_neustart, tmp_path)


def test_nachtraeglich_bucht_holz_um_statt_zweimal(tmp_path):
    async def p(app, ha):
        await asyncio.sleep(0.05)
        await tuer(app, ha, True)
        await tuer(app, ha, False)
        await ha.aendern(E.abgas, "260")       # Holz war drin: Der Anstieg bucht die Auflage
        await warte_auf(lambda: heute(app).get("auflagen") == 1)
        assert heute(app)["brikett_auflagen"] == 0
        app.briketts_dazu(True)
        await warte_auf(lambda: heute(app).get("brikett_auflagen") == 1)
        assert heute(app)["auflagen"] == 1 and heute(app)["brikett_kg"] == pytest.approx(1.06)
        assert app.steuerungen[NEU].zustand.nachlegen_anzahl == 0
        # Brennstoff umstellen fasst die umgebuchte Auflage nicht noch einmal an.
        app.brennstoff_setzen(BRIKETTS)
        assert heute(app)["brikett_kg"] == pytest.approx(1.06)

    mit_app(p, tmp_path)


def test_abbrechen_und_ablehnungen(tmp_path):
    async def p(app, ha):
        app.briketts_dazu(True)
        app.briketts_dazu(False)
        assert not app.speicher.zugabe["aktiv"] and not app.steuerungen[NEU].zustand.zugabe_aktiv
        app.briketts_dazu(False)        # nichts angekündigt: nichts zu tun
        app.brennstoff_setzen(BRIKETTS)
        with pytest.raises(EinstellungsFehler, match="schon auf Briketts"):
            app.briketts_dazu(True)
        app.brennstoff_setzen(HOLZ)
        app.steuerungen[NEU].zustand.phase = GLUT
        with pytest.raises(EinstellungsFehler, match="brennt"):
            app.briketts_dazu(True)
        s = ansicht.status(app)["zugabe"]
        assert not s["moeglich"] and s["grund"]

    mit_app(p, tmp_path)


def test_restholz_endet_durch_die_zugabe_nicht_und_glut_satz(tmp_path):
    async def p(app, ha):
        app.restholz_setzen(True)
        app.briketts_dazu(True)
        await tuer(app, ha, True)
        await tuer(app, ha, False)
        await warte_auf(lambda: heute(app).get("auflagen") == 1)
        assert app.restholz
        app.steuerungen[NEU].zustand.phase = GLUT
        await warte_auf(lambda: app.letzte[NEU][0].zustand.phase == GLUT)
        assert ansicht.status(app)["satz"] == ansicht.ZUGABE_GLUT_TEXT

    mit_app(p, tmp_path)


def test_api_und_integration():
    async def p(ober, integ, app, ha, tmp):
        await bereit_machen(ober, app, ha)
        kopf = {"Authorization": f"Bearer {app.speicher.token}"}
        r = await ober.post("/api/briketts_dazu", json={"an": True})
        assert r.status == 409 and "Regelung der App eingeschaltet" in (await r.json())["fehler"]
        r = await integ.post("/integration/befehl", json={"name": "briketts_dazu"}, headers=kopf)
        assert r.status == 409
        assert (await integ.post("/integration/befehl", json={"name": "restholz", "wert": True},
                                 headers=kopf)).status == 409
        await einschalten(ober)
        app.speicher.tuerkontakt_setzen(True)      # sonst gilt das Drücken sofort als Einlegen
        await warte_auf(lambda: ansicht.status(app)["zugabe"]["moeglich"])
        for unsinn in ({"an": "ja"}, [1], {}):
            assert (await ober.post("/api/briketts_dazu", json=unsinn)).status == 400
        r = await ober.post("/api/briketts_dazu", json={"an": True})
        daten = await r.json()
        assert r.status == 200 and daten["ok"] and daten["zugabe"]["aktiv"]
        assert set(daten["zugabe"]) == {"moeglich", "grund", "aktiv", "drin", "scharf_bis", "seit", "klappe"}
        assert (await ober.post("/api/briketts_dazu", json={"an": False})).status == 200
        r = await integ.post("/integration/befehl", json={"name": "briketts_dazu"}, headers=kopf)
        assert r.status == 200 and app.speicher.zugabe["aktiv"]
        assert (await integ.post("/integration/befehl", json={"name": "restholz", "wert": "an"},
                                 headers=kopf)).status == 400
        assert (await integ.post("/integration/befehl", json={"name": "restholz", "wert": True},
                                 headers=kopf)).status == 200
        assert app.restholz
        zustand = await (await integ.get("/integration/zustand", headers=kopf)).json()
        assert zustand["zugabe"]["aktiv"] and zustand["restholz"] is True
        felder = (await (await ober.get("/api/wirtschaft")).json())["einstellungen"]
        namen = list(felder)
        assert namen.index("brikett_kg_zugabe") == namen.index("brikett_kg_je_auflage") + 1
        assert felder["brikett_kg_zugabe"]["vorgabe"] == 1.06
        senden = {"aktion": "einstellungen", "werte": {"brikett_kg_zugabe": 1.5}}
        assert (await ober.post("/api/wirtschaft", json=senden)).status == 200
        senden["werte"]["brikett_kg_zugabe"] = 0
        assert (await ober.post("/api/wirtschaft", json=senden)).status == 400
    mit_web(p)


# ---- Fehlerbehebungen ----------------------------------------------------

def test_takt_steht_nach_ruecksprung_der_uhr_nicht(monkeypatch):
    uhr = iter([1000.0, 1000.0, 100.0, 100.0])
    schlaf = []

    async def schlafen(s):
        schlaf.append(s)
        if len(schlaf) == 2:
            raise asyncio.CancelledError

    class Stumm:
        _takte = {NEU: 5.0}
        _uhr = staticmethod(lambda: next(uhr))
        _warteschlange = asyncio.Queue()

    monkeypatch.setattr(asyncio, "sleep", schlafen)
    with pytest.raises(asyncio.CancelledError):
        asyncio.run(App._takt(Stumm(), NEU))
    assert all(0 < s <= 5 for s in schlaf), schlaf


def test_ableitung_beginnt_nach_grossem_ruecksprung_neu():
    a = Ableitung()
    for i in range(5):
        a.abgas(10_000.0 + 10 * i, 100.0 + i)
    a.abgas(10_035.0, 999.0)             # kleiner Rücksprung: verworfen
    assert a.t_max_3min(10_040.0) == 104.0
    a.abgas(100.0, 50.0)
    a.abgas(160.0, 60.0)
    assert a.t_max_3min(160.0) == 60.0 and a.gradient(160.0) > 0


def test_unlesbare_einstellungen_werden_gesichert_und_gemeldet(tmp_path):
    (tmp_path / "e.json").write_text("{kaputt")
    s = Speicher(tmp_path / "e.json")
    assert (tmp_path / "e.defekt").read_text() == "{kaputt" and "e.defekt" in s.defekt_meldung
    s.speichern()
    assert (tmp_path / "e.defekt").read_text() == "{kaputt"
    assert Speicher(tmp_path / "e.json").defekt_meldung is None

    async def p(app, ha):
        assert any("nicht lesbar" in m["text"] for m in app.meldungen)

    async def ablauf():
        async with FakeHa() as ha:
            (tmp_path / "x.json").write_text("{kaputt")
            async with betriebs_app(ha, tmp_path, steuerung_aus_kern, speicher=Speicher(tmp_path / "x.json")) as app:
                await p(app, ha)
    asyncio.run(ablauf())


@pytest.mark.parametrize("alter, briketts", [(60, 1), (2400, 0)])
def test_brennstoffwechsel_bucht_nur_eine_junge_auflage_um(tmp_path, alter, briketts):
    async def p(app, ha):
        profil = app.speicher.anlagenprofil
        app.buchfuehrung.auflage(time.time(), 1, profil, HOLZ)
        app.auflage.letzte = time.time() - alter
        app.brennstoff_setzen(BRIKETTS)
        assert heute(app)["auflagen"] == 1 and heute(app)["brikett_auflagen"] == briketts
    mit_app(p, tmp_path)


def test_plus_von_hand_bucht_den_gewaehlten_brennstoff_und_klappe_manuell():
    async def p(ober, integ, app, ha, tmp):
        app.brennstoff_setzen(BRIKETTS)
        assert (await ober.post("/api/wirtschaft", json={"aktion": "auflage", "delta": 1})).status == 200
        assert heute(app)["brikett_auflagen"] == 1
        app.speicher.parameter_setzen("klappe_manuell", 70)
        status = ansicht.status(app)
        assert status["klappe_manuell"] == status["hand"]["klappe"] == 70
    mit_web(p)


def test_katalog_ohne_verbindung_antwortet_mit_klartext():
    async def p(ober, integ, app, ha, tmp):
        async def weg():
            raise VerbindungWeg("weg")
        app.client.hole_zustaende = weg
        r = await ober.get("/api/katalog")
        assert r.status == 503 and "Keine Verbindung" in (await r.json())["fehler"]
    mit_web(p)


def test_buchfuehrung_zugabe_ohne_holzbuchung_und_wiegung(tmp_path):
    from anbindung.anlagenprofil import Anlagenprofil
    b = Buchfuehrung(tmp_path / "w.json", time.time)
    profil = Anlagenprofil()
    b.holz["wiegung"] = {"seit": 0.0, "kwh": 0.0, "auflagen": 0, "ungueltig": None, "zaehler": None}
    b.zugabe(time.time(), profil)
    zeile = b.tage[date.today().isoformat()]
    assert zeile["auflagen"] == zeile["brikett_auflagen"] == 1 and zeile["brikett_kg"] == pytest.approx(1.06)
    assert zeile["holz_kg"] == 0 and "Briketts" in b.holz["wiegung"]["ungueltig"]


def test_zugabe_zaehlt_nie_als_holz():
    s = auflage.AuflageStand()
    from kern.typen import Parameter
    assert auflage.schritt(s, Parameter(), 1000.0, 150.0, False, AUSBRAND, None, False, zugabe="neu",
                           zugabe_um=990.0) == "briketts"
    assert s.holz_um == 990.0 and s.letzte is None and not s.erlaubt
    assert auflage.schritt(s, Parameter(), 1001.0, 150.0, False, AUSBRAND, None, False, zugabe="still") is None


def test_marke_ueberlebt_zwei_laeufe_zur_selben_zeit(monkeypatch):
    zeile = {"regelstand": "neu", "eingaben": {"jetzt": 1000.0}, "ergebnis": {"zustand": {"phase": "Abbrand"}}}
    mit = zeile | {"anzeige": {"auflage_um": 990.0, "auflage_art": "briketts"}}
    monkeypatch.setattr(verlauf, "lesen", json.loads)
    monkeypatch.setattr(verlauf, "entfalten", lambda roh: roh)
    zeilen = verlauf._tag_lesen([], [json.dumps(zeile), json.dumps(mit)], 0.0, 2000.0)
    assert len(zeilen) == 1 and zeilen[0]["anzeige"]["auflage_art"] == "briketts"

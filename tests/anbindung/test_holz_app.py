"""Holz aus Wärme in Buchführung und Schnittstelle: Wahl der Holzart, Wiegen, Buchung, Datei."""
import json

import pytest

from anbindung.buchfuehrung import Buchfuehrung, Messung
from anbindung.einstellungen import EinstellungsFehler
from kern.typen import BRIKETTS, HOLZ
from test_buchfuehrung import PROFIL, Uhr, zeit
from test_web import mit_web


@pytest.fixture
def buch(tmp_path):
    return Buchfuehrung(tmp_path / "wirtschaft.json", Uhr(zeit(9)))


def tick(b, jetzt, stand, profil=PROFIL):
    b._uhr.jetzt = jetzt
    b.tick(jetzt, Messung(stand), profil)


def heizen(b, tag=9, kwh=40.0, start=1000.0):
    """Jede Minute ab 10 Uhr ein Stand, zusammen `kwh`."""
    for i in range(11):
        tick(b, zeit(tag, 10, i), start + kwh * i / 10)


def neu_laden(b):
    b.sichern(True)
    return Buchfuehrung(b.pfad, b._uhr)


def wiegen(b, kwh=40.0, kg=20.0):
    b.holz["feuchte"], b.holz["art"] = None, None       # Heizwert 4,0 aus dem Profil
    tick(b, zeit(9, 10, 0), 1000.0)
    b.wiegung_starten(zeit(9, 10, 0))
    tick(b, zeit(9, 10, 1), 1000.0 + kwh)
    b.wiegung_beenden(kg, zeit(9, 10, 2), PROFIL)


def test_holzart_gilt_statt_anlage_und_ohne_holzart_bleibt_alles(buch):
    assert buch.wirksames_profil(PROFIL) is PROFIL and buch.konfiguration(PROFIL).holz_heizwert == 4.0
    buch.holz_setzen({"art": "buche", "feuchte": 18}, zeit(9), PROFIL)
    assert buch.konfiguration(PROFIL).holz_heizwert == pytest.approx(4.13, abs=0.01)
    assert buch.wirksames_profil(PROFIL).holz.kg_je_rm == pytest.approx(461, abs=1)
    assert PROFIL.holz.heizwert == 4.0 and PROFIL.holz.kg_je_rm is None
    buch.holz_setzen({"art": ""}, zeit(9), PROFIL)
    assert buch.holz["art"] is None and buch.holz["feuchte"] == 18


@pytest.mark.parametrize("werte", [{"art": "teak"}, {"art": []}, {"feuchte": 101}, {"feuchte": -1}, {"feuchte": True},
                                   {"quelle": "x"}, {"quelle": None}, {"x": 1}, None, {"art": "buche", "feuchte": "nass"}])
def test_holz_setzen_lehnt_ab_alles_oder_nichts(buch, werte):
    vorher = dict(buch.holz)
    with pytest.raises(EinstellungsFehler):
        buch.holz_setzen(werte, zeit(9), PROFIL)
    assert buch.holz == vorher


def test_wiegung_legt_den_anteil_fest_und_uebersteht_den_neustart(buch):
    tick(buch, zeit(9, 10, 0), 1000.0)
    buch.wiegung_starten(zeit(9, 10, 0))
    tick(buch, zeit(9, 10, 1), 1015.0)
    buch.auflage(zeit(9, 10, 2), 1, PROFIL)
    buch = neu_laden(buch)
    tick(buch, zeit(9, 10, 3), None)                    # unavailable stört nicht
    tick(buch, zeit(9, 10, 4), 1040.0)
    assert buch.holz["wiegung"]["kwh"] == pytest.approx(40) and buch.holz["wiegung"]["auflagen"] == 1
    buch.wiegung_beenden(20, zeit(9, 10, 5), PROFIL)
    assert buch.holz["wasseranteil"] == pytest.approx(0.5) and buch.holz["wiegung"] is None
    buch = neu_laden(buch)
    letzte = buch.holz["letzte_wiegung"]
    assert letzte["kg"] == 20 and letzte["auflagen"] == 1 and letzte["wasseranteil"] == pytest.approx(0.5)
    assert buch.konfiguration(PROFIL).wasseranteil == pytest.approx(0.5)
    buch.wiegung_verwerfen(zeit(9, 11), PROFIL)
    assert buch.holz["wasseranteil"] is None and buch.holz["letzte_wiegung"] is None


@pytest.mark.parametrize("kwh, kg, text", [(40, 4.9, "5 bis 5000"), (40, 5001, "5 bis 5000"), (40, None, "eingeben"),
                                           (40, "x", "Zahl"), (7.9, 5, "nötig"), (40, 100, "20 bis 80"), (40, 10, "20 bis 80")])
def test_wiegung_abgelehnt_laeuft_weiter_und_alter_wert_bleibt(buch, kwh, kg, text):
    buch.holz["wasseranteil"] = 0.4
    with pytest.raises(EinstellungsFehler, match=text):
        wiegen(buch, kwh, kg)
    assert buch.holz["wasseranteil"] == 0.4 and buch.holz["wiegung"]["ungueltig"] is None


def test_wiegung_starten_braucht_stand_und_keine_laufende(buch):
    with pytest.raises(EinstellungsFehler, match="Stand"):
        buch.wiegung_starten(zeit(9))
    tick(buch, zeit(9, 10, 0), 1.0)
    buch.wiegung_starten(zeit(9, 10, 0))
    with pytest.raises(EinstellungsFehler, match="schon"):
        buch.wiegung_starten(zeit(9))
    buch.wiegung_abbrechen()
    for fehler in (buch.wiegung_abbrechen, lambda: buch.wiegung_beenden(10, zeit(9), PROFIL)):
        with pytest.raises(EinstellungsFehler, match="keine"):
            fehler()


def ruecksprung(b):
    tick(b, zeit(9, 10, 1), 3.0)


def neuer_bezug(b):
    b.verwaiste_zaehler_entfernen(set())
    tick(b, zeit(9, 10, 1), 1001.0)


def mitternacht(b):
    tick(b, zeit(10, 8, 0), 1020.0)


def brikett(b):
    b.auflage(zeit(9, 10, 1), 1, PROFIL, BRIKETTS)


def umgebucht(b):
    b.auflage(zeit(9, 10, 1), 1, PROFIL, HOLZ)
    assert b.umbuchen(zeit(9, 10, 2), BRIKETTS, PROFIL)


def zugewiesen(b):
    b.wiegung_zaehler_pruefen("sensor.anderer")


@pytest.mark.parametrize("stoerung", [ruecksprung, neuer_bezug, mitternacht, brikett, umgebucht, zugewiesen])
def test_gestoerte_wiegung_laesst_sich_nur_abbrechen(buch, stoerung):
    buch.holz["wasseranteil"] = 0.4
    tick(buch, zeit(9, 10, 0), 1000.0)
    buch.wiegung_starten(zeit(9, 10, 0))
    stoerung(buch)
    buch = neu_laden(buch)
    assert buch.holz["wiegung"]["ungueltig"]
    with pytest.raises(EinstellungsFehler, match="abbrechen"):
        buch.wiegung_beenden(10, zeit(10, 9), PROFIL)
    buch.wiegung_abbrechen()
    assert buch.holz["wasseranteil"] == 0.4 and buch.holz["wiegung"] is None


def test_auflagen_der_wiegung_nie_unter_null(buch):
    tick(buch, zeit(9, 10, 0), 1.0)
    buch.auflage(zeit(9, 10, 0), 1, PROFIL)
    buch.wiegung_starten(zeit(9, 10, 0))
    buch.auflage(zeit(9, 10, 1), -1, PROFIL)
    assert buch.holz["wiegung"]["auflagen"] == 0


def test_umstellen_gilt_heute_und_nicht_frueher(buch):
    heizen(buch, 9)
    buch.auflage(zeit(9, 11), 1, PROFIL)
    heizen(buch, 10, start=1040.0)                       # schließt den 9. nach Auflagen ab
    buch.tage["2026-11-10"]["waerme_luecke"] = False     # der Testtag beginnt nach einer Pause über Mitternacht
    alt = dict(buch.tage["2026-11-09"])
    buch.holz_setzen({"quelle": "waerme"}, zeit(10, 11), PROFIL)
    heute = buch.tage["2026-11-10"]
    erwartet = heute["waerme_zaehler_kwh"] / (4.0 * 0.8 / 1.7)
    assert heute["holz_kg_kosten"] == pytest.approx(erwartet) and heute["holz_eur_kosten"] == pytest.approx(erwartet * 0.2)
    assert buch.tage["2026-11-09"] == alt and alt["holz_eur_kosten"] is None
    buch.holz_setzen({"quelle": "auflagen"}, zeit(10, 11, 1), PROFIL)
    assert heute["holz_kg_kosten"] is None and heute["holz_eur_kosten"] is None


def test_umstellen_vor_dem_ersten_takt_des_tages_laesst_gestern_stehen(buch):
    heizen(buch, 9)
    buch.holz_setzen({"quelle": "waerme"}, zeit(10, 0, 0), PROFIL)
    assert buch.tage["2026-11-09"]["final"] and buch.tage["2026-11-09"]["holz_eur_kosten"] is None


def test_alte_datei_ohne_holz(tmp_path):
    pfad = tmp_path / "wirtschaft.json"
    pfad.write_text(json.dumps({"version": 1, "tage": {"2026-11-08": {"auflagen": 2, "holz_eur": 2.0, "final": True}}}))
    b = Buchfuehrung(pfad, Uhr(zeit(9)))
    assert b.holz == {"art": None, "feuchte": None, "quelle": "auflagen", "wasseranteil": None, "wiegung": None,
                      "letzte_wiegung": None}
    assert b.amortisation(PROFIL)["holz_eur"] == 2.0


@pytest.mark.parametrize("roh", [
    5, "x", [], {"art": [], "feuchte": "18", "quelle": {}, "wasseranteil": 5, "wiegung": 3, "letzte_wiegung": []},
    {"art": "teak", "feuchte": True, "wasseranteil": 10 ** 400, "wiegung": {"seit": "x"}, "letzte_wiegung": {"kg": 1}}])
def test_kaputte_werte_werden_zur_vorgabe(tmp_path, roh):
    pfad = tmp_path / "wirtschaft.json"
    pfad.write_text(json.dumps({"holz": roh, "tage": {"2026-11-08": {"holz_eur_kosten": "viel", "final": True}}}))
    b = Buchfuehrung(pfad, Uhr(zeit(9)))
    assert set(b.holz.values()) == {None, "auflagen"}
    assert b.amortisation(PROFIL)["holz_eur"] == 0


def test_ein_kaputter_wert_laesst_die_anderen_stehen(tmp_path):
    pfad = tmp_path / "wirtschaft.json"
    pfad.write_text(json.dumps({"holz": {"art": "eiche", "feuchte": 500, "quelle": "waerme",
                                         "wiegung": {"seit": 1, "kwh": 2, "auflagen": "x", "ungueltig": 7}}}))
    h = Buchfuehrung(pfad, Uhr(zeit(9))).holz
    assert h["art"] == "eiche" and h["feuchte"] is None and h["quelle"] == "waerme"
    assert h["wiegung"]["auflagen"] == 0 and h["wiegung"]["ungueltig"] is None


def test_schnittstelle_holz_und_wiegung():
    async def p(ober, _, app, ha, tmp):
        async def post(aktion, **mehr):
            return await ober.post("/api/wirtschaft", json={"aktion": aktion, **mehr})

        async def lesen():
            return await (await ober.get("/api/wirtschaft")).json()

        profil = {"ofen": "wassergefuehrt", "holz": {"preis": 0.2, "preis_einheit": "kg", "heizwert": 4.2}}
        assert (await ober.post("/api/profil", json=profil)).status == 200
        h = (await lesen())["holz"]
        assert h["art"] is None and h["heizwert"] == 4.2 and h["heizwert_quelle"] == "anlage"
        assert h["kg_je_rm"] == 400 and h["kg_je_rm_quelle"] == "vorgabe" and h["zaehler"] is False
        assert h["heute"] is None and h["gesamt"] is None and h["wiegung"] is None and len(h["arten"]) == 8
        assert (await post("holz", werte={"art": "buche", "feuchte": 30, "quelle": "waerme"})).status == 200
        h = (await lesen())["holz"]
        assert h["zu_feucht"] and h["heizwert_quelle"] == h["kg_je_rm_quelle"] == "holzart"
        assert h["quelle"] == "waerme" and h["wasseranteil"] == h["wasseranteil_vorgabe"] and not h["gewogen"]
        assert h["kwh_je_kg"] == pytest.approx(h["heizwert"] * h["wasseranteil"])
        assert app.speicher.anlagenprofil.holz.heizwert == 4.2
        assert (await post("wiegung_starten")).status == 400
        b, jetzt = app.buchfuehrung, app._uhr()
        b.tick(jetzt, Messung(100.0), app.speicher.anlagenprofil)
        assert (await post("wiegung_starten")).status == 200
        b.tick(jetzt, Messung(140.0), app.speicher.anlagenprofil)
        d = await lesen()
        assert set(d["holz"]["wiegung"]) == {"seit", "kwh", "auflagen", "ungueltig"}
        tag = d["tage"][0]
        assert tag["holz_kg_waerme"] == pytest.approx(d["holz"]["heute"]["kg"]) and tag["holz_eur"] > 0
        r = await post("wiegung_beenden", kg=2)
        assert r.status == 400 and "5 bis" in (await r.json())["fehler"]
        assert (await post("wiegung_beenden", kg=25)).status == 200
        h = (await lesen())["holz"]
        assert h["gewogen"] and h["letzte_wiegung"]["kg"] == 25 and h["wiegung"] is None
        assert (await post("wiegung_verwerfen")).status == 200
        assert (await post("wiegung_starten")).status == 200
        assert (await post("wiegung_abbrechen")).status == 200
        assert (await post("wiegung_abbrechen")).status == 400
        protokoll = [json.loads(z)["was"] for z in (tmp / "aenderungen.jsonl").read_text().splitlines()]
        assert protokoll[-6:] == ["holz", "wiegung_starten", "wiegung_beenden", "wiegung_verwerfen", "wiegung_starten",
                                  "wiegung_abbrechen"]
    mit_web(p)


def test_pause_ueber_mitternacht_ohne_waerme_stoert_die_wiegung_nicht(buch):
    tick(buch, zeit(9, 22), 1000.0)
    buch.wiegung_starten(zeit(9, 22))
    tick(buch, zeit(10, 2), 1000.0)         # vier Stunden aus, der Stand blieb gleich
    tick(buch, zeit(10, 2, 1), 1010.0)
    assert buch.holz["wiegung"]["ungueltig"] is None and buch.holz["wiegung"]["kwh"] == pytest.approx(10)


def test_wiegung_startet_und_endet_nur_mit_lesbarem_zaehler(buch):
    tick(buch, zeit(9, 8), 1000.0)
    with pytest.raises(EinstellungsFehler, match="nicht lesbar"):
        buch.wiegung_starten(zeit(9, 12))
    tick(buch, zeit(9, 12), 1000.0)
    buch.wiegung_starten(zeit(9, 12))
    tick(buch, zeit(9, 13), 1020.0)
    tick(buch, zeit(9, 15), None)
    with pytest.raises(EinstellungsFehler, match="nicht lesbar"):
        buch.wiegung_beenden(20, zeit(9, 15), PROFIL)
    tick(buch, zeit(9, 16), 1040.0)
    buch.wiegung_beenden(20, zeit(9, 16), PROFIL)
    assert buch.holz["wasseranteil"] == pytest.approx(0.5)


def test_anderer_waermezaehler_beginnt_neu(buch):
    def lesen(minute, stand, quelle):
        buch.tick(zeit(9, 10, minute), Messung(stand, waerme_quelle=quelle), PROFIL)
    tick(buch, zeit(9, 10, 0), 1000.0)          # Datei von früher: Quelle unbekannt, kein Wechsel
    lesen(1, 1002.0, "sensor.a")
    lesen(2, 6000.0, "sensor.b")
    buch = neu_laden(buch)
    lesen(3, 6003.0, "sensor.b")
    assert buch.tage["2026-11-09"]["waerme_zaehler_kwh"] == pytest.approx(5.0)


@pytest.mark.parametrize("ausfall, luecke", [(22, True), (23, False)])
def test_zaehler_fehlt_ueber_mitternacht_der_tag_gilt_nicht_als_gemessen(buch, ausfall, luecke):
    for minute in range(0, ausfall * 60 + (30 if ausfall == 23 else 0), 1):
        tick(buch, zeit(9, minute // 60, minute % 60), 1000.0 + minute / 100)
    for minute in range(3):
        tick(buch, zeit(10, 0, minute), None)
    alt = buch.tage["2026-11-09"]
    assert alt["final"] and alt["waerme_luecke"] is luecke
    assert (alt["waerme_art"] == "modell") is luecke


def test_schuettraummeter_folgt_der_holzart(buch):
    buch.holz_setzen({"art": "fichte"}, zeit(9), PROFIL)
    h = buch.wirksames_profil(PROFIL).holz
    assert h.kg_je_srm == pytest.approx(h.kg_je_rm * 0.7)


def test_kaputte_tageswerte_halten_die_auswertung_nicht_auf(tmp_path):
    pfad = tmp_path / "wirtschaft.json"
    pfad.write_text(json.dumps({"tage": {"2026-11-08": {
        "final": True, "auflagen": None, "s": None, "waerme_s": "x", "waerme_zaehler_kwh": "viel", "brikett_kg": "y",
        "t_summe": -50.0, "t_s": 10.0}}}))
    b = Buchfuehrung(pfad, Uhr(zeit(9)))
    zeile = b.zeilen(PROFIL)[0]
    assert zeile["waerme_zaehler_kwh"] is None and zeile["auflagen"] == 0 and zeile["t_summe"] == -50.0

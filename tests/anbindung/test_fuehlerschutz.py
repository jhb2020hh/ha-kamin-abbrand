"""Überbrücken, Widerspruch zum Wasser, Versatz und Drift des Abgasfühlers."""
import dataclasses
import json

import pytest

from anbindung import fuehlerschutz as fs
from kern.typen import Eingaben

T0 = 1_800_000_000.0


def ein(jetzt, t, twt=60.0, **w):
    return Eingaben(**({"jetzt": T0 + jetzt, "t": t, "t_alter_s": 5.0, "g": 0.0, "tmax3": t, "tuer_offen": False, "twt_roh": twt,
                        "twt_anstieg": 0.0, "puffer_unten": 40.0, "wartung": False, "handbetrieb": False, "ausloeser": "tick"} | w))


def test_ausfall_wird_180_s_ueberbrueckt_dann_nicht_mehr():
    m = fs.Messwertschutz()
    m.pruefen(ein(0, 230.0), 3.0)
    e = m.pruefen(ein(170, None, t_alter_s=170.0), 3.0)
    assert e.t == 230.0 and e.t_alter_s <= fs.HALTEN_ALTER_S and m.ueberbrueckt
    assert m.pruefen(ein(181, None), 3.0).t is None and not m.ueberbrueckt


def test_wackler_am_thermoelement_wird_ueberbrueckt():
    m = fs.Messwertschutz()
    m.pruefen(ein(0, 230.0), 3.0)
    assert m.pruefen(ein(10, 230.0, fuehler_defekt=True), 3.0).fuehler_defekt is False
    assert m.pruefen(ein(200, 230.0, fuehler_defekt=True), 3.0).fuehler_defekt is True
    m.pruefen(ein(205, 230.0), 3.0)
    assert m.pruefen(ein(210, 230.0, fuehler_defekt=True), 3.0).fuehler_defekt is False


def test_ohne_frueheren_wert_gibt_es_nichts_zu_ueberbruecken():
    assert fs.Messwertschutz().pruefen(ein(0, None), None).t is None


@pytest.mark.parametrize("t, twt, kw, anstieg, erwartet", [
    (22.0, 58.0, 3.0, 0.0, fs.ZU_KALT),             # abgerutscht bei Feuer
    (22.0, 58.0, 0.0, 0.0, None),                   # kalter Ofen am warmen Puffer
    (46.0, 60.0, 0.0, 0.0, None),                   # kälteste echte Differenz
    (60.0, 50.0, 0.0, 6.0, fs.FEUER_AM_WASSER),     # Wasser wird schnell warm
    (60.0, 60.0, 3.5, 0.0, fs.FEUER_AM_WASSER),
    (230.0, 60.0, 3.5, 6.0, None),
    (60.0, None, None, 0.0, None),                  # luftgeführter Ofen: kein Vergleich
])
def test_widerspruch_zum_wasser(t, twt, kw, anstieg, erwartet):
    m = fs.Messwertschutz()
    for s in range(0, 200, 5):
        m.pruefen(ein(s, t, twt, twt_anstieg=anstieg), kw)
    assert m.verdacht == erwartet and m.widerspruch(T0 + 195) is (erwartet is not None)
    assert m.feuer_moeglich is (erwartet is not None)


def test_heisses_abgas_ohne_warmes_wasser():
    m = fs.Messwertschutz()
    for s in range(0, 3000, 5):
        m.pruefen(ein(s, 250.0, 30.0), 0.0)
    assert m.verdacht == fs.ZU_HEISS and not m.feuer_moeglich


def kalte_tage(f, tage, versatz, beginn=0):
    """Je Tag 20 h ruhiger, kalter Ofen. `versatz`: Abgas gegen Wärmetauscher in K."""
    for tag in range(tage):
        for s in range(0, 20 * 3600, 60):
            f.schritt(ein(beginn + tag * 86400 + s, 30.0 + versatz, 30.0), 0.0, "Standby")


def abbraende(f, anzahl, t, kw, beginn):
    for i in range(anzahl):
        a = beginn + i * 7200
        for s in range(0, 2400, 10):
            f.schritt(ein(a + s, t), kw, "Abbrand")
        f.schritt(ein(a + 2400, t), kw, "Glut")


@pytest.mark.parametrize("fehler, zustand, korrektur", [
    (0.0, fs.OK, 0.0), (3.0, fs.OK, 0.0), (-10.0, fs.KORRIGIERT, 10.0), (12.0, fs.KORRIGIERT, -12.0),
    (60.0, fs.AUFFAELLIG, 0.0), (-25.0, fs.AUFFAELLIG, 0.0)])
def test_versatz_wird_bei_kaltem_ofen_gemessen_und_ausgeglichen(tmp_path, fehler, zustand, korrektur):
    f = fs.Fuehlerpruefung(tmp_path / "f.json")
    f.zuweisung("sensor.a", "sensor.w")
    kalte_tage(f, 2, -3.0)
    assert f.referenz == -3.0 and f.zustand == fs.OK
    kalte_tage(f, 2, -3.0 + fehler, 10 * 86400)
    assert f.zustand == zustand and f.korrektur == pytest.approx(korrektur)
    assert len(f.neue_hinweise()) == (zustand == fs.AUFFAELLIG) and f.neue_hinweise() == []
    e = fs.Messwertschutz().pruefen(ein(0, 200.0), 3.0, f.korrektur)
    assert e.t == pytest.approx(200.0 + korrektur) and e.tmax3 == pytest.approx(200.0 + korrektur)
    neu = fs.Fuehlerpruefung(tmp_path / "f.json")                   # übersteht einen Neustart
    neu.zuweisung("sensor.a", "sensor.w")
    assert neu.korrektur == f.korrektur
    neu.zuweisung("sensor.b", "sensor.w")                           # anderer Fühler: von vorn
    assert neu.zustand == fs.LERNT and neu.korrektur == 0.0


def test_schon_beim_lernen_unplausibel():
    f = fs.Fuehlerpruefung(None)
    kalte_tage(f, 2, 40.0)
    assert f.zustand == fs.AUFFAELLIG and f.korrektur == 0.0 and f.hinweise()


def test_ohne_ruhe_keine_kaltprobe():
    f = fs.Fuehlerpruefung(None)
    for s in range(0, 40 * 3600, 60):
        f.schritt(ein(s, 30.0, 30.0, tuer_offen=s % (5 * 3600) == 0), 0.0, "Standby")
    assert f.kalt == []


@pytest.mark.parametrize("t, teil", [(230.0, None), (200.0, None), (150.0, "verrußt"), (350.0, "Wärmetauscher reinigen")])
def test_drift_gegen_die_wasserleistung(t, teil):
    f = fs.Fuehlerpruefung(None)
    abbraende(f, 20, 230.0, 3.0, 0)
    abbraende(f, 10, t, 3.0, 10 * 86400)
    texte = f.neue_hinweise()
    assert (texte == []) if teil is None else (teil in texte[0] and len(texte) == 1)
    f.zuruecksetzen()
    assert f.hinweise() == [] and f.drift is None


@pytest.mark.parametrize("inhalt", ["", "[]", '{"kennung": 1}', '{"kennung":"a","kalt":[[1,"x"]],"referenz":null,"abbraende":[],"drift_referenz":null}',
                                    '{"kennung":"a","kalt":[[1,NaN]],"referenz":NaN,"abbraende":[],"drift_referenz":0}'])
def test_kaputte_datei_beginnt_neu(tmp_path, inhalt):
    pfad = tmp_path / "f.json"
    pfad.write_text(inhalt, encoding="utf-8")
    f = fs.Fuehlerpruefung(pfad)
    assert f.zustand == fs.LERNT and f.korrektur == 0.0 and json.dumps(f.zeigen())


def test_eingaben_bleiben_sonst_unveraendert():
    e = ein(0, 230.0)
    assert dataclasses.asdict(fs.Messwertschutz().pruefen(e, 3.0)) == dataclasses.asdict(e)

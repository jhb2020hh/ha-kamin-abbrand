"""Verlauf auf der Platte: Format, Ruhe bei kaltem Ofen, Packen, Umwandeln, Ausfälle."""
import errno
import gzip
import json
import logging
import os
import threading
import time
from dataclasses import asdict
from datetime import date, datetime, timedelta

import pytest

from anbindung import verlauf as modul
from anbindung.verlauf import Verlauf, proben_lesen, regler_proben, verlauf_lesen, verlauf_mb
from anbindung.verlauf_format import Ruhefilter, Umwandler, als_text, entfalten, lesen, verdichten
from kern.typen import ABBRAND, ANHEIZEN, NEU, PARITAET, STANDBY, Eingaben, Ergebnis, Meldung, Zustand

JETZT = datetime(2026, 12, 6, 12, 0, 0).timestamp()
HEUTE = date(2026, 12, 6)


@pytest.fixture(autouse=True)
def ohne_pausen(monkeypatch):
    monkeypatch.setattr(modul, "PAUSE_S", 0.0)


def ergebnis(phase=ABBRAND, klappe=50, **weiteres):
    return Ergebnis(zustand=Zustand(phase=phase, phase_seit=1000.0, i_anteil=57.912345, klappe_soll=klappe,
                                    klappe_genau=klappe + 0.3), klappe=klappe, **weiteres)


def anzeige(**weiteres):
    return {"druck": 9.123456, "klappe_ist": 49.2, "ziel": 255.0, "leistung_kw": 1.7, "pumpe": None, "betrieb": True} | weiteres


def alte_zeile(regelstand, jetzt, t, phase=ABBRAND, klappe=50, **weiteres):
    """Wie 0.5.7 sie geschrieben hat."""
    erg = ergebnis(phase, klappe)
    return {"regelstand": regelstand, "eingaben": asdict(Eingaben(jetzt=jetzt, t=t)), "ergebnis": asdict(erg),
            "live": {"phase": phase, "phase_seit": 1000.0, "klappe_soll": klappe, "i_anteil": 57.9, "t_maximum": 0.0,
                     "t_phasenstart": 0.0}, "anzeige": anzeige(**weiteres)}


def alter_tag(ordner, tag, beginn_h=10, minuten=20, betrieb=True):
    """Feuer mit Schwingung: neu alle 5 s, paritaet alle 30 s."""
    beginn = datetime(tag.year, tag.month, tag.day, beginn_h).timestamp()
    zeilen = []
    for k in range(minuten * 12):
        t = 200.0 + (k * 7 % 50)
        if k % 6 == 0:
            zeilen.append(alte_zeile(PARITAET, beginn + k * 5 + 0.01, t, betrieb=betrieb))
        zeilen.append(alte_zeile(NEU, beginn + k * 5 + 0.02, t, betrieb=betrieb))
    pfad = ordner / f"verlauf-{tag.isoformat()}.jsonl"
    pfad.write_text("".join(json.dumps(z, ensure_ascii=False) + "\n" for z in zeilen), encoding="utf-8")
    return pfad


def namen(ordner):
    return sorted(p.name for p in ordner.iterdir())


def gepackt(pfad):
    with gzip.open(pfad, "rt", encoding="utf-8") as datei:
        return [json.loads(z) for z in datei]


def verlauf(ordner, jetzt=JETZT, **weiteres):
    return Verlauf(ordner, uhr=lambda: jetzt, **weiteres)


# ---- Zeile ------------------------------------------------------------

def test_zeile_kommt_bis_auf_die_rundung_wieder_heraus():
    erg = ergebnis(uebergang=(ANHEIZEN, ABBRAND), meldungen=[Meldung("Störung", "Tür offen")], regel="r")
    erg.zustand.letzter_lauf = JETZT
    erg.zustand.sw_wellen = (1.5, 2.5)
    alt = {"regelstand": NEU, "eingaben": asdict(Eingaben(jetzt=JETZT, t=None, tuer_offen=None, t_alter_s=3.7)),
           "ergebnis": asdict(erg), "live": {"phase": ABBRAND, "phase_seit": 1000.0, "klappe_soll": 100, "i_anteil": 57.912345,
                                             "t_maximum": 0.0, "t_phasenstart": 0.0}, "anzeige": anzeige()}
    kompakt = json.loads(als_text(verdichten(alt)))
    neu = entfalten(kompakt)
    assert kompakt["l"] == {"klappe_soll": 100}         # nur, was vom Regler abweicht
    for name, wert in alt["eingaben"].items():
        assert neu["eingaben"].get(name) == pytest.approx(wert, abs=0.5), name
    for name, wert in alt["ergebnis"]["zustand"].items():
        wert = list(wert) if isinstance(wert, tuple) else wert
        assert neu["ergebnis"]["zustand"].get(name) == pytest.approx(wert, abs=0.01), name
    assert neu["ergebnis"]["klappe"] == 50 and neu["ergebnis"]["uebergang"] == [ANHEIZEN, ABBRAND]
    assert neu["ergebnis"]["meldungen"] == [{"titel": "Störung", "text": "Tür offen"}]
    assert neu["live"]["klappe_soll"] == 100 and neu["live"]["phase"] == ABBRAND
    assert entfalten(alt) is alt


def test_unbekannte_felder_und_unendliche_zahlen_stoeren_nicht():
    alt = alte_zeile(NEU, JETZT, float("nan"))
    alt["ergebnis"]["zustand"]["neues_feld"] = 7
    neu = entfalten(json.loads(als_text(verdichten(alt))))
    assert neu["eingaben"]["t"] is None and neu["ergebnis"]["zustand"]["neues_feld"] == 7


# ---- Ruhe --------------------------------------------------------------

def kalt(jetzt, t=25.0, **weiteres):
    return alte_zeile(NEU, jetzt, t, STANDBY, 0, **weiteres)


def test_kalter_ofen_alle_fuenf_minuten_eine_zeile():
    f = Ruhefilter()
    aus = [z for k in range(12 * 60) for z in f.auswaehlen(kalt(JETZT + 5 * k))]      # eine Stunde
    assert len(aus) == 12


def test_aenderung_bei_kaltem_ofen_kommt_mit_der_zeile_davor():
    f = Ruhefilter()
    for k in range(10):
        f.auswaehlen(kalt(JETZT + 5 * k))
    assert [z["eingaben"]["jetzt"] - JETZT for z in f.auswaehlen(kalt(JETZT + 50, klappe_ist=80.0))] == [45, 50]
    assert f.auswaehlen(kalt(JETZT + 55, klappe_ist=80.4)) == []


@pytest.mark.parametrize("aendern", [
    lambda z: z["ergebnis"].update(uebergang=(STANDBY, ANHEIZEN)),
    lambda z: z["ergebnis"].update(meldungen=[{"titel": "a", "text": "b"}]),
    lambda z: z["eingaben"].update(ausloeser="tuer"),
    lambda z: z["eingaben"].update(tuer_offen=True),
    lambda z: z.update(fehler="ValueError()"),
    lambda z: z["eingaben"].update(t=180.0),                    # Standby trotz Feuer (11.12.2026)
    lambda z: z["eingaben"].update(twt_anstieg=4.0),            # das Wasser wird warm, der Fühler nicht
    lambda z: z["live"].update(phase=ABBRAND),
    lambda z: z["ergebnis"]["zustand"].update(phase=ANHEIZEN),
])
def test_was_zaehlt_steht_immer_da(aendern):
    f = Ruhefilter()
    f.auswaehlen(kalt(JETZT))
    for k in range(1, 5):
        z = kalt(JETZT + 5 * k)
        aendern(z)
        assert z in f.auswaehlen(z)


def test_regelstaende_stoeren_sich_im_ruhefilter_nicht():
    f = Ruhefilter()
    assert f.auswaehlen(kalt(JETZT)) and f.auswaehlen(kalt(JETZT + 1) | {"regelstand": PARITAET})
    assert not f.auswaehlen(kalt(JETZT + 5)) and not f.auswaehlen(kalt(JETZT + 30) | {"regelstand": PARITAET})


# ---- Schreiben -----------------------------------------------------------

def test_schreiben_fasst_die_platte_nicht_an_und_die_grafik_sieht_die_zeile_sofort(tmp_path):
    v = verlauf(tmp_path / "neu")
    v.schreiben(NEU, Eingaben(jetzt=JETZT, t=200.0), ergebnis(), live=ergebnis().zustand, anzeige=anzeige())
    assert not (tmp_path / "neu").exists()
    assert verlauf_lesen(tmp_path / "neu", 1, JETZT + 1)["t"] == [200.0]
    assert v.sichern() and namen(tmp_path / "neu") == ["verlauf-2026-12-06.kompakt.jsonl"]
    assert verlauf_lesen(tmp_path / "neu", 1, JETZT + 1)["t"] == [200.0]


def test_mitternacht_trennt_die_tage(tmp_path):
    v = verlauf(tmp_path)
    nacht = datetime(2026, 12, 6, 23, 59, 50).timestamp()
    v.schreiben(NEU, Eingaben(jetzt=nacht, t=200.0), ergebnis())
    v.schreiben(NEU, Eingaben(jetzt=nacht + 20, t=201.0), ergebnis())
    v.sichern()
    assert namen(tmp_path) == ["verlauf-2026-12-06.kompakt.jsonl", "verlauf-2026-12-07.kompakt.jsonl"]
    assert verlauf_lesen(tmp_path, 1, nacht + 30)["t"] == [200.0, 201.0]


def test_wenige_schreibvorgaenge_und_wichtiges_sofort(tmp_path, monkeypatch):
    uhr = [1000.0]
    monkeypatch.setattr(modul.time, "monotonic", lambda: uhr[0])
    v = verlauf(tmp_path)
    for k in range(720):                                # eine Stunde Feuer
        uhr[0] = 1000.0 + 5 * k
        v.schreiben(NEU, Eingaben(jetzt=JETZT + 5 * k, t=200.0), ergebnis())
        v._sichern_wenn_faellig()
        assert v._faellig is None or v._faellig - uhr[0] <= modul.SICHERN_S
    assert v.schreibvorgaenge <= 20
    vorher = v.schreibvorgaenge
    uhr[0] += 60
    v.schreiben(NEU, Eingaben(jetzt=JETZT + 4000, t=200.0), ergebnis(uebergang=(ABBRAND, "Glut")))
    v._sichern_wenn_faellig()
    assert v.schreibvorgaenge == vorher + 1
    for k in range(60):                                 # Dauerfehler: nicht bei jedem Lauf auf die Platte
        uhr[0] += 5
        v.schreiben(NEU, Eingaben(jetzt=JETZT + 4005 + 5 * k, t=200.0), fehler="ValueError()")
        v._sichern_wenn_faellig()
    assert v.schreibvorgaenge <= vorher + 12


def voll(monkeypatch, art=errno.ENOSPC):
    """Die Platte nimmt nur noch halbe Zeilen an, gemessen am echten Aufruf."""
    echt = open

    class Voll:
        def __init__(self, datei):
            self._datei = datei
            self._n = 0

        def __enter__(self):
            return self

        def __exit__(self, *_):
            self._datei.close()

        def write(self, daten):
            self._n += 1
            if self._n == 1:
                return self._datei.write(daten[:10])
            raise OSError(art, "voll")

        def __getattr__(self, name):
            return getattr(self._datei, name)

    def oeffnen(pfad, modus="r", *a, **k):
        datei = echt(pfad, modus, *a, **k)
        return Voll(datei) if "kompakt" in str(pfad) and "a" in modus else datei
    monkeypatch.setattr(modul, "open", oeffnen, raising=False)


def test_volle_platte_haelt_die_zeilen_im_speicher_und_holt_sie_nach(tmp_path, monkeypatch, caplog):
    v = verlauf(tmp_path)
    v.schreiben(NEU, Eingaben(jetzt=JETZT, t=1.0), ergebnis())
    v.sichern()
    vorher = (tmp_path / "verlauf-2026-12-06.kompakt.jsonl").read_bytes()
    with monkeypatch.context() as m:
        voll(m)
        for k in range(1, 4):
            v.schreiben(NEU, Eingaben(jetzt=JETZT + 5 * k, t=1.0 + k), ergebnis())
            assert v.sichern() is False
    assert (tmp_path / "verlauf-2026-12-06.kompakt.jsonl").read_bytes() == vorher       # keine halbe Zeile
    assert len([r for r in caplog.records if r.levelno >= logging.ERROR]) == 1          # nicht bei jedem Versuch
    assert verlauf_lesen(tmp_path, 1, JETZT + 60)["t"] == [1.0, 2.0, 3.0, 4.0]
    assert v.sichern() is True and v._zeilen == []
    assert verlauf_lesen(tmp_path, 1, JETZT + 60)["t"] == [1.0, 2.0, 3.0, 4.0]


def test_dauerhaft_volle_platte_sprengt_den_speicher_nicht(tmp_path, monkeypatch):
    monkeypatch.setattr(modul, "MAX_ZEILEN_IM_SPEICHER", 50)
    v = verlauf(tmp_path)
    voll(monkeypatch)
    for k in range(300):
        v.schreiben(NEU, Eingaben(jetzt=JETZT + 5 * k, t=1.0), ergebnis())
        if k % 20 == 0:
            v.sichern()
    assert len(v._zeilen) == 50


def test_schreiben_wirft_nie(tmp_path, caplog):
    v = verlauf(tmp_path)
    v.schreiben(NEU, None, None)
    v.schreiben(NEU, Eingaben(jetzt=float("nan"), t=1.0), ergebnis())
    v.schreiben(NEU, Eingaben(jetzt=1e18, t=1.0), ergebnis())
    v.schreiben(NEU, Eingaben(jetzt=JETZT, t=1.0), ergebnis(), anzeige={"x": object()})
    (tmp_path / "datei").write_text("")
    w = verlauf(tmp_path / "datei" / "darunter")        # Ordner lässt sich nicht anlegen
    w.schreiben(NEU, Eingaben(jetzt=JETZT, t=1.0), ergebnis())
    assert w.sichern() is False


def test_nach_einem_absturz_mitten_in_der_zeile_geht_es_auf_einer_neuen_weiter(tmp_path):
    pfad = tmp_path / "verlauf-2026-12-06.kompakt.jsonl"
    pfad.write_text('{"z":17960')
    v = verlauf(tmp_path)
    v.schreiben(NEU, Eingaben(jetzt=JETZT, t=200.0), ergebnis())
    v.sichern()
    assert [lesen(z) is None for z in pfad.read_text().splitlines()] == [True, False]
    assert verlauf_lesen(tmp_path, 1, JETZT + 1)["t"] == [200.0]


def test_ein_tag_waechst_nicht_ohne_ende(tmp_path, monkeypatch):
    monkeypatch.setattr(modul, "TAG_MAX_MB", 0.001)
    v = verlauf(tmp_path)
    for k in range(50):
        v.schreiben(NEU, Eingaben(jetzt=JETZT + 5 * k, t=1.0), ergebnis())
        assert v.sichern()
    assert verlauf_mb(tmp_path) < 0.002


# ---- Packen und Aufräumen --------------------------------------------------

def test_fertige_tage_werden_gepackt_der_laufende_nicht(tmp_path):
    v = verlauf(tmp_path)
    for tag in (1, 0):
        v.schreiben(NEU, Eingaben(jetzt=JETZT - 86400 * tag, t=200.0), ergebnis(), live=ergebnis().zustand)
    assert v.pflegen() is True
    assert namen(tmp_path) == ["verlauf-2026-12-05.jsonl.gz", "verlauf-2026-12-06.kompakt.jsonl"]
    assert verlauf_lesen(tmp_path, 30, JETZT + 1)["t"] == [200.0, 200.0]


def test_loescht_nach_30_tagen_und_nur_eigene_dateien(tmp_path):
    for endung in (".jsonl.gz", ".kompakt.jsonl", ".jsonl"):
        for tage in (30, 31, 90):
            (tmp_path / f"verlauf-{HEUTE - timedelta(days=tage)}{endung}").write_bytes(b"")
    alter_tag(tmp_path, HEUTE - timedelta(days=1), minuten=1)
    fremd = ["verlauf-kaputt.jsonl", "verlauf-2026-13-99.jsonl", "aenderungen.jsonl", "options.json"]
    for name in fremd:
        (tmp_path / name).write_text("x")
    verlauf(tmp_path).pflegen()
    uebrig = namen(tmp_path)
    assert set(fremd) <= set(uebrig) and "verlauf-2026-12-05.jsonl.gz" in uebrig
    assert not any(str(HEUTE - timedelta(days=t)) in n for n in uebrig for t in (31, 90))
    assert any(str(HEUTE - timedelta(days=30)) in n for n in uebrig)


def test_obergrenze_aelteste_zuerst_und_nie_der_laufende_tag(tmp_path):
    for tage in range(6):
        (tmp_path / f"verlauf-{HEUTE - timedelta(days=tage)}.jsonl.gz").write_bytes(b"x" * 1000)
    (tmp_path / f"verlauf-{HEUTE}.kompakt.jsonl").write_bytes(b"x" * 1000)
    v = verlauf(tmp_path, max_mb=0.0045)
    v._obergrenze(HEUTE)
    assert namen(tmp_path) == ["verlauf-2026-12-04.jsonl.gz", "verlauf-2026-12-05.jsonl.gz", "verlauf-2026-12-06.jsonl.gz",
                               "verlauf-2026-12-06.kompakt.jsonl"]
    v._max_bytes = 10
    v._obergrenze(HEUTE)
    assert namen(tmp_path) == ["verlauf-2026-12-06.jsonl.gz", "verlauf-2026-12-06.kompakt.jsonl"]


def test_obergrenze_loescht_keinen_bestand_vor_der_umwandlung(tmp_path):
    for tage in range(1, 5):
        alter_tag(tmp_path, HEUTE - timedelta(days=tage))
    v = verlauf(tmp_path, max_mb=0.1)
    v._obergrenze(HEUTE)
    assert len(namen(tmp_path)) == 4
    assert v.pflegen() and len(namen(tmp_path)) == 4 and verlauf_mb(tmp_path) < 0.1


def test_zeitsprung_nach_vorn_loescht_nicht_alles(tmp_path):
    alter_tag(tmp_path, HEUTE - timedelta(days=1))
    alter_tag(tmp_path, HEUTE - timedelta(days=2))
    spaeter = JETZT + 400 * 86400
    v = verlauf(tmp_path, jetzt=spaeter)
    v.schreiben(NEU, Eingaben(jetzt=spaeter, t=20.0), ergebnis())
    assert v.pflegen()
    assert {"verlauf-2026-12-04.jsonl.gz", "verlauf-2026-12-05.jsonl.gz"} <= set(namen(tmp_path))


def test_zeitsprung_zurueck_bleibt_lesbar_und_sortiert(tmp_path):
    v = verlauf(tmp_path)
    for jetzt, t in ((JETZT, 1.0), (JETZT + 5, 2.0), (JETZT - 3600, 3.0), (JETZT - 3595, 4.0)):
        v.schreiben(NEU, Eingaben(jetzt=jetzt, t=t), ergebnis())
    v.sichern()
    assert verlauf_lesen(tmp_path, 2, JETZT + 10)["t"] == [3.0, 4.0, 1.0, 2.0]


@pytest.fixture
def berlin(monkeypatch):
    monkeypatch.setenv("TZ", "Europe/Berlin")
    time.tzset()
    yield
    monkeypatch.undo()
    time.tzset()


@pytest.mark.parametrize("tag,stunden", [(date(2026, 10, 25), 25), (date(2026, 3, 29), 23)])
def test_zeitumstellung_verliert_und_verdoppelt_keine_stunde(tmp_path, berlin, tag, stunden):
    beginn = datetime(tag.year, tag.month, tag.day).timestamp()
    v = verlauf(tmp_path, jetzt=beginn + stunden * 3600 + 60)
    zeiten = [beginn + 600 * k for k in range(-6, stunden * 6 + 6)]
    for jetzt in zeiten:
        v.schreiben(NEU, Eingaben(jetzt=jetzt, t=200.0), ergebnis())
    v.sichern()
    assert len((tmp_path / f"verlauf-{tag}.kompakt.jsonl").read_text().splitlines()) == stunden * 6
    for _ in range(2):
        assert verlauf_lesen(tmp_path, stunden + 2, zeiten[-1] + 1)["zeit"] == zeiten
        v.pflegen()


# ---- Umwandeln --------------------------------------------------------------

def test_bestand_wird_umgewandelt_und_liefert_dasselbe(tmp_path):
    for tage in (0, 1, 2):
        alter_tag(tmp_path, HEUTE - timedelta(days=tage))
    (tmp_path / "aenderungen.jsonl").write_text(json.dumps({"zeit": 1.0, "was": "modus", "alt": "lauschen", "neu": "betrieb"}) + "\n")
    vorher = (proben_lesen(tmp_path, 7, JETZT), regler_proben(tmp_path, JETZT), verlauf_lesen(tmp_path, 3, JETZT), verlauf_mb(tmp_path))
    assert verlauf(tmp_path).pflegen() is True
    nachher = (proben_lesen(tmp_path, 7, JETZT), regler_proben(tmp_path, JETZT), verlauf_lesen(tmp_path, 3, JETZT), verlauf_mb(tmp_path))
    assert not list(tmp_path.glob("verlauf-????-??-??.jsonl"))
    assert len(vorher[0]) == 120
    for i in (0, 1):
        assert [(p.klappe, p.t, p.phase) for p in vorher[i]] == [(p.klappe, p.t, p.phase) for p in nachher[i]]
    neu = dict(zip(nachher[2]["zeit"], nachher[2]["t"]))
    for zeit, t in zip(vorher[2]["zeit"], vorher[2]["t"]):
        assert neu[min(neu, key=lambda z: abs(z - zeit))] == t
    assert nachher[3] < vorher[3] / 20


def test_im_lauschen_bleiben_beide_regelstaende_im_betrieb_nur_neu(tmp_path):
    alter_tag(tmp_path, HEUTE - timedelta(days=1), betrieb=False)
    alter_tag(tmp_path, HEUTE - timedelta(days=2), betrieb=True)
    verlauf(tmp_path).pflegen()
    assert {z["r"] for z in gepackt(tmp_path / "verlauf-2026-12-05.jsonl.gz")} == {NEU, PARITAET}
    assert {z["r"] for z in gepackt(tmp_path / "verlauf-2026-12-04.jsonl.gz")} == {NEU}


def test_umwandler_behaelt_paritaet_wenn_neu_pausiert_und_den_rohen_messwert():
    u = Umwandler()
    aus = u.zeile(alte_zeile(PARITAET, JETZT, 200.0))                   # neu setzt aus
    aus += u.zeile(alte_zeile(NEU, JETZT + 20, 220.0))
    assert [z["regelstand"] for z in aus] == [PARITAET, NEU]
    for k in range(1, 4):                                               # Versatz 10 K
        u.zeile(alte_zeile(NEU, JETZT + 30 * k, 210.0 + k))
        u.zeile(alte_zeile(PARITAET, JETZT + 30 * k + 0.1, 200.0 + k))
    neu, = u.zeile(alte_zeile(NEU, JETZT + 125, 220.0))
    assert neu["anzeige"]["t_roh"] == 210.0 and neu["eingaben"]["t"] == 220.0


@pytest.mark.parametrize("stelle", ["packen", "pruefen", "tauschen", "loeschen"])
def test_abbruch_an_jeder_stelle_ist_wiederholbar(tmp_path, monkeypatch, stelle):
    alt = alter_tag(tmp_path, HEUTE - timedelta(days=1))
    erwartet = [(p.klappe, p.t) for p in proben_lesen(tmp_path, 7, JETZT)]

    def stromausfall(*_, **__):
        raise SystemExit        # kommt an jedem except Exception vorbei, wie ein Absturz
    with monkeypatch.context() as m:
        if stelle == "packen":
            m.setattr(modul.os, "fsync", stromausfall)
        elif stelle == "pruefen":
            m.setattr(modul.gzip, "open", stromausfall)
        elif stelle == "tauschen":
            m.setattr(modul.os, "replace", stromausfall)
        else:
            m.setattr(modul.Verlauf, "_ordner_sichern", stromausfall)
        with pytest.raises(SystemExit):
            verlauf(tmp_path).pflegen()
    assert alt.exists()
    assert [(p.klappe, p.t) for p in proben_lesen(tmp_path, 7, JETZT)] == erwartet
    (tmp_path / "verlauf-2026-12-05.jsonl.gz.tmp").write_bytes(b"halb")
    assert verlauf(tmp_path).pflegen() is True
    assert namen(tmp_path) == ["verlauf-2026-12-05.jsonl.gz"]
    assert [(p.klappe, p.t) for p in proben_lesen(tmp_path, 7, JETZT)] == erwartet
    inhalt = (tmp_path / "verlauf-2026-12-05.jsonl.gz").read_bytes()
    assert verlauf(tmp_path).pflegen() is True and (tmp_path / "verlauf-2026-12-05.jsonl.gz").read_bytes() == inhalt


def test_fehler_bei_einem_tag_haelt_die_uebrigen_nicht_auf(tmp_path, monkeypatch, caplog):
    for tage in (1, 2, 3):
        alter_tag(tmp_path, HEUTE - timedelta(days=tage))
    echt = modul.os.replace

    def manchmal(von, nach):
        if "12-04" in str(nach):
            raise OSError(errno.ENOSPC, "voll")
        echt(von, nach)
    monkeypatch.setattr(modul.os, "replace", manchmal)
    assert verlauf(tmp_path).pflegen() is False
    assert namen(tmp_path) == ["verlauf-2026-12-03.jsonl.gz", "verlauf-2026-12-04.jsonl", "verlauf-2026-12-05.jsonl.gz"]
    assert "2026-12-04 nicht gepackt" in caplog.text


def test_kaputte_dateien_und_zeilen(tmp_path):
    tag = HEUTE - timedelta(days=1)
    pfad = alter_tag(tmp_path, tag)
    zeilen = pfad.read_bytes().splitlines(keepends=True)
    muell = b'\x00\xff\xfe\n[]\n7\n{}\n{"regelstand": "neu", "eingaben": 5}\n{"z": 1, "r": "neu", "e": []}\n' + b'{"regelstand": "neu", "eingaben": {"jetzt": null}}\n'
    pfad.write_bytes(b"".join(zeilen[:100]) + muell + b"".join(zeilen[100:]) + zeilen[0][:50])
    (tmp_path / "verlauf-2026-12-03.jsonl").write_bytes(b"nur muell\n" * 10)
    verlauf_lesen(tmp_path, 72, JETZT)
    assert verlauf(tmp_path).pflegen() is True
    assert len(proben_lesen(tmp_path, 7, JETZT)) == 40
    # Gepackte Datei in der Mitte abgerissen: Der Anfang bleibt lesbar, und eine neue Quelle rettet ihn hinüber.
    gz = tmp_path / "verlauf-2026-12-05.jsonl.gz"
    gz.write_bytes(gz.read_bytes()[:gz.stat().st_size // 2])
    rest = len(verlauf_lesen(tmp_path, 72, JETZT)["zeit"])
    gz2 = tmp_path / "verlauf-2026-12-02.jsonl.gz"
    gz2.write_bytes(b"kein gzip")
    assert verlauf_lesen(tmp_path, 100, JETZT)["zeit"] and rest > 0
    v = verlauf(tmp_path)
    v.schreiben(NEU, Eingaben(jetzt=JETZT - 86400, t=99.0), ergebnis())
    assert v.pflegen() is True and len(gepackt(gz)) >= rest


def test_grafik_waehrend_der_umwandlung(tmp_path):
    """Dauernd lesen, während jeder Tag getauscht wird: nie eine Lücke, nie doppelt."""
    for tage in range(8):
        alter_tag(tmp_path, HEUTE - timedelta(days=tage), minuten=5)
    erwartet = [(p.klappe, p.t) for p in proben_lesen(tmp_path, 10, JETZT)]
    v = verlauf(tmp_path)
    faden = threading.Thread(target=v.pflegen)
    faden.start()
    gelesen = 0
    while faden.is_alive() or gelesen == 0:
        assert [(p.klappe, p.t) for p in proben_lesen(tmp_path, 10, JETZT)] == erwartet
        gelesen += 1
    faden.join()
    assert [(p.klappe, p.t) for p in proben_lesen(tmp_path, 10, JETZT)] == erwartet


def test_wieder_auf_057_und_zurueck(tmp_path):
    """0.5.7 schreibt in verlauf-TAG.jsonl, daneben liegen Dateien in neuer Form. Danach kommt alles zusammen."""
    v = verlauf(tmp_path)
    v.schreiben(NEU, Eingaben(jetzt=JETZT - 86400 * 2, t=111.0), ergebnis(), live=ergebnis().zustand)
    v.schreiben(NEU, Eingaben(jetzt=JETZT - 86400, t=222.0), ergebnis(), live=ergebnis().zustand)
    v.pflegen()
    alter_tag(tmp_path, HEUTE - timedelta(days=1), beginn_h=20, minuten=1)      # 0.5.7 am selben Tag
    assert verlauf(tmp_path).pflegen() is True
    assert namen(tmp_path) == ["verlauf-2026-12-04.jsonl.gz", "verlauf-2026-12-05.jsonl.gz"]
    assert len(gepackt(tmp_path / "verlauf-2026-12-05.jsonl.gz")) == 1 + 12


# ---- Thread --------------------------------------------------------------------

def bis(bedingung, sekunden=5.0):
    ende = time.monotonic() + sekunden
    while not bedingung():
        assert time.monotonic() < ende
        time.sleep(0.01)


def test_thread_wandelt_um_schreibt_dabei_weiter_und_endet_sofort(tmp_path, monkeypatch):
    for tage in range(1, 6):
        alter_tag(tmp_path, HEUTE - timedelta(days=tage), minuten=60)
    monkeypatch.setattr(modul, "PAUSE_S", 0.05)         # langsam genug, um mittendrin zu sein
    monkeypatch.setattr(modul, "SICHERN_WICHTIG_S", 0.0)
    v = verlauf(tmp_path)
    v.starten()
    v.starten()                                         # ein zweiter Aufruf startet keinen zweiten
    assert sum(f.name == "verlauf" for f in threading.enumerate()) == 1
    v.schreiben(NEU, Eingaben(jetzt=JETZT, t=200.0), ergebnis(uebergang=(ANHEIZEN, ABBRAND)))
    bis(lambda: (tmp_path / "verlauf-2026-12-06.kompakt.jsonl").exists())
    assert list(tmp_path.glob("verlauf-????-??-??.jsonl"))      # die Umwandlung läuft noch
    v.schreiben(NEU, Eingaben(jetzt=JETZT + 5, t=201.0), ergebnis())
    beginn = time.monotonic()
    v.schliessen()
    assert time.monotonic() - beginn < 1.0 and not list(tmp_path.glob("*.tmp"))
    assert len((tmp_path / "verlauf-2026-12-06.kompakt.jsonl").read_text().splitlines()) == 2


def test_thread_ueberlebt_fehler(tmp_path, monkeypatch):
    monkeypatch.setattr(modul, "SICHERN_WICHTIG_S", 0.0)
    v = verlauf(tmp_path)
    aufrufe = []
    monkeypatch.setattr(modul.Verlauf, "pflegen", lambda self: aufrufe.append(1) or 1 / 0)
    v.starten()
    bis(lambda: aufrufe)
    v.schreiben(NEU, Eingaben(jetzt=JETZT, t=200.0), ergebnis(uebergang=(ANHEIZEN, ABBRAND)))
    bis(lambda: v.schreibvorgaenge == 1)
    assert v._thread.is_alive() and len(aufrufe) == 1
    v.schliessen()


def test_haengende_platte_haelt_schreiben_nicht_auf(tmp_path, monkeypatch):
    v = verlauf(tmp_path)
    haengt, weiter = threading.Event(), threading.Event()
    monkeypatch.setattr(modul.Verlauf, "_anhaengen", lambda *_: (haengt.set(), weiter.wait(5)))
    v.schreiben(NEU, Eingaben(jetzt=JETZT, t=1.0), ergebnis())
    faden = threading.Thread(target=v.sichern)
    faden.start()
    assert haengt.wait(2)
    beginn = time.perf_counter()
    for k in range(100):
        v.schreiben(NEU, Eingaben(jetzt=JETZT + 5 * k, t=1.0), ergebnis())
    assert time.perf_counter() - beginn < 1.0
    weiter.set()
    faden.join()


# ---- Grafik ---------------------------------------------------------------------

def test_ausduennen_behaelt_spitzen_phasenwechsel_anfang_und_ende(tmp_path):
    v = verlauf(tmp_path)
    n = 12 * 720
    beginn = JETZT - n * 5
    for k in range(n):
        phase = "Tür offen" if 5000 <= k < 5002 else ABBRAND
        t = 417.0 if k == 3333 else 90.0 if k == 7777 else 250.0 + k % 2
        erg = ergebnis(phase, 100 if k == 6001 else 40)
        v._zeilen.append((HEUTE, als_text(verdichten({
            "regelstand": NEU, "eingaben": asdict(Eingaben(jetzt=beginn + 5 * k, t=t)), "ergebnis": asdict(erg),
            "live": asdict(erg.zustand), "anzeige": anzeige()}))))
    d = verlauf_lesen(tmp_path, 12.5, JETZT)
    assert 300 <= len(d["zeit"]) <= 720
    assert max(d["t"]) == 417.0 and min(d["t"]) == 90.0 and max(d["klappe"]) == 100
    assert d["zeit"][0] == beginn and d["zeit"][-1] == beginn + 5 * (n - 1) and d["zeit"] == sorted(d["zeit"])
    i = d["phase"].index("Tür offen")
    assert d["zeit"][i] == beginn + 25000 and d["zeit"][i - 1] == beginn + 24995 and d["zeit"][i + 2] == beginn + 25010
    assert {len(reihe) for name, reihe in d.items() if name not in ("tueren", "auflagen")} == {len(d["zeit"])}


def test_zug_fehlt_ohne_rolle(tmp_path):
    alter_tag(tmp_path, HEUTE)
    assert verlauf_lesen(tmp_path, 3, JETZT)["zug"][0] == pytest.approx(9.12, abs=0.01)
    d = verlauf_lesen(tmp_path, 3, JETZT, mit_zug=False)
    assert "zug" not in d and set(d) == {"zeit", "t", "ziel", "twt", "klappe", "klappe_ist", "leistung", "pumpe", "phase", "tueren",
                                        "auflagen"}


def test_rechte_kante_der_grafik_ist_auch_bei_kaltem_ofen_aktuell(tmp_path):
    v = verlauf(tmp_path)
    for k in range(20):
        v.schreiben(NEU, Eingaben(jetzt=JETZT + 5 * k, t=25.0), ergebnis(STANDBY, 0), live=ergebnis(STANDBY, 0).zustand)
    assert len(v._zeilen) == 1 and verlauf_lesen(tmp_path, 1, JETZT + 200)["zeit"] == [JETZT, JETZT + 95]
    v.schliessen()
    assert verlauf_lesen(tmp_path, 1, JETZT + 200)["zeit"] == [JETZT, JETZT + 95]


def test_ordner_fehlt(tmp_path):
    assert verlauf_lesen(tmp_path / "x", 1, JETZT)["zeit"] == [] and verlauf_mb(tmp_path / "x") == 0.0
    assert verlauf(tmp_path / "x").pflegen() is True and not os.path.exists(tmp_path / "x")


def test_kurze_tueroeffnung_und_auflage_ueberleben_das_ausduennen(tmp_path):
    v = verlauf(tmp_path)
    offen = {300, 310, 1795}        # 10 s offen, geschlossen ab 320; am Ende noch offen
    for k in sorted({*range(0, 1800, 20), *offen, 320}):
        marke = anzeige(auflage_um=JETZT - 1800 + 320, auflage_art="temperatur") if k == 600 else anzeige()
        v.schreiben(NEU, Eingaben(jetzt=JETZT - 1800 + k, t=200.0, tuer_offen=k in offen), ergebnis(), anzeige=marke)
    d = verlauf_lesen(tmp_path, 1, JETZT, max_punkte=20)
    anfang = JETZT - 1800
    assert len(d["zeit"]) <= 25
    assert d["tueren"] == [[anfang + 300, anfang + 320], [anfang + 1795, anfang + 1795]]
    assert d["auflagen"] == [{"zeit": anfang + 320, "art": "temperatur"}]


def test_luecke_im_verlauf_ist_keine_durchgehend_offene_tuer(tmp_path):
    v = verlauf(tmp_path)
    for k, auf in ((0, True), (10, True), (900, True), (905, False), (2000, False)):
        v.schreiben(NEU, Eingaben(jetzt=JETZT - 3000 + k, t=200.0, tuer_offen=auf), ergebnis())
    anfang = JETZT - 3000
    assert verlauf_lesen(tmp_path, 1, JETZT)["tueren"] == [[anfang, anfang + 10], [anfang + 900, anfang + 905]]


def test_marke_bei_paritaet_bleibt_trotz_zeile_von_neu(tmp_path):
    v = verlauf(tmp_path)
    v.schreiben(NEU, Eingaben(jetzt=JETZT - 60, t=200.0), ergebnis())
    v.schreiben("paritaet", Eingaben(jetzt=JETZT - 59, t=200.0), ergebnis(),
                anzeige={"auflage_um": JETZT - 90, "auflage_art": "nachlegen"})
    d = verlauf_lesen(tmp_path, 1, JETZT)
    assert d["zeit"] == [JETZT - 60] and d["auflagen"] == [{"zeit": JETZT - 90, "art": "nachlegen"}]


def test_zeile_mit_auflage_laesst_der_ruhefilter_nie_aus(tmp_path):
    v = verlauf(tmp_path)
    for k in (0, 5, 10):
        marke = {"auflage_um": JETZT - 100, "auflage_art": "abbrand"} if k == 5 else None
        v.schreiben(NEU, Eingaben(jetzt=JETZT - 100 + k, t=25.0), ergebnis(phase=STANDBY, klappe=0), anzeige=marke)
    assert verlauf_lesen(tmp_path, 1, JETZT)["auflagen"] == [{"zeit": JETZT - 100, "art": "abbrand"}]

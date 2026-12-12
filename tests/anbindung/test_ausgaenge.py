"""Ausgänge im Betrieb: Dienst je Domain, Senden bei Änderung, Abweichung, Aktionen, Schaltfehler."""
import asyncio

import pytest

from anbindung.ausgaenge import (Ausgaenge, befehlswert_aus_zustand, begrenzen, klappen_befehl,
                                 zugewiesene_ausgaenge)
from kern.typen import AKTION_SNIFFER_RESTART, AKTION_WARTUNG_AUS

ROLLEN = {"ausgang_klappe": "cover.k", "ausgang_heartbeat": "number.hb", "ausgang_neustart": "button.n",
          "wartung": "input_boolean.w"}


class Stand:
    def __init__(self, rollen=None, ist=None, invertiert=False, y0=0.0, fehler=None):
        self.rollen = dict(ROLLEN if rollen is None else rollen)
        self.ist = ist
        self.kennlinie = (invertiert, y0)
        self.fehler = fehler
        self.aufrufe = []
        self.stoerungen = []
        self.jetzt = 1000.0
        self.a = Ausgaenge(self.schalten, lambda: self.rollen, lambda eid: self.ist, lambda: self.kennlinie,
                           lambda eid: self.attribute, self.stoerungen.append, lambda: self.jetzt, sicher_pause_s=0)
        self.attribute = {}

    async def schalten(self, domain, dienst, eid, daten):
        self.aufrufe.append((f"{domain}.{dienst}", eid, daten))
        if self.fehler:
            raise self.fehler


def lauf(koroutine):
    return asyncio.run(koroutine)


@pytest.mark.parametrize("eid, soll, erwartet", [
    ("cover.k", 37, ("cover", "set_cover_position", {"position": 37}, 37)),
    ("number.k", 0, ("number", "set_value", {"value": 0}, 0)),
    ("input_number.k", 100, ("input_number", "set_value", {"value": 100}, 100)),
    ("light.k", 50, ("light", "turn_on", {"brightness_pct": 50, "transition": 0}, 50)),
    ("light.k", 100, ("light", "turn_on", {"brightness_pct": 100, "transition": 0}, 100)),
    ("light.k", 0, ("light", "turn_off", None, 0)),     # 0 ist beim Licht sicher „zu“
])
def test_dienst_je_domain(eid, soll, erwartet):
    assert klappen_befehl(eid, soll) == erwartet


def test_domain_ohne_stellmoeglichkeit():
    assert klappen_befehl("switch.k", 50) is None


@pytest.mark.parametrize("soll, y0, helligkeit", [(100, 2, 100), (50, 2, 60), (1, 2, 21), (10, 2, 28)])
def test_startspannung_wie_automation(soll, y0, helligkeit):
    assert klappen_befehl("light.k", soll, False, y0)[2]["brightness_pct"] == helligkeit


def test_startspannung_null_bleibt_aus():
    assert klappen_befehl("light.k", 0, False, 2)[1] == "turn_off"


def test_invertiert_100_prozent_heisst_ausgabe_null():
    assert klappen_befehl("cover.k", 100, True)[2] == {"position": 0}
    assert klappen_befehl("light.k", 100, True)[1] == "turn_off"
    assert klappen_befehl("light.k", 0, True, 0)[2]["brightness_pct"] == 100


@pytest.mark.parametrize("roh, wert", [(-5, 0), (140, 100), (55.4, 55), ("x", 100), (None, 100), (float("nan"), 100)])
def test_unbrauchbares_soll_oeffnet(roh, wert):
    assert begrenzen(roh) == wert


def test_senden_bei_aenderung_und_spaetestens_alle_5_min():
    async def ablauf():
        s = Stand()
        assert await s.a.klappe(40, 1000)
        assert await s.a.klappe(40, 1299)
        assert len(s.aufrufe) == 1
        await s.a.klappe(41, 1299)
        assert len(s.aufrufe) == 2
        await s.a.klappe(41, 1599)
        assert len(s.aufrufe) == 3
        assert s.a.gesendet == 41
    lauf(ablauf())


def test_fehlgeschlagener_befehl_wird_wiederholt_und_bricht_nichts_ab():
    async def ablauf():
        s = Stand(fehler=OSError("weg"))
        assert not await s.a.klappe(40, 1000)
        assert not await s.a.klappe(40, 1001)
        assert len(s.aufrufe) == 2 and s.a.gesendet is None
        s.fehler = None
        assert await s.a.klappe(40, 1002)
        assert s.a.gesendet == 40
    lauf(ablauf())


def test_mehrere_fehler_in_folge_sind_eine_stoerung():
    async def ablauf():
        s = Stand(fehler=OSError("weg"))
        for t in range(2):
            await s.a.klappe(40, 1000 + t)
        assert s.stoerungen == []
        for t in range(2, 5):
            await s.a.klappe(40, 1000 + t)
        assert len(s.stoerungen) == 1 and s.a.stoerung and "keine Befehle" in s.a.stoerung
        s.fehler = None
        await s.a.klappe(40, 1010)
        assert s.a.stoerung is None
    lauf(ablauf())


# ---- Klappe folgt nicht --------------------------------------------------------------

class Antrieb:
    """Sekundentakt: Antrieb mit Laufzeit, die Rückmeldung hinkt 12 s nach und steht in der Mitte zu hoch."""

    def __init__(self, ist=0.0, laufzeit=150.0, fehler=5.9):
        self.s = Stand(rollen={**ROLLEN, "klappe_ist": "sensor.ist"}, ist=ist)
        self.pos, self.laufzeit, self.fehler = float(ist), laufzeit, fehler
        self.klemmt = False
        self.alt = [float(ist)] * 12
        self.t = 0

    async def fahren(self, soll, dauer):
        for _ in range(dauer):
            if not self.klemmt:
                schritt = 100 / self.laufzeit
                self.pos += max(-schritt, min(schritt, soll - self.pos))
            p = self.alt.pop(0)
            self.alt.append(self.pos)
            self.s.ist = p + self.fehler * min(1.0, p / 10, (100 - p) / 10)
            if self.t % 5 == 0:
                await self.s.a.klappe(soll, 1000 + self.t)
            self.t += 1

    @property
    def meldungen(self):
        return self.s.stoerungen


def test_gesunder_antrieb_auf_langem_weg_meldet_nichts():
    """12.12.2026, 10:38: 100 → 10 %. Nach 120 s stand die Klappe noch bei 24 %, danach bleibend bei 15,9 %."""
    async def ablauf():
        a = Antrieb(ist=100)
        await a.fahren(100, 60)
        await a.fahren(10, 1800)
        assert a.s.ist == pytest.approx(15.9)
        for soll in (100, 0, 100, 10, 45, 8):
            await a.fahren(soll, 300)
        assert a.meldungen == []
    lauf(ablauf())


@pytest.mark.parametrize("takt", [15, 40, 60, 100])
def test_staendig_neues_soll_gesund_ruhig_geklemmt_gemeldet(takt):
    async def ablauf():
        a = Antrieb(ist=50)
        for i in range(3600 // takt):
            await a.fahren(100 if i % 2 else 10, takt)
        assert a.meldungen == []
        a.klemmt = True
        beginn, anzahl = a.t, 0
        while not a.meldungen and a.t - beginn < 900:
            await a.fahren(100 if anzahl % 2 else 10, takt)
            anzahl += 1
        assert a.meldungen and a.t - beginn <= 300
        for i in range(20):
            await a.fahren(100 if i % 2 else 10, takt)
        assert len(a.meldungen) == 1        # solange sie klemmt, keine zweite
    lauf(ablauf())


def test_schleichend_wanderndes_soll_entdeckt_den_klemmer():
    """Der Regler verstellt alle 5 s um 1 %: Jede Änderung wäre ein Neubeginn der alten Frist."""
    async def ablauf():
        a = Antrieb(ist=40)
        await a.fahren(40, 120)
        a.klemmt = True
        for i in range(60):
            await a.fahren(40 + min(i, 40), 5)
        assert len(a.meldungen) == 1
    lauf(ablauf())


@pytest.mark.parametrize("steht, soll, hoechstens", [
    (100, 10, 200),     # klemmt offen
    (5, 100, 210),      # klemmt fast zu
    (0, 10, 80),        # zu statt Glutstellung: die Glut erstickt
    (24, 10, 85),       # bleibt auf dem Weg stecken
    (40, 55, 90),       # kleiner Weg
])
def test_klemmer_werden_gemeldet(steht, soll, hoechstens):
    async def ablauf():
        a = Antrieb(ist=steht, fehler=0)
        a.klemmt = True
        await a.fahren(soll, hoechstens + 10)
        assert a.meldungen == [f"Die Klappe folgt nicht: Soll {soll} %, Ist {steht} %."]
        await a.fahren(soll, 3600)
        assert len(a.meldungen) == 1
    lauf(ablauf())


def test_stecken_geblieben_mitten_in_der_fahrt_und_wieder_geloest():
    async def ablauf():
        a = Antrieb(ist=100)
        await a.fahren(10, 60)
        a.klemmt = True
        await a.fahren(10, 180)
        assert len(a.meldungen) == 1 and a.s.a.stoerung
        a.klemmt = False
        await a.fahren(10, 120)
        assert a.s.a.stoerung is None
        a.klemmt = True         # Ein neuer Klemmer meldet sich neu.
        await a.fahren(100, 260)
        assert len(a.meldungen) == 2
    lauf(ablauf())


def test_rauschen_der_rueckmeldung_verdeckt_keinen_klemmer():
    async def ablauf():
        s = Stand(rollen={**ROLLEN, "klappe_ist": "sensor.ist"})
        for i in range(60):
            s.ist = 60 + (1.4 if i % 2 else -1.4)
            await s.a.klappe(30, 1000 + 5 * i)
        assert len(s.stoerungen) == 1
    lauf(ablauf())


def test_kriechender_antrieb_wird_gemeldet_ein_traeger_nicht():
    async def ablauf():
        a = Antrieb(ist=100, laufzeit=240)
        await a.fahren(10, 600)
        assert a.meldungen == []
        b = Antrieb(ist=100, laufzeit=1000)
        await b.fahren(10, 400)
        assert len(b.meldungen) == 1
    lauf(ablauf())


@pytest.mark.parametrize("ist, soll, gemeldet", [(50, 40, False), (30, 40, False), (51, 40, True), (29, 40, True),
                                                 (15.9, 10, False), (5, 10, False), (4, 10, True), (0, 5, False)])
def test_bleibende_abweichung(ist, soll, gemeldet):
    async def ablauf():
        s = Stand(rollen={**ROLLEN, "klappe_ist": "sensor.ist"}, ist=ist)
        for t in range(0, 900, 5):
            await s.a.klappe(soll, 1000 + t)
        assert bool(s.stoerungen) == gemeldet
    lauf(ablauf())


def test_ohne_rueckmeldung_und_ueber_luecken_kein_alarm():
    async def ablauf():
        s = Stand(rollen={**ROLLEN, "klappe_ist": "sensor.ist"}, ist=None)
        for t in range(0, 900, 5):
            await s.a.klappe(40, 1000 + t)
        s.ist = 100
        await s.a.klappe(40, 2000)
        await s.a.klappe(40, 9000)      # zwei Stunden ohne Lauf sind kein zweistündiger Stillstand
        assert s.stoerungen == []
    lauf(ablauf())


def test_rueckmeldung_des_ausgangs_selbst_vergleicht_die_ausgabe():
    async def ablauf():
        s = Stand(rollen={**ROLLEN, "klappe_ist": "cover.k"}, ist=70, invertiert=True)
        for t in range(0, 600, 5):
            await s.a.klappe(30, 1000 + t)
        assert s.stoerungen == []
    lauf(ablauf())


def test_heartbeat_wechselt_immer_und_bleibt_im_bereich():
    async def ablauf():
        s = Stand()
        s.attribute = {"min": 5, "max": 8}
        for t in range(9):
            await s.a.heartbeat(1000 + t)
        werte = [a[2]["value"] for a in s.aufrufe]
        assert all(a[0] == "number.set_value" and a[1] == "number.hb" for a in s.aufrufe)
        assert all(5 <= w <= 8 for w in werte) and all(x != y for x, y in zip(werte, werte[1:]))
    lauf(ablauf())


@pytest.mark.parametrize("aktion, rollen, erwartet", [
    (AKTION_WARTUNG_AUS, {"wartung": "input_boolean.w"}, ("input_boolean.turn_off", "input_boolean.w", None)),
    (AKTION_WARTUNG_AUS, {"wartung": "switch.w"}, ("switch.turn_off", "switch.w", None)),
    (AKTION_SNIFFER_RESTART, {"ausgang_neustart": "button.n"}, ("button.press", "button.n", None)),
    (AKTION_SNIFFER_RESTART, {"ausgang_neustart": "script.n"}, ("script.turn_on", "script.n", None)),
])
def test_aktion_geht_an_ihre_rolle(aktion, rollen, erwartet):
    s = Stand(rollen=rollen)
    assert lauf(s.a.aktion(aktion)) and s.aufrufe == [erwartet]


@pytest.mark.parametrize("aktion", [AKTION_WARTUNG_AUS, AKTION_SNIFFER_RESTART])
def test_fehlende_rolle_wird_geloggt_und_nichts_geschaltet(aktion, caplog):
    s = Stand(rollen={})
    assert not lauf(s.a.aktion(aktion)) and s.aufrufe == []
    assert any("nicht ausgeführt" in r.getMessage() for r in caplog.records)


def test_ohne_klappenrolle_und_watchdogrolle_wird_nichts_geschaltet():
    async def ablauf():
        s = Stand(rollen={})
        assert not await s.a.klappe(40, 1000) and not await s.a.heartbeat(1000) and not await s.a.sicher_stellen()
        assert s.aufrufe == []
    lauf(ablauf())


def test_sicher_stellen_sendet_auch_ohne_aenderung_und_versucht_es_mehrfach():
    async def ablauf():
        s = Stand()
        await s.a.klappe(100, 1000)
        s.fehler = OSError("weg")
        assert not await s.a.sicher_stellen()
        assert len(s.aufrufe) == 4
        s.fehler = None
        assert await s.a.sicher_stellen()
        assert s.aufrufe[-1] == ("cover.set_cover_position", "cover.k", {"position": 100})
    lauf(ablauf())


def test_zugewiesene_ausgaenge_ohne_reine_eingaenge():
    rollen = {**ROLLEN, "pumpe": "switch.pumpe", "klappe_ist": "cover.k", "abgas": "sensor.a"}
    assert zugewiesene_ausgaenge(rollen) == {"cover.k", "number.hb", "button.n", "input_boolean.w"}
    # Wer dieselbe Entität als Pumpe und Wartung einträgt, bekommt sie nicht schaltbar.
    gleich = {"pumpe": "switch.x", "wartung": "switch.x", "ausgang_klappe": "cover.k"}
    assert zugewiesene_ausgaenge(gleich) == {"cover.k"}


def test_stoerung_quittieren_setzt_zurueck_und_meldet_erneut():
    async def ablauf():
        s = Stand(fehler=OSError("weg"))
        for t in range(3):
            await s.a.klappe(40, 1000 + t)
        assert s.a.stoerung
        assert "keine Befehle" in s.a.stoerung_quittieren()
        assert s.a.stoerung is None
        for t in range(3):
            await s.a.klappe(40, 1010 + t)
        assert len(s.stoerungen) == 2
    lauf(ablauf())


# ---- Fremdes Schreiben auf den Klappenausgang --------------------------------------

@pytest.mark.parametrize("eid, zustand, attribute, erwartet", [
    ("input_number.k", "40.0", {}, 40.0),
    ("number.k", "7", {}, 7.0),
    ("light.k", "off", {}, 0.0),
    ("light.k", "on", {"brightness": 255}, 100.0),
    ("light.k", "on", {}, None),
    ("input_number.k", "unavailable", {}, None),
    ("cover.k", "open", {"current_position": 40}, None),    # Iststellung, fährt langsam nach
])
def test_befehlswert_aus_zustand(eid, zustand, attribute, erwartet):
    assert befehlswert_aus_zustand(eid, {"state": zustand, "attributes": attribute}) == erwartet


@pytest.mark.parametrize("invertiert, y0", [(False, 0.0), (True, 0.0), (False, 2.0), (True, 9.5)])
def test_fremder_wert_nach_derselben_umrechnung_wie_beim_senden(invertiert, y0):
    for eid in ("input_number.k", "light.k"):
        st = Stand(rollen={"ausgang_klappe": eid}, invertiert=invertiert, y0=y0)
        assert st.a.fremder_wert(eid, {"state": "40"}, st.jetzt) is None       # noch nichts gesendet
        lauf(st.a.klappe(63, st.jetzt))
        _, _, daten = st.aufrufe[-1]
        if eid.startswith("light."):
            echo = {"state": "on", "attributes": {"brightness": round(daten["brightness_pct"] * 255 / 100)}}
            fremd = {"state": "on", "attributes": {"brightness": round(min(daten["brightness_pct"] + 5, 100) * 255 / 100)
                                                   if daten["brightness_pct"] < 95 else 100}}
        else:
            echo = {"state": f"{daten['value']}.0"}
            fremd = {"state": str(daten["value"] + 5)}
        assert st.a.fremder_wert(eid, echo, st.jetzt) is None
        assert st.a.fremder_wert(eid, fremd, st.jetzt) is not None
        assert st.a.fremder_wert("input_number.anders", {"state": "1"}, st.jetzt) is None


def test_echo_eines_eben_ueberholten_befehls_zaehlt_nicht():
    st = Stand(rollen={"ausgang_klappe": "input_number.k"})
    lauf(st.a.klappe(60, st.jetzt))
    lauf(st.a.klappe(70, st.jetzt + 1))
    assert st.a.fremder_wert("input_number.k", {"state": "60.0"}, st.jetzt + 2) is None
    assert st.a.fremder_wert("input_number.k", {"state": "60.0"}, st.jetzt + 30) == 60.0
    assert st.a.fremder_wert("input_number.k", {"state": "70.6"}, st.jetzt + 30) is None   # bis 1 %-Punkt
    st.a.vergessen()
    assert st.a.fremder_wert("input_number.k", {"state": "10"}, st.jetzt + 30) is None

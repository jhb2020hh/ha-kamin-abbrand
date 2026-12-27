"""Reine Hilfsfunktionen der Verlaufsgrafik, ausgeführt in Node. Ohne Node übersprungen."""
import json
import shutil
import subprocess
from pathlib import Path

import pytest

WEB = Path(__file__).resolve().parents[2] / "kamin_abbrand" / "app" / "web"
NODE = shutil.which("node")
pytestmark = pytest.mark.skipif(NODE is None, reason="Node fehlt")


def js(ausdruck):
    skript = ("globalThis.matchMedia = () => ({ addEventListener() {} });\n" + (WEB / "verlauf.js").read_text(encoding="utf-8")
              + f"\nconsole.log(JSON.stringify({ausdruck}));")
    lauf = subprocess.run([NODE, "-"], input=skript, capture_output=True, text=True, timeout=30, env={"TZ": "Europe/Berlin"})
    assert lauf.returncode == 0, lauf.stderr
    return json.loads(lauf.stdout)


def test_naechster_index_bei_ungleichen_abstaenden():
    assert js("[-5, 0, 6, 59, 100, 1900, 9999].map((z) => naechsterIndex([0, 10, 20, 100, 3600], z))") == [0, 0, 1, 2, 3, 4, 4]
    assert js("[naechsterIndex([], 5), naechsterIndex([7], 5)]") == [-1, 0]


@pytest.mark.parametrize("min_, max_, anzahl, erwartet", [
    (0, 343, 5, (0, 400, 100)), (0, 230, 5, (0, 250, 50)), (0, 100, 5, (0, 100, 20)), (0, 4.7, 2, (0, 5, 5)), (-3, 12, 2, (-10, 20, 10))])
def test_achse_hat_runde_werte_und_umfasst_alles(min_, max_, anzahl, erwartet):
    a = js(f"achseRund({min_}, {max_}, {anzahl})")
    assert (a["von"], a["bis"], a["schritt"]) == erwartet


@pytest.mark.parametrize("stunden", [1, 3, 6, 12])
@pytest.mark.parametrize("anzahl", [4, 5, 15])
def test_zeitmarken_auf_runden_zeiten(stunden, anzahl):
    von = 1_797_070_123       # krumme Zeit im Winter
    marken = js(f"zeitMarken({von}, {von + stunden * 3600}, {anzahl})")
    assert 2 <= len(marken) <= anzahl + 1
    schritt = marken[1] - marken[0]
    assert all((z + 3600) % schritt == 0 for z in marken) and all(von <= z <= von + stunden * 3600 for z in marken)


def test_phasen_fassen_gleiche_zusammen_und_lassen_luecken():
    assert js("phasenAbschnitte([0, 10, 20, 30, 40], ['A', 'A', null, 'B', 'B'])") == [
        {"phase": "A", "von": 0, "bis": 20}, {"phase": "B", "von": 30, "bis": 40}]


def test_reihe_ohne_schluessel_oder_nur_null_gilt_als_nicht_da():
    assert js("REIHEN.filter((r) => reiheDa({ zeit: [1, 2], t: [null, 5], twt: [null, null], klappe: [0, 0] }, r)).map((r) => r.k)") == ["t", "klappe"]


def test_zeitraum_bleibt_im_angebot_des_servers():
    from anbindung.web import MAX_STUNDEN
    assert js("VERLAUF_STUNDEN")[-1] <= MAX_STUNDEN and js("stunden") in js("VERLAUF_STUNDEN")


def test_fahne_nennt_auch_eine_kurze_oeffnung_zwischen_zwei_punkten():
    ergebnis = js("[0, 1, 2].map((i) => ereignisTexte([0, 60, 120], i, [[50, 62]], [{ zeit: 118, art: 'temperatur' }]))")
    assert ergebnis == [[], ["Tür offen 12 s"], ["Auflage"]]


def test_fahne_bei_langer_oeffnung_und_nachlegen():
    ergebnis = js("ereignisTexte([0, 60, 120], 1, [[0, 600]], [{ zeit: 61, art: 'nachlegen' }])")
    assert ergebnis == ["Tür offen 10 min", "Nachgelegt"]


def test_fahne_trifft_die_marke_auch_neben_dem_punkt():
    ausdruck = "[0, 1, 2].map((i) => ereignisTexte([0, 10, 100], i, [], [{ zeit: 11, art: 'abbrand' }], 15))"
    assert js(ausdruck) == [["Auflage"], ["Auflage"], []]


def test_ereignisschalter_nur_mit_ereignis_im_zeitraum():
    d = "{ tueren: [[10, 20]], auflagen: [{ zeit: 500 }] }"
    assert js(f"EREIGNISSE.map((e) => ereignisDa({d}, e, 100, 1000))") == [False, True]
    assert js("EREIGNISSE.map((e) => ereignisDa({}, e, 0, 10))") == [False, False]


@pytest.mark.parametrize("gruppe, werte, erwartet", [
    ("t", [20, 343], (0, 400, 100)), ("t", [20, 40], (0, 100, 20)),
    ("twt", [20, 65], (20, 70, 10)), ("twt", [41, 43], (30, 55, 5)), ("twt", [], (20, 40, 5)),
    ("k", [3, 7], (0, 100, 25)), ("kw", [0.5], (0, 4, 1)), ("kw", [11], (0, 15, 5)), ("zug", [3, 8], (0, 10, 2)), ("zug", [-3, 12], (-5, 15, 5))])
def test_skalenbereich_je_gruppe(gruppe, werte, erwartet):
    a = js(f"skalaBereich('{gruppe}', {werte})")
    assert (a["von"], a["bis"], a["schritt"]) == erwartet


@pytest.mark.parametrize("text, einheit, erwartet", [
    ("2", "h", 2), ("1,5", "h", 1.5), ("1.5", "d", 36), (" 3 ", "h", 3), (",5", "h", 0.5), ("0,25", "h", 0.25), ("30", "d", 720), ("720", "h", 720),
    ("", "h", None), ("  ", "d", None), ("0,2", "h", False), ("0", "h", False), ("721", "h", False), ("31", "d", False), ("-1", "h", False),
    ("1,2,3", "h", False), ("abc", "h", False), ("1e2", "h", False), (".", "h", False)])
def test_freier_zeitraum_lesen(text, einheit, erwartet):
    ergebnis = js(f"zeitraumLesen({json.dumps(text)}, '{einheit}')")
    assert ergebnis is erwartet if erwartet is None or erwartet is False else ergebnis == erwartet


def test_grenzen_wie_im_server_und_nachfuehrtakt():
    from anbindung.web import MAX_STUNDEN, MIN_STUNDEN
    assert js("[VERLAUF_MIN_H, VERLAUF_MAX_H]") == [MIN_STUNDEN, MAX_STUNDEN]
    assert js("[0.25, 12, 13, 48, 49, 720].map(nachfuehrTakt)") == [10000, 10000, 60000, 60000, 300000, 300000]


def test_leertext_fuer_krumme_werte_und_tage():
    assert js("[1, 3, 1.5, 24, 60, 72].map(zeitraumText)") == [
        "der letzten Stunde", "den letzten 3 Stunden", "den letzten 1,5 Stunden", "den letzten 24 Stunden", "den letzten 2,5 Tagen", "den letzten 3 Tagen"]


@pytest.mark.parametrize("tage", [1, 2, 3, 7, 14, 30])
@pytest.mark.parametrize("anzahl", [4, 6, 15])       # 4: Handy
def test_lange_zeitmarken_bleiben_wenige_und_auf_vollen_stunden(tage, anzahl):
    von = 1_797_070_123
    bis = von + tage * 86400
    marken = js(f"zeitMarken({von}, {bis}, {anzahl}).map((z) => [z, new Date(z * 1000).getHours(), new Date(z * 1000).getMinutes()])")
    assert 1 <= len(marken) <= anzahl + 1
    assert all(von <= z <= bis and minute == 0 for z, _, minute in marken)
    if (bis - von) / anzahl > 43200:
        assert all(stunde == 0 for _, stunde, _ in marken)


@pytest.mark.parametrize("von, tage, anzahl", [
    ("2026-10-23T12:00:00", 4, 5), ("2027-03-26T12:00:00", 4, 5),       # Tagesschritte über die Umstellung
    ("2026-10-24T12:00:00", 2, 5), ("2027-03-27T12:00:00", 2, 5)])      # 12-Stunden-Schritte
def test_zeitmarken_ueber_die_zeitumstellung(von, tage, anzahl):
    marken = js(f"(() => {{ const v = new Date('{von}').getTime() / 1000; return zeitMarken(v, v + {tage * 86400}, {anzahl})"
                ".map((z) => [z, new Date(z * 1000).getHours()]); })()")
    assert len(marken) >= 3 and len({z for z, _ in marken}) == len(marken)
    assert {stunde for _, stunde in marken} <= ({0} if tage == 4 else {0, 12})


def test_zeitbeschriftung_datum_und_uhrzeit():
    ausdruck = ("(() => { const m = new Date('2026-12-24T00:00:00').getTime() / 1000, u = m + 43200;"
                "return [zeitText(m, 86400, 604800), zeitText(u, 21600, 172800), zeitText(m, 21600, 172800), zeitText(m, 3600, 21600), tagUhr(u - 480)]; })()")
    assert js(ausdruck) == ["24.12.", "12:00", "24.12.", "00:00", "Do 24.12. 11:52"]


def test_viele_ereignisse_werden_gezaehlt():
    assert js("ereignisseKurz(['Tür offen 3 s', 'Auflage', 'Tür offen 2 min', 'Auflage', 'Auflage'])") == ["2× Tür offen", "3× Auflage"]
    assert js("ereignisseKurz(['Tür offen 3 s', 'Auflage'])") == ["Tür offen 3 s", "Auflage"]

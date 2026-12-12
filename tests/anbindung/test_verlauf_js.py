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

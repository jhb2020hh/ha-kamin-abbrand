"""Holzrechnung: Kontrollwerte und die Bewertung der Tage."""
from dataclasses import replace

import pytest

from anbindung.anlagenprofil import Anlagenprofil, Holz
from kern import holz
from kern import wirtschaft as w

PROFIL = Anlagenprofil(holz=Holz(preis=0.2, preis_einheit="kg", heizwert=4.0, nutzungsgrad_ofen=0.8, kg_je_auflage=5))


def konfig(quelle="waerme", anteil=0.5, profil=PROFIL):
    return w.konfiguration_aus(profil, {}, quelle, anteil)


def zeile(**werte):
    return {"auflagen": 4, "holz_kg": 20.0, "holz_eur": 4.0, "brikett_auflagen": 0, "brikett_kg": 0.0,
            "waerme_holz_kwh": 64.0, "waerme_zaehler_kwh": 40.0, "s": 86400.0, "waerme_s": 86400.0,
            "waerme_luecke": False, "t_s": 0.0, "t_summe": 0.0, "verbrauch_kwh": None} | werte


def u_fuer(wassergehalt):
    return 100 * wassergehalt / (1 - wassergehalt)


def test_heizwert_und_gewicht_je_raummeter():
    assert holz.heizwert("laub", 18) == pytest.approx(4.13, abs=0.005)
    assert holz.heizwert("buche", 18) == pytest.approx(4.1, abs=0.05)
    assert holz.heizwert("laub") == holz.heizwert("laub", 18)
    assert holz.heizwert("laub", u_fuer(0.15)) == pytest.approx(4.15, abs=0.005)
    assert holz.heizwert("nadel", u_fuer(0.15)) == pytest.approx(4.32, abs=0.005)
    assert holz.kg_je_rm("buche", u_fuer(0.15)) == pytest.approx(459, abs=1)
    assert holz.kg_je_rm("laub") is None and holz.kg_je_rm("nadel") is None
    assert all(holz.heizwert(a, u) > 0 for a in holz.ARTEN for u in (0, 100))


def test_menge_aus_waerme_und_briketts_gehen_vorher_ab():
    assert holz.holz_kg(40, 0, 5.3, 4.0, 0.5) == pytest.approx(20)
    assert holz.holz_kg(40, 4, 5.3, 4.0, 0.5) == pytest.approx((40 - 4 * 5.3 * 0.5) / 2)
    assert holz.holz_kg(1, 10, 5.3, 4.0, 0.5) == 0
    assert holz.holz_kg(40, 0, 5.3, 0.0, 0.5) is None
    assert holz.wiegung_anteil(40, 20, 4.0) == pytest.approx(0.5)
    assert holz.wiegung_anteil(40, 0, 4.0) is None
    assert holz.wasseranteil_vorgabe(0.8, 0.7) == pytest.approx(0.8 / 1.7)


def test_vorgabe_und_gewogener_anteil():
    assert konfig(anteil=None).wasseranteil == pytest.approx(0.8 / 1.7)
    assert w.konfiguration_aus(PROFIL, {}).holz_quelle == "auflagen"
    assert konfig().wasseranteil == 0.5


def test_tag_bucht_aus_waerme_nur_bei_dieser_quelle():
    e = w.tag_auswerten(zeile(), konfig(), True)
    assert e["holz_kg_kosten"] == pytest.approx(20) and e["holz_eur_kosten"] == pytest.approx(4.0)
    e = w.tag_auswerten(zeile(), konfig("auflagen"), True)
    assert e["holz_kg_kosten"] is None and e["holz_eur_kosten"] is None


@pytest.mark.parametrize("werte", [{"waerme_luecke": True}, {"waerme_s": 40000.0}, {"waerme_zaehler_kwh": None}])
def test_unvollstaendiger_tag_hat_keine_menge(werte):
    z = zeile(**werte)
    assert w.holz_kg_waerme(z, konfig()) is None and w.tag_auswerten(z, konfig(), True)["holz_eur_kosten"] is None
    assert w.holz_summe([z], konfig(), 400) is None


def test_ohne_preis_null_euro_und_auch_ohne_feuer_bewertet():
    k = konfig(profil=replace(PROFIL, holz=replace(PROFIL.holz, preis=None)))
    e = w.tag_auswerten(zeile(waerme_zaehler_kwh=0.0, waerme_holz_kwh=0.0), k, True)
    assert e["holz_kg_kosten"] == 0 and e["holz_eur_kosten"] == 0
    assert w.tag_auswerten(zeile(), k, True)["holz_eur_kosten"] == 0


def test_summe_zaehlt_nur_holzauflagen_und_volle_tage():
    s = w.holz_summe([zeile(brikett_auflagen=1, brikett_kg=2.0), zeile(waerme_luecke=True)], konfig(), 400)
    kg = (40 - 2 * 5.3 * 0.5) / 2
    assert s["kg"] == pytest.approx(kg) and s["rm"] == pytest.approx(kg / 400) and s["tage"] == 1
    assert s["auflagen"] == 3 and s["kg_je_auflage"] == pytest.approx(kg / 3)
    assert s["kg_nach_auflagen"] == 20 and s["kwh"] == 40
    assert w.holz_summe([zeile(auflagen=0)], konfig(), 400)["kg_je_auflage"] is None


def test_amortisation_nimmt_den_wirksamen_betrag_plus_briketts():
    a = w.amortisation([{"holz_eur": 4.0, "holz_eur_kosten": 6.0, "brikett_eur": 1.0},
                        {"holz_eur": 4.0, "holz_eur_kosten": None}], {}, None, None)
    assert a["holz_eur"] == pytest.approx(11.0)

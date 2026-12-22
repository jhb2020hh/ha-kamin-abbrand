"""Laufzeiten nach den Regeln der Automation „Dauer erfassen“."""
from kern.abbrand_dauer import DauerStand, anzeige, aus_daten, fortschreiben
from kern.auflage import BEI_ABBRAND, NACHLEGEN, TEMPERATUR
from kern.typen import ABBRAND, ANHEIZEN, AUSBRAND, GLUT, STANDBY, TUER_OFFEN

TAG = "2026-11-09"


def folge(s, *schritte, tag=TAG):
    for phase, minute in schritte:
        fortschreiben(s, phase, minute * 60.0, minute * 60.0, tag)


def test_abbrand_laeuft_von_tuer_bis_glut():
    s = DauerStand()
    folge(s, (STANDBY, 0), (TUER_OFFEN, 10), (ANHEIZEN, 11), (ABBRAND, 13), (AUSBRAND, 40), (GLUT, 55))
    assert s.letzte_min == 45.0 and s.anzahl_gesamt == 1 and s.anzahl_heute == 1 and not s.laeuft


def test_fehlstart_zaehlt_nicht():
    s = DauerStand()
    folge(s, (STANDBY, 0), (TUER_OFFEN, 10), (ANHEIZEN, 11), (STANDBY, 20))
    assert s.anzahl_gesamt == 0 and s.letzte_min is None and not s.laeuft


def test_nachlegen_beendet_den_vorigen_beim_oeffnen_der_tuer():
    s = DauerStand()
    folge(s, (STANDBY, 0), (TUER_OFFEN, 10), (ANHEIZEN, 11), (ABBRAND, 13), (AUSBRAND, 40), (TUER_OFFEN, 50), (ANHEIZEN, 51), (ABBRAND, 53))
    assert s.letzte_min == 40.0 and s.anzahl_gesamt == 1 and s.laeuft and s.start == 50 * 60.0


def test_mitternacht_setzt_nur_heute_zurueck():
    s = DauerStand()
    folge(s, (STANDBY, 0), (TUER_OFFEN, 10), (ANHEIZEN, 11), (ABBRAND, 13), (GLUT, 40))
    fortschreiben(s, GLUT, 40 * 60.0, 90 * 60.0, "2026-11-10")
    assert s.anzahl_heute == 0 and s.summe_heute_min == 0 and s.anzahl_gesamt == 1


def test_abbrand_ueber_mitternacht_zaehlt_zum_tag_des_endes():
    s = DauerStand()
    folge(s, (STANDBY, 0), (TUER_OFFEN, 10), (ANHEIZEN, 11), (ABBRAND, 13))
    folge(s, (GLUT, 70), tag="2026-11-10")
    assert s.anzahl_heute == 1 and s.summe_heute_min == 60.0


def test_erster_lauf_bucht_nichts():
    s = DauerStand(laeuft=True, start=60.0)
    assert fortschreiben(s, GLUT, 600.0, 600.0, TAG)
    assert s.anzahl_gesamt == 0 and s.laeuft


def test_anzeige_ohne_abbrand_hat_keinen_schnitt():
    a = anzeige(DauerStand(), 1000.0)
    assert a["aktuell_min"] is None and a["schnitt_heute_min"] is None and a["schnitt_gesamt_min"] is None


def test_anzeige_rechnet_schnitt_und_laufzeit():
    a = anzeige(DauerStand(laeuft=True, start=0.0, summe_gesamt_min=4932.0, anzahl_gesamt=102, summe_heute_min=90.0, anzahl_heute=2), 600.0)
    assert a["aktuell_min"] == 10.0 and a["schnitt_gesamt_min"] == 48.4 and a["schnitt_heute_min"] == 45.0


def test_verdorbener_stand_faengt_neu_an():
    assert aus_daten("kaputt") == DauerStand()
    assert aus_daten({"anzahl_gesamt": 3, "unbekannt": 1}).anzahl_gesamt == 3


# ---------- Auflagen über den Temperaturanstieg (kern/auflage.py) ----------

def schritt(s, phase, minute, beleg=None):
    fortschreiben(s, phase, minute * 60.0, minute * 60.0, TAG, beleg=beleg)


def test_temperaturbeleg_bestaetigt_ein_feuer_ohne_abbrand():
    s = DauerStand()
    folge(s, (STANDBY, 0), (TUER_OFFEN, 10), (ANHEIZEN, 11))
    schritt(s, ANHEIZEN, 20, TEMPERATUR)
    assert s.laeuft and s.start == 10 * 60.0
    folge(s, (AUSBRAND, 30), (GLUT, 40))
    assert s.anzahl_gesamt == 1 and s.letzte_min == 30.0 and not s.laeuft


def test_abbrand_nach_dem_temperaturbeleg_bestaetigt_nicht_noch_einmal():
    s = DauerStand()
    folge(s, (STANDBY, 0), (TUER_OFFEN, 10), (ANHEIZEN, 11))
    schritt(s, ANHEIZEN, 20, TEMPERATUR)
    folge(s, (ABBRAND, 25), (GLUT, 55))
    assert s.anzahl_gesamt == 1 and s.letzte_min == 45.0


def test_holz_zurechtlegen_und_flackern_nach_dem_temperaturbeleg_teilen_den_abbrand_nicht():
    s = DauerStand()
    folge(s, (STANDBY, 0), (TUER_OFFEN, 10), (ANHEIZEN, 11))
    schritt(s, ANHEIZEN, 20, TEMPERATUR)
    folge(s, (TUER_OFFEN, 22), (ANHEIZEN, 23), (AUSBRAND, 24), (ANHEIZEN, 26), (ABBRAND, 28), (GLUT, 55))
    assert s.anzahl_gesamt == 1 and s.letzte_min == 45.0


def test_neue_auflage_nach_feuer_ohne_abbrand_beendet_das_vorige():
    for beleg_beim_anheizen, beleg_beim_abbrand in ((TEMPERATUR, None), (None, BEI_ABBRAND)):
        s = DauerStand()
        folge(s, (STANDBY, 0), (TUER_OFFEN, 10), (ANHEIZEN, 11))
        schritt(s, ANHEIZEN, 20, TEMPERATUR)
        folge(s, (AUSBRAND, 30), (TUER_OFFEN, 50), (ANHEIZEN, 51))
        schritt(s, ANHEIZEN, 55, beleg_beim_anheizen)
        schritt(s, ABBRAND, 60, beleg_beim_abbrand)
        assert s.anzahl_gesamt == 1 and s.letzte_min == 40.0 and s.start == 50 * 60.0 and s.laeuft


def test_nachgelegt_zaehlt_nur_mit_gebuchter_auflage():
    s = DauerStand()
    folge(s, (STANDBY, 0), (TUER_OFFEN, 10), (ANHEIZEN, 11), (ABBRAND, 13), (TUER_OFFEN, 18), (ABBRAND, 21))
    assert s.nachlegen == 0                              # 5 min nach Beginn: geschürt, nichts gebucht
    schritt(s, TUER_OFFEN, 40)
    schritt(s, ABBRAND, 41, NACHLEGEN)
    assert s.nachlegen == 1 and s.start == 10 * 60.0 and s.anzahl_gesamt == 0


def test_stand_alter_fassung_laedt_und_ein_laufender_abbrand_laeuft_weiter():
    alt = DauerStand(phase=ABBRAND, start=600.0, kandidat=600.0, laeuft=True, nachlegen=1).als_dict()
    del alt["per_temperatur"]
    s = aus_daten(alt)
    assert s.laeuft and s.nachlegen == 1
    folge(s, (GLUT, 55))
    assert s.letzte_min == 45.0 and s.letzte_nachlegen == 1


def test_zweite_auflage_im_anheizen_beginnt_mit_dem_oeffnen_der_tuer():
    for phase, beleg in ((ANHEIZEN, TEMPERATUR), (ABBRAND, BEI_ABBRAND)):
        s = DauerStand()
        folge(s, (STANDBY, 0), (TUER_OFFEN, 10), (ANHEIZEN, 11))
        schritt(s, ANHEIZEN, 20, TEMPERATUR)
        folge(s, (TUER_OFFEN, 55), (ANHEIZEN, 56))
        schritt(s, phase, 62, beleg)
        assert s.anzahl_gesamt == 1 and s.letzte_min == 45.0 and s.start == 55 * 60.0 and s.laeuft
        folge(s, (ABBRAND, 65), (GLUT, 100))
        assert s.anzahl_gesamt == 2 and s.letzte_min == 45.0


def test_spaetes_oeffnen_ohne_buchung_teilt_den_abbrand_nicht():
    s = DauerStand()
    folge(s, (STANDBY, 0), (TUER_OFFEN, 10), (ANHEIZEN, 11))
    schritt(s, ANHEIZEN, 20, TEMPERATUR)
    folge(s, (TUER_OFFEN, 55), (ANHEIZEN, 56), (ABBRAND, 62), (GLUT, 100))
    assert s.anzahl_gesamt == 1 and s.letzte_min == 90.0


def test_nachlegen_erst_im_ausbrand_gebucht_bleibt_ein_abbrand():
    s = DauerStand()
    folge(s, (STANDBY, 0), (TUER_OFFEN, 10), (ANHEIZEN, 11), (ABBRAND, 13), (TUER_OFFEN, 40), (ABBRAND, 41), (AUSBRAND, 45))
    schritt(s, AUSBRAND, 48, NACHLEGEN)
    folge(s, (ANHEIZEN, 50), (ABBRAND, 52), (GLUT, 90))
    assert s.anzahl_gesamt == 1 and s.letzte_min == 80.0 and s.letzte_nachlegen == 1

"""Regelstand neu 0.8.0: Ziel je Auflage, sanfter Ausbrand, Glut-Rampe und „Holz liegt noch drin“."""
import pytest

from anbindung.betrieb import zustand_laden, zustand_sichern
from kern.steuerung import Steuerung
from kern.typen import (ABBRAND, ABKUEHLEN, ANHEIZEN, AUSBRAND, BRIKETTS, GLUT, NEU, PARITAET, STANDBY, STOERUNG,
                        TUER_OFFEN, WARTUNG, Eingaben, Parameter, Zustand)

T0 = 1_800_000_000.0
TAKT = 5


def steuerung(phase, seit=600, p=None, regelstand=NEU, **felder):
    felder.setdefault("letzter_lauf", T0 - TAKT)
    return Steuerung(p or Parameter(), Zustand(phase=phase, phase_seit=T0 - seit, **felder),
                     regelstand=regelstand, takt_s=TAKT)


class Lauf:
    """Eine Folge von Läufen im 5-s-Takt."""
    def __init__(self, st):
        self.st, self.jetzt = st, T0

    def __call__(self, dauer_s=TAKT, t=180.0, **felder):
        felder.setdefault("dp_alter_s", 2.0)
        aus = []
        for _ in range(max(1, int(dauer_s / TAKT))):
            aus.append(self.st.schritt(Eingaben(jetzt=self.jetzt, t=t, **felder)))
            self.jetzt += TAKT
        return aus

    def klappe(self, dauer_s=TAKT, t=180.0, **felder):
        return self(dauer_s, t, **felder)[-1].klappe


def ausbrand(klappe, p=None, **felder):
    return Lauf(steuerung(AUSBRAND, p=p, klappe_soll=klappe, t_maximum=220, t_phasenstart=180, **felder))


def glut_aus_ausbrand(klappe=60, p=None, **felder):
    """Der erste Lauf wechselt von Ausbrand in Glut."""
    lauf = ausbrand(klappe, p, **felder)
    lauf(t=125.0)
    assert lauf.st.zustand.phase == GLUT
    return lauf


# ---------- Ausbrand ----------

def test_ausbrand_von_100_schliesst_3_prozent_je_minute_und_haelt_bei_50():
    lauf = ausbrand(100)
    assert lauf.klappe(600) == 70
    assert lauf.klappe(600) == 50
    assert lauf.klappe(1800) == 50


def test_ausbrand_von_65():
    lauf = ausbrand(65)
    assert lauf.klappe(120) == 59
    assert lauf.klappe(600) == 50


def test_ausbrand_unter_50_geht_sofort_auf_50():
    assert ausbrand(30).klappe() == 50


def test_ausbrand_deckel_und_briketts():
    assert ausbrand(30, Parameter(klappe_max_abbrand=35)).klappe() == 35
    lauf = ausbrand(100)
    assert lauf.klappe(3600, brennstoff=BRIKETTS) == Parameter().klappe_min_abbrand_brikett


def test_ausbrand_paritaet_bleibt_bei_mindestens_60():
    st = steuerung(AUSBRAND, regelstand=PARITAET, klappe_soll=30, t_maximum=220)
    assert st.schritt(Eingaben(jetzt=T0, t=180.0)).klappe == 60


# ---------- Glut ----------

def test_glut_beginnt_hoechstens_beim_ausbrandwert():
    assert glut_aus_ausbrand(60).st.zustand.klappe_soll == 50
    assert glut_aus_ausbrand(37).st.zustand.klappe_soll <= 50


def test_glut_bei_125_grad_nie_unter_20():
    lauf = glut_aus_ausbrand()
    stellungen = [e.klappe for e in lauf(5400, t=125.0)]
    assert min(stellungen) == 20 and stellungen[-1] == 20
    assert stellungen == sorted(stellungen, reverse=True)


def test_glut_rampe_in_5er_stufen_und_endet_bei_10():
    lauf = glut_aus_ausbrand()
    stellungen = [e.klappe for e in lauf(900, t=95.0)]
    assert stellungen[-1] == 30
    stellungen += [e.klappe for e in lauf(900, t=95.0)]
    assert stellungen[-1] == 10
    assert all(k % 5 == 0 for k in stellungen)
    assert stellungen == sorted(stellungen, reverse=True)
    assert len(set(stellungen)) <= 9


def test_glut_dauer_einstellbar_und_null_heisst_sofort():
    lauf = glut_aus_ausbrand(p=Parameter(glut_schliessdauer=0))
    assert lauf.klappe(t=95.0) == 10


def test_glut_briketts_endet_bei_25():
    lauf = glut_aus_ausbrand(100)
    lauf(t=95.0, brennstoff=BRIKETTS)
    assert lauf.klappe(3600, t=95.0, brennstoff=BRIKETTS) == 25


def test_uebergang_abkuehlen_ohne_sprung_nach_unten():
    lauf = glut_aus_ausbrand()
    vorher = lauf.klappe(600, t=90.0)
    lauf(t=75.0)
    assert lauf.st.zustand.phase == ABKUEHLEN
    stellungen = [e.klappe for e in lauf(1500, t=75.0)]
    nach_oeffnen = stellungen[12:]          # die erste Minute steht Abkühlen wie bisher auf 100 %
    assert vorher - 5 <= nach_oeffnen[0] <= vorher
    rampe = nach_oeffnen[:(1800 - 600 - 70) // TAKT]      # bis die Rampe fertig ist
    assert all(0 <= a - b <= 5 for a, b in zip(rampe, rampe[1:]))
    assert rampe[-1] == 15
    assert nach_oeffnen[-1] < 10                          # danach gilt wieder der Abkühlwert


def test_abkuehlen_nach_hoechstdauer_haelt_20_solange_heiss():
    lauf = glut_aus_ausbrand(p=Parameter(glut_max_dauer=40))
    lauf(2500, t=125.0)
    assert lauf.st.zustand.phase == ABKUEHLEN
    assert lauf.klappe(600, t=125.0) == 20


def test_tuer_auf_in_glut_oeffnet_und_neuer_eintritt_startet_die_rampe_neu():
    lauf = glut_aus_ausbrand()
    lauf(1800, t=95.0)
    assert lauf.klappe(t=95.0, tuer_offen=True) == 100
    assert lauf.st.zustand.phase == TUER_OFFEN
    assert lauf.st.zustand.glut_seit is None and lauf.st.zustand.glut_start is None
    lauf(t=95.0)                                        # Tür zu: Anheizen
    lauf.st.zustand.phase_seit = lauf.jetzt - 700       # ohne Feuer zurück
    lauf(t=95.0)
    assert lauf.st.zustand.phase == GLUT
    assert lauf.klappe(t=95.0) == 50


def test_rampe_uebersteht_neustart(tmp_path):
    lauf = glut_aus_ausbrand()
    lauf(900, t=95.0)
    zustand_sichern(tmp_path / "z.json", lauf.st.zustand, lauf.jetzt)
    z = zustand_laden(tmp_path / "z.json", lauf.jetzt + 60)
    assert (z.glut_start, z.glut_seit) == (50, lauf.st.zustand.glut_seit)
    neu = Lauf(Steuerung(Parameter(), z, regelstand=NEU, takt_s=TAKT))
    neu.jetzt = lauf.jetzt
    assert neu.klappe(t=95.0) == 30


def test_glut_ohne_gemerkten_start_beginnt_eine_rampe():
    """Gesicherter Zustand aus einer früheren Version."""
    lauf = Lauf(steuerung(GLUT, klappe_soll=30))
    assert lauf.klappe(t=95.0) == 30
    assert lauf.klappe(1800, t=95.0) == 10


# ---------- Holz liegt noch drin ----------

@pytest.mark.parametrize("phase, seit, t, felder", [
    (AUSBRAND, 600, 180.0, dict(klappe_soll=40, t_maximum=220)),
    (GLUT, 3600, 95.0, dict(klappe_soll=10, glut_start=40, glut_seit=T0 - 3600)),
    (ABKUEHLEN, 600, 75.0, dict(klappe_soll=5)),
    (STANDBY, 600, 60.0, dict(klappe_soll=0)),
    (ABBRAND, 1000, 190.0, dict(klappe_soll=35, i_anteil=35, t_maximum=220)),
], ids=["ausbrand", "glut", "abkuehlen", "standby", "abbrand_unter_ziel"])
def test_restholz_haelt_die_klappe_offen(phase, seit, t, felder):
    p = Parameter(regler_verstaerkung=0.05)
    assert Lauf(steuerung(phase, seit, p, **felder)).klappe(t=t) < 60
    assert Lauf(steuerung(phase, seit, p, **felder)).klappe(t=t, restholz=True) == 60


def test_restholz_im_abbrand_nur_unter_dem_ziel():
    lauf = Lauf(steuerung(ABBRAND, 1000, klappe_soll=35, i_anteil=35, t_maximum=230))
    assert lauf.klappe(t=225.0, restholz=True) < 60


@pytest.mark.parametrize("phase, felder", [(ANHEIZEN, dict(t_phasenstart=150)), (WARTUNG, {}), (STOERUNG, {}),
                                           (TUER_OFFEN, {})])
def test_restholz_aendert_andere_phasen_nicht(phase, felder):
    # In der Wartung ist der Ofen kalt, sonst gilt es als Feuer.
    e = dict(t=30.0 if phase == WARTUNG else 150.0, wartung=phase == WARTUNG, tuer_offen=phase == TUER_OFFEN)
    if phase == STOERUNG:
        e["t_alter_s"] = e["dp_alter_s"] = 9000
    mit = Lauf(steuerung(phase, 100, **felder))
    ohne = Lauf(steuerung(phase, 100, **felder))
    assert mit.klappe(restholz=True, **e) == ohne.klappe(**e)
    assert mit.st.zustand.phase == phase


def test_handbetrieb_schlaegt_restholz():
    lauf = ausbrand(40)
    assert lauf.klappe(restholz=True, handbetrieb=True) == Parameter().klappe_manuell
    lauf = Lauf(steuerung(AUSBRAND, p=Parameter(klappe_manuell=15), klappe_soll=40, t_maximum=220))
    assert lauf.klappe(restholz=True, handbetrieb=True) == 15


@pytest.mark.parametrize("phase, t, felder", [
    (ABBRAND, 450.0, dict(klappe_soll=50, i_anteil=50, t_maximum=450)),
    (AUSBRAND, 450.0, dict(klappe_soll=60)),
])
def test_uebertemperatur_schlaegt_restholz(phase, t, felder):
    p = Parameter(t_ziel=500)
    lauf = Lauf(steuerung(phase, 1000, p, **felder))
    assert lauf.klappe(t=t, restholz=True) == Parameter().klappe_uebertemperatur


@pytest.mark.parametrize("phase, t, felder", [
    (ABBRAND, 190.0, dict(klappe_soll=40, i_anteil=40, t_maximum=220)),
    (AUSBRAND, 180.0, dict(klappe_soll=40, t_maximum=220)),
    (GLUT, 95.0, dict(klappe_soll=10, glut_start=40, glut_seit=T0 - 3600)),
])
def test_heisses_wasser_schlaegt_restholz(phase, t, felder):
    lauf = Lauf(steuerung(phase, 1000, **felder))
    assert lauf.klappe(t=t, restholz=True, twt_roh=88.0) <= Parameter().klappe_wasser


def test_restholz_gilt_nur_im_regelstand_neu():
    st = steuerung(GLUT, regelstand=PARITAET)
    assert st.schritt(Eingaben(jetzt=T0, t=100.0, restholz=True, ziel_auflage=160.0)).klappe == 10


# ---------- Ziel je Auflage ----------

def abbrand(p=None, **felder):
    felder.setdefault("t_maximum", 300)
    return Lauf(steuerung(ABBRAND, 1000, p, klappe_soll=50, i_anteil=50, **felder))


@pytest.mark.parametrize("auflage, ziel", [(None, 220), (180.0, 180), (100.0, 155), (300.0, 220)])
def test_ziel_je_auflage(auflage, ziel):
    assert abbrand()(t=200.0, ziel_auflage=auflage)[-1].ziel == ziel


def test_ziel_nie_ueber_dem_eingestellten():
    p = Parameter(t_ziel=140)
    assert abbrand(p)(t=200.0, ziel_auflage=130.0)[-1].ziel == 140


def test_ziel_springt_bei_neuer_auflage_zurueck():
    lauf = abbrand()
    assert lauf(t=200.0, ziel_auflage=180.0)[-1].ziel == 180
    assert lauf(t=200.0, ziel_auflage=None)[-1].ziel == 220


def test_ziel_fuehrt_den_regler():
    mit, ohne = abbrand(), abbrand()
    assert mit.klappe(120, t=200.0, ziel_auflage=180.0) < ohne.klappe(120, t=200.0)
    assert mit.st.zustand.i_anteil < ohne.st.zustand.i_anteil


def test_ziel_je_auflage_in_der_ausbrandbedingung():
    for auflage, phase in ((190.0, ABBRAND), (None, AUSBRAND)):
        lauf = abbrand(t_maximum=300)
        lauf(t=170.0, ziel_auflage=auflage)
        assert lauf.st.zustand.phase == phase


def test_ziel_wirkt_nicht_im_anheizen_und_nicht_bei_briketts():
    lauf = Lauf(steuerung(ANHEIZEN, 100, t_phasenstart=100))
    assert lauf(t=150.0, ziel_auflage=160.0)[-1].ziel == 220
    assert abbrand()(t=200.0, ziel_auflage=180.0, brennstoff=BRIKETTS)[-1].ziel == 220


def test_ziel_je_auflage_aus_ist_das_alte_verhalten():
    p = Parameter(ziel_je_auflage=0)
    mit, ohne = abbrand(p), abbrand(p)
    a = mit(600, t=170.0, ziel_auflage=180.0)
    b = ohne(600, t=170.0)
    assert [(x.klappe, x.ziel, x.zustand) for x in a] == [(x.klappe, x.ziel, x.zustand) for x in b]
    assert a[0].ziel == 220


def test_paritaet_kennt_kein_wirksames_ziel():
    st = steuerung(ABBRAND, 1000, regelstand=PARITAET, klappe_soll=50, i_anteil=50, t_maximum=300)
    assert st.schritt(Eingaben(jetzt=T0, t=200.0, ziel_auflage=160.0)).ziel is None


def test_glut_pendelt_nicht_an_der_100_grad_grenze():
    lauf = glut_aus_ausbrand()
    lauf(3000, t=110.0)
    assert lauf.klappe(t=100.0) == 20
    assert lauf.klappe(t=99.0) == 10
    assert lauf.klappe(t=101.0) == 10
    assert lauf.klappe(t=104.9) == 10
    assert lauf.klappe(t=105.0) == 20
    assert lauf.klappe(t=101.0) == 20


def test_restholz_oeffnet_bei_heissem_wasser_im_kuehlen_ausbrand_nicht_weiter():
    """Unter t_glut + 20 greift die Wassergrenze wie bisher nicht. Der Knopf hebt die Klappe dort trotzdem nicht an."""
    ohne, mit = ausbrand(50), ausbrand(50)
    assert mit.klappe(t=140.0, restholz=True, twt_roh=88.0) == ohne.klappe(t=140.0, twt_roh=88.0) == 50


# ---------- Deckel nach der Temperaturspitze ----------

def deckel_lauf(p=None, **felder):
    """Abbrand weit unter dem Ziel, der Regler steht ganz offen."""
    return Lauf(steuerung(ABBRAND, 1000, p, **{**dict(klappe_soll=100, i_anteil=95, t_maximum=180), **felder}))


def test_deckel_schliesst_nach_der_spitze_mit_der_schliessrate_auf_60():
    lauf = deckel_lauf()
    assert lauf.klappe(60, t=170.0) == 100
    stellungen = [e.klappe for e in lauf(300, t=170.0, spitze_vorbei=True)]
    assert stellungen[0] > 95 and stellungen[-1] == 60
    assert stellungen == sorted(stellungen, reverse=True)


def test_deckel_endet_mit_der_neuen_auflage():
    lauf = deckel_lauf()
    assert lauf.klappe(300, t=170.0, spitze_vorbei=True) == 60
    assert lauf.klappe(600, t=170.0) > 80


def test_deckel_laedt_den_i_anteil_nicht_auf():
    lauf = deckel_lauf()
    lauf(1800, t=170.0, spitze_vorbei=True)
    assert lauf.klappe(60, t=235.0, spitze_vorbei=True) < 60
    assert lauf.st.zustand.i_anteil <= 60


def test_deckel_laesst_den_regler_darunter_frei():
    mit, ohne = abbrand(), abbrand()
    assert mit.klappe(120, t=235.0, spitze_vorbei=True) == ohne.klappe(120, t=235.0) < 50


def test_deckel_100_ist_aus():
    assert deckel_lauf(Parameter(klappe_nach_spitze=100)).klappe(600, t=170.0, spitze_vorbei=True) == 100


@pytest.mark.parametrize("felder, erwartet", [
    (dict(klappe_max_abbrand=50), 50),
    (dict(klappe_min_abbrand=70), 70),
    (dict(klappe_min_entgasung=75), 75),
], ids=["hoechstens", "mindestens", "entgasung"])
def test_deckel_und_die_anderen_grenzen(felder, erwartet):
    assert deckel_lauf(Parameter(**felder)).klappe(600, t=170.0, spitze_vorbei=True) == erwartet


def test_deckel_gilt_nicht_bei_briketts_und_nicht_im_anheizen():
    assert deckel_lauf().klappe(600, t=170.0, spitze_vorbei=True, brennstoff=BRIKETTS) == 100
    lauf = Lauf(steuerung(ANHEIZEN, 60, t_phasenstart=60, klappe_soll=100))
    assert lauf.klappe(t=120.0, spitze_vorbei=True) == 100
    assert lauf.st.zustand.phase == ANHEIZEN


def test_deckel_vorrang_von_hand_und_uebertemperatur():
    assert deckel_lauf().klappe(t=170.0, spitze_vorbei=True, handbetrieb=True) == Parameter().klappe_manuell
    assert deckel_lauf().klappe(t=450.0, spitze_vorbei=True) == Parameter().klappe_uebertemperatur


def test_paritaet_kennt_keinen_deckel():
    st = steuerung(ABBRAND, 1000, regelstand=PARITAET, klappe_soll=100, i_anteil=95, t_maximum=180)
    assert st.schritt(Eingaben(jetzt=T0, t=170.0, spitze_vorbei=True)).klappe == 100


def test_deckel_weicht_holz_liegt_noch_drin():
    p = Parameter(klappe_restholz=80)
    assert deckel_lauf(p).klappe(600, t=170.0, spitze_vorbei=True, restholz=True) == 80

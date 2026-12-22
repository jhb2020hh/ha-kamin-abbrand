"""Auflagen zählen (kern/auflage.py). Die Zeiten folgen dem 22.12.2026, Werte in °C."""
import pytest

from kern.auflage import BEI_ABBRAND, NACHLEGEN, TEMPERATUR, AuflageStand, schritt
from kern.typen import ABBRAND, ANHEIZEN, AUSBRAND, GLUT, STANDBY, TUER_OFFEN, Parameter

T0 = 1_800_000_000.0


class Ofen:
    """Spielt Läufe nach: (Sekunde, T, Phase, Tür offen) und sammelt die gebuchten Auflagen."""
    def __init__(self, mit_kontakt=True):
        self.s, self.mit_kontakt, self.phase, self.gebucht = AuflageStand(), mit_kontakt, None, []

    def __call__(self, sekunde, t, phase, tuer=False, nachgelegt=False, brennstoff="Holz"):
        uebergang = (self.phase, phase) if self.phase and self.phase != phase else None
        self.phase = phase
        beleg = schritt(self.s, Parameter(), T0 + sekunde, t, tuer, phase, uebergang, nachgelegt, self.mit_kontakt,
                        brennstoff)
        if beleg:
            self.gebucht.append((sekunde, beleg))
        return beleg

    def nachlegen(self, sekunde, t_vor, phase, offen_s=15):
        self(sekunde - 5, t_vor, phase)
        self(sekunde, t_vor, TUER_OFFEN, True)
        self(sekunde + offen_s, t_vor - 30, ANHEIZEN)


def test_feuer_ohne_abbrand_zaehlt_ueber_den_anstieg():
    o = Ofen()
    o.nachlegen(0, 137, AUSBRAND, 9)
    assert o(60, 150, ANHEIZEN) is None                     # erst 13 K über dem Wert vor dem Öffnen
    assert o(90, 185, AUSBRAND) == TEMPERATUR
    o(200, 190, GLUT)
    assert len(o.gebucht) == 1


def test_rueckprall_ohne_holz_zaehlt_nicht():
    o = Ofen()
    o.nachlegen(0, 160, AUSBRAND)                           # offene Tür kühlt auf 130
    o(60, 165, ANHEIZEN)                                    # 35 K über dem Tiefpunkt, 5 K über vorher
    o(1300, 200, AUSBRAND)                                  # nach der Frist zählt auch ein Anstieg nicht mehr
    assert o.gebucht == []


def test_anstieg_muss_auch_ueber_die_glutschwelle():
    o = Ofen()
    o.nachlegen(0, 90, GLUT)
    o(120, 139, ANHEIZEN)
    assert o.gebucht == []
    o(150, 140, ANHEIZEN)
    assert o.gebucht == [(150, TEMPERATUR)]


def test_anstieg_bei_offener_tuer_zaehlt_beim_schliessen():
    o = Ofen()
    o(0, 30, STANDBY)
    o(5, 30, TUER_OFFEN, True)
    assert o(900, 170, TUER_OFFEN, True) is None
    assert o(1000, 170, ANHEIZEN) == TEMPERATUR


def test_zurechtlegen_im_anheizen_ist_dieselbe_auflage():
    o = Ofen()
    o(0, 31, STANDBY)
    o(5, 31, TUER_OFFEN, True)
    o(1083, 144, ANHEIZEN)
    assert o.gebucht == [(1083, TEMPERATUR)]
    o.nachlegen(1660, 144, ANHEIZEN, 14)                    # 9,5 min später, Sperre fast um
    o(1700, 130, ANHEIZEN)
    o.nachlegen(2000, 150, ANHEIZEN)                        # auch nach der Sperre
    o(2100, 200, ANHEIZEN)
    o(2300, 238, ABBRAND)                                   # auch nicht über den Übergang zum Abbrand
    assert len(o.gebucht) == 1


def test_schueren_kurz_nach_abbrandbeginn_ohne_anstieg():
    o = Ofen()
    o.nachlegen(0, 80, GLUT)
    o(60, 150, ANHEIZEN)
    o(900, 230, ABBRAND)                                    # bucht nichts, die Auflage zählt schon
    o.nachlegen(1200, 200, ABBRAND)                         # 5 min nach Abbrandbeginn: geschürt
    o(1260, 215, ABBRAND, nachgelegt=True)
    assert o.gebucht == [(60, TEMPERATUR)]


def test_misslungenes_anzuenden_zaehlt_nicht_das_zweite_schon():
    o = Ofen()
    o(0, 52, STANDBY)
    o(5, 52, TUER_OFFEN, True)
    o(320, 90, ANHEIZEN)
    o(600, 129, ANHEIZEN)
    o(700, 82, GLUT)
    o(705, 82, TUER_OFFEN, True)
    o(1220, 120, ANHEIZEN)
    o(1700, 210, ANHEIZEN)
    o(1800, 250, ABBRAND)
    assert o.gebucht == [(1700, TEMPERATUR)]


def test_langsames_feuer_zaehlt_beim_abbrand_auch_nach_der_frist():
    o = Ofen()
    o.nachlegen(0, 150, GLUT)
    o(1000, 165, ANHEIZEN)
    assert o(2000, 172, ABBRAND) == BEI_ABBRAND


def test_nachlegen_im_abbrand_und_nur_einmal():
    o = Ofen()
    o(0, 250, ABBRAND)
    o.s.erlaubt = False
    o(5, 250, TUER_OFFEN, True)
    assert o(30, 240, ABBRAND, nachgelegt=True) is None     # erst der Anstieg zählt
    assert o(60, 270, ABBRAND) == NACHLEGEN
    o(120, 300, ABBRAND)
    assert len(o.gebucht) == 1


def test_ungueltige_messwerte_werden_uebersprungen():
    o = Ofen()
    o(0, 100, GLUT)
    o(5, float("nan"), GLUT)
    o(10, None, TUER_OFFEN, True)
    o(20, None, ANHEIZEN)
    o(25, float("nan"), ANHEIZEN)
    assert o.s.t_vor == 100 and o.gebucht == []
    assert o(30, 180, ANHEIZEN) == TEMPERATUR


def test_unbekannter_tuerkontakt_ist_weder_offen_noch_zu():
    o = Ofen()
    o(0, 100, GLUT)
    o(5, 100, TUER_OFFEN, True)
    o(10, 90, TUER_OFFEN, None)
    assert o.s.offen and o.s.zu_seit is None


def test_ohne_tuerkontakt_zaehlt_jeder_uebergang_und_kein_anstieg():
    o = Ofen(mit_kontakt=False)
    o(0, 80, GLUT)
    o(5, 200, ANHEIZEN)
    assert o.gebucht == []
    o(10, 200, ABBRAND)
    o(20, 150, AUSBRAND)
    o(30, 170, ANHEIZEN)
    o(40, 200, ABBRAND)
    assert o.gebucht == [(10, BEI_ABBRAND), (40, BEI_ABBRAND)]


def _gebucht_beim_anzuenden():
    o = Ofen()
    o(0, 30, STANDBY)
    o(5, 30, TUER_OFFEN, True)
    o(100, 150, ANHEIZEN)                                   # Tür zu und gebucht bei Sekunde 100
    assert o.gebucht == [(100, TEMPERATUR)]
    return o


def test_spaet_im_anheizen_geoeffnet_ist_neues_holz():
    for t_vor, spitze in ((108, 187), (158, 224), (136, 186)):      # 17.12.
        o = _gebucht_beim_anzuenden()
        o.nachlegen(2100, t_vor, ANHEIZEN)
        o(2200, spitze, ANHEIZEN)
        o(2400, spitze, ABBRAND)
        assert o.gebucht == [(100, TEMPERATUR), (2200, TEMPERATUR)]


def test_grenze_zaehlt_ab_dem_schliessen():
    for abstand, anzahl in ((1800, 1), (1801, 2)):
        o = _gebucht_beim_anzuenden()
        o.nachlegen(100 + abstand, 150, ANHEIZEN)
        o(2100, 200, ANHEIZEN)
        assert len(o.gebucht) == anzahl


def test_spaet_geoeffnet_ohne_anstieg_bucht_der_abbrand_nicht():
    o = _gebucht_beim_anzuenden()
    o.nachlegen(2100, 160, ANHEIZEN)
    o(2200, 170, ANHEIZEN)
    o(2300, 175, ABBRAND)
    o.nachlegen(2500, 175, ABBRAND)                         # Sperre läuft ab Abbrandbeginn
    o(2600, 190, ABBRAND, nachgelegt=True)
    assert o.gebucht == [(100, TEMPERATUR)]


def test_spaet_geoeffnet_und_erst_nach_der_frist_angestiegen_zaehlt_beim_abbrand():
    o = _gebucht_beim_anzuenden()
    o.nachlegen(2100, 150, ANHEIZEN)
    o(3500, 165, ANHEIZEN)
    assert o(3600, 171, ABBRAND) == BEI_ABBRAND


def test_spaet_geoeffnet_und_erst_nach_dem_abbrandbeginn_angestiegen():
    o = _gebucht_beim_anzuenden()
    o.nachlegen(2100, 150, ANHEIZEN)
    o(2200, 162, ABBRAND)                                   # erst 12 K über dem Wert vor dem Öffnen
    assert o(2300, 200, ABBRAND) == TEMPERATUR
    assert len(o.gebucht) == 2


# ---------- Öffnungen aus dem Abbrand: es zählt der Anstieg ----------

def _im_abbrand(t=250):
    o = Ofen()
    o.s.erlaubt = False
    o(0, t, ABBRAND)
    return o


def _tuer(o, um, offen_s=15, phase=ABBRAND, t=250, brennstoff="Holz"):
    """Tür aus dem laufenden Stand auf und wieder zu; der Kern meldet ab 10 s „nachgelegt“."""
    o(um, t, TUER_OFFEN, True, brennstoff=brennstoff)
    return o(um + offen_s, t - 30, phase, nachgelegt=phase == ABBRAND and offen_s >= 10, brennstoff=brennstoff)


@pytest.mark.parametrize("offen_s", [6, 40])
def test_anstieg_zaehlt_unabhaengig_von_der_dauer(offen_s):
    o = _im_abbrand()
    assert _tuer(o, 100, offen_s) is None
    assert o(300, 269, ABBRAND) is None
    assert o(330, 270, ABBRAND) == NACHLEGEN
    o(400, 320, ABBRAND)
    assert len(o.gebucht) == 1


def test_ohne_anstieg_ausbrand_bis_glut_und_frist():
    o = _im_abbrand()
    _tuer(o, 100, 30)
    o(300, 260, ABBRAND)
    o(1400, 280, ABBRAND)                                   # Frist um
    o = _im_abbrand()
    _tuer(o, 100, 30)
    o(300, 200, AUSBRAND)
    o(600, 120, GLUT)
    o(900, 280, GLUT)
    o(901, 280, ABBRAND)
    assert o.gebucht == []


def test_anstieg_erst_im_ausbrand_ist_nachlegen():
    o = _im_abbrand()
    _tuer(o, 100)
    o(300, 230, AUSBRAND)
    assert o(400, 275, AUSBRAND) == NACHLEGEN
    o(500, 270, ANHEIZEN)                                   # aufgeflackert
    o(700, 280, ABBRAND)
    assert len(o.gebucht) == 1


@pytest.mark.parametrize("vorher, zaehlt", [(None, True), (245, True), (240, True), (239, False)])
def test_stieg_schon_vor_dem_oeffnen(vorher, zaehlt):
    o = Ofen()
    o.s.erlaubt = False
    if vorher is not None:
        o(0, vorher, ABBRAND)                               # 5 min vor dem Öffnen
    o(290, 250, ABBRAND)
    _tuer(o, 300)
    o(400, 290, ABBRAND)
    assert bool(o.gebucht) is zaehlt


def test_keine_sperre_aber_eine_auflage_je_gruppe():
    o = _im_abbrand()
    _tuer(o, 100)
    assert o(200, 280, ABBRAND) == NACHLEGEN
    _tuer(o, 115 + 300, t=280)                              # binnen 300 s nach dem Schließen: dieselbe Gruppe
    o(600, 340, ABBRAND)
    assert len(o.gebucht) == 1
    o(890, 290, ABBRAND)
    _tuer(o, 900, t=290)                                    # 6 min später: neu, die Sperre gilt nicht
    o(1000, 320, ABBRAND)
    assert [b for _, b in o.gebucht] == [NACHLEGEN, NACHLEGEN]


def test_gruppe_behaelt_t_vor_und_frist_ab_dem_letzten_schliessen():
    o = _im_abbrand()
    _tuer(o, 100)                                           # T_vor 250
    _tuer(o, 300, t=220)
    assert o(400, 245, ABBRAND) is None                     # 25 K über dem zweiten Öffnen, unter dem ersten
    assert o(315 + 1190, 270, ABBRAND) == NACHLEGEN


def test_nach_der_tuer_ins_anheizen():
    for t_vor_abbrand, beleg in ((200, BEI_ABBRAND), (280, TEMPERATUR)):
        o = _im_abbrand()
        _tuer(o, 100, phase=ANHEIZEN)
        o(200, t_vor_abbrand, ANHEIZEN)
        o(300, 280, ABBRAND)
        assert [b for _, b in o.gebucht] == [beleg]


def test_nach_der_tuer_ins_anheizen_ohne_anstieg_bucht_der_abbrand_nicht():
    o = Ofen()
    o(0, 250, ABBRAND)                                      # nach dem Start: erlaubt
    _tuer(o, 100, phase=ANHEIZEN)
    o(200, 200, ANHEIZEN)
    o(300, 255, ABBRAND)
    assert o.gebucht == []


def test_briketts_zaehlen_sofort_mit_sperre():
    o = Ofen()
    o(0, 250, ABBRAND)
    assert _tuer(o, 100, brennstoff="Briketts") == NACHLEGEN
    _tuer(o, 300, brennstoff="Briketts")
    assert len(o.gebucht) == 1


def test_neustart_zwischen_tuer_und_anstieg_bucht_hoechstens_einmal():
    o = _im_abbrand()
    _tuer(o, 100)
    o.s = AuflageStand()
    o(200, 230, ABBRAND)
    o(300, 300, ABBRAND)
    assert o.gebucht == []

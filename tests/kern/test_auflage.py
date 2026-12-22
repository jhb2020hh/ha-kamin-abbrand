"""Auflagen zählen (kern/auflage.py). Die Zeiten folgen dem 22.12.2026, Werte in °C."""
from kern.auflage import BEI_ABBRAND, NACHLEGEN, TEMPERATUR, AuflageStand, schritt
from kern.typen import ABBRAND, ANHEIZEN, AUSBRAND, GLUT, STANDBY, TUER_OFFEN, Parameter

T0 = 1_800_000_000.0


class Ofen:
    """Spielt Läufe nach: (Sekunde, T, Phase, Tür offen) und sammelt die gebuchten Auflagen."""
    def __init__(self, mit_kontakt=True):
        self.s, self.mit_kontakt, self.phase, self.gebucht = AuflageStand(), mit_kontakt, None, []

    def __call__(self, sekunde, t, phase, tuer=False, nachgelegt=False):
        uebergang = (self.phase, phase) if self.phase and self.phase != phase else None
        self.phase = phase
        beleg = schritt(self.s, Parameter(), T0 + sekunde, t, tuer, phase, uebergang, nachgelegt, self.mit_kontakt)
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


def test_sperre_beginnt_beim_abbrand_neu():
    o = Ofen()
    o.nachlegen(0, 80, GLUT)
    o(60, 150, ANHEIZEN)
    o(900, 230, ABBRAND)                                    # bucht nichts, die Auflage zählt schon
    o.nachlegen(1200, 200, ABBRAND)                         # 5 min nach Abbrandbeginn: geschürt
    o(1260, 250, ABBRAND, nachgelegt=True)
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
    assert o(30, 240, ABBRAND, nachgelegt=True) == NACHLEGEN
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
    o(2600, 250, ABBRAND, nachgelegt=True)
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

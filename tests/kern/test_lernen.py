"""Lernen aus dem Maximum (kern/lernen.py): rechnet nur mit."""
import copy

from kern import lernen
from kern.lernen import Lernstand, beobachten, werte
from kern.typen import ABBRAND, ANHEIZEN, AUSBRAND, BRIKETTS, STANDBY, TUER_OFFEN, Eingaben, Parameter

T0 = 1_800_000_000.0


class Ofen:
    def __init__(self, ziel=225.0, **e):
        self.l, self.p, self.jetzt, self.e = Lernstand(), Parameter(t_ziel=ziel), T0, e
        self.gestellt = True

    def lauf(self, t, phase=ABBRAND, klappe=50, **e):
        beobachten(self.l, Eingaben(jetzt=self.jetzt, t=t, **(self.e | e)), self.p, phase, klappe, self.gestellt)
        self.jetzt += 5

    def rampe(self, von, bis, minuten, k_von=50, k_bis=50, phase=ABBRAND, **e):
        n = int(minuten * 12)
        for i in range(1, n + 1):
            self.lauf(von + (bis - von) * i / n, phase, k_von + (k_bis - k_von) * i / n, **e)

    def auflage(self, spitze=200.0):
        self.rampe(100, 100, 0.5, phase=TUER_OFFEN, tuer_offen=True)
        self.rampe(100, spitze - 10, 3, 100, 100, phase=ANHEIZEN)
        self.rampe(spitze - 10, spitze, 1)
        return self


def test_ziel_folgt_der_eigenen_spitze():
    o = Ofen().auflage(200)
    assert o.l.ziel is None                 # Spitze noch nicht vorbei
    o.rampe(200, 185, 3)
    assert round(o.l.ziel, 1) == 182.0


def test_ziel_nie_ueber_dem_eingestellten():
    o = Ofen().auflage(300)
    o.rampe(300, 225, 3, 60, 40)
    assert o.l.ziel == 225
    o = Ofen().auflage(224)
    o.rampe(224, 200, 3)
    assert o.l.ziel < 225


def test_anteil_unabhaengig_vom_fuehlerfehler():
    def ziel(anteil):
        o = Ofen(ziel=300).auflage(20 + 200 * anteil)
        o.rampe(20 + 200 * anteil, 20 + 170 * anteil, 3)
        return (o.l.ziel - 20) / anteil
    assert abs(ziel(1.0) - ziel(0.85)) < 1e-6


def test_nachlegen_beginnt_neu_schauen_nicht():
    o = Ofen().auflage(200)
    o.rampe(200, 180, 3)
    o.lauf(180, tuer_offen=True, phase=TUER_OFFEN)
    o.lauf(180)
    assert o.l.spitze == 200                # 5 s: nur geschaut
    o.rampe(180, 150, 0.5, phase=TUER_OFFEN, tuer_offen=True)
    o.lauf(150, phase=ANHEIZEN)
    assert o.l.spitze == 150 and o.l.ziel is None


def test_holz_ende_wenn_klappe_oeffnet_und_t_faellt():
    o = Ofen().auflage(215)
    o.rampe(215, 212, 8)
    assert o.l.holz_ende is None
    o.rampe(212, 170, 12, 50, 80)
    assert o.l.holz_ende is not None and 50 < o.l.klappe_ende < 80


def test_kein_holz_ende_wenn_der_regler_drosselt():
    o = Ofen().auflage(290)
    o.rampe(290, 285, 6, 80, 80)
    o.rampe(285, 200, 12, 80, 40)
    assert o.l.holz_ende is None


def test_kein_holz_ende_im_handbetrieb_ohne_regelung_und_bei_briketts():
    for aendern in ({"handbetrieb": True}, {"brennstoff": BRIKETTS}, None):
        o = Ofen(**(aendern or {}))
        o.gestellt = aendern is not None
        o.auflage(215)
        o.rampe(215, 212, 8)
        o.rampe(212, 170, 12, 50, 80)
        assert o.l.holz_ende is None


def test_neustart_mitten_im_abbrand_zaehlt_nicht():
    o = Ofen()
    o.rampe(200, 150, 15, 50, 90)
    assert werte(o.l) == {}


def test_luecke_und_ungueltiger_wert():
    o = Ofen().auflage(215)
    o.rampe(215, 212, 8)
    o.rampe(212, 200, 3, 50, 60)
    o.lauf(None)
    o.lauf(float("nan"))
    o.jetzt += 600
    o.lauf(150, klappe=90)
    assert o.l.holz_ende is None and len(o.l._fenster) == 1


def test_ausbrand_gemerkt_und_standby_leert():
    o = Ofen().auflage(215)
    o.rampe(215, 180, 10)
    o.lauf(180, phase=AUSBRAND)
    assert o.l.ausbrand == o.jetzt - 5
    o.lauf(40, phase=STANDBY)
    assert werte(o.l) == {}


def test_eingaben_und_parameter_bleiben_unveraendert():
    e, p = Eingaben(jetzt=T0, t=200.0), Parameter()
    vorher = copy.deepcopy((e, p))
    beobachten(Lernstand(), e, p, ANHEIZEN, 60)
    assert (e, p) == vorher


def test_fenster_bleibt_begrenzt():
    o = Ofen().auflage(215)
    o.rampe(215, 214, 60)
    assert len(o.l._fenster) <= lernen.FENSTER_S / 5 + 1


def test_kurz_nachgelegt_nach_dem_ausbrand_ist_eine_neue_auflage():
    o = Ofen().auflage(200)
    o.rampe(200, 150, 5)
    o.lauf(150, phase=AUSBRAND)
    o.lauf(90, tuer_offen=True, phase=TUER_OFFEN)
    o.lauf(90, phase=ANHEIZEN)
    assert o.l.spitze == 90 and o.l.ausbrand is None and o.l.seit == o.jetzt - 5

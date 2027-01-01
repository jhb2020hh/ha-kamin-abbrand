"""Briketts zur Glut dazulegen (kern/zugabe.py, nur Regelstand neu) und die Zählung dazu."""
from __future__ import annotations

from dataclasses import asdict

import pytest

from kern import abbrand_dauer, auflage, lernen, zugabe
from kern.steuerung import Steuerung
from kern.typen import (ABBRAND, ABKUEHLEN, ANHEIZEN, ANHEIZFEHLER, AUSBRAND, BRIKETTS, GLUT, NEU, PARITAET, STANDBY,
                        TUER_OFFEN, Eingaben, Parameter, Zustand)
from kern_hilfen import JETZT, JETZT_INT, zustand

DAUER_S = 1800


class Ofen:
    """Ein Regelstand „neu“ mit laufender Uhr."""

    def __init__(self, phase=ABBRAND, p=None, t=240.0, kontakt=True, regelstand=NEU, **felder):
        werte = {"t_maximum": 260.0, "t_phasenstart": 150.0, "i_anteil": 55.0, "klappe_soll": 60} | felder
        self.st = Steuerung(p or Parameter(), zustand(phase, DAUER_S, **werte), regelstand=regelstand, takt_s=5)
        self.jetzt, self.t, self.tuer, self.kontakt = JETZT, t, False, kontakt
        self.brennstoff = "Holz"
        self.letztes = None

    @property
    def z(self) -> Zustand:
        return self.st.zustand

    def lauf(self, dt=5, t=None, tuer=None, **e):
        self.jetzt += dt
        self.t = self.t if t is None else t
        self.tuer = self.tuer if tuer is None else tuer
        e.setdefault("brennstoff", self.brennstoff)
        self.letztes = self.st.schritt(Eingaben(jetzt=self.jetzt, t=self.t, tuer_offen=self.tuer,
                                                tuerkontakt_vorhanden=self.kontakt, **e))
        return self.letztes

    def druecken(self):
        assert zugabe.moeglich(self.z, self.jetzt)
        zugabe.druecken(self.z, self.jetzt)

    def tuer_auf_zu(self, t_offen=None, t_zu=None, offen_s=60):
        self.lauf(tuer=True, t=t_offen)
        self.lauf(dt=offen_s, tuer=False, t=t_zu)
        return self.letztes

    def dazulegen(self, t_zu=None):
        self.druecken()
        return self.tuer_auf_zu(t_zu=t_zu)


def gleich_wie_vorher(ofen, vorher):
    for feld in ("phase", "phase_seit", "t_phasenstart", "t_maximum", "nachgelegt_seit", "nachlegen_anzahl"):
        assert getattr(ofen.z, feld) == getattr(vorher, feld), feld
    assert ofen.z.i_anteil == pytest.approx(vorher.i_anteil, abs=1.0)


def kopie(z):
    return Zustand(**vars(z))


@pytest.mark.parametrize("phase, t", [(ABBRAND, 240.0), (AUSBRAND, 150.0)])
def test_tuer_mit_knopf_der_ablauf_laeuft_weiter(phase, t):
    ofen = Ofen(phase, t=t)
    ofen.lauf()
    vorher = kopie(ofen.z)
    e = ofen.dazulegen(t_zu=t - 20)
    assert e.zugabe == "neu" and e.regel == "Tür zu → Briketts dazugelegt, Ablauf läuft weiter"
    gleich_wie_vorher(ofen, vorher)
    assert ofen.z.zugabe_drin and ofen.z.zugabe_aktiv and ofen.z.zugabe_zu == ofen.jetzt
    assert ofen.z.zugabe_tuer is None and e.klappe > 80          # von offen mit normaler Rate zu
    assert ofen.z.brikett_nachlauf_bis == ofen.jetzt + 600 * 60
    assert ofen.lauf().zugabe is None


def test_waehrend_offener_tuer_gedrueckt():
    ofen = Ofen()
    ofen.lauf()
    vorher = kopie(ofen.z)
    ofen.lauf(tuer=True)
    assert ofen.z.phase == TUER_OFFEN
    ofen.druecken()
    assert ofen.lauf(tuer=False).zugabe == "neu"
    gleich_wie_vorher(ofen, vorher)


def test_rechtzeitig_geoeffnet_zaehlt_auch_wenn_die_tuer_ueber_den_ablauf_offen_bleibt():
    ofen = Ofen()
    ofen.druecken()
    ofen.lauf(tuer=True)
    assert ofen.lauf(dt=1000).zugabe is None and not ofen.z.zugabe_drin
    assert ofen.lauf(tuer=False).zugabe == "neu"
    assert ofen.z.phase == ABBRAND


@pytest.mark.parametrize("t_zu, phase", [(150.0, ANHEIZEN), (240.0, ABBRAND)])
def test_nachtraeglich_gedrueckt(t_zu, phase):
    ofen = Ofen()
    ofen.lauf()
    vorher = kopie(ofen.z)
    ofen.tuer_auf_zu(t_zu=t_zu)
    assert ofen.z.phase == phase
    zu = ofen.jetzt
    ofen.lauf(dt=20)
    ofen.druecken()
    e = ofen.lauf()
    assert e.zugabe == "neu" and e.regel == "Briketts nachträglich gemeldet → Ablauf läuft weiter"
    gleich_wie_vorher(ofen, vorher)
    assert ofen.z.zugabe_zu == zu and ofen.z.zugabe_scharf_bis > ofen.jetzt


def test_nachtraeglich_im_anheizen_nach_ausbrand():
    ofen = Ofen(AUSBRAND, t=150.0)
    ofen.lauf()
    vorher = kopie(ofen.z)
    ofen.tuer_auf_zu(t_zu=140.0)
    ofen.tuer_auf_zu(t_zu=140.0)     # im Anheizen noch einmal auf: Der Stand bleibt
    assert ofen.z.phase == ANHEIZEN
    ofen.druecken()
    assert ofen.lauf(dt=600).zugabe == "neu"
    gleich_wie_vorher(ofen, vorher)


def test_spaet_im_abbrand_nur_noch_angekuendigt():
    ofen = Ofen()
    ofen.tuer_auf_zu()
    ofen.lauf(dt=301)
    assert ofen.z.zugabe_tuer is None
    ofen.druecken()
    assert ofen.lauf().zugabe is None and not ofen.z.zugabe_drin


def test_ohne_knopf_bleibt_alles_wie_bisher():
    ofen = Ofen(AUSBRAND, t=150.0)
    ofen.tuer_auf_zu()
    assert ofen.z.phase == ANHEIZEN and not ofen.z.zugabe_aktiv
    ofen = Ofen()
    e = ofen.tuer_auf_zu()
    assert e.regel == "Tür zu → zurück in Abbrand (Nachlegen im Abbrand)" and ofen.z.nachlegen_anzahl == 1
    assert e.zugabe is None and ofen.z.brikett_nachlauf_bis is None


def test_paritaet_kennt_keine_zugabe():
    ofen = Ofen(regelstand=PARITAET)
    zugabe.druecken(ofen.z, ofen.jetzt)
    assert ofen.tuer_auf_zu().zugabe is None and ofen.z.phase == ANHEIZEN and ofen.z.zugabe_tuer is None


def test_ohne_tuerkontakt_gilt_das_druecken():
    ofen = Ofen(kontakt=False)
    ofen.druecken()
    e = ofen.lauf()
    assert e.zugabe == "neu" and ofen.z.zugabe_drin and ofen.z.phase == ABBRAND
    assert not zugabe.loesen(ofen.z)


def test_ablauf_der_ankuendigung_gilt_als_eingelegt():
    ofen = Ofen()
    ofen.druecken()
    assert ofen.lauf(dt=900).zugabe is None
    assert ofen.lauf(dt=1).zugabe == "neu"
    assert ofen.z.zugabe_drin and ofen.z.brikett_nachlauf_bis is not None
    assert ofen.lauf().zugabe is None


def test_abbrechen():
    ofen = Ofen()
    ofen.druecken()
    assert zugabe.loesen(ofen.z) and not ofen.z.zugabe_aktiv and ofen.z.zugabe_scharf_bis is None
    assert ofen.tuer_auf_zu().zugabe is None
    assert not zugabe.loesen(ofen.z)


def test_weitere_zugabe_und_abbrechen_behaelt_die_erste():
    ofen = Ofen()
    ofen.dazulegen()
    zu = ofen.z.zugabe_zu
    ofen.lauf(dt=600)
    ofen.druecken()
    assert not ofen.z.zugabe_drin and ofen.z.zugabe_vorher
    assert zugabe.loesen(ofen.z) and ofen.z.zugabe_aktiv and ofen.z.zugabe_drin and ofen.z.zugabe_zu == zu
    ofen.druecken()
    assert ofen.tuer_auf_zu().zugabe == "neu" and not ofen.z.zugabe_vorher


def test_nachschlag_kurz_danach_ist_dieselbe_zugabe():
    ofen = Ofen()
    ofen.dazulegen()
    ofen.lauf(dt=60)
    assert ofen.tuer_auf_zu(offen_s=20).zugabe == "still" and ofen.z.nachlegen_anzahl == 0
    ofen.lauf(dt=121)
    assert ofen.tuer_auf_zu().zugabe is None and ofen.z.nachlegen_anzahl == 1     # wieder normales Nachlegen


@pytest.mark.parametrize("phase, t, kalt", [(ABBRAND, 240.0, 100.0), (ABBRAND, 240.0, 135.0),
                                            (AUSBRAND, 150.0, 100.0)])
def test_kalte_tuerluft_in_der_schonfrist(phase, t, kalt):
    ofen = Ofen(phase, t=t)
    ofen.dazulegen(t_zu=kalt)
    assert ofen.z.phase == phase
    for _ in range(58):
        ofen.lauf(t=kalt)
    assert ofen.z.phase == phase
    ofen.lauf(dt=10, t=kalt)
    assert ofen.z.phase != phase


def test_zu_kalt_geschlossen_geht_ins_anheizen_und_zaehlt_trotzdem():
    ofen = Ofen(AUSBRAND, t=150.0)
    e = ofen.dazulegen(t_zu=70.0)
    assert ofen.z.phase == ANHEIZEN and e.zugabe == "neu" and ofen.z.zugabe_drin
    ofen.lauf(dt=120, t=260.0)
    assert ofen.letztes.uebergang == (ANHEIZEN, ABBRAND)       # neues Feuer: Zugabe vorbei, Nachlauf bleibt
    assert not ofen.z.zugabe_aktiv and ofen.z.brikett_nachlauf_bis == ofen.jetzt + 600 * 60


@pytest.mark.parametrize("phase, t", [(AUSBRAND, 150.0), (GLUT, 110.0), (ABKUEHLEN, 70.0)])
def test_aufflammen_nach_der_zugabe_loest_kein_anheizen_aus(phase, t):
    ofen = Ofen(AUSBRAND, t=150.0)
    ofen.dazulegen()
    ofen.z.phase, ofen.z.phase_seit = phase, float(int(ofen.jetzt))
    ofen.lauf(dt=400, t=t)
    ofen.z.t_tief = t
    ofen.lauf(t=t + 40, g=8.0)
    assert ofen.z.phase == phase


def test_spaeteres_nachlegen_ohne_knopf_wirkt_und_die_sperre_endet():
    ofen = Ofen(AUSBRAND, t=150.0)
    ofen.dazulegen()
    ofen.lauf(dt=600)
    ofen.tuer_auf_zu(t_zu=140.0)
    assert ofen.z.phase == ANHEIZEN and ofen.letztes.zugabe is None
    ofen.lauf(dt=200, t=260.0)
    assert ofen.z.phase == ABBRAND and not ofen.z.zugabe_aktiv

    ofen = Ofen(AUSBRAND, t=150.0)
    ofen.dazulegen()
    ofen.lauf(dt=3600)          # Ruhezeit vorbei: ein Anstieg zählt wieder
    ofen.z.phase, ofen.z.t_tief = GLUT, 100.0
    ofen.lauf(t=125.0, g=8.0)
    assert ofen.z.phase == ANHEIZEN


def test_ohne_kontakt_ist_die_sperre_kuerzer():
    ofen = Ofen(AUSBRAND, t=150.0, kontakt=False)
    ofen.druecken()
    ofen.lauf()
    ofen.lauf(dt=1190, g=8.0)
    assert ofen.z.phase == AUSBRAND
    ofen.lauf(dt=20, g=8.0)
    assert ofen.z.phase == ANHEIZEN


@pytest.mark.parametrize("phase", [GLUT, ABKUEHLEN, STANDBY, ANHEIZFEHLER])
@pytest.mark.parametrize("t", [120.0, 60.0, 51.0])
def test_klappe_bleibt_offen_solange_die_kohle_gluehen_kann(phase, t):
    ofen = Ofen(AUSBRAND, t=150.0, p=Parameter(klappe_glut=0))
    ofen.dazulegen()
    ofen.z.phase, ofen.z.phase_seit = phase, float(int(ofen.jetzt))
    ofen.z.klappe_soll, ofen.z.klappe_genau = 25, 25.0
    assert ofen.lauf(dt=6000, t=t).klappe >= 25


def test_nachlauf_haelt_auch_kalt_und_endet_dann_die_zugabe():
    ofen = Ofen(AUSBRAND, t=150.0)
    ofen.dazulegen()
    ofen.z.phase = STANDBY
    e = ofen.lauf(t=30.0)       # kalt: Zugabe vorbei, der Nachlauf hält die Klappe weiter
    assert not ofen.z.zugabe_aktiv and e.klappe >= 25
    assert ofen.lauf(dt=601 * 60).klappe <= 25
    assert ofen.z.brikett_nachlauf_bis is None and ofen.lauf().klappe == 0


def test_klappe_im_ausbrand_mindestens_brikettwert_aber_grenzen_gehen_vor():
    p = Parameter(klappe_ausbrand=20)
    ofen = Ofen(AUSBRAND, t=150.0, p=p)
    ofen.dazulegen()
    for _ in range(60):
        ofen.lauf(dt=30)
    assert ofen.letztes.klappe == 50
    assert ofen.lauf(twt_roh=95.0, t=175.0).klappe == p.klappe_wasser
    assert ofen.lauf(t=420.0, twt_roh=40.0).klappe == p.klappe_uebertemperatur


def test_parameter_nur_glut_und_abkuehlen():
    p = zugabe.parameter(Parameter())
    assert (p.klappe_glut, p.glut_max_dauer, p.abkuehlen_max_dauer) == (25, 420, 600)
    assert p.klappe_min_abbrand == Parameter().klappe_min_abbrand and p.anheizen_timeout == Parameter().anheizen_timeout
    assert zugabe.parameter(Parameter(glut_max_dauer=480)).glut_max_dauer == 480


@pytest.mark.parametrize("stufe", ["angekuendigt", "offen", "drin", "anheizen"])
def test_neustart_in_jedem_zustand(tmp_path, stufe):
    from anbindung.betrieb import zustand_laden, zustand_sichern
    ofen = Ofen()
    ofen.lauf()
    vorher = kopie(ofen.z)
    if stufe == "anheizen":
        ofen.tuer_auf_zu(t_zu=150.0)
    else:
        ofen.druecken()
        if stufe != "angekuendigt":
            ofen.lauf(tuer=True)
        if stufe == "drin":
            ofen.lauf(tuer=False)
    zustand_sichern(tmp_path / "z.json", ofen.z, ofen.jetzt)
    geladen = zustand_laden(tmp_path / "z.json", ofen.jetzt + 5)
    assert asdict(geladen) | {"sw_wellen": ()} == asdict(ofen.z)
    ofen.st.zustand = geladen
    if stufe == "anheizen":
        ofen.druecken()
        assert ofen.lauf().zugabe == "neu"
    else:
        if stufe == "angekuendigt":
            ofen.lauf(tuer=True)
        ofen.lauf(tuer=False)
    assert ofen.z.phase == ABBRAND and ofen.z.zugabe_drin and ofen.z.phase_seit == vorher.phase_seit


def test_verdorbener_tuerstand_wird_verworfen(tmp_path):
    from anbindung.betrieb import zustand_laden, zustand_sichern
    ofen = Ofen()
    ofen.lauf(tuer=True)
    zustand_sichern(tmp_path / "z.json", ofen.z, ofen.jetzt)
    roh = (tmp_path / "z.json").read_text().replace('"phase": "Abbrand"', '"phase": "Standby"')
    (tmp_path / "z.json").write_text(roh)
    assert zustand_laden(tmp_path / "z.json", ofen.jetzt).zugabe_tuer is None


def test_anheizfehler_mit_abbrandtemperatur_wird_wieder_anheizen():
    ofen = Ofen(ANHEIZFEHLER, t=140.0)
    assert ofen.lauf(g=1.0).klappe < 100 and ofen.z.phase == ANHEIZFEHLER
    e = ofen.lauf(t=260.0, g=1.0)
    assert ofen.z.phase == ANHEIZEN and e.klappe >= 60
    alt = Ofen(ANHEIZFEHLER, t=260.0, regelstand=PARITAET)
    alt.lauf(g=1.0)
    assert alt.z.phase == ANHEIZFEHLER


@pytest.mark.parametrize("phase", [ABKUEHLEN, ANHEIZFEHLER, GLUT])
def test_uhr_springt_zurueck_die_merkzeiten_liegen_nicht_in_der_zukunft(phase):
    ofen = Ofen(phase, t=120.0, glut_start=50.0, glut_seit=JETZT_INT - 100, letzte_tuer=JETZT - 10,
                nachgelegt_seit=JETZT_INT, zugabe_zu=JETZT, zugabe_aktiv=True, zugabe_drin=True)
    ofen.lauf()
    e = ofen.lauf(dt=-86400)
    for feld in ("phase_seit", "letzte_tuer", "nachgelegt_seit", "glut_seit", "zugabe_zu", "letzter_lauf"):
        wert = getattr(ofen.z, feld)
        assert wert is None or wert <= ofen.jetzt, feld
    assert e.klappe >= 20


# ---- Zählung, Dauer, Lernen ----------------------------------------------

class Zaehlung:
    def __init__(self, ofen):
        self.ofen, self.stand, self.belege = ofen, auflage.AuflageStand(erlaubt=False), []
        self.dauer = abbrand_dauer.DauerStand(phase=ofen.z.phase, laeuft=True, start=JETZT - DAUER_S, tag="t")

    def lauf(self, **e):
        o = self.ofen
        erg = o.lauf(**e)
        nachgelegt = erg.regel and erg.regel.endswith("(Nachlegen im Abbrand)")
        beleg = auflage.schritt(self.stand, o.st.parameter, o.jetzt, o.t, o.tuer, erg.zustand.phase, erg.uebergang,
                                nachgelegt, o.kontakt, o.brennstoff, erg.zugabe, erg.zustand.zugabe_zu)
        abbrand_dauer.fortschreiben(self.dauer, erg.zustand.phase, erg.zustand.phase_seit, o.jetzt, "t",
                                    beleg or ("still" if erg.zugabe == "still" else None))
        if beleg:
            self.belege.append(beleg)
        return erg


@pytest.mark.parametrize("phase, t, t_zu", [(ABBRAND, 240.0, 200.0), (AUSBRAND, 150.0, 120.0),
                                            (AUSBRAND, 150.0, 70.0)])
def test_einmal_als_brikett_nie_als_holz_und_die_dauer_laeuft_durch(phase, t, t_zu):
    z = Zaehlung(Ofen(phase, t=t))
    z.lauf()
    z.ofen.druecken()
    z.lauf(tuer=True)
    z.lauf(dt=60, tuer=False, t=t_zu)
    z.lauf(dt=60, tuer=True)
    z.lauf(dt=10, tuer=False)
    for temperatur in (170.0, 200.0, 250.0, 260.0):
        z.lauf(dt=200, t=temperatur)
    assert z.belege == ["briketts"] and z.dauer.nachlegen == 0
    assert z.dauer.anzahl_gesamt == 0 or t_zu == 70.0      # nur das neue Feuer beendet den alten Abbrand
    if t_zu != 70.0:
        assert z.dauer.laeuft and z.dauer.start == JETZT - DAUER_S


def test_echtes_holz_danach_zaehlt_wieder():
    z = Zaehlung(Ofen(AUSBRAND, t=150.0))
    z.lauf()
    z.ofen.druecken()
    z.lauf(tuer=True)
    z.lauf(tuer=False)
    z.lauf(dt=700, tuer=True)
    z.lauf(dt=60, tuer=False, t=140.0)
    z.lauf(dt=200, t=260.0)
    assert z.belege[0] == "briketts" and len(z.belege) == 2 and z.belege[1] != "briketts"


def test_lernen_behaelt_spitze_und_ziel():
    p = Parameter(t_ziel=300)
    l = lernen.Lernstand(seit=JETZT - 900, spitze=260.0, spitze_vorbei=True, ziel=236.0, _phase=ABBRAND)
    e = lambda dt, **k: Eingaben(jetzt=JETZT + dt, t=200.0, **k)
    lernen.beobachten(l, e(0, tuer_offen=True), p, TUER_OFFEN, 100)
    lernen.beobachten(l, e(60), p, ABBRAND, 90, zugabe=True)
    assert (l.spitze, l.spitze_vorbei, l.ziel) == (260.0, True, 236.0)
    lernen.beobachten(l, e(70, tuer_offen=True), p, TUER_OFFEN, 100)
    lernen.beobachten(l, e(130), p, ABBRAND, 90)
    assert l.spitze == 200.0 and not l.spitze_vorbei


def test_neue_spitze_nach_einer_delle():
    p = Parameter(t_ziel=400)
    l = lernen.Lernstand()
    temperaturen = [100, 200] + [180] * 8 + [320]
    for i, t in enumerate(temperaturen):
        lernen.beobachten(l, Eingaben(jetzt=JETZT + 10 * i, t=float(t)), p, ANHEIZEN, 100)
        if i == len(temperaturen) - 2:
            assert l.spitze_vorbei and l.ziel is not None
    assert l.spitze == 320 and not l.spitze_vorbei and l.ziel is None


# ---- Ganzer Ablauf -------------------------------------------------------

def test_ganzer_ablauf_abbrand_zugabe_ausbrand_glut_abkuehlen_standby():
    ofen = Ofen()
    z = Zaehlung(ofen)
    z.lauf()
    seit = ofen.z.phase_seit
    ofen.druecken()
    z.lauf(tuer=True, t=200.0)
    z.lauf(dt=40, tuer=False, t=170.0)
    assert ofen.z.phase == ABBRAND and ofen.z.phase_seit == seit
    phasen, klappen = [ABBRAND], []
    t = 170.0
    for i in range(4000):
        t = min(250.0, t + 2) if i < 60 else max(25.0, t - (0.5 if t > 120 else 0.03))
        g = 4.0 if i < 60 else -1.0
        e = z.lauf(dt=10, t=t, g=g, tmax3=t + 1)
        if e.zustand.phase != phasen[-1]:
            phasen.append(e.zustand.phase)
        if e.zustand.phase in (GLUT, ABKUEHLEN, STANDBY):
            klappen.append((t, e.klappe, e.zustand.brikett_nachlauf_bis))
    assert phasen == [ABBRAND, AUSBRAND, GLUT, ABKUEHLEN, STANDBY], phasen
    assert all(k >= 25 for t, k, bis in klappen if t >= 50 or (bis is not None and bis > ofen.jetzt))
    assert not ofen.z.zugabe_aktiv and z.belege == ["briketts"]
    assert ofen.lauf(dt=13 * 3600, t=25.0).zustand.brikett_nachlauf_bis is None and ofen.lauf().klappe == 0


def test_brennstoff_briketts_bleibt_davon_unberuehrt():
    ofen = Ofen()
    ofen.brennstoff = BRIKETTS
    assert ofen.tuer_auf_zu().zugabe is None and not ofen.z.zugabe_aktiv

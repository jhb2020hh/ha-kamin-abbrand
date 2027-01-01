"""Zufällige Abläufe mit „Briketts zur Glut dazulegen“: Die CO-Untergrenze der Klappe hält immer."""
from __future__ import annotations

import random

import pytest

from kern import zugabe
from kern.steuerung import Steuerung
from kern.typen import (ABBRAND, ABKUEHLEN, ANHEIZFEHLER, AUSBRAND, GLUT, NEU, STANDBY, Eingaben, Parameter)
from kern_hilfen import JETZT, zustand

RUHIG = (GLUT, ABKUEHLEN, ANHEIZFEHLER, STANDBY)


@pytest.mark.parametrize("saat", range(40))
def test_klappe_nie_unter_der_brikett_stellung(saat):
    w = random.Random(saat)
    p = Parameter(klappe_ausbrand=w.choice([10, 50]), klappe_glut=w.choice([0, 10, 40]))
    st = Steuerung(p, zustand(w.choice([ABBRAND, AUSBRAND]), 1800, t_maximum=230.0, t_phasenstart=150.0,
                              i_anteil=50.0, klappe_soll=50), regelstand=NEU, takt_s=20)
    kontakt = w.random() < 0.8
    jetzt, t, tuer, zu_um, trend = JETZT, w.uniform(140, 230), False, 0.0, -0.3
    eingelegt = None
    gesehen = set()
    for schritt in range(2400):     # gut 13 h
        jetzt += 20
        if schritt % 90 == 0:
            trend = w.choice([-1.2, -0.5, -0.2, 0.0, 0.9]) if schritt < 1500 else -0.4     # am Ende geht es aus
        t = min(max(t + trend + w.uniform(-0.5, 0.5), 30.0), 330.0)
        if schritt == 0 or (zugabe.moeglich(st.zustand, jetzt) and w.random() < 0.002):
            zugabe.druecken(st.zustand, jetzt)
        elif eingelegt is not None and w.random() < 0.01:
            zugabe.loesen(st.zustand)
        if not tuer and w.random() < 0.004:
            tuer, zu_um = True, jetzt + w.choice([20, 60, 300, 1200])
        elif tuer and jetzt >= zu_um:
            tuer = False
        e = st.schritt(Eingaben(jetzt=jetzt, t=None if w.random() < 0.01 else t, tuer_offen=tuer if kontakt else False,
                                g=trend * 3, tuerkontakt_vorhanden=kontakt, twt_roh=60.0))
        if e.zugabe == "neu":
            eingelegt = jetzt
        gesehen.add(e.zustand.phase)
        if eingelegt is not None and (jetzt - eingelegt < p.brikett_nachlauf * 60) and e.zustand.phase in RUHIG:
            assert e.klappe >= p.klappe_glut_brikett, (schritt, e.zustand)
        if e.zustand.zugabe_aktiv and e.zustand.phase == AUSBRAND:
            assert e.klappe >= p.klappe_min_abbrand_brikett, (schritt, e.zustand)
    assert eingelegt is not None and gesehen & set(RUHIG)

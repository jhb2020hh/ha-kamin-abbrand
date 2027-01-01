"""Abgeleitete Größen eines Laufs: die top-level `variables` der Automation.

`Werte` wird EINMAL zu Laufbeginn gebildet und ändert sich danach nicht, genau wie
die Variablen in HA. Wer den DANN aktuellen Helferwert braucht (states() in einer
späteren Aktion), liest ihn aus dem Zustand. Die Feldnamen sind die Variablennamen
der Automation, damit Port und Template nebeneinander lesbar bleiben.
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Optional

from kern.typen import (ABBRAND, ANHEIZEN, AUSBRAND, SIGNAL_FRISCH, SIGNAL_STILL, SIGNAL_STUMM,
                        Eingaben, Parameter, Zustand)

T_DECKEL = 1200     # Obergrenze des Helfers t_maximum / t_phasenstart
TWT_MIN = 0
TWT_MAX = 120


def runde(wert: float, stellen: int = 0):
    """`| round(n)` wie HA forgiving_round: Python-round, Halbe also auf gerade.

    Gegen das echte HA geprüft (06.11.2026): 2.5 → 2, 62.5 → 62, 0.35 → 0.3.
    Bei stellen=0 kommt eine Ganzzahl zurück ("230", nicht "230.0").
    """
    ergebnis = round(float(wert), stellen)
    return int(ergebnis) if stellen == 0 else ergebnis


def t_gueltig(t: Optional[float]) -> bool:
    """`is_number(t_raw)`: None, nan und inf sind keine Zahlen."""
    return t is not None and math.isfinite(t)


def t_oder_null(t: Optional[float]) -> float:
    """`t_raw | float(0)`."""
    return t if t_gueltig(t) else 0


def twt_plausibel(roh: Optional[float]) -> float:
    """T.WT: nur 0..120 °C gilt, alles andere wird 0 (Fühler offen meldet 1638 °C)."""
    if roh is not None and TWT_MIN <= roh <= TWT_MAX:
        return roh
    return 0


def s_phase(jetzt: float, phase_seit: float) -> int:
    """Variable `s`: ganze Sekunden, auf null hin abgeschnitten wie `| int`."""
    return int(jetzt - phase_seit)


def frist_seit(z: Zustand) -> float:
    """Bezug für die Fristen des Abbrands: Phasenbeginn oder, später, das letzte Nachlegen im Abbrand.

    Entgasungs-Minimum, frühester Ausbrand und Zusammenbruch zählen ab dem Nachlegen neu (Issue #4).
    Die Abbranddauer selbst rechnet weiter ab phase_seit.
    """
    if z.phase == ABBRAND and z.nachgelegt_seit is not None:
        return max(z.phase_seit, z.nachgelegt_seit)
    return z.phase_seit


def sp_phase(jetzt: float, phase_seit: float) -> float:
    """Template-Größe `sp`: ungerundet, mit dem dann aktuellen phase_seit."""
    return jetzt - phase_seit


# Signalbewertung im Regelstand neu. Die Grenzen sind bewusst Konstanten: Im Parallelbetrieb
# zeigt sich, ob sie passen, erst danach lohnt ein Helfer.
CAN_STUMM_S = 60       # kein Messframe, nach dem Flashen messbar
CAN_FRISCH_S = 30
FRISCH_S = 60
FUEHLER_LUC = 1
FUEHLER_EIGEN = 2


def fuehler_eigen(p: Parameter) -> bool:
    """Eigener Abgasfühler, der regelmäßig meldet (Wahl unter Parameter → Sicherheit)."""
    return round(p.fuehler_art) == FUEHLER_EIGEN


def signal_bewerten(e: Eingaben, p: Parameter, phase: str) -> str:
    """Stillstand des Werts von Funkstille trennen.

    Eigener Fühler: Er meldet regelmäßig, sein eigenes Alter entscheidet. Bei Feuer gilt
    `fuehler_timeout_feuer`, sonst `fuehler_timeout`. Druck und CAN-Alter des LUC zählen nicht,
    sonst hielte ein lebender LUC einen toten Abgasfühler für frisch.
    LEDA LUC: Mit CAN-Alter ist das eindeutig. Ohne zählt die jüngste Änderung von Abgas oder Druck.
    Nur bei Feuer ist die kurze Grenze zulässig: In Ruhe stand der Druck schon 14 min still.
    """
    if e.fuehler_defekt:
        return SIGNAL_STUMM     # Der Fühler meldet selbst einen Defekt, sein Wert steht nur noch.
    feuer_phase = phase in (ANHEIZEN, ABBRAND, AUSBRAND)
    if fuehler_eigen(p):
        if e.t_alter_s > (p.fuehler_timeout_feuer if feuer_phase else p.fuehler_timeout):
            return SIGNAL_STUMM
        return SIGNAL_FRISCH if e.t_alter_s < FRISCH_S else SIGNAL_STILL
    if e.can_alter_s is not None:
        if e.can_alter_s > CAN_STUMM_S:
            return SIGNAL_STUMM
        return SIGNAL_FRISCH if e.can_alter_s <= CAN_FRISCH_S else SIGNAL_STILL
    alter = e.t_alter_s if e.dp_alter_s is None else min(e.t_alter_s, e.dp_alter_s)
    feuer = feuer_phase and e.dp_alter_s is not None
    if alter > (p.fuehler_timeout_feuer if feuer else p.fuehler_timeout):
        return SIGNAL_STUMM
    return SIGNAL_FRISCH if alter < FRISCH_S else SIGNAL_STILL


def anh_min_eff(tref: float, glut: float, abk: float, p: Parameter) -> float:
    if tref >= glut:
        return p.anheizen_mindestdauer_feuer * 60
    if tref >= abk:
        return p.anheizen_mindestdauer_nachlegen * 60
    return p.anheizen_mindestdauer * 60


def ziel_min_s(tref: float, tstart: float, abk: float) -> int:
    if tref >= tstart:
        return 120
    if tref >= abk:
        return 180
    return 300


@dataclass(frozen=True)
class Werte:
    t_ok: bool
    t: float
    g: float
    tmax3: float
    tuer_offen: Optional[bool]
    phase: str
    s: int
    kalt: float
    tstart: float
    ziel: float
    glut: float
    abk: float
    uebert: float
    gstart: float
    abfall: float
    tmax: float
    anh_to: float
    fenster: float
    glut_max: float
    wart_to: float
    kmin: float
    kmax: float
    kglut: float
    kwart: float
    kman: float
    kp: float
    kuebert: float
    abk_max: float
    tref: float
    anstieg: float
    anh_min_eff: float
    twt: float
    twmax: float
    kwasser: float
    puffer_u: float
    puffer_voll: float
    tn: float
    kd: float
    ziel_min_s: int
    kmin_ent: float
    ent_s: float
    krate: float
    t_alter: int
    fuehler_to: float
    twt_anstieg: float
    feuer_anstieg: float
    kfeuer: float
    kkalt: float
    t_kalt_ende: float
    s_frist: int                        # Sekunden seit frist_seit: im Abbrand ab dem letzten Nachlegen
    # Brennstoff (nur Regelstand neu)
    brikett: bool = False               # Briketts gewählt: Parameter sind schon ersetzt
    nachlauf: bool = False              # Kohle glüht womöglich noch: Klappe nicht unter kglut_brikett
    kglut_brikett: float = 25
    g_kurz: Optional[float] = None      # Steigung über 60 s für den Vorhalt der Regelstrategie 2.0
    zugabe: bool = False                # Briketts zur Glut dazugelegt: im Ausbrand mindestens kmin_brikett
    kmin_brikett: float = 50
    # Ausbrand, Glut, Restholz (nur Regelstand neu, siehe kern.typen.Parameter)
    kausbrand: float = 50
    ausbrand_rate: float = 3            # %/min
    glut_dauer: float = 1800            # s
    t_glut_zu: float = 100
    krestholz: float = 60


def nachlauf_aktiv(e: Eingaben, z: Zustand, p: Parameter, brikett: bool) -> bool:
    """Brikett-Nachlauf: gewählt oder noch nicht vorbei, und dann erst zu Ende, wenn der Ofen kalt ist.

    Das gilt auch, nachdem auf Holz zurückgestellt wurde: Die Kohle unter dem Holz glüht weiter.
    """
    bis = z.brikett_nachlauf_bis
    if bis is not None and e.jetzt < bis:
        return True
    if not (brikett or bis is not None):
        return False
    return not t_gueltig(e.t) or e.t >= p.t_kalt


def ziel_wirksam(e: Eingaben, p: Parameter, phase: str, brikett: bool) -> float:
    """Im Abbrand führt das gelernte Ziel der Auflage, nie über dem eingestellten und nie so tief, dass es
    innerhalb des Ausbrand-Abfalls an die Glutschwelle heranreicht. Sonst gilt das eingestellte Ziel."""
    if phase != ABBRAND or brikett or e.ziel_auflage is None or round(p.ziel_je_auflage) != 1:
        return p.t_ziel
    return min(p.t_ziel, max(e.ziel_auflage, p.t_glut + p.ausbrand_abfall))


def klappe_hoechstens(p: Parameter, spitze_vorbei: bool, restholz: bool = False) -> float:
    """Obergrenze im Abbrand. Nach der Temperaturspitze der Auflage bringt mehr Luft keine höhere Temperatur mehr,
    der Regler würde sonst bis 100 % öffnen. Mindeststellungen und „Holz liegt noch drin“ gehen dem Deckel vor."""
    if not spitze_vorbei:
        return p.klappe_max_abbrand
    deckel = max(p.klappe_nach_spitze, p.klappe_min_abbrand, p.klappe_min_entgasung,
                 p.klappe_restholz if restholz else 0)
    return min(p.klappe_max_abbrand, deckel)


def werte_ermitteln(e: Eingaben, p: Parameter, z: Zustand, brikett: bool = False,
                    nachlauf: bool = False, neu: bool = False, zugabe: bool = False) -> Werte:
    t = t_oder_null(e.t)
    tref = z.t_phasenstart
    return Werte(
        t_ok=t_gueltig(e.t),
        t=t,
        g=e.g,
        tmax3=t if e.tmax3 is None else e.tmax3,
        tuer_offen=e.tuer_offen,
        phase=z.phase,
        s=s_phase(e.jetzt, z.phase_seit),
        s_frist=s_phase(e.jetzt, frist_seit(z)),
        kalt=p.t_kalt,
        tstart=p.t_abbrandstart,
        ziel=ziel_wirksam(e, p, z.phase, brikett) if neu else p.t_ziel,
        glut=p.t_glut,
        abk=p.t_abkuehlen,
        uebert=p.t_uebertemperatur,
        gstart=p.gradient_start,
        abfall=p.ausbrand_abfall,
        tmax=z.t_maximum,
        anh_to=p.anheizen_timeout * 60,
        fenster=p.startfenster * 60,
        glut_max=p.glut_max_dauer * 60,
        wart_to=p.wartung_timeout * 60,
        kmin=p.klappe_min_abbrand,
        kmax=klappe_hoechstens(p, neu and z.phase == ABBRAND and not brikett and e.spitze_vorbei, e.restholz),
        kglut=p.klappe_glut,
        kwart=p.klappe_wartung,
        kman=p.klappe_manuell,
        kp=p.regler_verstaerkung,
        kuebert=p.klappe_uebertemperatur,
        abk_max=p.abkuehlen_max_dauer * 60,
        tref=tref,
        anstieg=p.startanstieg,
        anh_min_eff=anh_min_eff(tref, p.t_glut, p.t_abkuehlen, p),
        twt=twt_plausibel(e.twt_roh),
        twmax=p.t_wasser_max,
        kwasser=p.klappe_wasser,
        puffer_u=e.puffer_unten,
        puffer_voll=p.puffer_voll,
        tn=max(p.regler_nachstellzeit, 1),
        kd=p.regler_vorhaltung,
        ziel_min_s=ziel_min_s(tref, p.t_abbrandstart, p.t_abkuehlen),
        kmin_ent=p.klappe_min_entgasung,
        ent_s=p.entgasung_dauer * 60,
        krate=max(p.klappe_schliessrate, 1),
        t_alter=int(e.t_alter_s),
        fuehler_to=p.fuehler_timeout,
        twt_anstieg=e.twt_anstieg,
        feuer_anstieg=p.feuer_twt_anstieg,
        kfeuer=p.klappe_anheizen_feuer,
        kkalt=p.klappe_kaltstart,
        t_kalt_ende=p.t_kaltstart_ende,
        brikett=brikett,
        nachlauf=nachlauf,
        kglut_brikett=p.klappe_glut_brikett,
        g_kurz=e.g_kurz,
        zugabe=zugabe,
        kmin_brikett=p.klappe_min_abbrand_brikett,
        kausbrand=p.klappe_ausbrand,
        ausbrand_rate=max(p.ausbrand_rate, 0),
        glut_dauer=p.glut_schliessdauer * 60,
        t_glut_zu=p.t_glut_schliessen,
        krestholz=p.klappe_restholz,
    )

"""Übersetzt den Stand der App in das, was Oberfläche und Integration zeigen."""
from __future__ import annotations

import time
from datetime import datetime, timedelta
from typing import Any, Optional

from anbindung.anlagenprofil import AMORTISATION, HOLZ_ART, KOSTEN, fehlende_angaben, rolle_passt
from anbindung.betrieb import offene_punkte
from anbindung.buchfuehrung import EINSTELLUNGEN, SALDO, VORGABEN
from anbindung.einstellungen import AUSGANG, HAND_DAUERN_MIN, ROLLEN
from anbindung.verlauf import (aenderungen_lesen, proben_lesen, regler_proben,  # noqa: F401
                               regler_zeitraeume, verlauf_lesen)
from kern import abbrand_dauer, holz, lernen, wartung, wirtschaft, zugabe
from kern.wirtschaft import leistung_nach_kw
from kern.typen import (ABBRAND, ABKUEHLEN, ANHEIZEN, ANHEIZFEHLER, AUSBRAND, BRIKETTS, GLUT, NEU, PARITAET,
                        SIGNAL_FRISCH, SIGNAL_STUMM, STANDBY, STOERUNG, TUER_OFFEN, WARTUNG)

BEOBACHTUNG_TEXT = "Die Regelung ist aus. Einschalten in der App unter Service."
HAND_AUS_TEXT = "Der Handbetrieb geht nur, wenn die Regelung der App eingeschaltet ist."
BETRIEB_NUR_HA_TEXT = ("Das liest die App nur. Bitte die zugewiesene Entität "
                       "in Home Assistant schalten.")
AUTOTUNE_GESPERRT = "In dieser Version gesperrt: Der Testlauf darf die Klappe nicht bewegen."
RESTHOLZ_AUS_TEXT = "„Holz liegt noch drin“ geht nur, wenn die Regelung der App eingeschaltet ist."
QUITTIEREN_AUS_TEXT = "Die Regelung ist aus, es gibt nichts zu quittieren."
QUITTIEREN_STOERUNG_TEXT = "Die Regelung ist nach einer Störung aus. Ursache klären, dann die Regelung wieder einschalten."

# Phase: (Stil, blinkt, Satz für den Nutzer, Erklärung hinter dem Info-Knopf)
ZUSTAENDE: dict[str, tuple[str, bool, str, str]] = {
    STANDBY: ("standby", False, "Der Ofen ist aus. Es gibt nichts zu tun.",
              "Die Klappe ist zu, damit keine Wärme durch den Schornstein entweicht."),
    TUER_OFFEN: ("tuer", False, "Die Tür ist offen. Die Klappe steht voll auf.",
                 "So zieht der Rauch sicher ab. Nach dem Schließen beginnt das Anheizen."),
    ANHEIZEN: ("anheizen", True, "Das Feuer kommt in Gang. Tür bitte geschlossen lassen.",
               "Die Klappe bleibt weit offen, bis die Abgastemperatur den Abbrand erreicht."),
    ABBRAND: ("abbrand", False, "Das Feuer brennt gut. Die Klappe regelt von selbst.",
              "Die Steuerung hält die Abgastemperatur am Ziel und gibt dem Holz so viel Luft wie nötig."),
    AUSBRAND: ("ausbrand", False, "Das Holz brennt aus. Gleich entsteht die Glut.",
               "Die Temperatur fällt. Die Klappe bleibt teilweise offen, damit alles sauber verbrennt."),
    GLUT: ("glut", False, "Nur noch Glut. Der Puffer ist fast voll, Nachlegen lohnt nicht.",
           "Mit wenig Luft hält die Glut lange."),
    ABKUEHLEN: ("abkuehlen", False, "Der Ofen kühlt ab.",
                "Die Klappe schließt langsam, damit keine Glut erstickt."),
    ANHEIZFEHLER: ("fehler", True, "Das Feuer ist nicht richtig angegangen. Bitte nachsehen.",
                   "Oft ist das Holz zu feucht oder zu dick. Die Klappe bleibt offen."),
    STOERUNG: ("fehler", True, "Störung: Der Fühler meldet nichts.",
               "Ohne Messwert kann die Steuerung das Feuer nicht einordnen."),
    WARTUNG: ("wartung", False, "Wartung läuft.", "Die Klappe steht für die Reinigung auf der gewählten Stellung."),
}
# Stellt die App die Klappe nicht und ist auch keine Automation eingeschaltet, gilt kein Satz über die Klappe.
SATZ_REGELUNG_AUS = {TUER_OFFEN: "Die Tür ist offen.", ABBRAND: "Das Feuer brennt gut."}
INFO_REGELUNG_AUS = "Die Regelung der App ist aus. Die Phase ist berechnet, die Klappe stellt die App dabei nicht."
PHASENBAND = (STANDBY, ANHEIZEN, ABBRAND, AUSBRAND, GLUT, ABKUEHLEN)
NACHLEGEN_TEXT = "Glutphase: Jetzt kannst du nachlegen."
NACHLEGEN_TEXT_BRIKETTS = "Glutphase: Jetzt kannst du nachlegen, höchstens 2,12 kg (etwa 4 Briketts) quer auf die Glut."
ZUGABE_GLUT_TEXT = "Die Briketts halten die Glut. Nachlegen geht trotzdem jederzeit."
ZUGABE_AUS_TEXT = "Briketts dazulegen geht nur, wenn die Regelung der App eingeschaltet ist."
ZUGABE_EINMESSEN_TEXT = "Beim Einmessen steht die Klappe auf 100 %, Briketts dazulegen geht erst danach."
ZUGABE_BRIKETTS_TEXT = "Der Brennstoff steht schon auf Briketts, dafür braucht es keine Zugabe."
ZUGABE_PHASE_TEXT = "Das geht nur, solange das Feuer brennt oder ausbrennt."
ZUGABE_DRIN_TEXT = "Die Briketts gelten schon als eingelegt. Wegen Kohlenmonoxid lässt sich das nicht zurücknehmen."
_FEUER_PHASEN = (ANHEIZEN, ABBRAND, AUSBRAND, GLUT)


def _zustand_zum_zeigen(app: Any, jetzt: float) -> tuple[Optional[Any], str]:
    """Führt die Live-Automation, zeigen ihre Helfer, was der Ofen tut, sonst rechnet die App. Ist die
    Automation aus, stehen ihre Helfer still und zeigten „Der Ofen ist aus“ auch bei vollem Feuer."""
    if app.app_fuehrt:
        stand = app.letzte.get(NEU)
        return (stand[0].zustand, "app") if stand else (None, "keine")
    live = app.eingaenge.startzustand(jetzt) if not app.ohne_helfer else None
    if live is not None:
        return live, "automation"
    stand = app.letzte.get(NEU) or app.letzte.get(PARITAET)
    return (stand[0].zustand, "app") if stand else (None, "keine")


def _rolle(app: Any, name: str) -> Optional[str]:
    return app.speicher.rollen.get(name)


def _nachlauf_bis(app: Any, z: Optional[Any], jetzt: float) -> Optional[float]:
    """Bis wann die Klappe wegen Briketts mindestens offen bleibt, solange das noch aussteht."""
    neu = app.letzte.get(NEU)
    bis = neu[0].zustand.brikett_nachlauf_bis if neu else app.speicher.brikett_nachlauf_bis
    return bis if bis is not None and bis > jetzt else None


def nachlegen_moeglich(app: Any) -> bool:
    """Der Puffer ist nicht voll (oder es gibt keinen), Nachlegen lohnt also."""
    puffer = app.eingaenge.zahl(_rolle(app, "puffer_unten"))
    return puffer is None or puffer < app.eingaenge.parameter.puffer_voll


def reinigung_zeigen(app: Any) -> Optional[dict]:
    """None, wenn es keine Erinnerung gibt (luftgeführt oder 0 h)."""
    if not app.speicher.anlagenprofil.wassergefuehrt:
        return None
    stand = app.speicher.wartungsstand
    r = wartung.pruefen(float(app.speicher.daten["betrieb_s"]), stand, app.speicher.reinigung_intervall_h)
    if not r.aktiv:
        return None
    return {"intervall_h": r.intervall_h, "gefahren_h": round(r.gefahren_h, 1), "rest_h": round(r.rest_h, 1),
            "faellig": r.faellig, "bald": r.bald, "letzte": stand.letzte_reinigung}


def wasser_zeigen(app: Any) -> Optional[dict]:
    """Karte der Wasserseite. None bei luftgeführtem Ofen. Leistung und Energie sind nur Anzeige."""
    if not app.speicher.anlagenprofil.wassergefuehrt:
        return None
    rollen, ein = app.speicher.rollen, app.eingaenge
    erg = app.wasser_ergebnis

    def lesen(rolle: str, umrechnen, einheiten: str) -> tuple[Optional[float], Optional[str]]:
        eid = rollen.get(rolle)
        eintrag = ein.eintrag(eid)
        if not eid or eintrag is None:
            return None, None
        einheit = eintrag.attribute.get("unit_of_measurement")
        zahl = ein.zahl(eid)
        if zahl is None:
            return None, None
        wert = umrechnen(zahl, einheit)
        return wert, None if wert is not None else f"Die Einheit „{einheit or 'fehlt'}“ wird nicht gelesen. Erlaubt: {einheiten}."

    leistung, leistung_problem = lesen("waermeleistung", leistung_nach_kw, "W, kW")
    energie_stand, energie_problem = lesen("waermezaehler", wirtschaft.energie_nach_kwh, "Wh, kWh, MWh")
    heute = None
    buch = getattr(app, "buchfuehrung", None)
    if buch is not None and energie_stand is not None:
        zeile = buch.tage.get(datetime.fromtimestamp(app._uhr()).date().isoformat())
        heute = zeile.get("waerme_zaehler_kwh") if zeile else None
    return {
        "stufe": erg.stufe if erg else "ok", "befunde": [b.als_dict() for b in erg.befunde] if erg else [],
        "leistung_kw": leistung, "leistung_problem": leistung_problem,
        "energie_heute_kwh": heute, "energie_problem": energie_problem,
        "hat_waermezaehler": bool(rollen.get("waermezaehler")), "hat_leistung": bool(rollen.get("waermeleistung")),
    }


def automation_zeigen(app: Any) -> Optional[dict]:
    """Die zugewiesene eigene Automation. `an` ist None, solange ihr Zustand nicht lesbar ist."""
    eid = _rolle(app, "konkurrierende_automation")
    return {"id": eid, "an": {"on": True, "off": False}.get(app.eingaenge.wert(eid))} if eid else None


def betrieb_zeigen(app: Any, jetzt: float) -> dict:
    """Die Oberfläche zeigt nur an, ob etwas erlaubt ist, entschieden wird auf dem Server."""
    s = app.speicher
    eintrag = s.bestaetigung.get("betrieb") if s.bestaetigt else None
    return {
        "offene_punkte": [p.als_dict() for p in offene_punkte(app, jetzt, start=not app.im_betrieb)],
        "bestaetigt": s.bestaetigt,
        "bestaetigt_am": eintrag["datum"] if eintrag else None,
        "bestaetigt_version": eintrag["version"] if eintrag else None,
        "watchdog_zugewiesen": bool(s.rollen.get("ausgang_heartbeat")),
        "ohne_watchdog_bestaetigt": s.ohne_watchdog_bestaetigt,
        "stoerung": app.ausgaenge.stoerung if app.haelt_klappe else None,
        "anlaufschutz": app.anlaufschutz,
        "motorisiert": bool(s.anlagenprofil.klappe_motorisiert),
        "automation": automation_zeigen(app),
        "stoerstellung": None if app.stoerung is None else dict(app.stoerung, klappe=app.stoerstellung()),
    }


RECHENHILFE_TEXT = ("Rechenhilfe: Die Zahlen beruhen auf deinen Preisen, Heizwerten und Nutzungsgraden. "
                    "Sie sind keine Abrechnung und keine Beratung.")


TAGE_ANZEIGEN = 60


def amortisation_zeigen(app: Any) -> Optional[dict]:
    """Kurzfassung für Start, Sensor und Integration. None, solange es keine Buchführung gibt."""
    buch = getattr(app, "buchfuehrung", None)
    if buch is None:
        return None
    profil = app.speicher.anlagenprofil
    a = buch.amortisation(profil)
    return {k: a[k] for k in ("status", "art", "prozent", "netto_eur", "rest_eur", "prognose_jahre", "investition")} | {
        "waehrung": profil.waehrung}


def wirtschaft_zeigen(app: Any, menge_kwh: Optional[float] = None) -> dict:
    """Brennstoffvergleich für eine Menge Nutzwärme, dazu Amortisation und Tageswerte."""
    profil = app.speicher.anlagenprofil
    buch = getattr(app, "buchfuehrung", None)
    v = wirtschaft.vergleich(profil if buch is None else buch.wirksames_profil(profil),
                             wirtschaft.VORGABE_MENGE_KWH if menge_kwh is None else menge_kwh)
    erg = {
        "waehrung": profil.waehrung,
        "rechenhilfe": RECHENHILFE_TEXT,
        "vergleich": v.als_dict(),
        "hinweise": [h for h in fehlende_angaben(profil, app.speicher.rollen) if h["bereich"] == KOSTEN],
    }
    if buch is None:
        return erg
    zeilen = buch.zeilen(profil)
    heute = zeilen[-1] if zeilen and zeilen[-1]["tag"] == datetime.fromtimestamp(app._uhr()).date().isoformat() else None
    k = buch.konfiguration(profil)
    return erg | {
        "holz": _holz_zeigen(app, buch, zeilen, k),
        "amortisation": buch.amortisation(profil),
        "amortisation_hinweise": [h for h in fehlende_angaben(profil, app.speicher.rollen) if h["bereich"] == "Amortisation"],
        "tage": [_tag_zeigen(z, k) for z in zeilen[-TAGE_ANZEIGEN:]][::-1],
        "heute_auflagen": heute["auflagen"] if heute else 0,
        "kg_je_auflage": k.kg_je_auflage,
        "einstellungen": {n: {"wert": buch.einstellungen.get(n), "vorgabe": VORGABEN.get(n), "minimum": m, "maximum": x, "titel": t}
                          for n, (m, x, t) in EINSTELLUNGEN.items()},
        "saldo": buch.saldo,
        "saldo_felder": {n: t for n, (_, _, t) in SALDO.items()},
        "referenz": buch.referenz_vorschlag(profil).als_dict(),
    }


def _holz_zeigen(app: Any, buch: Any, zeilen: list[dict], k: wirtschaft.Konfiguration) -> dict:
    """Angaben zum Holz und die aus der Wasserwärme geschätzten Mengen."""
    profil, h = app.speicher.anlagenprofil, buch.holz
    buch.wiegung_zaehler_pruefen(_rolle(app, "waermezaehler"))
    jetzt = datetime.fromtimestamp(app._uhr()).date()
    heute, ab = jetzt.isoformat(), (jetzt - timedelta(days=29)).isoformat()
    art = h["art"]
    gewicht = buch.wirksames_profil(profil).holz.kg_je_rm or HOLZ_ART.kg_je_rm
    gewicht_holzart = holz.kg_je_rm(art, h["feuchte"]) if art else None
    wiegung = h["wiegung"]
    return {
        "art": art, "arten": [{"schluessel": s, "titel": a.titel} for s, a in holz.ARTEN.items()],
        "feuchte": h["feuchte"], "feuchte_vorgabe": holz.FEUCHTE_VORGABE,
        "zu_feucht": h["feuchte"] is not None and h["feuchte"] > holz.FEUCHTE_MAX_ERLAUBT,
        "heizwert": k.holz_heizwert,
        "heizwert_quelle": "holzart" if art else "anlage" if profil.holz.heizwert is not None else "vorgabe",
        "kg_je_rm": gewicht,
        "kg_je_rm_quelle": ("anlage" if profil.holz.kg_je_rm is not None
                            else "holzart" if gewicht_holzart is not None else "vorgabe"),
        "kg_je_rm_holzart": gewicht_holzart,
        "quelle": h["quelle"],
        "zaehler": bool(_rolle(app, "waermezaehler")) and rolle_passt("waermezaehler", profil),
        "wasseranteil": k.wasseranteil,
        "wasseranteil_vorgabe": holz.wasseranteil_vorgabe(k.holz_nutzungsgrad, k.raum_wasser),
        "gewogen": h["wasseranteil"] is not None,
        "kwh_je_kg": k.holz_heizwert * k.wasseranteil,      # im Wasser ankommend
        "heute": wirtschaft.holz_summe([z for z in zeilen if z["tag"] == heute], k, gewicht),
        "tage30": wirtschaft.holz_summe([z for z in zeilen if ab <= z["tag"] <= heute], k, gewicht),
        "gesamt": wirtschaft.holz_summe(zeilen, k, gewicht),
        "wiegung": None if wiegung is None else {n: wiegung[n] for n in ("seit", "kwh", "auflagen", "ungueltig")},
        "letzte_wiegung": h["letzte_wiegung"],
        "wiegen_min_kg": holz.WIEGEN_MIN_KG, "wiegen_min_kwh": holz.WIEGEN_MIN_KWH,
    }


def _tag_zeigen(z: dict, k: wirtschaft.Konfiguration) -> dict:
    t = wirtschaft.mittel_t_aussen(z)
    return {"tag": z["tag"], "auflagen": z["auflagen"], "holz_kg": z["holz_kg"], "holz_eur": wirtschaft.holz_eur_wirksam(z),
            "holz_kg_waerme": wirtschaft.holz_kg_waerme(z, k),
            "brikett_auflagen": z.get("brikett_auflagen", 0), "brikett_kg": z.get("brikett_kg", 0.0),
            "brikett_eur": z.get("brikett_eur", 0.0),
            "kaminwaerme_kwh": z.get("kaminwaerme_kwh", 0.0), "waerme_art": z.get("waerme_art"),
            "verbrauch_kwh": z["verbrauch_kwh"], "t_aussen": t, "einsparung_kwh": z.get("einsparung_kwh", 0.0),
            "einsparung_eur": z.get("einsparung_eur"), "art": z.get("art"), "vorlaeufig": not z["final"],
            "ohne_menge": z["ohne_menge"]}


def zugabe_hindernis(app: Any, jetzt: float) -> Optional[str]:
    """None, wenn jetzt Briketts zur Glut dazugelegt werden dürfen, sonst der Grund."""
    if not app.im_betrieb:
        return ZUGABE_AUS_TEXT
    if getattr(app, "einmessen_handregelung", False):
        return ZUGABE_EINMESSEN_TEXT
    if app.speicher.brennstoff == BRIKETTS:
        return ZUGABE_BRIKETTS_TEXT
    neu = app.steuerungen.get(NEU)
    if neu is None or not zugabe.moeglich(neu.zustand, jetzt):
        return ZUGABE_PHASE_TEXT
    return None


def zugabe_zeigen(app: Any, jetzt: float) -> dict:
    """Karte „Briketts zur Glut dazulegen“ und Integration."""
    stand, grund = app.speicher.zugabe, zugabe_hindernis(app, jetzt)
    p = app.parameter_neu
    return {
        "moeglich": grund is None, "grund": grund,
        "aktiv": stand["aktiv"], "drin": stand["drin"],
        "scharf_bis": stand["scharf_bis"] if stand["aktiv"] and not stand["drin"] else None,
        "seit": stand["zu"] if stand["aktiv"] and stand["drin"] else None,
        "klappe": float(max(p.klappe_glut, p.klappe_glut_brikett)),
    }


def hand_zeigen(app, jetzt: float) -> dict:
    """Handbetrieb der App für Karte und Integration."""
    sp = app.speicher
    aktiv = app.hand_aktiv(jetzt)
    ha_an = app.eingaenge.wert(_rolle(app, "handbetrieb")) == "on"
    return {
        "aktiv": aktiv,
        "ha_an": ha_an,
        "rest_s": sp.hand_rest_s(jetzt) if aktiv else None,
        "bis": sp.hand_bis if aktiv else None,
        "dauer_min": sp.hand_dauer_min,
        "dauern_min": list(HAND_DAUERN_MIN),
        "klappe": float(sp.parameter_neu.get("klappe_manuell", app.parameter_neu.klappe_manuell)),
        "moeglich": app.im_betrieb,
        "grund": None if app.im_betrieb else HAND_AUS_TEXT,
        "motorisiert": bool(sp.anlagenprofil.klappe_motorisiert),
    }


def status(app: Any, jetzt: Optional[float] = None) -> dict:
    jetzt = time.time() if jetzt is None else jetzt
    ein = app.eingaenge
    z, quelle = _zustand_zum_zeigen(app, jetzt)
    t = ein.temperatur_c(_rolle(app, "abgas"))
    p = ein.parameter
    phase = z.phase if z else None
    stil, blinkt, satz, info = ZUSTAENDE.get(phase, ("standby", False, "Warte auf Daten aus Home Assistant.", ""))
    automation = automation_zeigen(app)
    if phase and not app.haelt_klappe and not (automation and automation["an"]):
        satz, info = SATZ_REGELUNG_AUS.get(phase, satz), INFO_REGELUNG_AUS
    puffer = ein.zahl(_rolle(app, "puffer_unten"))
    nachlegen = phase == GLUT and nachlegen_moeglich(app)
    brennstoff = app.speicher.brennstoff
    if nachlegen:
        stil, satz = "nachlegen", NACHLEGEN_TEXT_BRIKETTS if brennstoff == BRIKETTS else NACHLEGEN_TEXT
    if phase == GLUT and app.speicher.zugabe["aktiv"]:
        satz = ZUGABE_GLUT_TEXT
    neu = app.letzte.get(NEU)
    paritaet = app.letzte.get(PARITAET)
    signal = neu[0].signal if neu else None
    tuer_eid = _rolle(app, "tuer") if app.tuerkontakt_vorhanden() else None
    fortschritt = None
    if phase == ANHEIZEN and t is not None:
        anfang = min(z.t_phasenstart, t)
        spanne = max(p.t_abbrandstart - anfang, 1.0)
        fortschritt = round(min(max((t - anfang) / spanne, 0.0), 1.0) * 100)
    leistung_live = ein.wert(f"input_select.{ein.praefix}_leistungsmodus")
    if leistung_live in ("unknown", "unavailable"):
        leistung_live = None
    leistung_app = app.speicher.leistung
    einrichtung = [x for x in fehlende_angaben(app.speicher.anlagenprofil, app.speicher.rollen)
                   if x["bereich"] not in (KOSTEN, AMORTISATION)]
    gesendet = app.ausgaenge.gesendet if app.haelt_klappe else None
    fehlend = [r.titel for r in ROLLEN if r.stufe == "pflicht" and r.art != AUSGANG and not _rolle(app, r.schluessel)]
    hand = hand_zeigen(app, jetzt)
    if hand["aktiv"] and phase:
        stil, satz = "wartung", f"Handbetrieb: Klappe {hand['klappe']:.0f} %, noch {hand['rest_s'] / 60:.0f} min."
    if app.stoerung is not None:
        stil, blinkt = "fehler", True
        satz = (f"Störung: Die Regelung ist aus, die Klappe steht fest auf {app.stoerstellung():.0f} %."
                if app.stoerung["klappe_steht"] else "Störung: Die Klappe ließ sich nicht stellen. Bitte am Ofen prüfen!")
        info = f"{app.stoerung['grund']} Ursache klären, dann auf der Startseite die Regelung wieder einschalten."
    einmessen = app.einmessen_kurz(jetzt) if hasattr(app, "einmessen_kurz") else None
    if einmessen and einmessen["handregelung"] and phase:
        stil, satz = "wartung", (f"Einmessen: Klappe 100 %, du regelst an den Ofenklappen. "
                                 f"Nachgelegt {einmessen['nachgelegt']} von {einmessen['n']}.")
    return {
        "zeit": jetzt,
        "phase": phase,
        "stil": stil,
        "blinkt": blinkt,
        "satz": satz if phase or app.stoerung is not None else ("Bitte zuerst die Abgastemperatur zuweisen." if fehlend else satz),
        "info": info,
        "quelle": quelle,
        "modus": app.modus,
        "beobachtung": not app.haelt_klappe,
        "betrieb": betrieb_zeigen(app, jetzt),
        "phasenband": PHASENBAND,
        "fortschritt": fortschritt,
        "seit_s": max(0, jetzt - z.phase_seit) if z else None,
        "abgas": t,
        "ziel": app.speicher.parameter_neu.get("t_ziel", p.t_ziel),     # eingestellt, stellt auch die Integration
        "ziel_wirksam": _ziel_wirksam(app, neu, p.t_ziel),
        "zugabe": zugabe_zeigen(app, jetzt),
        "restholz": app.speicher.restholz,
        "restholz_moeglich": app.im_betrieb,
        "klappe_soll": gesendet if gesendet is not None else (z.klappe_soll if z else None),
        "klappe_ist": app.klappe_ist_prozent(_rolle(app, "klappe_ist")),
        "zug": ein.zahl(_rolle(app, "druck")),
        "twt": ein.zahl(_rolle(app, "t_wt")),
        "puffer_unten": puffer,
        "pumpe": app.pumpe_laeuft(),
        "pumpe_stellsignal": app.pumpe_stellsignal(),
        "gradient": app.letzte_eingaben.g if app.letzte_eingaben else None,
        "t_maximum": z.t_maximum if z else None,
        "phase_seit": z.phase_seit if z else None,
        "lernen": lernen.werte(app.lernstand) or None,
        "abbrand_dauer": _dauer_zeigen(app, jetzt, p.t_glut),
        "lueftung_frei": {"on": True, "off": False}.get(ein.wert(_rolle(app, "lueftung"))),
        "klappe_folgt_nicht": _klappe_folgt_nicht(app),
        "i_anteil": z.i_anteil if z else None,
        "tuer_offen": {"on": True, "off": False}.get(ein.wert(tuer_eid)),
        "tuerkontakt_vorhanden": app.tuerkontakt_vorhanden(),
        "feuer": phase in _FEUER_PHASEN,
        "stoerung": app.stoerung is not None or phase in (STOERUNG, ANHEIZFEHLER),
        "nachlegen_empfohlen": nachlegen,
        # Ohne Wasserseite gibt es nichts zum Vergleichen.
        "fuehler": (app.fuehlerpruefung.zeigen() | {"ueberbrueckt": app.messwertschutz.ueberbrueckt}
                    if app.eingaenge.ent.t_wt else None),
        "fuehler_stumm": signal == SIGNAL_STUMM,
        "signal": signal or SIGNAL_FRISCH,
        "ausgaenge_zugewiesen": bool(_rolle(app, "ausgang_klappe")),
        "handbetrieb": ein.wert(_rolle(app, "handbetrieb")) == "on" or hand["aktiv"],
        "hand": hand,
        "wartung": ein.wert(_rolle(app, "wartung")) == "on",
        "klappe_manuell": hand["klappe"],
        "leistung": leistung_app or leistung_live,
        "leistung_live": leistung_live,
        "leistung_eigen": leistung_app is not None,
        "brennstoff": brennstoff,
        "brikett_nachlauf_bis": _nachlauf_bis(app, z, jetzt),
        "einrichtung": einrichtung,
        "betrieb_h": round(app.speicher.daten["betrieb_s"] / 3600.0, 1),
        "app": {
            "paritaet": _kurz(paritaet),
            "neu": _kurz(neu),
        },
        "fehlende_pflicht": fehlend,
        "reinigung": reinigung_zeigen(app),
        "amortisation": amortisation_zeigen(app),
        "wasser": wasser_zeigen(app),
        "fehler": dict(app._fehler),
        "einmessen": einmessen,
    }


def _ziel_wirksam(app: Any, neu: Any, t_ziel: float) -> float:
    """Das eingestellte Ziel, im geregelten Abbrand das wirksame Ziel der Auflage."""
    if app.im_betrieb and neu and neu[0].zustand.phase == ABBRAND and neu[0].ziel is not None:
        return neu[0].ziel
    return app.speicher.parameter_neu.get("t_ziel", t_ziel)


def _dauer_zeigen(app: Any, jetzt: float, t_glut: float) -> Optional[dict]:
    stand = getattr(app, "dauer", None)
    return None if stand is None else abbrand_dauer.anzeige(stand, jetzt) | {"t_glut": t_glut}


def _klappe_folgt_nicht(app: Any) -> bool:
    """Hält die App die Klappe, prüft sie selbst. Sonst gilt der Helfer der eigenen Automation, wenn es ihn gibt."""
    if app.haelt_klappe:
        return bool(app.ausgaenge.stoerung_abweichung)
    return app.eingaenge.wert(f"input_boolean.{app.eingaenge.praefix}_klappe_stoerung") == "on"


def _kurz(stand: Any) -> Optional[dict]:
    if not stand:
        return None
    ergebnis = stand[0]
    return {"phase": ergebnis.zustand.phase, "klappe": ergebnis.klappe, "i_anteil": ergebnis.zustand.i_anteil}


def uhrzeit(zeit: float) -> str:
    return datetime.fromtimestamp(zeit).strftime("%d.%m. %H:%M")

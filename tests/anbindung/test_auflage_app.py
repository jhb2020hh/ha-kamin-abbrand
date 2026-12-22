"""Auflagen über den Temperaturanstieg in der App: Buchung, Neustart, Brennstoff, Anzeige, Fehler."""
from anbindung.main import App
from anbindung.verlauf import verlauf_lesen
from kern import auflage
from kern.phasen import ZURUECK_IN_ABBRAND
from kern.typen import ABBRAND, ANHEIZEN, AUSBRAND, BRIKETTS, PARITAET, TUER_OFFEN, Ergebnis
from test_buchfuehrung_app import auflagen, einrichten
from test_push import ablauf_mit, lauf

T0 = 1_800_000_000.0


class Drehbuch:
    """Ein Lauf je Phase aus dem Drehbuch, mit Übergang wie im Kern."""
    def __init__(self, zustand, phasen):
        self.zustand, self.phasen = zustand, phasen

    def schritt(self, eingaben):
        z = self.zustand
        alt, neu = z.phase, self.phasen.pop(0) if self.phasen else z.phase
        if neu != alt:
            z.phase, z.phase_seit = neu, float(int(eingaben.jetzt))
        regel = None
        if (alt, neu) == (TUER_OFFEN, ABBRAND):
            regel, z.nachgelegt_seit = ZURUECK_IN_ABBRAND, float(int(eingaben.jetzt))
        return Ergebnis(zustand=z, klappe=50, regel=regel, uebergang=(alt, neu) if neu != alt else None)


def fabrik(phasen):
    def bauen(parameter, zustand, regelstand, takt_s):
        return Drehbuch(zustand, list(phasen) if regelstand == PARITAET else [])
    return bauen


async def feuer(app, ha, s, *schritte):
    """schritte: (Sekunde, T, Tür offen). Ein Lauf je Schritt."""
    s.rollen_setzen(s.rollen | {"tuer": "binary_sensor.tuer"}, True)
    app._wirklicher_zustand = lambda jetzt: None            # keine Automation: Die Anzeige folgt dem Kern
    original = app.eingaenge.eingaben
    for sekunde, t, tuer in schritte:
        app._uhr = lambda jetzt=T0 + sekunde: jetzt

        def eingaben(jetzt, ausloeser, t=t, tuer=tuer):
            e = original(jetzt, ausloeser)
            e.t, e.tuer_offen = t, tuer
            return e

        app.eingaenge.eingaben = eingaben
        await lauf(app, (PARITAET,))
    app.eingaenge.eingaben = original


AUF_ZU = ((0, 100.0, False), (5, 100.0, True), (20, 80.0, False))


def test_feuer_ohne_abbrand_bucht_und_zaehlt_in_der_dauer():
    async def p(app, ha, s):
        einrichten(s)
        await feuer(app, ha, s, *AUF_ZU, (60, 180.0, False))
        assert auflagen(app) == 1
        assert app.dauer.laeuft and app.dauer.start == T0 + 5
        assert s.daten["auflage_anheiz_um"] == [T0 + 60, T0 + 20]
    ablauf_mit(p, fabrik([AUSBRAND, TUER_OFFEN, ANHEIZEN, ANHEIZEN]), {})


def test_uebergang_nach_dem_anstieg_bucht_nicht_doppelt_und_briketts_werden_umgebucht():
    async def p(app, ha, s):
        einrichten(s)
        await feuer(app, ha, s, *AUF_ZU, (60, 180.0, False))
        app.brennstoff_setzen(BRIKETTS)                     # noch im Anheizen
        zeile = next(iter(app.buchfuehrung.tage.values()))
        assert zeile["auflagen"] == 1 and zeile["brikett_auflagen"] == 1
        await feuer(app, ha, s, (600, 250.0, False))
        assert auflagen(app) == 1 and app.auflage.anheiz_um is None
    ablauf_mit(p, fabrik([AUSBRAND, TUER_OFFEN, ANHEIZEN, ANHEIZEN, ABBRAND]), {})


def test_neustart_im_anheizen_bucht_nicht_noch_einmal():
    async def p(app, ha, s):
        einrichten(s)
        await feuer(app, ha, s, *AUF_ZU, (60, 180.0, False))
        app.auflage = app._auflage_laden(T0 + 120)          # wie nach einem Neustart
        assert app.auflage.anheiz_zu == T0 + 20
        s.daten["auflage_anheiz_um"] = T0 + 60              # nur eine Zahl abgelegt
        assert app._auflage_laden(T0 + 120).anheiz_zu == T0 + 60
        await feuer(app, ha, s, (600, 250.0, False))
        assert auflagen(app) == 1
        assert app._auflage_laden(T0 + 700).erlaubt
    ablauf_mit(p, fabrik([AUSBRAND, TUER_OFFEN, ANHEIZEN, ANHEIZEN, ABBRAND]), {})


def test_fehler_in_der_zaehlung_haelt_die_klappe_nicht_an(monkeypatch):
    def kaputt(*args, **kwargs):
        raise ValueError("kaputt")

    gestellt = []

    async def p(app, ha, s):
        einrichten(s)
        monkeypatch.setattr(auflage, "schritt", kaputt)
        monkeypatch.setattr(App, "fuehrender_regelstand", property(lambda self: "neu"))

        async def stellen(self, ergebnis, eingaben, jetzt):
            gestellt.append(ergebnis.klappe)

        monkeypatch.setattr(App, "_stellen", stellen)
        app._betrieb = True
        try:
            await app._ausfuehren("test", ("neu",))
        finally:
            app._betrieb = False
        assert gestellt == [50]
        assert any("Auflagenzählung fehlgeschlagen" in m["text"] for m in app.meldungen)
    ablauf_mit(p, fabrik([]), {})


def test_nachgelegt_wird_erst_beim_anstieg_gebucht_und_gemeldet():
    async def p(app, ha, s):
        einrichten(s)
        meldungen = lambda: [m["text"] for m in app.meldungen if "Nachgelegt" in m["text"]]
        await feuer(app, ha, s, (0, 200.0, False), (60, 250.0, False), (900, 250.0, True), (906, 220.0, False))
        assert auflagen(app) == 1 and meldungen() == []         # die erste: Anheizen → Abbrand
        app.brennstoff_setzen(BRIKETTS)                         # die neue steht noch aus: nichts umbuchen
        zeile = next(iter(app.buchfuehrung.tage.values()))
        assert not zeile.get("brikett_auflagen")
        app.brennstoff_setzen("Holz")
        await feuer(app, ha, s, (1100, 275.0, False))
        assert auflagen(app) == 2
        assert meldungen() == ["Nachgelegt im Abbrand (1. Mal), ohne Anheizen"]
        assert app.dauer.nachlegen == 1
        # Im Verlauf steht die Marke dort, wo die Tür der zweiten Auflage schloss, nicht erst bei der Buchung.
        marken = verlauf_lesen(app.verlauf._ordner, 1, app._uhr() + 1)["auflagen"]
        assert [m["art"] for m in marken] == ["abbrand", "nachlegen"]
        assert marken[1]["zeit"] - marken[0]["zeit"] > 600 and app._uhr() - marken[1]["zeit"] >= 190
    ablauf_mit(p, fabrik([ANHEIZEN, ABBRAND, TUER_OFFEN, ABBRAND, ABBRAND]), {})

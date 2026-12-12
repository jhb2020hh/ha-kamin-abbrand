import asyncio
from datetime import datetime

from anbindung.schatten import Schatten
from kern.typen import NEU, PARITAET, Ergebnis, Zustand

JETZT = datetime(2026, 11, 6, 23, 59, 50).timestamp()


def ergebnis(klappe=50, phase="Abbrand"):
    return Ergebnis(zustand=Zustand(phase=phase, i_anteil=57.9, klappe_soll=klappe), klappe=klappe)


class Schreiber:
    def __init__(self):
        self.aufrufe = []
        self.fehler = None

    async def __call__(self, eid, wert, attribute):
        if self.fehler:
            raise self.fehler
        self.aufrufe.append((eid, wert))


def test_namen_und_werte_je_regelstand():
    async def ablauf():
        schreiber = Schreiber()
        schatten = Schatten(schreiber)
        await schatten.ergebnis(PARITAET, ergebnis(), JETZT)
        await schatten.ergebnis(NEU, ergebnis(30, "Glut"), JETZT)
        await schatten.status("ok", JETZT)
        assert dict(schreiber.aufrufe) == {
            "sensor.kamin_app_p_phase": "Abbrand",
            "sensor.kamin_app_p_klappe_soll": "50",
            "sensor.kamin_app_p_i_anteil": "57.90",
            "sensor.kamin_app_p_signal": "frisch",
            "sensor.kamin_app_n_phase": "Glut",
            "sensor.kamin_app_n_klappe_soll": "30",
            "sensor.kamin_app_n_i_anteil": "57.90",
            "sensor.kamin_app_n_signal": "frisch",
            "sensor.kamin_app_status": "ok",
        }

    asyncio.run(ablauf())


def test_schreibt_nur_bei_aenderung_oder_nach_60_s():
    async def ablauf():
        schreiber = Schreiber()
        schatten = Schatten(schreiber)
        await schatten.status("ok", JETZT)
        await schatten.status("ok", JETZT + 59)
        assert len(schreiber.aufrufe) == 1
        await schatten.status("fehler", JETZT + 59.5)
        assert len(schreiber.aufrufe) == 2
        await schatten.status("fehler", JETZT + 119.5)
        assert len(schreiber.aufrufe) == 3

    asyncio.run(ablauf())


def test_fehlgeschlagener_schreibvorgang_wird_wiederholt():
    async def ablauf():
        schreiber = Schreiber()
        schatten = Schatten(schreiber)
        schreiber.fehler = OSError("weg")
        await schatten.status("ok", JETZT)
        schreiber.fehler = None
        await schatten.status("ok", JETZT + 1)
        assert schreiber.aufrufe == [("sensor.kamin_app_status", "ok")]

    asyncio.run(ablauf())


def test_vergessen_schreibt_alles_neu():
    async def ablauf():
        schreiber = Schreiber()
        schatten = Schatten(schreiber)
        await schatten.status("ok", JETZT)
        schatten.vergessen()
        await schatten.status("ok", JETZT + 1)
        assert len(schreiber.aufrufe) == 2

    asyncio.run(ablauf())


def test_sensor_reinigung_zustaende_und_attribute():
    from kern import wartung

    async def ablauf():
        aufrufe = []

        async def schreiber(eid, wert, attribute):
            aufrufe.append((eid, wert, attribute))

        schatten = Schatten(schreiber)
        stand = wartung.Stand(basis_s=0)
        await schatten.reinigung(wartung.pruefen(40 * 3600, stand, 100), None, JETZT)
        await schatten.reinigung(wartung.pruefen(100 * 3600, stand, 100), JETZT - 86400, JETZT + 1)
        await schatten.reinigung(wartung.pruefen(100 * 3600, stand, 0), None, JETZT + 2)
        rest = [(w, a) for e, w, a in aufrufe if e == "sensor.kamin_app_wt_reinigung_rest"]
        aufrufe = [x for x in aufrufe if x[0] != "sensor.kamin_app_wt_reinigung_rest"]
        assert [w for w, _ in rest] == ["60.0", "0.0", "unknown"]
        assert rest[0][1]["unit_of_measurement"] == "h" and rest[0][1]["device_class"] == "duration"
        assert [(e, w) for e, w, _ in aufrufe] == [("sensor.kamin_app_wt_reinigung", "ok"),
                                                   ("sensor.kamin_app_wt_reinigung", "faellig"),
                                                   ("sensor.kamin_app_wt_reinigung", "aus")]
        ok, faellig, aus = (a for _, _, a in aufrufe)
        assert ok["reststunden"] == 60 and ok["intervall_stunden"] == 100 and ok["letzte_reinigung"] is None
        assert faellig["reststunden"] == 0 and faellig["letzte_reinigung"].startswith("2026-11-05")
        assert "reststunden" not in aus

    asyncio.run(ablauf())

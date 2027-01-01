# Kamin Abbrand

Die App überwacht den Abbrand eines Kaminofens und kann auf Wunsch die Zuluftklappe steuern. Sie vergleicht außerdem die Heizkosten mit deiner übrigen Heizung und überwacht bei wassergeführten Öfen die Wasserseite.

## Sicherheit

**Eine falsch gestellte Zuluftklappe kann das Feuer ersticken und zu Kohlenmonoxid im Raum führen.** Die App ersetzt keine Sicherheitseinrichtung des Ofens, keinen CO-Melder, keine thermische Ablaufsicherung und nicht die Vorgaben von Hersteller und Schornsteinfeger. Die voreingestellten Reglerwerte stammen von einem einzigen Ofen. Du nutzt die App auf eigene Verantwortung.

## Regelung ein- und ausschalten

Nach der Installation ist die Regelung **aus**: Die App zeigt nur an und stellt die Klappe nicht. Einschalten und ausschalten kannst du sie auf der Seite **Service**. Nach einem Neustart macht die App weiter wie zuvor.

Auf der Startseite steht dazu im Normalfall nichts. Ist die Regelung aus, erscheint dort ein Hinweis mit einem Link, nach einer Störung die Karte zum Wiedereinschalten.

| | Regelung aus | Regelung ein |
|---|---|---|
| Rechnen und anzeigen | ja | ja |
| Push-Nachrichten | nach deiner Auswahl | nach deiner Auswahl |
| Klappe, Watchdog, Fühler-Neustart | nie | ja |
| Pumpe | nie | nie |

Einschalten lässt sich die Regelung erst, wenn alle Bedingungen erfüllt sind. Was noch fehlt, zeigt sie dir an:

- Die Klappe ist unter Anlage als motorisiert eingetragen, „Klappe Soll“ ist zugewiesen und erreichbar.
- Der Abgasfühler liefert einen frischen, plausiblen Wert, Home Assistant ist verbunden, und der Regelstand `neu` liefert Ergebnisse.
- Stellt in Home Assistant noch eine eigene Automation die Klappe, weist du sie als „Konkurrierende Automation“ zu. Die App schaltet sie beim Einschalten der Regelung aus. Sie bleibt danach aus, auch wenn du die Regelung ausschaltest und nach einer Störung; willst du sie zurück, schalte sie selbst ein. Lässt sie sich nicht ausschalten, bleibt die Regelung aus. Zwei Regler auf derselben Klappe arbeiten gegeneinander: Gibt es weitere Automationen, die die Klappe bewegen, schalte sie selbst ab. Schreibt bei eingeschalteter Regelung trotzdem etwas in den Klappen-Ausgang, stellt die App sofort ihren Wert wieder her und meldet das.
- Ein Watchdog ist zugewiesen, oder du bestätigst, dass die Klappe bei einem Ausfall nicht schließen kann.
- Du bestätigst einmalig: CO-Melder vorhanden, Betrieb mit Hersteller oder Schornsteinfeger geklärt, Nutzung auf eigene Verantwortung.

Solange die Regelung eingeschaltet ist, lassen sich Zuweisungen und Anlage nicht ändern. Unter Anlage legst du fest, ob der Ausgang invertiert ist und welche Startspannung ein Antrieb mit 2-10-V-Eingang braucht.

### Ausfälle und Störungen

Kurze Ausfälle überbrückt die App, ohne dass die Regelung endet:

- **Fühler ohne Wert, bis 3 Minuten:** Sie rechnet mit dem letzten guten Wert weiter. Nach 1 Minute startet sie den Fühler neu, wenn die Rolle „Fühler-Neustart“ zugewiesen ist.
- **Fühler weg bei kaltem Ofen:** Sie wartet bis zu 30 Minuten, solange die Tür zu bleibt.
- **Wert steht still:** Home Assistant meldet nur geänderte Werte. Die App fragt deshalb nach, ob der Fühler noch sendet.
- **Home Assistant weg oder neu gestartet:** Die Klappe behält ihre Stellung. Danach regelt die App weiter, Fühler und Klappe haben 3 Minuten Zeit, wiederzukommen.
- **Einzelner Rechenfehler:** Die Klappe behält ihre Stellung, die App versucht es neu. Fehler bei Verlauf, Statistik oder Anzeige berühren die Regelung nicht.

Geht es so nicht weiter, ist es eine **Störung**. Die App schaltet die Regelung ab, stellt die Klappe fest auf die **Störstellung** (Vorgabe 30 %, unter Parameter → Sicherheit) und schickt eine Nachricht „Störung“. Bei offener Tür steht die Klappe auf 100 %, damit der Rauch abzieht. Dabei bleibt es, auch über einen Neustart der App, bis du auf der Startseite **Regelung wieder einschalten** drückst. Eine andere Automation übernimmt nicht.

Damit die Nachricht ankommt, muss unter Benachrichtigungen bei „Störung“ ein Gerät angehakt sein.

Beim Ausschalten der Regelung und beim Beenden öffnet die App die Klappe auf 100 %. Solange sie ein heißes Feuer nicht einordnen kann, bleibt die Klappe ebenfalls offen. Ist die Verbindung zu Home Assistant weg, kann die App weder schalten noch Nachrichten senden; dafür ist der Watchdog da. Fahre den ersten geregelten Abbrand unter Aufsicht.

### Prüfung des Abgasfühlers

Bei wassergeführten Öfen prüft die App den Fühler von selbst (Karte „Abgasfühler“ in der Ansicht Experte):

- **Versatz:** Ist der Ofen mindestens 6 Stunden kalt, vergleicht sie den Fühler mit dem Wärmetauscher. Aus den ersten drei Messungen lernt sie den normalen Abstand. Weicht der Fühler später um 4 bis 20 K davon ab, gleicht sie das aus. Bei mehr bekommst du eine Nachricht.
- **Verschmutzung:** Je Abbrand vergleicht sie Abgastemperatur und Wasserleistung (Rolle „Wärmemengenzähler Leistung“). Nach 20 Abbränden kennt sie den normalen Wert. Zeigt der Fühler 30 % weniger als früher oder 40 % mehr, bekommst du eine Nachricht. Kleinere Änderungen gehen in der normalen Streuung unter.
- **Widerspruch:** Meldet der Fühler kalt, während das Wasser Feuer zeigt, schließt die Klappe nicht unter die Störstellung. Nach 3 Minuten ist es eine Störung.

Nach einem Tausch oder Umbau des Fühlers drückst du dort „Fühler getauscht: neu lernen“. Der Wert zeigt die Abgastemperatur ohne Ausgleich, gerechnet wird mit dem ausgeglichenen Wert.

### Rückmeldung der Klappe

Die Rolle „Klappe Iststellung“ darf einen Sensor in %, V oder mA bekommen. Die App rechnet linear in Prozent um. Ohne eigene Werte gilt die Vorgabe der Einheit: 0–100 % bzw. 2–10 V bzw. 4–20 mA. Misst dein Antrieb andere Endwerte, trägst du unter Anlage „Rückmeldung bei zu“ und „bei auf“ ein, zum Beispiel 1,87 und 10,01 V. Ist der Wert bei zu größer als bei auf, gilt die Rückmeldung als invertiert. Bei einer anderen Einheit (etwa mV) braucht die App beide Werte. Bis dahin warnt die Seite Ein-/Ausgänge, und die Iststellung bleibt leer.

Passt die Iststellung nicht zum Soll, meldet die App **Klappe folgt nicht**. Normale Fahrten lösen das nicht aus:

- Bis 10 Prozentpunkte Abstand gelten als in Ordnung, so ungenau sind Antrieb und Rückmeldung. Steht die Klappe weiter **zu** als gewollt, ist die Grenze bei kleinen Stellungen enger (ab 5 Prozentpunkten), weil dann Luft fehlt.
- Gezählt wird die Zeit, in der die Klappe außerhalb dieser Grenze steht und sich nicht bewegt. Eine Bewegung baut die Zeit wieder ab, ein neuer Sollwert setzt sie nicht zurück. So bleibt auch eine klemmende Klappe nicht unbemerkt, wenn sich das Soll ständig ändert.
- Die Meldung kommt nach 1 bis 3,5 Minuten Stillstand, je nach Abstand.

### Handbetrieb

Zum Testen der Klappe und für die Wartung gibt es auf der Startseite die Karte **Handbetrieb**. Dort stellst du die Klappe mit dem Schieber oder mit 0, 50 und 100 % und wählst eine Dauer von 15, 30, 60 oder 120 Minuten. Ist die Zeit um, übernimmt wieder die Automatik und die App meldet das. „Verlängern“ startet die Zeit neu.

Der Handbetrieb wirkt nur bei eingeschalteter Regelung. Beim Ausschalten und bei einer Störung endet er. Die Begrenzung bei Übertemperatur bleibt auch im Handbetrieb aktiv. Der Schalter „Handbetrieb“ der Integration schaltet denselben Handbetrieb.

### Holz liegt noch drin

Liegt nach dem Ausbrand noch ein dunkles Scheit ohne Flamme im Ofen, erkennt die App das an den Messwerten nicht. Drücke dann auf der Startseite **Holz liegt noch drin** (sichtbar im Abbrand, Ausbrand, in der Glut und beim Abkühlen). Die Klappe bleibt mindestens auf der eingestellten Stellung (Vorgabe 60 %), im Abbrand nur, solange die Abgastemperatur unter dem Ziel liegt. Übertemperatur, heißes Wasser, Handbetrieb, Wartung und Störung gehen vor.

Der Knopf bleibt auch über einen Neustart an. Er endet, wenn du ihn löst, mit der nächsten gezählten Auflage, wenn das Feuer vom Anheizen in den Abbrand kommt oder wenn der Ofen im Standby kalt ist. Die Tür allein zu öffnen, etwa um das Scheit umzulegen, beendet ihn nicht. Einschalten lässt er sich nur bei eingeschalteter Regelung.

Löst du ihn in der Glut, fährt die Klappe zurück auf die Stellung, die dort gerade gilt. Er ersetzt nicht den Blick in den Ofen und keinen CO-Melder.

### Briketts zur Glut dazulegen

Brennt noch genug Holz, legst du ein paar Braunkohlebriketts dazu, damit die Glut lange hält. Das ist **keine neue Auflage**: Abbrand, Ausbrand und Glut laufen weiter, als wäre die Tür nicht offen gewesen.

So gehst du vor:

1. Drücke auf der Startseite **Briketts zur Glut dazulegen**, bevor du die Tür öffnest. Drückst du erst bei offener Tür, geht das auch, ebenso gleich nach dem Schließen (im Anheizen oder in den ersten 5 Minuten zurück im Abbrand).
2. Öffne die Tür, lege die Briketts ein und schließe sie. Die Karte wartet 15 Minuten auf die Tür.

Die Karte erscheint im Abbrand und Ausbrand, wenn die Regelung eingeschaltet, die Klappe motorisiert und der Brennstoff Holz ist. In Home Assistant gibt es dafür den Knopf „Briketts zur Glut dazulegen“ und den Zustand „Briketts im Feuer“ (an, sobald sie als eingelegt gelten).

Was die App dann anders macht:

- Der Ablauf geht dort weiter, wo er war. Ist das Abgas beim Schließen schon unter „Abkühlen beginnt unter“, heizt sie wie gewohnt an.
- Im Ausbrand bleibt die Klappe mindestens auf der Brikett-Stellung „Klappe mindestens im Abbrand“, in der Glut mindestens auf der Brikett-Glut-Stellung (Vorgabe 25 %). Glut und Abkühlen dürfen länger dauern.
- Die ersten 5 Minuten wechselt sie nicht weiter, weil die kalte Luft aus der offenen Tür das Abgas drückt.
- Auf der Seite „Kosten“ bucht sie Briketts (je Zugabe Vorgabe 1,06 kg, dort einstellbar) und keine Holz-Auflage. Im Verlauf steht „Briketts“. Eine laufende Wiegung wird ungültig.

**Unterschied zu „Brennstoff Briketts“:** Der Brennstoff gilt für eine ganze Auflage Briketts auf Grundglut, mit Zünden bei ganz offener Klappe (siehe unten). „Dazulegen“ ist für einige Briketts in ein noch brennendes Holzfeuer.

**Rückgängig geht es nur, solange nichts eingelegt ist** („Abbrechen“). Öffnest du die Tür innerhalb der 15 Minuten nicht, gelten die Briketts sicherheitshalber als eingelegt; ohne Türkontakt gelten sie sofort als eingelegt. Danach bleibt es dabei, weil glühende Briketts ohne Luft viel **Kohlenmonoxid** bilden: Die Klappe bleibt mindestens auf der Glut-Stellung (25 %), bis der Ofen kalt ist und der Nachlauf (Vorgabe 10 h) vorbei ist.

Ein CO-Melder im Aufstellraum gehört dazu. Lege nur so viele Briketts dazu, wie die Anleitung deines Ofens zusammen mit dem brennenden Holz erlaubt, und nur, wenn der Ofen für Braunkohlebriketts zugelassen ist. Die App kann beides nicht prüfen.

### Fehler quittieren

Es gibt zwei Arten von Fehlern, die du quittierst. Eine **Störung** quittierst du nicht, dort schaltest du die Regelung wieder ein (siehe oben).

| Fehler | Ursache | Ende ohne Zutun |
|---|---|---|
| **Anheizfehler** | Abbrandtemperatur nicht erreicht oder Feuer nach < 15 min zusammengefallen | nach 90 min Standby, bei Temperaturanstieg wieder Anheizen |
| **Klappenstörung** | Klappe nimmt keine Befehle an oder folgt der Sollstellung nicht | sobald ein Befehl wieder ankommt bzw. die Stellung wieder passt |

Bei eingeschalteter Regelung erscheint bei einem Fehler auf der Startseite die Karte **Fehler quittieren**, in Home Assistant gibt es dafür den Knopf „Fehler quittieren“. Behebe zuerst die Ursache und quittiere dann. Ist der Ofen kalt, geht die Steuerung zurück in **Standby**. Ist er noch warm, wechselt sie in die passende Phase, also Ausbrand, Glut oder Abkühlen. Besteht ein Klappenfehler weiter, meldet er sich nach dem Quittieren wieder.

Ist die Regelung aus, gibt es nichts zu quittieren. Ein Anheizfehler endet dann nach 90 min von selbst, ein Fühlerfehler, sobald wieder Werte kommen.

## Voraussetzungen

- Home Assistant mit Supervisor, also Home Assistant OS oder Supervised.
- Ein Sensor für die Abgastemperatur. Alles Weitere ist optional, und die App sagt dir, welche Funktion was braucht.

Die App braucht den Zugriff auf die Home-Assistant-API (`homeassistant_api`). Dieser Zugang hat Administratorrechte. Die Begrenzung liegt deshalb im Code der App: Sie schreibt nur eigene Sensoren `sensor.kamin_app_*`, ruft `notify.*` für deine Nachrichten auf und schaltet die zugewiesenen Ausgänge nur bei eingeschalteter Regelung. Eine zugewiesene konkurrierende Automation schaltet sie aus.

## Installation

1. Einstellungen → Apps → App installieren öffnen.
2. Im Menü oben rechts **Repositories** wählen und die URL dieses Repositorys eintragen.
3. „Kamin Abbrand“ installieren. Das Abbild wird auf dem Gerät gebaut, das dauert einige Minuten.
4. App starten und in der Seitenleiste „Kamin“ öffnen.

## Einstellungen

Das Menü **Einstellungen** hat sechs Reiter:

- **Parameter:** Grenzwerte und Vorgaben. Es erscheint nur, was zu deiner Anlage passt.

  Die Mindestklappe im Abbrand („Klappe mindestens“, beim Entgasen und bei Briketts) geht bis 0 %. Unter 5 % fragt die App nach, weil der Regler die Luft dann auch bei voller Flamme ganz schließen darf. Das Feuer kann schwelen und viel Kohlenmonoxid bilden. Stelle das nur ein, wenn ein CO-Melder im Raum ist. Die Bestätigung protokolliert die App mit Zeit und Wert im Änderungsprotokoll (`aenderungen.jsonl`, Eintrag `rueckfrage_bestaetigt`) und zeigt sie am Feld an. Ein Wert ab 5 % oder „Zurücksetzen“ hebt sie auf.
- **Anlage:** Ofen normal (luftgeführt) oder wassergeführt, Puffer, Pumpe, Klappe, Türkontakt, Wärmeerzeuger, Einheiten, Holz. Die Erzeuger lassen sich beliebig kombinieren.
- **Ein-/Ausgänge:** Sensoren und Schalter zuweisen. Pflicht ist nur die Abgastemperatur. Der Kaminzug dient nur zur Anzeige: Ist kein Sensor zugewiesen oder liefert er keinen Wert, fehlt die Kachel, die Regelung läuft unverändert. (Nur wenn der LEDA LUC selbst die Abgastemperatur liefert, gilt der Zug auch als dessen Lebenszeichen.) Änderungen gelten ohne Neustart. Bei wassergeführten Öfen weist du hier auch die Fühler und den Wärmemengenzähler zu, getrennt nach Energie und Leistung.
- **Regler:** Oben die Wahl der Regelstrategie: „Klassisch“ (PI mit Vorhalt, Vorgabe) oder „Regelstrategie 2.0“ (PI mit gerichtetem Vorhalt und Schwingungswächter). Darunter stehen die Werte der gewählten Strategie. Bei 2.0 zeigt die Seite die Dämpfung, die wirksamen Werte und den Zeitpunkt der letzten Dämpfung, dazu „Dämpfung auf 100 % zurücksetzen“. Was die Werte bewirken, steht unten unter „Regelung und Parameter erklärt“.

  Bei „Klassisch“ gibt es Kp, Tn und Kd sowie Auto-Tune. „Aus dem Verlauf berechnen“ prüft den geregelten Abbrand seit der letzten Regleränderung (höchstens sieben Tage, mindestens 30 min Abbrand) auf Schwingungen der Abgastemperatur. Schwingt sie, senkt der Vorschlag die Verstärkung, die der Regler bei dieser Periode wirklich hat: bei abklingender Schwingung auf 70 %, bei Dauerschwingung auf ein Drittel. Tn wird mindestens 2,2 Perioden, und der D-Anteil geht auf 0. Ist der Regelkreis ruhig, gibt es keinen neuen Vorschlag, die Werte werden also nie schärfer. „Vorschlag übernehmen“ setzt Kp, Tn und Kd zusammen. Der Testlauf mit gezielter Klappenbewegung ist derzeit gesperrt.

  Der D-Anteil (Kd) wirkt auf den Temperaturanstieg der letzten 2 min. Der hinkt etwa eine Minute nach. Bei Schwingungen um 3–4 min wirkt Kd deshalb wie zusätzliche Verstärkung: Kd 1 verdreifacht sie dort ungefähr. Lass ihn auf 0.
- **Einmessen:** Aufzeichnung eines von Hand geregelten Abbrands, aus der die App Grenzwerte für deinen Ofen und Fühler vorschlägt (siehe unten).
- **Benachrichtigungen:** Für jede Nachrichtenart wählst du die Geräte. Ohne Haken wird nichts gesendet. Je Gerät gibt es eine Testnachricht. „Übertemperatur“ meldet Abgas oder Wasser über der Grenze, auch bei ausgeschalteter Regelung, alle 5 min erneut und mit Entwarnung 10 K unter der Grenze.

### Einmessen

Jeder Ofen und jeder Fühler ist anders. Beim Einmessen zeichnet die App einen Abbrand auf, den du selbst regelst, und leitet daraus die Grenzwerte ab.

1. Bei eingeschalteter Regelung und kaltem Ofen unter Einstellungen → Einmessen die Anzahl der Nachlegezyklen (1–5) wählen, auf Wunsch Push und eine Notiz, dann starten.
2. Anzünden. Die Zuluftklappe steht auf 100 %, als wäre sie nicht da. Du regelst an den Luftschiebern des Ofens wie gewohnt. Übertemperatur wird nur gemeldet, nicht gedrosselt.
3. Nach dem letzten Nachlegen (Türöffnung, ohne Türkontakt am wieder steigenden Abgas) übernimmt die Automatik. Die Aufzeichnung läuft still weiter, bis der Ofen kalt ist, damit das Abkühlen sichtbar wird.

Sie endet sofort bei „Abbrechen“, ohne Feuer nach 60 min (auch wenn das Feuer gleich wieder ausgeht), bei kaltem Ofen, nach 8 h, beim Ausschalten der Regelung, nach einem Neustart der App und wenn das Aufzeichnen dreimal in Folge fehlschlägt. Die Automatik übernimmt dann sofort. Das letzte Nachlegen gilt erst, wenn die Tür 30 s zu ist. Meldet der Türkontakt länger als 2 min nichts, erkennt die App das Nachlegen am Temperaturverlauf. Danach setzt die App im Trend Punkte: Anheizen Max (→ Kaltstart offen bis), Abbrand stabil (→ Abbrandstart und Anstieg für die Feuererkennung), Bester Abbrand (→ Zieltemperaturen und Ausbrand-Abfall), Nachlegen/Glut (→ Glut), Abkühlen (→ Abkühlen). „Zu heiß“ (→ Übertemperatur) setzt du nur selbst. Ziehe die Punkte an die richtige Stelle, speichere sie und übernimm die Vorschläge einzeln. Bei mehreren Zyklen gilt das Mittel. Alle Aufzeichnungen bleiben gespeichert, eine ist maßgeblich.

Die Leistung wählst du mit Eco, Normal und Power auf der Startseite. Sie setzt das Ziel der App, die Zieltemperaturen je Stufe stehen unter Parameter. Ist die Regelung aus, wirkt die Wahl nur auf die Berechnung.

### Brennstoff Briketts

Den Brennstoff wählst du auf der Startseite (Holz oder Briketts) oder in Home Assistant mit der Auswahl „Brennstoff“ der Integration (`select.kamin_abbrand_brennstoff`). Er gilt je Auflage und lässt sich in jeder Phase umstellen, ohne dass eine Phase neu beginnt. Am besten stellst du um, bevor du die Tür öffnest. Bei Briketts und Holz zusammen wählst du Briketts.

Mit Briketts zündet die App mit ganz offener Klappe, wartet länger auf den Abbrand, regelt mit mindestens 50 % und hält die Glut mit 25 %. Braunkohle glüht bis zu neun Stunden nach und bildet ohne Luft viel Kohlenmonoxid, auch wenn das Abgas schon kalt wirkt. Deshalb bleibt die Klappe nach dem letzten Brikett-Feuer mindestens auf der Glut-Stellung, bis der Ofen kalt ist und der Nachlauf (Vorgabe 10 h) vorbei ist. Das gilt auch nach dem Zurückstellen auf Holz. Danach stellt die App selbst auf Holz zurück. Die Regler am Ofen stellst du von Hand: bei Briketts Automatikregler auf 2 Uhr und Sekundärluft 30 %, bei Holz zurück auf 5 Uhr und 45–50 %. Ein CO-Melder im Aufstellraum gehört dazu. Ist die Regelung aus, wirkt die Wahl nur auf die Berechnung.

Unter Einstellungen → Apps stehen nur `log_stufe` und `helfer_praefix`. Das Präfix brauchst du nur, wenn in Home Assistant noch die Helfer einer eigenen Kamin-Automation stehen. Gibt es sie nicht, startet die App nach einer Minute im Standby mit ihren Vorgaben.

## Regelung und Parameter erklärt

Dieser Abschnitt erklärt die Begriffe und was jede Einstellung bewirkt. Die Zahlen in Klammern sind Vorgaben; was bei dir gilt, zeigt die App am Feld.

### Begriffe

| Begriff | Bedeutung |
|---|---|
| Abgastemperatur (T) | Messwert am Rauchrohr. Die Regelgröße: Die App führt sie im Abbrand auf das Ziel. |
| Ziel | Die gewünschte Abgastemperatur im Abbrand (`t_ziel`, über die Leistungsknöpfe Eco/Normal/Power gesetzt). Höher heißt mehr Leistung und schnelleres Abbrennen, niedriger heißt sparsamer und länger, aber zu niedrig verrußt die Scheibe. |
| Regelabweichung | Ziel minus Abgastemperatur. Positiv: zu kalt, die Klappe geht auf. Negativ: zu heiß, die Klappe geht zu. |
| Klappe (Stellgröße) | Öffnung der Zuluftklappe in %. 0 % zu, 100 % ganz offen. Mehr Luft heißt im Abbrand mehr Flamme und mehr Abgastemperatur. |
| Phase | Abschnitt des Feuers: Standby, Tür offen, Anheizen, Abbrand, Ausbrand, Glut, Abkühlen, dazu Anheizfehler, Störung, Wartung. Geregelt wird nur im Abbrand. In den anderen Phasen gilt eine feste Stellung oder, im Ausbrand und in der Glut, ein langsames Schließen. |
| Totzeit | Wie lange es dauert, bis eine Klappenbewegung am Abgasfühler ankommt. An deinem Ofen gemessen: 35–80 s. Je länger, desto vorsichtiger muss ein Regler sein. |
| Streckenverstärkung | Wie viele Kelvin die Abgastemperatur je % Klappe ändert. Gemessen: 0,7 bis 2,7 K/%, je nach Holz und Abbrandstand. Bei hoher Verstärkung schwingt ein scharfer Regler leicht. |
| Schwingung | Die Temperatur pendelt regelmäßig um das Ziel, weil der Regler zu spät und zu stark nachsteuert. Typisch hier: 3 min Periode, ±10 K, die Klappe pendelt mit. |
| P-Anteil, Verstärkung Kp | Sofortige Reaktion auf die Abweichung: Klappe ändert sich um Kp × Abweichung. Kp 0,3 %/K heißt: 10 K zu heiß, also 3 % weniger Klappe. Größer reagiert schneller, schwingt aber eher. Kleiner ist ruhiger, aber träger. |
| I-Anteil, Nachstellzeit Tn | Der Teil der Klappe, der eine bleibende Abweichung langsam wegarbeitet. Er gleicht aus, dass das Holz im Lauf des Abbrands mehr Luft braucht. Kürzeres Tn arbeitet schneller nach, macht aber unruhiger. Längeres Tn ist ruhiger, die Temperatur bleibt dann länger neben dem Ziel. Der I-Anteil steht im Experten-Modus auf der Startseite. |
| D-Anteil, Vorhalt Kd | Bei „Klassisch“: reagiert auf den Anstieg der letzten 2 min. Der hinkt etwa 1 min nach, deshalb verstärkt Kd bei 3–4 min Periode die Schwingung. Empfohlen: 0. |
| Gerichteter Vorhalt (2.0) | Reagiert auf die Steigung der letzten 60 s (hinkt nur etwa 30 s nach), und nur, wenn sich das Abgas vom Ziel entfernt: unter dem Ziel fallend öffnet er die Klappe, über dem Ziel steigend schließt er sie. Läuft die Temperatur schon aufs Ziel zu, ist er aus. So fängt er Unter- und Überschreiten früh ab, ohne die Rückkehr zum Ziel zu bremsen. Beim Fallen wirkt er stärker als beim Steigen. |
| Anti-Windup | Steht die Klappe an ihrer Grenze (mindestens/höchstens), wächst der I-Anteil nicht weiter. So überschießt der Regler danach nicht. |
| Startwert | Mit dieser Klappenstellung (I-Anteil) beginnt der Regler beim Eintritt in den Abbrand, abhängig davon, wie heiß der Ofen beim Anheizen war. |
| Schwingungswächter | Nur bei 2.0. Er zählt Umkehrpunkte der Abgastemperatur: Ein Umkehrpunkt gilt, wenn die Temperatur danach mindestens 8 K zurückläuft. Drei gleichmäßige Halbwellen von 40–300 s heißen Schwingung. |
| Dämpfung | Nur bei 2.0. Faktor, mit dem der Wächter den Regler beruhigt: Kp wirksam = Kp × Dämpfung, Tn wirksam = Tn ÷ √Dämpfung. Bei 100 % gelten die Grundwerte. Je Schwingung sinkt sie auf 70 % des bisherigen Werts, nie unter 30 %. Nach 15 min ruhigem Abbrand steigt sie um 10 %. Gelernt wird nur bei eingeschalteter Regelung, und sie bleibt über Abbrände und Neustarts erhalten. |
| Regelung ein / aus | Eingeschaltet stellt die App die Klappe. Ausgeschaltet rechnet sie nur mit und zeigt an. |

### Regelstrategie

- **Klassisch:** PI-Regler mit optionalem Vorhalt und festen Werten (Kp, Tn, Kd). Auto-Tune „Aus dem Verlauf“ schlägt bei Schwingung ruhigere Werte vor, du bestätigst sie.
- **Regelstrategie 2.0:** PI-Regler mit Grundwerten Kp 0,3 %/K und Tn 2 min und gerichtetem Vorhalt (0,5 beim Fallen, 0,25 beim Steigen). Der Schwingungswächter dämpft selbst, sobald die Temperatur pendelt, und gibt nach ruhiger Zeit wieder frei. Grund: Dein Ofen reagiert je nach Holz bis zu viermal unterschiedlich stark auf die Klappe. Feste Werte wären entweder für das eine Holz zu scharf oder für das andere zu träge.

Warum der Vorhalt beim Fallen stärker ist: Die Klappe öffnet schnell, und mehr Luft ist immer sicher. Schließen ist dagegen auf die Schließrate begrenzt (10 % je 30 s). Dazu zeigt ein Fühler über der Wassertasche den Abfall verzögert. Der langsame Antrieb (150 s für den ganzen Weg) begrenzt die 2.0 im Abbrand nicht: Sie verstellt höchstens wenige % je 30 s, der Antrieb schafft 20 %. Seine Ansprechschwelle (die Iststellung folgt in Stufen von 1,5–3 %) trägt nur wenig zum Pendeln bei.

Was du bei 2.0 beobachten kannst: Sinkt die Dämpfung bei jedem Abbrand auf 30 %, ist der Grundwert Kp zu hoch; stelle ihn etwas niedriger. Bleibt sie immer bei 100 % und die Temperatur liegt lange unter dem Ziel, darf Kp etwas höher oder Tn etwas kürzer sein. Nach einer Änderung der Grundwerte lohnt sich „Dämpfung auf 100 % zurücksetzen“.

### Regler (Einstellungen → Regler)

| Einstellung | Wirkung |
|---|---|
| Regelstrategie | Klassisch oder 2.0, gilt ab dem nächsten Takt (5 s). |
| Verstärkung Kp (2.0: 0,3 %/K) | Höher reagiert schneller auf Abweichungen und schwingt eher. Niedriger ist ruhiger und träger. |
| Nachstellzeit Tn (2.0: 2 min) | Kürzer: Bleibende Abweichungen sind schneller weg, aber unruhiger. Länger: ruhiger, folgt dem Abbrand langsamer. |
| Vorhalt Kd (nur Klassisch) | Auf 0 lassen (siehe Begriffe). |
| Vorhalt beim Fallen (2.0: 0,5 %·min/K) | Höher fängt ein Absacken unter das Ziel früher ab, die Klappe bewegt sich aber mehr. Über 0,75 wird es auf steilen Strecken unruhig. 0 = aus. |
| Vorhalt beim Steigen (2.0: 0,25 %·min/K) | Höher bremst ein Überschießen früher. 0 = aus. |

### Parameter (Einstellungen → Parameter)

**Anheizen**

| Einstellung | Wirkung |
|---|---|
| Abbrand beginnt bei | Ab dieser Abgastemperatur wechselt das Feuer vom Anheizen in den Abbrand und die Regelung beginnt. Höher: länger mit viel Luft anheizen. Niedriger: früher regeln, das Feuer kann zu früh gedrosselt werden. |
| Anstieg für Feuererkennung | So schnell (K/min) muss die Temperatur steigen, damit die App ein Feuer erkennt. Höher verhindert Fehlalarme, erkennt aber später. |
| Mindestanstieg nach dem Öffnen / Zeit dafür | Steigt die Temperatur nach dem Türöffnen nicht so weit in dieser Zeit, war es kein Anheizen (Fehlstart), und die App kehrt still zurück. |
| Mindestdauer kalter Ofen / beim Nachlegen / auf heißem Feuer | So lange bleibt das Anheizen mindestens, auch wenn die Temperatur schon reicht. Länger gibt dem Holz mehr Zeit zum Durchzünden. |
| Höchstdauer Anheizen | Wird der Abbrand bis dahin nicht erreicht, meldet die App einen Anheizfehler. |
| Klappe beim Kaltstart / Kaltstart offen bis | Kaltstart: Mit dieser Stellung zündet der kalte Ofen. Sie gilt bis zur angegebenen Abgastemperatur. |
| Klappe beim Nachlegen | Stellung beim Nachlegen auf einen heißen Ofen. Weniger Luft verhindert, dass die frische Auflage durchschießt. |
| Ofen gilt als kalt unter | Darunter darf die Klappe ganz schließen (Standby). |

**Abbrand**

| Einstellung | Wirkung |
|---|---|
| Zieltemperatur, Ziel bei Eco/Normal/Power | Siehe Begriff „Ziel“. Die Leistungsknöpfe wählen einen dieser Werte. |
| Ziel je Auflage (An) | Bleibt die höchste Temperatur einer Auflage unter der Zieltemperatur, ist das Ziel mit diesem Holz nicht erreichbar, und der Regler würde die Klappe immer weiter öffnen. Sobald die Temperatur 60 s lang 8 K unter der Spitze liegt, regelt die App im Abbrand auf 90 % der Spitze (gerechnet über 20 °C Raumtemperatur). Das Ziel liegt nie über der Zieltemperatur und mindestens „Abfall für Ausbrand“ über „Glut beginnt unter“. Jede Auflage beginnt wieder mit der Zieltemperatur, ebenso ein Neustart der App. Gilt nicht für Briketts. |
| Klappe mindestens | Untergrenze der Regelung. Höher hält die Flamme sicher, auch wenn es zu heiß wird. Niedriger drosselt stärker, das Feuer kann aber ersticken und CO bilden (unter 5 % nur nach Rückfrage). Liegt die Klappe oft an dieser Grenze und die Temperatur trotzdem über dem Ziel, ist das Ziel für dieses Holz zu niedrig. |
| Klappe höchstens | Obergrenze der Regelung. |
| Klappe höchstens nach der Temperaturspitze (60 %) | Lag die Temperatur 60 s lang 8 K unter der Spitze der Auflage, gilt im Abbrand diese Obergrenze. Die Klappe schließt mit der Schließgeschwindigkeit dorthin, darunter regelt die App weiter. Eine neue Auflage hebt die Grenze auf, eine Türöffnung kürzer als „Tür offen ab (Nachlegen)“ nicht. „Klappe mindestens“, „Klappe mindestens beim Entgasen“ und „Holz liegt noch drin“ gehen vor. Nach einem Neustart mitten in einer Auflage gilt sie erst ab der nächsten. Nicht bei Briketts, 100 % heißt aus. Startwert aus Erfahrung. |
| Klappe mindestens beim Entgasen / Dauer der Entgasung | In den ersten Minuten nach dem Auflegen gast das Holz stark aus und braucht mehr Luft. So lange gilt die höhere Untergrenze. Nach dem Nachlegen im Abbrand beginnt sie neu. |
| Tür offen ab (Nachlegen) | Legst du im laufenden Abbrand nach und ist das Abgas beim Schließen der Tür noch mindestens „Abbrand beginnt bei“, regelt die App ohne Anheizen weiter. Der Abbrand läuft weiter, der Regler behält seinen Stand. Entgasung, frühester Ausbrand (15 min) und die Prüfung auf ein zusammengefallenes Feuer zählen ab dem Nachlegen neu. Erst eine Türöffnung ab dieser Dauer (Vorgabe 10 s) gilt der Regelung als Nachlegen, kürzer als „nur geschaut“. Ob eine Auflage zählt, hängt bei Holz nicht davon ab, sondern vom Temperaturanstieg (siehe „Kosten“). Ist es beim Schließen kälter oder fehlt der Messwert, heizt die App wie bisher an. Gilt nur im Regelstand „neu“. |
| Schließgeschwindigkeit | So viel % darf die Klappe je 30 s höchstens zugehen. Langsamer verhindert, dass ein heißer Moment das Feuer abwürgt. Öffnen ist nicht begrenzt. |
| Startwert kalter / heißer Ofen | Klappe, mit der der Regler im Abbrand beginnt. Passt der Startwert, gibt es beim Übergang weniger Überschwingen. |

**Glut**

| Einstellung | Wirkung |
|---|---|
| Abfall für Ausbrand | So weit muss die Temperatur vom Höchstwert fallen, bis der Abbrand als Ausbrand gilt. Dann schließt die App langsam, statt nachzuregeln. |
| Klappe im Ausbrand (50 %) / Schließen im Ausbrand (3 %/min) | Von der Stellung beim Eintritt schließt die Klappe mit dieser Geschwindigkeit auf diesen Wert und bleibt dort. Steht sie darunter, geht sie sofort dorthin. Bei Briketts gilt zusätzlich deren „Klappe mindestens im Abbrand“, für beide „Klappe höchstens“. |
| Schließen in der Glut (30 min) | Beim Eintritt in die Glut beginnt die Klappe bei ihrer Stellung, höchstens bei „Klappe im Ausbrand“, und schließt in dieser Zeit in 5-%-Stufen auf „Klappe in der Glut“. Beginnt vorher das Abkühlen, läuft das Schließen weiter. Jede neue Glut beginnt von vorn. |
| Glut ganz schließen erst unter (100 °C) | Ab dieser Abgastemperatur bleibt die Klappe in der Glut und im Abkühlen danach mindestens auf 20 %. War sie einmal darunter, gilt das erst 5 K darüber wieder. |
| Klappe bei „Holz liegt noch drin“ (60 %) | Mindeststellung, solange der Knopf an ist. |
| Glut beginnt unter / Abkühlen beginnt unter | Temperaturgrenzen für die Phasen Glut und Abkühlen. |
| Klappe in der Glut | Ziel des Schließens. Wenig Luft hält die Glut lange, mehr Luft brennt sie schneller ab. |
| Höchstdauer Glut / Abkühlen | Danach wechselt die Phase von selbst. |
| Puffer gilt als voll ab | Ab dieser Puffertemperatur rät die App vom Nachlegen ab. |

Die Vorgaben zu Ausbrand, Glut und „Holz liegt noch drin“ sind Startwerte aus Erfahrung, keine Literaturwerte.

**Briketts:** wie Holz, mit eigenen Werten für Braunkohlebriketts (siehe „Brennstoff Briketts“).

**Sicherheit**

| Einstellung | Wirkung |
|---|---|
| Übertemperatur ab / Klappe bei Übertemperatur | Darüber drosselt die App sofort auf diese Stellung, in jeder Phase. |
| Wasser höchstens / Klappe bei heißem Wasser | Schützt den Wasserkreis. Ist das Wasser zu heiß, begrenzt die App die Klappe auf diese Stellung. |
| Abgasfühler | **LEDA LUC:** Der LUC meldet den Abgaswert nur, wenn er sich ändert. Ein stehender Wert ist deshalb kein Ausfall, solange Druck oder CAN-Alter vom LUC frisch sind. Wähle das nur, wenn der Abgaswert wirklich vom LUC kommt. **Eigener Fühler:** Ein eigener Fühler (zum Beispiel ein ESPHome-Thermoelement) meldet regelmäßig. Dann zählt nur sein eigenes Alter, ein LUC wird dafür nicht gebraucht und kann einen toten Fühler nicht überdecken. Wählst du nichts, erkennt die App den LUC daran, dass „luc“ im Namen des Abgasfühlers steht. |
| Fühler gilt ohne Feuer als stumm nach | Bleibt der Abgaswert ohne Feuer (Standby, Glut, Abkühlen) so lange ohne Meldung, gilt der Fühler als stumm. Ohne Feuer folgt daraus nur dann eine Störung, wenn das Wasser am Ofen steigt. Home Assistant meldet nur geänderte Werte, auch ein lebender Fühler kann in Ruhe mehrere Minuten still wirken. Deshalb nicht unter 300 s. |
| Fühler gilt bei Feuer als stumm nach | Bei Feuer (Anheizen, Abbrand, Ausbrand) schaltet die App nach dieser Zeit ohne Meldung die Regelung ab und stellt die Klappe auf die Störstellung. Kleiner heißt schneller sicher, aber eine falsche Störung wird wahrscheinlicher. Maßgeblich ist die längste Pause, in der der Fühler nichts schickt. Viele ESPHome-Fühler senden nur bei einer Änderung (etwa ab 1 K) und sonst spätestens alle 60 s; fällt die Temperatur langsam, kommt dann nur ein Wert pro Minute. Faustregel: dreifache längste Pause, also 180 s (Vorgabe). Einen Defekt meldet die Rolle „Abgasfühler Fehler“ ohnehin sofort. |
| Abgasfühler Fehler (Ein-/Ausgänge) | Optionale Rolle für einen Fehlermelder des Fühlers (an = Defekt), zum Beispiel `binary_sensor.…_abgasfuhler_fehler` eines MAX31856. Viele Fühler verwerfen ungültige Messungen, ihr Wert bleibt dann einfach stehen. Ein kurzer Wackler wird 3 Minuten überbrückt. Bleibt der Melder bei Feuer an, folgt die Störung. |
| Störung bei ausgefallenem Fühler nach | Ist der Abgasfühler in Home Assistant „nicht verfügbar“ oder „unbekannt“ (Funk weg, Gerät neu gestartet, Thermoelement offen), schaltet die App nach dieser Zeit die Regelung ab. 3 Minuten überbrückt sie immer, kleinere Werte wirken nicht. |
| Klappe bei Störung | Feste Stellung, bis du die Regelung wieder einschaltest. Vorgabe 30 %, bei offener Tür 100 %. |
| Feuer am Wasser erkannt ab | Steigt das Wasser in 10 min so weit, nimmt die App auch ohne Abgasanstieg ein Feuer an. |
| Wartung endet nach / Klappe in der Wartung / Klappe im Handbetrieb | Feste Stellungen für Reinigung und Handbetrieb. |

**Wasserseite und Wartung:** Grenzen für Warnungen zu Rücklauf, Vorlauf und Pumpe sowie die Erinnerung zur Reinigung des Wärmetauschers. Sie stellen die Klappe nicht.

## Verlauf ansehen

Die Seite **Verlauf** zeigt die letzten 1, 3, 6 oder 12 Stunden oder einen eigenen Zeitraum. Oben stehen der neueste Wert und die Phase.

- **Zeitraum:** Trage neben den Knöpfen eine Zahl ein und wähle „Stunden“ oder „Tage“, zum Beispiel 1,5 Stunden oder 7 Tage. Möglich sind 0,25 Stunden bis 30 Tage, ältere Daten bewahrt die App nicht auf. Über 12 Stunden führt die Seite jede Minute nach, über 2 Tage alle 5 Minuten.
- **Überlagert oder getrennt:** „Überlagert“ legt alle Linien in ein Feld. Links steht die Skala der Abgastemperatur, rechts in der jeweiligen Farbe die Skalen für Wärmetauscher (°C, an seine Werte angepasst), Klappe und Pumpe (%), Wärmeleistung (kW) und Kaminzug (Pa). Blendest du das Abgas aus, rückt die nächste Skala nach links. Auf schmalen Bildschirmen ist rechts Platz für eine Skala: Tippe oben auf einen Wert, um seine zu sehen. „Getrennt“ zeigt je Einheit ein eigenes Feld.

- **Ablesen:** Wische waagerecht über die Grafik oder halte den Finger kurz ruhig, dann zeigt die Zeile die Werte zu diesem Zeitpunkt. Nach dem Loslassen springt sie zurück auf den neuesten Wert.
- **Phase und Linien:** Das farbige Band zeigt die Phase. Mit den Schaltern unter der Grafik blendest du Linien aus und ein. Linien ohne Daten, zum Beispiel der Kaminzug ohne Drucksensor, erscheinen nicht.
- **Tür und Auflagen:** Ein kurzer Balken unter dem Phasenband zeigt, wann die Tür offen war, eine senkrechte Linie mit Dreieck jede gezählte Auflage („Auflage“, „Nachgelegt“ oder „Briketts“) zu der Zeit, zu der das Holz hineinkam. Beide Zeichen blendest du unter der Grafik einzeln aus.
- **Tastatur:** Pfeiltasten wählen den Zeitpunkt, mit Umschalttaste in größeren Schritten. Pos1 und Ende springen an den Rand, Escape zeigt wieder den neuesten Wert.

## Kosten

Die Seite **Kosten** vergleicht Holz mit deinen Wärmeerzeugern je kWh Nutzwärme und rechnet die Amortisation. Sie ist eine Rechenhilfe.

- Preise sind nicht vorbelegt. Was keinen Preis hat, erscheint nicht im Vergleich, und die Seite nennt, was fehlt.
- Mit Wärmemengenzähler und Zähler der bisherigen Heizung ist die Einsparung **gemessen**, sonst eine gekennzeichnete **Schätzung** aus dem Holz. Eine gemessene Einsparung entsteht erst am abgeschlossenen Tag.
- Mit Türkontakt zählt die App je Türöffnung höchstens eine Auflage: wenn das Abgas innerhalb von 20 min nach dem Schließen mindestens 20 K über den Wert vor dem Öffnen steigt (und mindestens 10 °C über „Glut“), oder beim Beginn des Abbrands. Öffnest du die Tür innerhalb von 10 min nach einer Auflage, gilt das als Schüren. Öffnest du sie mit Holz im laufenden Abbrand, entscheidet allein der Anstieg um 20 K innerhalb von 20 min, egal wie lange die Tür offen war und auch kurz nach der letzten Auflage. Stieg die Temperatur schon vorher deutlich, zählt nichts. Öffnungen im Abstand von höchstens 5 min gehören zusammen. Bei Briketts zählt das Nachlegen im Abbrand sofort. Legst du im noch laufenden Anheizen bis 30 min nach dem Schließen der Tür Holz zurecht, ist das dieselbe Auflage. Ohne Türkontakt zählt jeder Beginn eines Abbrands. Ohne „kg je Auflage“ zählt sie nur und bucht kein Holz. Korrigieren kannst du von Hand.
- Die Referenz (Verbrauch über Außentemperatur) kannst du eintragen oder nach mindestens 14 Tagen ohne Feuer vorschlagen lassen.
- Ein Urteil zur Amortisation gibt es erst ab 50 kWh Kaminwärme. Der Tagespreis wird fest gebucht, spätere Preisänderungen ändern die Vergangenheit nicht.

### Holzmenge aus der Wärme

Ohne Waage schätzt die App die aufgelegte Holzmenge aus der Wasserwärme. Je Tag gilt: Holzmenge = Wasserwärme ÷ (Heizwert × Wasseranteil). Die Wasserwärme ist um die Briketts bereinigt. Beispiel: 20 kWh Wasserwärme, Buche bei 18 % Feuchte mit 4,13 kWh/kg, davon 47 % im Wasser: 20 / (4,13 × 0,47) = 10,3 kg.

Der Heizwert kommt aus Holzart und Feuchte (LWF-Merkblatt 12, 2024), der Wassergehalt aus der Feuchte.

- **Holzart:** Sie ändert den Heizwert je kg kaum (Laub 5,0, Nadel 5,2 kWh/kg trocken). Ihr Gewicht zählt beim Raummeter und beim Schüttraummeter, solange unter Anlage keines eingetragen ist. Eine gewählte Holzart gilt auch im Brennstoffvergleich und für künftige Auflagen.
- **Feuchte:** Sie ändert den Heizwert deutlich, etwa 4,4 kWh/kg bei 12 % und 3,7 bei 30 %. Trockeneres Holz gibt je kg mehr Wärme, dieselbe Wärme entspricht also weniger kg.

Es gibt keine Menge je Auflage. Die Wärme läuft nach, dicht folgende Auflagen überlappen sich. Angezeigt werden deshalb nur Tage und Zeiträume und daraus das Mittel je Auflage.

Genauigkeit: Ohne Wiegung grob ±25 %. Die größte Unsicherheit ist der Anteil der Holzenergie, der im Wasser landet. Den legt nur eine Wiegung fest.

So wiegst du:

1. Starte die Wiegung bei kaltem Ofen: Kosten → Holzmenge → „Durch Wiegen kalibrieren“.
2. Lege über einige Heiztage nur das gewogene Holz auf, mindestens 5 kg und 8 kWh Wasserwärme, besser 20 kg.
3. Trage bei wieder kaltem Ofen die Summe der Kilogramm ein und beende die Wiegung. Die App rechnet den Wasseranteil daraus und behält ihn.
4. Briketts, ein Zählersprung oder eine Lücke über Mitternacht machen die Wiegung ungültig. Dann kannst du nur abbrechen. Ein Anteil außerhalb 20 bis 80 % wird abgelehnt. Ist der Zähler gerade nicht lesbar, lässt sich die Wiegung weder starten noch beenden.

Unter Kosten wählst du die Kostengrundlage: Auflagen × kg (Vorgabe) oder die Wärme. Die Wahl gilt ab heute und für künftige Tage, abgeschlossene Tage behalten ihre Kosten. Ohne vollständigen Zählertag gelten immer die Auflagen.

## Wasserseite

Nur bei wassergeführten Öfen. Die App warnt bei zu kaltem Rücklauf, zu hohem Vorlauf, zu heißem Wärmetauscher, stehender Pumpe bei heißem Wasser und vollem Puffer. Jede Prüfung läuft nur, wenn ihr Fühler zugewiesen ist, die Grenzen stellst du unter Parameter ein. **Die App schaltet auf der Wasserseite nichts und ersetzt keine thermische Ablaufsicherung.**

Unter Parameter → Wartung stellst du ein, nach wie vielen Brennstunden der Wärmetauscher gereinigt werden soll (Vorgabe 100, 0 = aus, maßgeblich ist die Herstellerangabe). Die Erinnerung erscheint auf der Startseite und kommt als Nachricht, bis du „Gereinigt“ drückst.

## Integration

Die App kopiert beim Start die Integration nach `custom_components/kamin_abbrand` und ändert in der HA-Konfiguration sonst nichts. Nach einem Neustart von Home Assistant fügst du sie unter Geräte & Dienste hinzu. Adresse und Token stehen auf der Seite **Service**. Ist die Regelung aus, lehnen Bedienelemente, die den Ofen beträfen, jeden Befehl mit einer Meldung ab. Dann steht auch der Sensor „Nur Anzeige“ auf an (früher „Lauschen“, bestehende Entitäts-IDs bleiben).

## Schattensensoren

| Sensor | Inhalt |
|---|---|
| `sensor.kamin_app_p_phase`, `sensor.kamin_app_n_phase` | Phase |
| `sensor.kamin_app_p_klappe_soll`, `sensor.kamin_app_n_klappe_soll` | Klappe Soll in % |
| `sensor.kamin_app_p_i_anteil`, `sensor.kamin_app_n_i_anteil` | I-Anteil des Reglers |
| `sensor.kamin_app_p_signal`, `sensor.kamin_app_n_signal` | Signalzustand des Abgaswerts |
| `sensor.kamin_app_status` | `start`, `wartet`, `ok`, `fehler` oder `gestoppt` |
| `sensor.kamin_app_wt_reinigung` | `ok`, `faellig` oder `aus` |
| `sensor.kamin_app_wt_reinigung_rest` | Brennstunden bis zur Reinigung des Wärmetauschers |
| `sensor.kamin_app_wasser_status` | `ok`, `hinweis`, `warnung` oder `alarm`, Texte als Attribut |
| `sensor.kamin_app_amortisation` | Amortisation |

`n` steht für `neu`, das ist die Berechnung, mit der die App regelt. `p` steht für `paritaet`, eine Nachrechnung nach den alten Regeln, nur zum Vergleich. Solange die App die Klappe stellt, rechnet `paritaet` nicht, seine Sensoren sind dann nicht verfügbar. Die Sensoren werden bei Änderung und sonst mindestens alle 60 Sekunden geschrieben. Es sind einfache Zustände ohne Entitätsregistrierung. Nach einem Neustart von Home Assistant fehlen sie, bis die App sie wieder schreibt.

## Gespeicherter Verlauf

Home Assistant speichert die Messwerte. Die App speichert zusätzlich, wie der Regler gerechnet hat: Das brauchen die Verlaufsgrafik, Auto-Tune und die Fehlersuche. Der laufende Tag steht in `/config/verlauf/verlauf-JJJJ-MM-TT.kompakt.jsonl` (auf dem Host unter `/addon_configs/`), fertige Tage gepackt in `verlauf-JJJJ-MM-TT.jsonl.gz`. Bei Feuer gibt es alle 5 Sekunden eine Zeile, bei kaltem Ofen alle 5 Minuten oder wenn sich etwas ändert. Nach 30 Tagen oder ab 25 MB löscht die App den ältesten Tag. Die Dateien sind von Sicherungen ausgenommen.

## Grenzen

- Ohne Verbindung zu Home Assistant rechnet und schaltet die App nicht. Sie verbindet sich neu, die Wartezeit steigt bis 60 Sekunden.
- Gibt es noch Helfer einer eigenen Kamin-Automation, übernimmt die App deren Zustand nur beim ersten Start und rechnet danach selbst weiter. Ist die Regelung aus und die Automation an, richtet sich die Anzeige nach ihr.
- Die Oberfläche ist derzeit nur auf Deutsch.

# Changelog

## 0.11.0

- Neu: Knopf „Briketts zur Glut dazulegen“ auf der Startseite. Legst du zu einem noch brennenden Holzfeuer Briketts, laufen Abbrand, Ausbrand und Glut weiter. Die Klappe bleibt in der Glut mindestens auf der Brikett-Stellung, der Nachlauf gegen Kohlenmonoxid gilt, und die Kosten buchen Briketts (Menge je Zugabe einstellbar).
- Neu in Home Assistant: Knopf „Briketts zur Glut dazulegen“, Schalter „Holz liegt noch drin“ und Zustand „Briketts im Feuer“. Nach dem Update Home Assistant einmal neu starten.
- Neu: Lehnt die App das Token ab, fragt Home Assistant nach dem neuen.
- Neu: Symbol und Logo für den App-Store von Home Assistant.
- Geändert: Größere Tippflächen am Handy und besser lesbare Schrift im Ablaufband und auf den Hauptknöpfen.
- Korrigiert: Nach einer zurückgestellten Uhr stand die Regelung still.
- Korrigiert: Ein Anheizfehler schloss die Klappe, obwohl das Feuer doch noch brannte.
- Korrigiert: Der Deckel von 60 % griff nach einer Delle beim Anheizen zu früh.
- Korrigiert: Eine unlesbare Einstellungsdatei wird jetzt gesichert.
- Korrigiert: Ein Brennstoffwechsel buchte eine alte Auflage um.
- Korrigiert: „+“ bei den Auflagen bucht den gewählten Brennstoff.
- Korrigiert: „Klappe manuell“ zeigte in Home Assistant den alten Wert.
- Korrigiert: Fielen zwei Berechnungen zusammen, konnte im Verlauf eine Auflage fehlen.
- Korrigiert: Die Startseite verlor beim Auffrischen den Fokus, und das Ziehen am Schieber brach ab.
- Korrigiert: Aufgeklappte Bereiche unter Einstellungen und Kosten klappten nach dem Speichern zu.
- Korrigiert: Schlug „Zurücksetzen“ fehl, gab es keine Meldung.

## 0.10.0

- Neu: Die App schätzt die verbrannte Holzmenge aus der gemessenen Wasserwärme, je Tag, für 30 Tage und gesamt. Tage, die der Zähler nicht ganz gesehen hat, fehlen in den Summen.
- Neu: Holzart und Holzfeuchte sind auf der Seite „Kosten“ einstellbar, auch bei eingeschalteter Regelung. Sie bestimmen den Heizwert der Schätzung und gelten auch im Brennstoffvergleich und für künftige Auflagen. Ohne gewählte Holzart gelten die Angaben unter Anlage.
- Neu: Kalibrieren durch Wiegen: Du wiegst über einige Heiztage das aufgelegte Holz, die App bestimmt daraus, wie viel der Holzenergie im Wasser ankommt.
- Neu: Die Holzkosten lassen sich wahlweise aus der Wärme statt aus Auflagen × kg buchen. Ohne Umstellung bleibt alles wie bisher.
- Korrigiert: Nach dem Wechsel auf einen anderen Wärmemengenzähler galt dessen höherer Stand als Wärme des Tages. Jetzt beginnt die Zählung neu.
- Korrigiert: Fehlte der Wärmemengenzähler vom Abend bis über Mitternacht, galt der alte Tag trotzdem als ganz gemessen. Fehlt mehr als die letzte Stunde, wird seine Wärme jetzt aus dem Holz geschätzt.
- Hinweis: Gehst du auf eine ältere Version zurück, gehen Holzart, Kostengrundlage und Kalibrierung verloren.

## 0.9.0

- Geändert: Der Verlauf zeigt alle Linien in einem Feld. Wärmetauscher, Klappe und Pumpe, Wärmeleistung und Kaminzug haben eigene Skalen, so bleibt auch eine kleine Temperaturänderung am Wärmetauscher sichtbar. Am Handy steht rechts eine Skala, du wählst sie durch Antippen des Werts über der Grafik. Die bisherige Darstellung gibt es weiter unter „Getrennt“.
- Geändert: Der Wärmetauscher ist von Beginn an eingeblendet, „Klappe Ist“ ausgeblendet. Hast du selbst schon Linien ein- oder ausgeblendet, bleibt deine Wahl.
- Neu: Der Zeitraum ist frei eintragbar, von 0,25 Stunden bis 30 Tage. Lange Zeiträume werden seltener nachgeführt.

## 0.8.0

Gilt alles nur bei eingeschalteter Regelung. Die neuen Vorgaben sind Startwerte aus Erfahrung, keine Literaturwerte; alle stehen unter Einstellungen → Parameter.

- Geändert: Im Ausbrand bleibt die Klappe nicht mehr auf mindestens 60 %, sondern schließt von der Stellung beim Eintritt mit 3 % je Minute auf 50 % und bleibt dort.
- Geändert: In der Glut springt die Klappe nicht mehr auf 10 %. Sie beginnt bei höchstens 50 % und schließt in 30 Minuten in 5-%-Stufen auf die Glut-Stellung. Ab 100 °C Abgas bleibt sie mindestens auf 20 %.
- Neu: Knopf „Holz liegt noch drin“ auf der Startseite. Solange er an ist, bleibt die Klappe mindestens auf 60 %, damit ein liegen gebliebenes Scheit nicht schwelt. Er endet mit der nächsten Auflage, wenn das Feuer wieder brennt, bei kaltem Ofen oder von Hand. Übertemperatur, heißes Wasser und Handbetrieb gehen vor.
- Geändert: Das gelernte Ziel je Auflage führt jetzt den Regler im Abbrand („Ziel je Auflage“, abschaltbar). Es liegt nie über deiner Zieltemperatur. Anzeige und Verlauf zeigen das wirksame Ziel.
- Neu: Ist die Temperaturspitze einer Auflage vorbei, öffnet die Klappe im Abbrand höchstens noch auf 60 % („Klappe höchstens nach der Temperaturspitze“, 100 % schaltet es aus). Bisher ging sie bis 100 %, um eine Temperatur zu halten, die das Holz nicht mehr hergab. Anheizen und Nachlegen bleiben unverändert, Briketts auch.
- Entfernt: Die Angabe „Holz geht aus“ in der Ansicht „Experte“. Sie war nicht verlässlich und steht nur noch im Verlauf.

## 0.7.2

- Geändert: Legst du Holz im laufenden Abbrand nach, erkennt die App das mit Türkontakt am Anstieg der Abgastemperatur, nicht mehr daran, wie lange die Tür offen war. Kurzes Nachlegen fehlt nicht mehr, langes Schauen zählt nicht. „Nachgelegt im Abbrand“ erscheint deshalb erst, wenn die Temperatur gestiegen ist. Bei Briketts bleibt alles wie bisher, an der Regelung ändert sich nichts.
- Neu: Die Verlaufsgrafik zeigt Türöffnungen und Auflagen, beides lässt sich unter der Grafik einzeln ausblenden.

## 0.7.1

- Korrigiert: Eine Auflage fehlte, wenn das Feuer nach dem Nachlegen den Abbrand nicht erreichte. Mit Türkontakt zählt sie jetzt auch, wenn das Abgas nach dem Schließen der Tür deutlich steigt. Auflagen, Holzkosten und Abbrand-Dauer können dadurch höher ausfallen als bisher, frühere Tage bleiben unverändert.
- Korrigiert: „Nachgelegt“ zählte auch kurzes Schüren. Jetzt zählt nur, was auch als Auflage gebucht wird.

## 0.7.0

- Neu: Die App lernt aus der höchsten Abgastemperatur jeder Auflage, zunächst nur zur Probe. Blieb die Spitze unter dem Ziel, berechnet sie ein erreichbares Ziel für diese Auflage. Fällt die Temperatur, obwohl die Klappe öffnet, merkt sie sich, dass das Holz ausgeht. An der Klappe ändert das nichts. Beides steht im Verlauf und in der Ansicht „Experte“ auf der Startseite.

## 0.6.0

- Geändert: Die Regelung schaltest du jetzt auf der Seite „Service“ ein und aus. Auf der Startseite steht dazu nur noch etwas, wenn sie aus ist oder nach einer Störung.
- Geändert: Statt „Lauschen“ und „Betrieb“ heißt es „Regelung aus“ und „Regelung ein“. In Home Assistant heißt der Sensor „Lauschen“ jetzt „Nur Anzeige“, seine Entitäts-ID bleibt.
- Neu: Der Verlauf ist neu gebaut, vor allem fürs Handy. Wischst du mit dem Finger über die Grafik, zeigt eine feste Zeile darüber Uhrzeit, Phase und alle Werte. Es wird kein Text mehr markiert, senkrecht scrollt die Seite wie gewohnt.
- Neu: Temperatur, Klappe und Pumpe, Wärmeleistung und Kaminzug haben im Verlauf je ein eigenes Feld mit eigener Achse. Der Zeitraum ist wählbar: 1, 3, 6 oder 12 Stunden. Kurze Spitzen und Phasenwechsel bleiben sichtbar.
- Geändert: Beim Einmessen liest Wischen neben den Punkten nur ab. Eng liegende Punkte lassen sich einzeln greifen.
- Geändert: Der Verlauf braucht unter 10 MB statt 800 MB für 30 Tage, höchstens 25 MB. Bei Feuer bleibt die volle Auflösung, bei kaltem Ofen schreibt die App nur alle fünf Minuten oder wenn sich etwas ändert. Vorhandene Dateien wandelt sie nach dem Update im Hintergrund um, das dauert einige Minuten.
- Geändert: Der Drucksensor (Kaminzug) ist entbehrlich. Fehlt er, verschwinden nur Kachel und Linie.
- Korrigiert: „Klappe folgt nicht“ meldete sich, obwohl der Antrieb nur unterwegs war. Eine klemmende Klappe fällt jetzt auch auf, wenn sich das Soll ständig ändert.
- Korrigiert: Ein eigener Abgasfühler, der verstummt, konnte unbemerkt bleiben, solange noch das Alter des LUC-Signals zugewiesen war.
- Korrigiert: War die Regelung aus und gab es keine eigene Automation, rechnete die App mit deren alten Regeln und nannte den LEDA LUC in Nachrichten. Jetzt gilt immer die Rechnung der App.
- Korrigiert: Ist die Regelung aus, zeigt die Startseite die wirkliche Klappenstellung statt der gerechneten.
- Geändert: Solange die App die Klappe stellt, rechnet sie die alte Automation nicht mehr mit. Die Sensoren `sensor.kamin_app_p_*` sind dann nicht verfügbar.

## 0.5.7

- Geändert: Bei einer Störung fällt die App nicht mehr auf die alte Automation in Home Assistant zurück. Sie schaltet die Regelung ab, stellt die Klappe fest auf die neue „Klappe bei Störung“ (Vorgabe 30 %, bei offener Tür 100 %), schickt eine Nachricht und wartet, bis die Regelung von Hand wieder eingeschaltet wird. Das gilt auch nach einem Neustart der App.
- Geändert: Die App schaltet die konkurrierende Automation nie wieder ein, auch nicht beim Wechsel auf Lauschen.
- Korrigiert: Nach einer Trennung von Home Assistant über 30 s gab die App die Regelung ab. Rechnete die Automation dort mit einem anderen Fühler, schloss sie die Klappe bei vollem Feuer. Jetzt regelt die App nach der Trennung weiter.
- Korrigiert: Ein gleichbleibender Messwert sah wie ein stummer Fühler aus, weil Home Assistant nur Änderungen meldet. Die App fragt jetzt nach, wann der Fühler zuletzt gesendet hat.
- Korrigiert: Ein Fehler beim Schreiben des Verlaufs, in der Statistik oder in der Anzeige beendete die Regelung.
- Korrigiert: Ist die Automation aus, zeigte die App im Lauschen deren stehen gebliebene Phase, etwa „Der Ofen ist aus“ bei Feuer.
- Neu: Fühlerausfälle bis 3 Minuten werden überbrückt. Nach 1 Minute startet die App den Fühler neu (Rolle „Fühler-Neustart“).
- Geändert: „Fühler gilt bei Feuer als stumm nach“ hat die Vorgabe 180 s statt 120 s. Fällt der Fühler bei kaltem Ofen aus, wartet die App bis zu 30 Minuten ohne Störung.
- Neu: Einzelne Rechenfehler beenden die Regelung nicht mehr.
- Neu: Prüfung des Abgasfühlers gegen das Wasser: Versatz wird ausgeglichen, Verschmutzung gemeldet, ein abgerutschter Fühler als Störung erkannt.
- Geändert: Ist die Art des Abgasfühlers nicht gewählt und gehört er nicht zum LUC, gilt er als eigener Fühler. Der Druck des LUC verdeckt dann keinen toten Fühler mehr.
- Geändert: „Störung“ und „Betrieb“ gehen als normale Nachricht raus, nicht mehr durch den Fokus-Modus.

## 0.5.6

- Neu: Nachlegen im laufenden Abbrand ohne Anheizen (Issue #4, Regelstand neu). Bisher ging es nach dem Schließen der Tür immer ins Anheizen mit fester Klappe 60 %, und die Abbrand-Dauer zählte zwei kurze Abbrände. Ist das Abgas beim Schließen noch mindestens „Abbrand beginnt bei“ (160 °C), geht es jetzt direkt zurück in den Abbrand:
  - Der Abbrand läuft weiter, Phasenbeginn und I-Anteil des Reglers bleiben.
  - Entgasungs-Minimum, frühester Ausbrand (15 min) und „Feuer zusammengefallen“ zählen ab dem Nachlegen neu.
  - Die Abbrand-Dauer bleibt ein Abbrand und zeigt, wie oft nachgelegt wurde. Im Verlauf steht „Nachgelegt im Abbrand“.
  - Eine Auflage wird gebucht, mit derselben 10-min-Schürsperre wie bisher. Auch mit Briketts.
  - Neue Einstellung „Tür offen ab (Nachlegen)“ unter Parameter → Abbrand (Vorgabe 10 s). Kürzeres Öffnen gilt als „nur geschaut“: zurück in den Abbrand, aber kein Nachlegen und keine Auflage.
  - Kälter als 160 °C, ohne Messwert, aus Ausbrand oder Glut und im Regelstand „paritaet“ bleibt alles wie bisher.
- Im Simulator (14 Szenarien, Start im Abbrand) liegen Spitze, Zeit im Band und Einbrüche gleichauf mit dem Weg über das Anheizen (Spitze max 290 statt 289 °C, Median 275 statt 274 °C, kein Einbruch). Die Spitzen nach dem Nachlegen kommen vom Entgasungs-Minimum und dem Klappenversatz, nicht vom Anheizen. Das bleibt ein eigenes Thema.

## 0.5.5

- Korrigiert: Schieber in Regler und Einstellungen speicherten bei schnellen Schritten mit den Pfeiltasten manchmal einen Zwischenwert. Jeder Schritt schickte eine eigene Anfrage, und die kamen in beliebiger Reihenfolge an (22.11.: Vorhalt beim Fallen stand auf 0,30, obwohl der Schieber 0,25 zeigte). Jetzt ist je Feld nur eine Anfrage unterwegs, und wartende Zwischenwerte entfallen, sobald ein neuerer kommt. Gespeichert wird also immer der zuletzt eingestellte Wert.
- Ebenso beim Klappenschieber im Handbetrieb. Die Knöpfe Hand, Automatik und Verlängern senden weiter sofort.

## 0.5.4

- Regelstrategie 2.0 überarbeitet: gerichteter Vorhalt statt gar keinem D-Anteil.
  - Der Vorhalt reagiert auf die Steigung der letzten 60 s statt auf den 2-min-Gradienten. Er hinkt damit nur noch etwa 30 s nach statt 1 min. Der eigene Fühler meldet alle paar Sekunden, das macht das erst möglich.
  - Er wirkt nur, wenn sich das Abgas vom Ziel entfernt: unter dem Ziel fallend → Klappe weiter auf, über dem Ziel steigend → Klappe weiter zu. Läuft die Temperatur aufs Ziel zu, ist er aus. Ein Bremsen dort hätte das Unterschwingen nur verlängert.
  - Beim Fallen stärker (Vorgabe 0,5 %·min/K) als beim Steigen (0,25). Öffnen geht schnell und ist sicher, Schließen ist ohnehin auf die Schließrate begrenzt, und der Fühler über der Wassertasche zeigt den Abfall verzögert. Beide Werte stehen im Reiter Regler.
  - Der Schwingungswächter nimmt den Vorhalt mit der Dämpfung im Quadrat zurück, bei 70 % Dämpfung also auf 49 %.
  - Auf dem Abbrand vom 16.11. 21:42 hätte der Vorhalt beim Absacken von 263 auf 236 °C ab 21:45:40 um 7–9 % zusätzlich geöffnet. Der 2-min-Gradient zeigte da erst −4 K/min. Als die Temperatur ab 21:47:50 wieder stieg, war er sofort aus. Der alte D-Anteil hätte da noch weiter geöffnet.
  - Geprüft in einer Vergleichsbank mit Antrieb (150 s, 2 % Ansprechschwelle), eigenem Fühler (5 s, Median, 1 K / 60 s) und langsamerem Abfall als Anstieg, 54 Strecken über je drei Abbrände. Im Median sinkt das Unterschwingen von 10,9 auf 9,4 K und das Pendeln von 3,1 auf 2,5 K, die Klappe bewegt sich etwas mehr (1,7 statt 1,5 %/min). Ein klassischer D-Anteil auf dem 2-min-Gradienten pendelt dort bis 74 K. Im Regelkreismodell mit bis zu 3,5 K/% bleibt 2.0 mit Vorhalt überall unter 5 K.
- Antrieb geprüft: Die 150 s Laufzeit begrenzen die 2.0 im Abbrand nicht, nur die Schließrate direkt nach dem Anheizen. Die Iststellung folgt in Stufen von 1,5–3 %. In der Bank macht das etwa 0,5 K Pendeln aus, es ist nicht die Ursache.

## 0.5.3

- Neu: Rolle „Abgasfühler Fehler“ unter Ein-/Ausgänge (optional, binary_sensor, an = Defekt). Der ESPHome-Fühler mit MAX31856 verwirft ungültige Messungen (`filter_out: nan`). Bei einem offenen Thermoelement bleibt sein Wert stehen, statt „nicht verfügbar“ zu werden, und die App merkte das erst nach der Meldepause. Jetzt gilt der Fühler sofort als stumm, sobald der Fehlermelder an ist: Bei Feuer folgt die Störung mit offener Klappe und Neustart des Fühlers, im Betrieb der Rückfall auf Lauschen. Die Störung endet erst, wenn der Melder wieder aus ist und frische Werte kommen.
- Korrigiert: In 0.5.2 nannte die Doku 30 s als Grenze „bei Feuer stumm“ für einen Fühler mit 5-s-Takt. Der Fühler sendet bei kleinen Änderungen aber nur alle 60 s, fällt die Temperatur langsam, kommt also nur ein Wert pro Minute (gemessen: Pausen bis 62 s). 30 s hätten eine falsche Störung ausgelöst. Die Vorgabe 120 s passt; Doku und Hilfetext erklären jetzt die Regel „doppelte längste Pause“.

## 0.5.2

- Neu: Unter Parameter → Sicherheit wählst du den Abgasfühler: „LEDA LUC“ (Vorgabe, wie bisher) oder „Eigener Fühler“. Ein eigener Fühler meldet regelmäßig, dann zählt nur sein eigenes Alter. Bisher galt bei Feuer die jüngste Meldung von Abgas oder Druck, und der Druck kommt weiter vom LUC. Ein eigener Fühler, der verbunden bleibt, aber nichts mehr meldet, wäre bei Feuer nicht aufgefallen, solange der LUC lief. Fällt er ganz aus („nicht verfügbar“), griff schon bisher die Störung.
- Neu einstellbar: „Fühler gilt bei Feuer als stumm nach“ (Vorgabe 120 s, bisher fest) und „Störung bei ausgefallenem Fühler nach“ (Vorgabe 60 s, bisher fest). Für einen Fühler mit 5-s-Takt reichen jeweils 30 s.
- Behoben: Seit 0.5.0 öffnete sich der Reiter Ein-/Ausgänge nicht mehr („Cannot read properties of undefined“), und die Zählerauswahl unter Anlage brach ab. Eine neue Funktion hatte denselben Namen wie die Sensorauswahl. Ein Test verhindert das jetzt.
- Layout: Auswahlfelder werden nicht mehr abgeschnitten. Bei Werten, die es nur in der App gibt, stand fälschlich „Automation: …“, jetzt steht dort die Vorgabe. Am Handy stehen die Messwert-Kacheln zu zweit nebeneinander, und die Phasenleiste bricht um, statt die Namen zu kürzen.

## 0.5.1

- Geändert: Die Regelstrategie wählst du jetzt oben unter Einstellungen → Regler. Bisher stand sie unter Parameter.
- Neu: In der Dokumentation erklärt der Abschnitt „Regelung und Parameter erklärt“ die Begriffe (Totzeit, Kp, Tn, Kd, Dämpfung, Schwingungswächter usw.) und was jede Einstellung bewirkt.

## 0.5.0

- Neu: Regelstrategie 2.0, wählbar (Vorgabe bleibt „Klassisch“). Sie soll das Pendeln der Abgastemperatur im Abbrand beenden (am 16.11. ±10–12 K mit 3 min Periode, Klappe 30–51 %).
  - Ursache laut Verlauf 14.–16.11. (20 Abbrände): Die Klappe wirkt erst nach 35–80 s auf das Abgas, und je nach Holz und Abbrandstand mit 0,7 bis 2,7 K je % Klappe. Ein fest eingestellter Regler ist für die steile Strecke zu scharf. Der Vorhalt (Kd) auf dem 2-min-Anstieg hinkt etwa 1 min nach und verstärkt die Schwingung zusätzlich.
  - 2.0 regelt als PI ohne Vorhalt mit eigenen Grundwerten (Kp 0,3 %/K, Tn 2 min, im Reiter Regler einstellbar).
  - Ein Schwingungswächter beobachtet im Abbrand die Umkehrpunkte der Abgastemperatur (mindestens 8 K Hub, Halbwellen 40–300 s). Drei regelmäßige Halbwellen gelten als Schwingung: Die Verstärkung sinkt auf 70 %, die Nachstellzeit wird länger, bis höchstens 30 % Dämpfung. Nach 15 min Abbrand ohne Schwingung steigt sie um 10 %.
  - Die Dämpfung lernt die App nur im Betrieb. Sie bleibt über Abbrände und Neustarts erhalten (`einstellungen.json`, `regelung`), steht im Änderungsprotokoll und im Reiter Regler und lässt sich dort auf 100 % zurücksetzen.
  - Geprüft im Regelkreismodell mit dem echten Kern: Auf steilen Strecken (2,5–3,5 K/%, 60–90 s Totzeit) schwingt die klassische Einstellung vom 16.11. (0,45 / 6 min / Kd 1) mit 17–55 K. 2.0 bleibt dort bei 3–4 K, das ist nur noch die Störung des Modells. In einer Vergleichsbank mit 36 Strecken und Flackern des Feuers verstärkt 2.0 die Eigenschwankung im Median nicht mehr (Faktor 1,1 statt 4,8), und die Klappe bewegt sich etwa zwölfmal weniger. Auf den Verläufen vom 14.–16.11. erkennt der Wächter jede Schwingphase, auch die vom 16.11. 18:45. Bei ruhigem Feuer dämpft er nicht.
- Klassisch arbeitet unverändert mit Kp, Tn, Kd und Auto-Tune.

## 0.4.7

- Geändert: „Klappe mindestens“ im Abbrand lässt sich bis 0 % einstellen, ebenso „Klappe mindestens beim Entgasen“ und bei Briketts „Klappe mindestens im Abbrand“. Bisher war bei 5 % Schluss. Unter 5 % fragt die App nach: Der Regler darf die Luft dann auch bei voller Flamme fast oder ganz schließen, das Feuer kann schwelen und viel CO bilden. Erst nach Bestätigung gilt der Wert.
- Neu: Jede solche Bestätigung steht mit Zeit, Wert, Grenze, Rückfragetext und App-Version im Änderungsprotokoll (`rueckfrage_bestaetigt` in `aenderungen.jsonl`) und unter Diagnose bei den letzten Änderungen. Am Feld steht, wann sie bestätigt wurde. Ein Wert ab 5 % oder „Zurücksetzen“ hebt die Bestätigung auf, für einen neuen Wert unter 5 % fragt die App erneut.
- Behoben: Die Oberfläche zeigte als Version noch 0.3.9.

## 0.4.6

- Geändert: Auto-Tune „Aus dem Verlauf berechnen“ arbeitet als Schwingungsbremse. Bisher legte es Tangenten an Klappensprünge. Im laufenden Regelkreis sind diese Sprünge aber die Antwort des Reglers auf die Schwingung selbst, deshalb wurden die Vorschläge mit jedem Lauf schärfer (Kp 0,36 → 0,47, Tn 7,3 → 6,0 min), und die Abgastemperatur schwang weiter, nach dem Abbrandstart mit 3 min Periode und bis ±15 K. Jetzt gilt:
  - Ausgewertet wird nur der Abbrand im Betrieb seit der letzten Regleränderung. Im Lauschen stellt die Automation die Klappe mit ihren eigenen Werten, das zählt nicht.
  - Schwingt die Abgastemperatur (regelmäßige Umkehrpunkte, mindestens 8 K Spitze-Spitze), sinkt die Verstärkung, die der Regler bei dieser Periode wirklich hat: auf 70 % bei abklingender Schwingung, auf ein Drittel bei Dauerschwingung. Tn wird mindestens 2,2 Perioden.
  - Der Vorschlag setzt den D-Anteil immer auf 0, und „Vorschlag übernehmen“ setzt Kp, Tn und Kd zusammen. Der D-Anteil arbeitet auf dem 2-min-Anstieg, der etwa 1 min nachhinkt. Bei 3–4 min Periode wirkt er wie zusätzliche Verstärkung, mit Kd 1 etwa das Dreifache von Kp.
  - Ist der Regelkreis ruhig, gibt es keinen neuen Vorschlag („Regelkreis ruhig, Werte passen“). Kp sinkt also nur, solange es schwingt.
  - Geprüft an einem Regelkreismodell, das auf die Messung vom 15.11. abgestimmt ist: Die Einstellung von damals schwingt dort ±11 K, nach einem Auto-Tune bleibt nur die Störung durch den Abbrand (±3 K). Das gilt für 27 Ofenvarianten (Verstärkung, Zeitkonstante, Totzeit) nach höchstens zwei Vorschlägen, ohne Drift. Auf den Verläufen vom 13.–15.11. schlägt es Kp 0,45, Tn 6,6 min und Kd 0 vor.
- Neu: Jede Verlaufszeile vermerkt, ob die App im Betrieb war.

## 0.4.5

Enthält auch die Punkte der nicht veröffentlichten 0.4.4.

- Neu: Brennstoff „Briketts“ für Braunkohlebriketts auf der Glut (Issue #3). Du wählst Holz oder Briketts auf der Startseite oder in Home Assistant (`select.kamin_app_brennstoff`). Umstellen geht in jeder Phase, auch mitten im Abbrand; die Phase läuft weiter, nur die Werte wechseln. Mit Briketts gilt nur im Betrieb (Regelstand neu):
  - Anheizen mit Klappe 100 %, Zeit für den Mindestanstieg 20 min, Anheizfehler erst nach 60 min. Der stille Rücksprung in die Glut entfällt, damit die Briketts nicht mit 10 % Klappe ersticken.
  - Abbrand mit mindestens 50 % Klappe, Glut mit 25 % und bis zu 7 h.
  - Nachlauf: Die Klappe bleibt in Glut, Abkühlen, Anheizfehler und Standby mindestens auf 25 %, bis der Ofen unter `t_kalt` ist **und** 10 h seit dem letzten Brikett-Feuer vergangen sind. Das gilt auch, wenn du danach wieder auf Holz stellst, etwa morgens Holz auf die Restglut legst. Der Nachlauf übersteht einen Neustart der App. Danach stellt die App selbst auf Holz zurück.
  - Die Werte stehen unter Einstellungen → Parameter → Briketts. Sie sind teils Annahmen und sollen mit den ersten Auflagen geprüft werden.
- Neu: Nachrichtenart „Briketts“: Erinnerung an die Regler am Ofen beim Umstellen (Briketts: Automatikregler 2 Uhr, Sekundärluft 30 %; Holz: 5 Uhr, 45–50 %), Ende der Glut mit Uhrzeit, bis zu der die Klappe offen bleibt, und Ende des Nachlaufs. Die Nachricht beim Nachlegen nennt bei Briketts die Höchstmenge von 2,12 kg.
- Neu: Kosten zählen Brikett-Auflagen getrennt, mit eigener Menge (Vorgabe 2,12 kg), eigenem Preis je kg und 5,3 kWh/kg Heizwert. Stellst du im laufenden Abbrand um, zählt die Auflage für den neuen Brennstoff. Die Tageswerte zeigen die Brikett-Auflagen mit „B“, die Spalte heißt jetzt „Brennstoff“.
- Behoben: Im Betrieb fiel die App auf Lauschen zurück, wenn die Abgastemperatur länger als die Fühler-Zeitgrenze (10 min) auf demselben Wert stand, etwa nachts in der Glut. Home Assistant meldet gleichbleibende Werte nicht weiter, für die App sah der Fühler deshalb stumm aus. Ist „Alter des Fühlersignals“ zugewiesen, gilt der Fühler jetzt als lebendig, solange dort frische Datenpakete ankommen (höchstens 60 s alt). Ohne diese Rolle bleibt es bei der Zeitgrenze.
- Behoben: „Klappe in der Glut“ lässt sich bis 100 % einstellen, vorher war bei 50 % Schluss.

## 0.4.3

- Neu: Die Seite „Verlauf“ lädt sich alle 10 s selbst neu, das Zeitfenster läuft also mit. Solange der Zeiger auf der Grafik steht, bleibt sie stehen, damit der abgelesene Wert nicht wegspringt.

## 0.4.2

- Neu: Restlaufzeit bis zur Reinigung des Wärmetauschers. Die Startseite zeigt eine Kachel mit den verbleibenden Brennstunden, auch wenn die Reinigung noch nicht ansteht. In Home Assistant gibt es dazu `sensor.kamin_app_wt_reinigung_rest` in Stunden.
- Behoben: Eine Auflage wurde auch gezählt, wenn die Glut von selbst wieder aufflammte (Ausbrand → Anheizen → Abbrand) oder die Tür kurz nach dem Nachlegen zum Schüren geöffnet wurde. Mit Türkontakt zählt eine Auflage jetzt nur, wenn die Tür seit der letzten Auflage offen war, und frühestens 10 min nach ihr. Ohne Türkontakt bleibt es beim Übergang Anheizen → Abbrand. Die Holzmenge war dadurch um rund 10–25 % zu hoch.
- Behoben: Ein Tag galt als „gemessen“, auch wenn der Wärmemengenzähler nur einen Teil davon gesehen hat (spät zugewiesen, länger nicht lesbar). Die Kaminwärme war dann viel zu klein. Solche Tage werden jetzt aus dem Holz geschätzt.
- Geändert: Fehlt ein Zählerwert länger als eine Stunde und kommt am selben Tag wieder, wird der Zuwachs gebucht statt verworfen. Nur wenn Mitternacht in der Lücke liegt, beginnt der Zähler neu.
- Geändert: Die Prognose der Amortisation zieht die laufenden Kosten für ein ganzes Jahr ab, statt sie mit der Wärme hochzurechnen. Zehren sie den Jahresertrag auf, lautet das Urteil „keine Amortisation“.
- Hinweis: „Verhältnis Raum- zu Wasserwärme“ und „Anteil Aufstellraum“ bestimmen, wie viel Kaminwärme aus dem Wärmemengenzähler wird. Passen sie nicht zur gemessenen Einsparung, stimmt die Prognose nicht. Prüfe sie nach den ersten Wochen: Einsparung in kWh × Nutzungsgrad der Heizung ÷ Wasserwärme − 1 ergibt das Produkt beider Werte.

## 0.4.1

- Behoben: Im Betrieb konnte eine Automation in Home Assistant, die denselben Klappen-Helfer schreibt (z. B. die alte Phasensteuerung), die Klappe alle 30 s zurückstellen. Beim Einmessen pendelte die Klappe deshalb, statt auf 100 % zu bleiben.
- Neu: Die als „Konkurrierende Automation“ zugewiesene Automation schaltet die App jetzt selbst: beim Wechsel auf Betrieb aus, bei Lauschen und bei jedem Rückfall wieder an. Lässt sie sich nicht ausschalten, bleibt die App im Lauschen. Wird sie im Betrieb wieder eingeschaltet, schaltet die App sie einmal aus und meldet das.
- Neu: Schreibt trotzdem etwas anderes in den Klappen-Ausgang, stellt die App sofort ihren Wert wieder her und meldet das einmal je Betrieb.
- Hinweis unter Ein-/Ausgänge, wenn der Klappen-Ausgang ein Helfer ist und keine konkurrierende Automation zugewiesen ist.

## 0.4.0

- Neu: Einmessen unter Einstellungen → Einmessen. Du startest eine Aufzeichnung, zündest dann an und regelst von Hand an den Ofenklappen, die App hält die Zuluftklappe auf 100 %. Nach dem gewählten Nachlegen (1–5, erkannt an der Türöffnung oder ohne Türkontakt am wieder steigenden Abgas) übernimmt die Automatik, die Aufzeichnung läuft still weiter, bis der Ofen kalt ist. Danach schlägt die App im Trend Punkte vor (Anheizen Max, Abbrand stabil, Bester Abbrand, Nachlegen/Glut, Abkühlen, von Hand: Zu heiß). Du verschiebst sie und übernimmst die daraus abgeleiteten Grenzwerte einzeln. Aufzeichnungen bleiben gespeichert und sind löschbar, eine ist maßgeblich. Nur im Betrieb. Während der Handregelung drosselt die App bei Übertemperatur nicht, sie meldet nur. Sie endet auch bei Abbrechen, ohne Feuer nach 60 min, bei kaltem Ofen, nach 8 h, beim Wechsel auf Lauschen und nach einem Neustart der App.
- Neu: Nachrichtenart „Übertemperatur“ für Abgas und Wasser, im Lauschen wie im Betrieb. Die erste Warnung kommt nach 30 s (Abgas) bzw. 60 s (Wasser) über der Grenze, danach alle 5 min, bis der Wert wieder 10 K unter der Grenze ist. Dann kommt einmal „wieder normal“. Die beiden Automationen in Home Assistant, die das bisher meldeten, sind aus. Wichtig: Unter Benachrichtigungen ein Gerät zuordnen, sonst kommt nichts.
- Neu: Nachrichtenart „Einmessen“, gesendet nur, wenn du sie beim Start der Aufzeichnung wählst.
- Neu: Pumpe mit zwei Eingängen, „Pumpe Ein/Aus“ und „Pumpe Stellsignal“, sichtbar bei jedem wassergeführten Ofen. Ohne Ein/Aus gilt die Pumpe ab „Pumpe läuft ab“ (Anlage, Vorgabe 5 %) als laufend. Kachel auf der Startseite, Linie im Verlauf.
- Startseite: Umschalter Einfach/Experte. Gradient, I-Anteil und T-Maximum Phase stehen nur noch unter Experte.

## 0.3.9

- Neu: Fehler lassen sich im Betrieb von Hand quittieren, über die Karte „Fehler quittieren“ auf der Startseite oder den Knopf „Fehler quittieren“ der Integration. Ein Anheizfehler geht bei kaltem Ofen sofort in Standby, bei warmem Ofen in Ausbrand, Glut oder Abkühlen. Bisher musste man dafür 90 min warten. Eine Störung lässt sich quittieren, sobald der Fühler wieder frische Werte liefert. Eine Klappenstörung wird zurückgesetzt und meldet sich wieder, falls sie weiter besteht.

## 0.3.8

- Behoben: Eine Klappenrückmeldung in Volt wurde als Prozent gelesen (5,8 V ergaben „Iststellung 6 %“). Im Betrieb hätte das nach zwei Minuten „Klappe folgt nicht“ ausgelöst.
- Neu: Die Rückmeldung darf in %, V oder mA kommen. Unter Anlage lässt sich einstellen, welcher Wert „zu“ und welcher „auf“ bedeutet. Ohne Eintrag gelten 2–10 V bzw. 4–20 mA. Ein-/Ausgänge zeigt den umgerechneten Wert mit an.

## 0.3.7

- Startseite neu geordnet: Die Leistung (Eco/Normal/Power) steht direkt unter den Hinweisen, der Handbetrieb ganz unten.

## 0.3.6

- Neu: Handbetrieb für Klappentest und Wartung direkt in der App, als Karte auf der Startseite. Wählbar sind Klappenstellung (Schieber oder 0/50/100 %) und Dauer (15, 30, 60 oder 120 min). Danach übernimmt die Automatik von selbst. Die Begrenzung bei Übertemperatur bleibt aktiv.
- Der Handbetrieb wirkt nur im Betrieb. Im Lauschen stellt weiter die Automation die Klappe, die App schreibt dort nichts. Beim Wechsel auf Lauschen endet der Handbetrieb.
- Der Schalter „Handbetrieb“ der Integration schaltet jetzt im Betrieb den Handbetrieb der App, statt den Befehl abzulehnen.

## 0.3.5

- Behoben: Ein Kaltstart wurde als heißes Nachlegen gewertet, wenn das Feuer bei offener Tür schon hochgebrannt war, und die Klappe ging auf „Klappe beim Nachlegen“. Für den Startfall zählt jetzt die Temperatur von vor dem ersten Öffnen. Öffnet man die Tür im Anheizen erneut, bleibt der Startfall erhalten.
- Neu: Beim Kaltstart (keine Glut vor dem Anheizen) steht die Klappe auf „Klappe beim Kaltstart“ (100 %). Der Abbrand beginnt erst ab „Kaltstart offen bis“ (220 °C) oder nach der Höchstdauer Anheizen. Beide Werte sind unter Einstellungen → Anheizen einstellbar.

## 0.3.4

- Behoben: Lag die Seite länger im Hintergrund, zeigte sie „Fehler 401“, bis man von Hand neu lud. Die abgelaufene Anmeldung bei Home Assistant wird jetzt erkannt und die Seite einmal neu geladen. Im Hintergrund fragt die Seite nicht mehr ab.
- Behoben: Der Hinweis „Energiezähler ist nicht zugewiesen“ erschien auch, wenn beim Wärmeerzeuger ein Zähler eingetragen ist.

## 0.3.3

- Neu: Karte Abbrand-Dauer auf der Startseite mit aktuellem und letztem Abbrand, Durchschnitt und Anzahl für heute und gesamt. Vorhandene Summen der Live-Automation werden einmalig übernommen.
- Neu: Gradient, T-Maximum der Phase, Phasenbeginn, Lüftungsfreigabe (neue Rolle „Lüftung frei“) und Warnung „Klappe folgt nicht“ auf der Startseite.
- Neu: Der Verlauf zeigt zusätzlich Wärmeleistung, Ziel, Klappe Ist und Wärmetauscher. Jede Linie lässt sich ein- und ausschalten.
- Die Rolle „Klappe Iststellung“ akzeptiert jetzt auch Sensoren.

## 0.3.2

- Behoben: Die Startseite zeigte nach der Wahl der Leistung weiter das Ziel der Automation statt des Ziels der App.

## 0.3.1

- Neu: Knöpfe Eco, Normal und Power auf der Startseite, Zieltemperatur je Stufe unter Einstellungen → Parameter. Die Stufe gilt für die App, die Live-Automation in Home Assistant bleibt unberührt.
- Neu: Hinweis auf der Startseite mit Direktlinks zu Anlage und Ein-/Ausgänge, solange Angaben fehlen.
- Behoben: Nach einem Update lief im Browser teils noch das alte JavaScript, dadurch fehlten die Reiter unter Einstellungen.

## 0.3.0

- Neu: Umschalter Lauschen/Betrieb. Im Betrieb steuert die App die Zuluftklappe. Das geht nur nach Prüfung aller Bedingungen und einmaliger Bestätigung. Sicherer Zustand ist Klappe 100 % offen.
- Neu: Anlagenprofil für jedes System: Ofen normal oder wassergeführt, beliebige Kombination von Wärmeerzeugern, Einheiten, Währung.
- Neu: Seite Kosten mit Brennstoffvergleich und Amortisation, gemessen oder als gekennzeichnete Schätzung.
- Neu: Wasserseite mit Warnungen, Wärmemengenzähler für Energie und Leistung. Die App schaltet dort nichts.
- Neu: Push-Nachrichten, je Nachrichtenart wählbar für jedes Gerät. Vorgabe: keine.
- Neu: Erinnerung zum Reinigen des Wärmetauschers nach einstellbaren Brennstunden.
- Geändert: Parameter, Anlage, Ein-/Ausgänge, Regler und Benachrichtigungen liegen unter Einstellungen.
- Entfernt: Option `modus`. Die Rolle `ausgang_meldungen` ist durch die Geräteauswahl ersetzt.

## 0.2.2

- Behoben: Die Iststellung der Klappe wird auch von Cover- und Licht-Entitäten gelesen.

## 0.2.1

- Behoben: Die App-Optionen ließen sich nicht speichern (fehlende Option `entitaeten`). Der alte Block ist entfernt, zugewiesen wird nur noch in der Oberfläche.

## 0.2.0

- Eigene Oberfläche in der Seitenleiste: Start, Verlauf, Ein-/Ausgänge, Einstellungen, Regler, Service.
- Alle Ein- und Ausgänge sind zuweisbar, gespeichert in `/config/einstellungen.json`. Wechsel ohne Neustart.
- Türkontakt wählbar. Ohne Helfer der Live-Automation startet die App im Standby und rechnet Anstieg und Maximum selbst.
- Eigene Reglerwerte für den Regelstand `neu`, jede Änderung wird protokolliert.
- Auto-Tune aus dem Verlauf. Der aktive Testlauf ist bis zur Umschaltung gesperrt.
- Mitgelieferte Integration „Kamin Abbrand“ für Home Assistant.
- Keine festen Sensoren und kein fester Hostname mehr, damit die App auch über eine Repository-URL läuft.

## 0.1.0

- Erste Fassung für den Parallelbetrieb: lesen, rechnen, protokollieren. Die App steuert nichts.

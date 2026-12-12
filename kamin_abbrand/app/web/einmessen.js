"use strict";
// Teil der Oberfläche, wird vor app.js geladen und nutzt dessen Helfer (h, farbe, zahl, api) erst beim Zeichnen.
// ---- Einmessen: reine Hilfsfunktionen (ohne DOM) ----
// Zyklus 1 beginnt mit dem ersten FEUER, nach jedem NACHLEGEN zählt er eins weiter. Vor dem Feuer gilt Zyklus 1.
function zyklusAus(ereignisse, zeit) {
  const art = (e) => String(e.art || "").toUpperCase();
  let feuer = null;
  for (const e of ereignisse || []) if (art(e) === "FEUER" && (feuer === null || e.zeit < feuer)) feuer = e.zeit;
  if (feuer === null) return 1;
  let zyklus = 1;
  for (const e of ereignisse) if (art(e) === "NACHLEGEN" && e.zeit > feuer && e.zeit <= zeit) zyklus++;
  return zyklus;
}
const nachZeit = (a, b) => a.zeit - b.zeit;
// Je Art und Zyklus gibt es höchstens einen Punkt: Setzen ersetzt ihn, Verschieben in einen anderen Zyklus verdrängt den dortigen.
function punktSetzen(punkte, art, zeit, zyklus) {
  const punkt = { art, zeit: Math.round(zeit), zyklus, auto: false };
  return { punkte: [...punkte.filter((p) => !(p.art === art && p.zyklus === zyklus)), punkt].sort(nachZeit), punkt };
}
function punktVerschieben(punkte, alt, zeit, zyklus) {
  const punkt = { ...alt, zeit: Math.round(zeit), zyklus, auto: false };
  return { punkte: [...punkte.filter((p) => p !== alt && !(p.art === alt.art && p.zyklus === zyklus)), punkt].sort(nachZeit), punkt };
}
const punktEntfernen = (punkte, punkt) => punkte.filter((p) => p !== punkt);
const punkteFuerServer = (punkte) => punkte.map(({ art, zeit, zyklus }) => ({ art, zeit, zyklus }));
function ereignisKurz(e) {
  const t = String(e.text || e.art || "").trim();
  return t.length > 18 ? t.slice(0, 17) + "…" : t;
}
// Beschriftungen [{von, bis}] (x-Bereich) auf Zeilen verteilen, damit sie sich nicht überdecken. Liefert die Zeile je Eintrag.
function zeilenVerteilen(bereiche, maxZeilen = 6) {
  const enden = [], zeilen = new Array(bereiche.length);
  bereiche.map((b, i) => [b, i]).sort((a, b) => a[0].von - b[0].von).forEach(([b, i]) => {
    let z = enden.findIndex((e) => e + 4 <= b.von);
    if (z < 0) z = enden.length < maxZeilen ? enden.length : enden.indexOf(Math.min(...enden));
    enden[z] = b.bis; zeilen[i] = z;
  });
  return zeilen;
}
// Zeit auf ganze Sekunden innerhalb [von, bis] der Aufzeichnung; die Rundung bleibt in den Grenzen.
function zeitKlemmen(z, von, bis) {
  const unten = Math.ceil(von), oben = Math.max(Math.floor(bis), unten);
  return Math.min(Math.max(Math.round(z), unten), oben);
}
const wertText = (w) => w === null || w === undefined ? "–" : Number(w).toLocaleString("de-DE", { maximumFractionDigits: 2 });
// ---- Einmessen: Seite ----
const PUNKT_FARBE = { anheizen_max: "--nachlegen", abbrand_stabil: "--wartung", bester_abbrand: "--abbrand", glut: "--glut", abkuehlen: "--abkuehlen", zu_heiss: "--fehler" };
const punktFarbe = (art) => `var(${PUNKT_FARBE[art] || "--akzent"})`;
const EINMESS_REIHEN = ["t", "klappe", "twt", "pumpe"];
let einmessenOffen = null;        // id der geöffneten Aufzeichnung, null = Übersicht
let einmessenGeaendert = false;   // ungespeicherte Punkte in der Detailansicht
let einmessenStand = 0;           // wann die Übersicht zuletzt gezeichnet wurde
let einmessenAngezeigt = null;    // { laeuft, modus } der gezeichneten Übersicht
const einmessenEntwurf = { zyklen: 3, push: null, notiz: "" };
const uhrzeit = uhrKurz;

const wartetAufFeuer = (e) => !e.nachlauf && e.zyklus === 0;
function einmessenSatz(e) {
  if (wartetAufFeuer(e)) return "Zünde jetzt an. Die Klappe steht auf 100 %.";
  if (e.nachlauf) return "Die Automatik regelt wieder. Die Aufzeichnung läuft bis der Ofen kalt ist.";
  if (e.handregelung) return "Regle jetzt von Hand an den Ofenklappen.";
  return "Zünde jetzt an. Die Klappe steht auf 100 %.";
}
function einmessenStartKarte(s) {
  const e = s.einmessen;
  if (!e) return null;
  return h("div", { klasse: "karte auffaellig", stil: "--farbe:var(--nachlegen)" },
    h("div", { klasse: "status" }, h("div", { klasse: "punkt blinkt" }),
      h("div", { stil: "min-width:0" }, h("h2", {}, e.nachlauf ? "Einmessen läuft – Nachlauf" : wartetAufFeuer(e) ? "Einmessen läuft – wartet auf Feuer" : `Einmessen läuft – Zyklus ${e.zyklus}/${e.n}`),
        h("div", {}, einmessenSatz(e)),
        h("div", { klasse: "leise" }, `${e.nachgelegt} von ${e.n} nachgelegt · seit ${dauer(e.seit_s)}`))),
    h("p", { stil: "margin-top:10px" }, h("button", { klasse: "haupt", onclick: () => gehe("einmessen") }, "Zum Einmessen")));
}
async function einmessenAbbrechen(l) {
  if (!confirm(l.nachlauf ? "Aufzeichnung jetzt beenden?" : "Aufzeichnung abbrechen? Die Automatik übernimmt dann wieder die Klappe.")) return;
  try { const d = await api("api/einmessen/abbrechen", {}); toast("Aufzeichnung abgebrochen."); einmessenZeichnen(d); } catch (f) { melden(f); }
}
function einmessenLaufKarte(l) {
  const zeile = l.nachlauf ? `Nachlauf · ${l.nachgelegt} von ${l.n} nachgelegt · seit ${dauer(l.seit_s)}`
    : wartetAufFeuer(l) ? `Wartet auf Feuer · ${l.n} Nachlegezyklen · seit ${dauer(l.seit_s)}`
    : `Zyklus ${l.zyklus} von ${l.n} · nachgelegt ${l.nachgelegt} · seit ${dauer(l.seit_s)}`;
  return h("div", { klasse: "karte auffaellig", stil: "--farbe:var(--nachlegen)" },
    h("div", { klasse: "status" }, h("div", { klasse: "punkt blinkt" }),
      h("div", { stil: "min-width:0" }, h("h2", {}, "Aufzeichnung läuft"),
        h("div", { klasse: "satz" }, einmessenSatz(l)),
        h("div", { klasse: "leise", stil: "margin-top:4px" }, zeile),
        l.notiz && h("div", { klasse: "leise notiz" }, `Notiz: ${l.notiz}`),
        h("div", { klasse: "leise" }, l.push ? "Push-Nachrichten sind an." : "Ohne Push-Nachrichten."))),
    !l.nachlauf && h("p", { klasse: "warnung", stil: "margin-top:10px" }, "Übertemperatur meldet die App nur, sie drosselt beim Einmessen nicht."),
    h("p", { stil: "margin-top:12px" }, h("button", { klasse: "neben", onclick: () => einmessenAbbrechen(l) }, "Abbrechen")));
}
function einmessenNeuKarte(d) {
  const e = einmessenEntwurf, max = d.max_zyklen || 5;
  e.zyklen = Math.min(Math.max(e.zyklen, 1), max);
  if (e.push === null) e.push = !!d.push_geraet;
  const zahlen = Array.from({ length: max }, (_, i) => i + 1);
  const gruppe = h("div", { klasse: "modus", role: "group", "aria-label": "Anzahl Nachlegezyklen" });
  const markieren = () => gruppe.querySelectorAll("button").forEach((b) => b.setAttribute("aria-pressed", String(+b.dataset.n === e.zyklen)));
  gruppe.append(...zahlen.map((n) => h("button", { type: "button", "data-n": n, "aria-pressed": String(n === e.zyklen), onclick: () => { e.zyklen = n; markieren(); } }, String(n))));
  const knopf = h("button", { klasse: "haupt", disabled: !d.startbar, onclick: async () => {
    if (!confirm(`Einmessen mit ${e.zyklen} Nachlegezyklen starten?\n\nDie Klappe geht auf 100 % und bleibt dort bis zum letzten Nachlegen.`)) return;
    knopf.disabled = true;
    try {
      const neu = await api("api/einmessen/start", { zyklen: e.zyklen, push: !!e.push, notiz: e.notiz.trim() });
      e.notiz = ""; toast("Aufzeichnung läuft. Jetzt anzünden."); einmessenZeichnen(neu);
    } catch (f) { melden(f); knopf.disabled = !d.startbar; }
  } }, "Aufzeichnung starten");
  return h("div", { klasse: "karte" }, h("h2", {}, "Neue Aufzeichnung"),
    h("ol", { klasse: "schritte" },
      h("li", {}, "Starte die Aufzeichnung und zünde dann an. Die Klappe steht auf 100 %."),
      h("li", {}, "Regle von Hand an den Ofenklappen, bis du zum letzten Mal nachgelegt hast."),
      h("li", {}, "Danach übernimmt die Automatik. Die Aufzeichnung läuft still weiter, bis der Ofen kalt ist.")),
    h("p", { klasse: "warnung" }, "Übertemperatur meldet die App beim Einmessen nur, sie drosselt nicht. Behalte den Ofen im Blick."),
    h("div", { stil: "margin-top:14px" }, h("div", { klasse: "etikett" }, "Nachlegezyklen"), gruppe),
    h("div", { stil: "margin-top:14px" }, jaNein(e, "push", "Push-Nachrichten beim Einmessen", "Meldet Start, Feuer, Nachlegen und Ende. Übertemperatur kommt über die eigene Nachricht „Übertemperatur“.", () => {})),
    !d.push_geraet && h("p", { klasse: "leise", stil: "margin-top:6px" }, "Noch kein Gerät für Nachrichten gewählt. ",
      h("button", { klasse: "textknopf", onclick: () => gehe("benachrichtigungen") }, "Zu den Benachrichtigungen")),
    h("div", { klasse: "angaben", stil: "margin-top:14px" },
      angabe("Notiz", h("input", { type: "text", maxLength: 80, value: e.notiz, placeholder: "z. B. Buche, 2 kg", "aria-label": "Notiz zur Aufzeichnung", oninput: (x) => { e.notiz = x.target.value; } }))),
    h("p", { stil: "margin-top:14px" }, knopf),
    !d.startbar && d.startbar_grund && h("p", { klasse: "warnung" }, d.startbar_grund));
}
async function einmessenListeAktion(pfad, text) {
  try { const d = await api(pfad, {}); toast(text); einmessenZeichnen(d); } catch (f) { melden(f); }
}
function einmessenListeKarte(d) {
  const laufId = d.laeuft ? d.laeuft.id : null;
  const zeile = (k) => {
    const laeuft = k.id === laufId;
    const pfad = `api/einmessen/${encodeURIComponent(k.id)}`;
    return h("div", { klasse: "einmess-zeile" },
      h("div", { klasse: "titelzeile" }, h("b", {}, uhr(k.start)),
        laeuft && h("span", { klasse: "chip eigen" }, "läuft"),
        k.massgeblich && h("span", { klasse: "chip massgeblich" }, "maßgeblich"),
        k.punkte_bearbeitet && h("span", { klasse: "chip" }, "Punkte bearbeitet")),
      k.notiz && h("div", { klasse: "notiz" }, k.notiz),
      h("div", { klasse: "leise" }, [`${k.nachgelegt} von ${k.n} nachgelegt`, k.ende_text].filter(Boolean).join(" · ")),
      h("div", { klasse: "aktionen" },
        h("button", { klasse: "neben klein", onclick: () => einmessenOeffnen(k.id) }, "Öffnen"),
        !laeuft && h("button", { klasse: "neben klein wahl", "aria-pressed": String(!!k.massgeblich), disabled: !!k.massgeblich,
          title: k.massgeblich ? "Diese Aufzeichnung ist maßgeblich" : "Diese Aufzeichnung maßgeblich machen",
          onclick: () => einmessenListeAktion(`${pfad}/massgeblich`, "Diese Aufzeichnung ist jetzt maßgeblich.") }, "Maßgeblich"),
        !laeuft && h("button", { klasse: "textknopf", onclick: () => {
          if (confirm(`Aufzeichnung vom ${uhr(k.start)} löschen? Das kann nicht rückgängig gemacht werden.`)) einmessenListeAktion(`${pfad}/loeschen`, "Aufzeichnung gelöscht.");
        } }, "Löschen")));
  };
  return h("div", { klasse: "karte" }, h("h2", {}, "Aufzeichnungen"),
    d.liste.length === 0 ? h("p", { klasse: "leise" }, "Noch keine Aufzeichnung. Die erste startest du oben.")
      : [h("p", { klasse: "leise" }, "Die Vorschläge der maßgeblichen Aufzeichnung gelten als Grundlage. Genau eine ist maßgeblich."), ...d.liste.map(zeile)]);
}
async function einmessenZeichnen(daten) {
  const d = daten || await api("api/einmessen");
  if (seite !== "einmessen" || einmessenOffen !== null) return;
  einmessenStand = Date.now(); einmessenAngezeigt = { laeuft: !!d.laeuft, modus };
  zeige(h("div", { klasse: "kopf" }, h("h1", {}, "Einmessen"),
      h("p", { klasse: "leise" }, "Du regelst einen Abbrand von Hand, die App zeichnet auf. Aus den Punkten im Verlauf schlägt sie Parameter für deinen Ofen vor.")),
    d.laeuft ? einmessenLaufKarte(d.laeuft) : einmessenNeuKarte(d),
    einmessenListeKarte(d));
}
// Im Takt der Statusabfrage: die Übersicht alle ~10 s neu (auch für startbar), sofort bei Start, Ende oder Moduswechsel. Nie mitten in einer Eingabe.
function einmessenAuffrischen(s) {
  if (einmessenOffen !== null || !einmessenAngezeigt) return;
  const wechsel = einmessenAngezeigt.laeuft !== !!s.einmessen || einmessenAngezeigt.modus !== s.modus;
  if (!wechsel && Date.now() - einmessenStand < 9500) return;
  const f = document.activeElement;
  if (f && inhalt.contains(f) && (f.tagName === "INPUT" || f.tagName === "TEXTAREA")) return;
  einmessenZeichnen().catch(() => { /* nächster Versuch im nächsten Takt */ });
}
async function einmessenOeffnen(id) {
  einmessenOffen = id;
  try { const d = await api(`api/einmessen/${encodeURIComponent(id)}`); einmessenDetail(d); }
  catch (f) { einmessenOffen = null; melden(f); }
}
function einmessenDetail(d, behalten = {}) {
  const k = d.kopf, v = d.verlauf, arten = d.punktarten || [], ereignisse = d.ereignisse || [];
  if (seite !== "einmessen" || String(einmessenOffen) !== String(k.id)) return;
  const pfad = `api/einmessen/${encodeURIComponent(k.id)}`;
  const st = { punkte: behalten.punkte || (d.punkte || []).map((p) => ({ ...p })), geaendert: !!behalten.punkte, gewaehlt: null,
    art: arten.some((a) => a.art === behalten.art) ? behalten.art : (arten[0] ? arten[0].art : null), aus: behalten.aus || new Set(), evOffen: !!behalten.evOffen };
  const artName = (a) => (arten.find((x) => x.art === a) || {}).name || a;
  const feldTitel = (f) => ((d.vorschlaege || []).find((x) => x.feld === f) || {}).titel || f;
  const tAm = (z) => { const i = naechsterIndex(v.zeit, z); return i < 0 ? null : v.t[i]; };
  const punktText = (p) => { const t = tAm(p.zeit); return t === null || t === undefined ? artName(p.art) : `${artName(p.art)} ${zahl(t)} °C`; };
  const merken = () => ({ art: st.art, aus: st.aus, evOffen: st.evOffen, ...(st.geaendert ? { punkte: st.punkte } : {}) });
  const laden = async () => einmessenDetail(await api(pfad), merken());
  const zurueck = () => {
    if (st.geaendert && !confirm("Die geänderten Punkte sind noch nicht gespeichert. Trotzdem zurück?")) return;
    einmessenOffen = null; einmessenGeaendert = false; einmessenZeichnen().catch(melden);
  };
  const aendern = (ergebnis) => { st.punkte = ergebnis.punkte; st.gewaehlt = ergebnis.punkt; st.geaendert = true; neu(); };
  const klemmen = (z) => zeitKlemmen(z, k.start, k.ende || v.zeit[v.zeit.length - 1] || k.start);
  const setzen = (zeit) => { if (!st.art) return; const z = klemmen(zeit); aendern(punktSetzen(st.punkte, st.art, z, zyklusAus(ereignisse, z))); };
  const verschieben = (p, zeit) => { const z = klemmen(zeit); aendern(punktVerschieben(st.punkte, p, z, zyklusAus(ereignisse, z))); };
  const laufend = !k.ende;
  const entfernen = () => { st.punkte = punktEntfernen(st.punkte, st.gewaehlt); st.gewaehlt = null; st.geaendert = true; neu(); };
  const speichern = async () => {
    try { const n = await api(`${pfad}/punkte`, { punkte: punkteFuerServer(st.punkte) }); toast("Punkte gespeichert, die Vorschläge sind neu berechnet."); einmessenDetail(n, { art: st.art, aus: st.aus, evOffen: st.evOffen }); }
    catch (f) { melden(f); }
  };
  const zuruecksetzen = async () => {
    if (!confirm("Alle Punkte auf die Vorschläge der App zurücksetzen? Deine Änderungen an den Punkten gehen verloren.")) return;
    try { const n = await api(`${pfad}/punkte_zuruecksetzen`, {}); toast("Vorschläge der App wiederhergestellt."); einmessenDetail(n, { art: st.art, aus: st.aus, evOffen: st.evOffen }); }
    catch (f) { melden(f); }
  };
  const massgeblich = async () => {
    try { await api(`${pfad}/massgeblich`, {}); toast("Diese Aufzeichnung ist jetzt maßgeblich."); await laden(); } catch (f) { melden(f); }
  };
  // Punkte in der Grafik: Antippen wählt, Ziehen verschiebt, Tippen auf freie Fläche setzt die gewählte Art im Zyklus dort.
  const griffe = new Map();     // Punkt → Element in der gezeichneten Grafik
  const zusatz = (g) => {
    griffe.clear();
    const sichtbar = st.punkte.filter((p) => p.zeit >= g.von && p.zeit <= g.bis);
    const lage = sichtbar.map((p) => {
      const xp = g.x(p.zeit), breite = textBreite(punktText(p), "600 11px system-ui, sans-serif") + 8, rechts = xp + breite > g.rechts;
      return { xp, rechts, von: rechts ? xp - breite : xp, bis: rechts ? xp : xp + breite };
    });
    const zeilen = zeilenVerteilen(lage);
    // Anfasser, die sich überdecken würden, stehen übereinander. Am Handy trägt nur der gewählte Punkt seinen Text.
    const stufen = zeilenVerteilen(lage.map(({ xp }) => ({ von: xp - 8, bis: xp + 8 })), 4);
    sichtbar.forEach((p, j) => {
      const { xp, rechts } = lage[j], c = punktFarbe(p.art), aktiv = p === st.gewaehlt, cy = g.unten - 10 - stufen[j] * 20;
      const griff = g.s("g", { class: "punkt-griff" });
      griff.append(g.s("line", { x1: xp, x2: xp, y1: g.oben, y2: g.unten, stroke: "transparent", "stroke-width": 20, "pointer-events": "stroke" }));
      const strich = { x1: xp, x2: xp, y1: g.oben, y2: g.unten, style: `stroke:${c}`, "stroke-width": aktiv ? 3.2 : 2 };
      if (p.auto) strich["stroke-dasharray"] = "6 4";
      griff.append(g.s("line", strich));
      griff.append(g.s("circle", { cx: xp, cy, r: aktiv ? 9 : 7, class: "wertpunkt", style: `fill:${c}` }));
      griff.append(g.s("text", { x: rechts ? xp - 5 : xp + 5, y: g.oben + 11 + (g.schmal ? 0 : zeilen[j] * 13), visibility: g.schmal && !aktiv ? "hidden" : "visible", "text-anchor": rechts ? "end" : "start", class: "punkt-text" }, punktText(p)));
      griffe.set(p, { el: griff, xp, cy });
      g.ebene.append(griff);
    });
  };
  // Der nächste Punkt unter Finger oder Zeiger. Am runden Anfasser unten ist die Fläche für den Finger größer.
  const griffAm = (g, px, py, ziel, finger) => {
    const el = ziel.closest ? ziel.closest(".punkt-griff") : null, text = ziel.tagName === "text";
    let p = null, naechster = Infinity;
    for (const [q, e] of griffe) {
      if (text && e.el === el) { p = q; break; }
      const am = Math.hypot(e.xp - px, e.cy - py), seitlich = Math.abs(e.xp - px);
      // Der Anfasser geht vor, sonst zählt der Strich.
      const a = am <= (finger ? 22 : 11) ? am - 100 : seitlich <= (finger ? 12 : 10) ? seitlich : Infinity;
      if (a < naechster) { p = q; naechster = a; }
    }
    if (!p) return null;
    const { el: griff, xp: start } = griffe.get(p), beschriftung = griff.querySelector("text"), sichtbar = beschriftung.getAttribute("visibility");
    // Der Text klappt am rechten Rand auf die andere Seite des Strichs.
    const beschriften = (z) => {
      const t = punktText({ ...p, zeit: z }), rechts = g.x(z) + textBreite(t, "600 11px system-ui, sans-serif") + 8 > g.rechts;
      beschriftung.textContent = t; beschriftung.setAttribute("x", start + (rechts ? -5 : 5)); beschriftung.setAttribute("text-anchor", rechts ? "end" : "start");
    };
    return { zeit: p.zeit,
      ziehen: (z) => { griff.setAttribute("transform", `translate(${(g.x(z) - start).toFixed(1)} 0)`); beschriftung.setAttribute("visibility", "visible"); beschriften(z); },
      fertig: (z) => verschieben(p, z),
      antippen: () => { st.gewaehlt = p; st.art = p.art; neu(); },
      abbruch: () => { griff.removeAttribute("transform"); beschriftung.setAttribute("visibility", sichtbar); beschriften(p.zeit); } };
  };
  const bezug = (z) => `${dauer(Math.max(0, z - k.start))} nach dem Start`;
  let bild = null;              // bleibt über alle Änderungen dieselbe Grafik, damit nichts springt
  const vorschlagZeile = (x) => h("div", { klasse: "vorschlag-zeile" },
    h("div", {}, h("b", {}, x.titel),
      h("div", { klasse: "wechsel" }, `bisher ${wertText(x.alt)}${x.einheit ? " " + x.einheit : ""} → neu `, h("b", {}, `${wertText(x.wert)}${x.einheit ? " " + x.einheit : ""}`)),
      x.begruendung && h("div", { klasse: /achtung/i.test(x.begruendung) ? "warnung" : "leise" }, x.begruendung),
      x.gleich && h("div", { klasse: "leise" }, "Entspricht schon dem eingestellten Wert.")),
    h("button", { klasse: "neben", disabled: laufend || !!x.gleich || x.wert === null || x.wert === undefined, title: laufend ? "Erst nach dem Ende der Aufzeichnung" : null, onclick: async (e) => {
      const b = e.currentTarget; b.disabled = true;
      try { const r = await api(`${pfad}/uebernehmen`, { feld: x.feld }); toast(`${r.titel || x.titel} auf ${wertText(r.wert)}${x.einheit ? " " + x.einheit : ""} gesetzt`); await laden(); }
      catch (f) { melden(f); b.disabled = false; }
    } }, "Übernehmen"));
  const neu = () => {
    einmessenGeaendert = st.geaendert;
    const da = REIHEN.filter((r) => EINMESS_REIHEN.includes(r.k) && reiheDa(v, r)).map((r) => (r.k === "klappe" ? { ...r, name: "Klappe" } : r));
    const optionen = { reihen: da.filter((r) => !st.aus.has(r.k)), tuer: true, zusatz, griff: griffAm, tipp: setzen, bezug,
      marker: ereignisse.map((e) => ({ zeit: e.zeit, text: ereignisKurz(e), titel: `${uhrzeit(e.zeit)} ${e.text || e.art}` })) };
    const fokus = bild && bild.contains(document.activeElement) ? document.activeElement : null;
    if (bild) bild.setzen(v, optionen); else bild = grafik(v, optionen);
    const pa = arten.find((a) => a.art === st.art);
    const anzahl = (a) => st.punkte.filter((p) => p.art === a).length;
    const tuerDa = (v.tuer || []).includes(1);
    const legende = h("div", { klasse: "legende", role: "group", "aria-label": "Linien ein- und ausblenden" },
      reihenSchalter(da, (r) => !st.aus.has(r.k), (r) => { if (st.aus.has(r.k)) st.aus.delete(r.k); else st.aus.add(r.k); neu(); }),
      tuerDa && h("span", { klasse: "schluessel" }, h("i", { klasse: "tuer" }), "Tür offen"), h("span", { klasse: "schluessel" }, "Gestrichelt: Ereignis oder Vorschlag der App"));
    const g = st.gewaehlt;
    zeige(h("div", { klasse: "kopf" },
        h("p", {}, h("button", { klasse: "textknopf", onclick: zurueck }, "← Alle Aufzeichnungen")),
        h("h1", { stil: "margin-top:6px" }, `Aufzeichnung vom ${uhr(k.start)}`),
        h("p", { klasse: "leise" }, [k.notiz, `${k.nachgelegt} von ${k.n} nachgelegt`, k.ende_text].filter(Boolean).join(" · "), " ",
          k.massgeblich && h("span", { klasse: "chip massgeblich" }, "maßgeblich"))),
      !k.ende && h("div", { klasse: "karte auffaellig", stil: "--farbe:var(--nachlegen)" }, h("p", {}, "Die Aufzeichnung läuft noch. Neu laden zeigt den aktuellen Stand."),
        h("p", { stil: "margin-top:8px" }, h("button", { klasse: "neben", onclick: () => laden().catch(melden) }, "Neu laden"))),
      h("div", { klasse: "karte verlauf-karte" }, h("h2", {}, "Punkte im Verlauf"),
        arten.length > 0 && h("div", { klasse: "punktwahl", role: "group", "aria-label": "Punktart wählen" },
          arten.map((a) => h("button", { type: "button", stil: `--c:${punktFarbe(a.art)}`, "aria-pressed": String(a.art === st.art),
            onclick: () => { st.art = a.art; if (st.gewaehlt && st.gewaehlt.art !== a.art) st.gewaehlt = null; neu(); } }, h("i", {}), a.name, h("span", { klasse: "leise" }, ` ${anzahl(a.art)}`)))),
        pa && h("p", { klasse: "leise", stil: "margin-top:8px" }, pa.hilfe, pa.felder && pa.felder.length ? ` Bestimmt: ${(pa.feld_titel && pa.feld_titel.length ? pa.feld_titel : pa.felder.map(feldTitel)).join(", ")}.` : ""),
        pa && h("p", { klasse: "leise", stil: "margin-top:4px" }, `Tippe in die Grafik, um „${pa.name}“ im Zyklus dort zu setzen. Einen Punkt ziehst du zur Seite, antippen wählt ihn. Wischst du daneben, liest du nur die Werte ab.`),
        h("div", { stil: "margin-top:10px" }, bild), legende,
        g && h("div", { klasse: "punkt-wahl-info" },
          h("span", {}, h("b", {}, artName(g.art)), ` · Zyklus ${g.zyklus} · ${uhrzeit(g.zeit)} Uhr · ${zahl(tAm(g.zeit))} °C`, g.auto ? " · Vorschlag der App" : ""),
          h("button", { klasse: "neben klein", onclick: entfernen }, "Entfernen")),
        st.geaendert && h("p", { klasse: "warnung" }, "Noch nicht gespeichert. Die Vorschläge unten gelten erst nach dem Speichern."),
        h("div", { klasse: "knopfzeile" }, h("button", { klasse: "haupt", disabled: laufend || !st.geaendert, onclick: speichern }, "Punkte speichern"),
          h("button", { klasse: "neben", disabled: laufend, onclick: zuruecksetzen }, "Vorschläge der App wiederherstellen")),
        laufend && h("p", { klasse: "leise", stil: "margin-top:6px" }, "Speichern, Wiederherstellen und Übernehmen erst nach dem Ende der Aufzeichnung.")),
      h("div", { klasse: "karte" }, h("h2", {}, "Vorschläge für die Parameter"),
        !k.massgeblich && h("div", { klasse: "vorschlagbox" }, h("p", { klasse: "leise" }, "Diese Aufzeichnung ist nicht maßgeblich. Du kannst ihre Vorschläge trotzdem übernehmen."),
          h("button", { klasse: "neben klein", onclick: massgeblich }, "Maßgeblich machen")),
        laufend && h("p", { klasse: "warnung" }, "Übernehmen erst nach dem Ende der Aufzeichnung."),
        (d.vorschlaege || []).length > 0 ? d.vorschlaege.map(vorschlagZeile) : h("p", { klasse: "leise" }, "Noch keine Vorschläge. Setze Punkte und speichere sie.")),
      ereignisse.length > 0 && h("details", { klasse: "karte", open: st.evOffen, ontoggle: (e) => { st.evOffen = e.target.open; } }, h("summary", {}, `Ereignisse (${ereignisse.length})`),
        ereignisse.map((e) => h("div", { klasse: "meldung" }, h("time", {}, uhrzeit(e.zeit)), e.zyklus ? `Zyklus ${e.zyklus} · ` : "", e.text || e.art))));
    if (fokus) fokus.focus({ preventScroll: true });
  };
  neu();
}

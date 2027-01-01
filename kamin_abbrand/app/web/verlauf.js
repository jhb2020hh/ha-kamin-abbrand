"use strict";
// Teil der Oberfläche, wird vor app.js geladen und nutzt dessen Helfer (h, farbe, zahl, dauer, api) erst beim Zeichnen.
// ---- Verlauf: reine Hilfsfunktionen (ohne DOM) ----
// feld: das Teilbild mit eigener Achse. zu: Der Wert steht in der Ablesung klein unter dieser Reihe.
// stufe: gilt bis zum nächsten Punkt, dazwischen wird nicht schräg verbunden.
const REIHEN = [
  { k: "t", name: "Abgas", einheit: "°C", farbe: "--reihe-abgas", feld: "t", breite: 2.2, flaeche: true },
  { k: "ziel", name: "Ziel", einheit: "°C", farbe: "--reihe-abgas", feld: "t", breite: 1.5, strich: "6 4", stufe: true, zu: "t" },
  { k: "twt", name: "Wärmetauscher", einheit: "°C", farbe: "--reihe-twt", feld: "t", breite: 2, stellen: 1 },
  { k: "klappe", name: "Klappe Soll", kurz: "Klappe", einheit: "%", farbe: "--reihe-klappe", feld: "k", breite: 2, flaeche: true, stufe: true },
  { k: "klappe_ist", name: "Klappe Ist", kurz: "Ist", einheit: "%", farbe: "--reihe-klappe", feld: "k", breite: 1.5, strich: "3 3", zu: "klappe" },
  { k: "pumpe", name: "Pumpe", einheit: "%", farbe: "--reihe-pumpe", feld: "k", breite: 1.8 },
  { k: "leistung", name: "Wärmeleistung", einheit: "kW", farbe: "--reihe-leistung", feld: "kw", breite: 2, stellen: 1, flaeche: true },
  { k: "zug", name: "Kaminzug", einheit: "Pa", farbe: "--reihe-zug", feld: "zug", breite: 2, stellen: 1, flaeche: true },
];
// hoehe: [schmal, breit] in Pixeln. spanne: mindestens gezeigter Höchstwert.
const GRAFIK_FELDER = [
  { k: "t", titel: () => "Temperatur", einheit: "°C", spanne: 100, hoehe: [196, 240], marken: 5 },
  { k: "k", titel: (an) => [an.some((r) => r.k !== "pumpe") && "Klappe", an.some((r) => r.k === "pumpe") && "Pumpe"].filter(Boolean).join(" und "),
    einheit: "%", fest: { von: 0, bis: 100, schritt: 50 }, hoehe: [92, 116] },
  { k: "kw", titel: () => "Wärmeleistung", einheit: "kW", spanne: 4, hoehe: [62, 80], marken: 2 },
  { k: "zug", titel: () => "Kaminzug", einheit: "Pa", spanne: 10, hoehe: [62, 80], marken: 2 },
];
// Überlagerte Darstellung: je Gruppe eine eigene Skala in dieser Reihenfolge, die erste gezeigte steht links.
const UEBERLAGERT_HOEHE = [300, 420];      // [schmal, breit]
const ACHSEN = [
  { k: "t", einheit: "°C" },
  { k: "twt", einheit: "°C" },
  { k: "k", einheit: "%" },
  { k: "kw", einheit: "kW" },
  { k: "zug", einheit: "Pa" },
];
const achseVon = (r) => r.k === "twt" ? "twt" : r.feld;     // Der Wärmetauscher hat hier eine eigene Skala.
const reihenWerte = (d, k) => ((d && d[k]) || []).filter((v) => v !== null && v !== undefined);
const reiheDa = (d, r) => ((d && d[r.k]) || []).some((v) => v !== null && v !== undefined);
// Index der Zeit, die z am nächsten liegt (Binärsuche, die Abstände dürfen ungleich sein). -1 ohne Zeiten.
function naechsterIndex(zeiten, z) {
  if (!zeiten || zeiten.length === 0) return -1;
  let a = 0, b = zeiten.length - 1;
  while (b - a > 1) { const m = (a + b) >> 1; if (zeiten[m] <= z) a = m; else b = m; }
  return Math.abs(zeiten[a] - z) <= Math.abs(zeiten[b] - z) ? a : b;
}
// Achse mit runden Werten: etwa `anzahl` Schritte zwischen von und bis, beide Enden auf einer Marke.
function achseRund(min, max, anzahl) {
  const roh = Math.max(max - min, 1e-9) / anzahl, zehner = 10 ** Math.floor(Math.log10(roh));
  const schritt = [1, 2, 5, 10].map((f) => f * zehner).find((s) => s >= roh * 0.999);
  return { von: Math.floor(min / schritt + 1e-9) * schritt, bis: Math.ceil(max / schritt - 1e-9) * schritt, schritt };
}
// Skalenbereich einer Gruppe in der überlagerten Darstellung, aus den Werten im Zeitraum.
function skalaBereich(k, werte) {
  if (k === "k") return { von: 0, bis: 100, schritt: 25 };
  // Nicht Math.min(...werte): Die Liste darf beliebig lang sein.
  const tief = werte.reduce((a, b) => Math.min(a, b), Infinity), hoch = werte.reduce((a, b) => Math.max(a, b), -Infinity);
  if (k === "twt") {      // nicht ab 0, mindestens 20 K, sonst wird aus Rauschen ein Gebirge
    if (!werte.length) return achseRund(20, 40, 5);
    const mitte = (tief + hoch) / 2;
    return hoch - tief < 20 ? achseRund(mitte - 10, mitte + 10, 5) : achseRund(tief, hoch, 5);
  }
  const [spanne, anzahl] = { t: [100, 6], kw: [4, 4], zug: [10, 5] }[k];
  return achseRund(Math.min(0, tief), Math.max(spanne, hoch), anzahl);
}
const ZEIT_SCHRITTE = [1, 2, 5, 10, 15, 30, 60, 120, 180, 240, 360, 720, 1440, 2880, 7200, 10080].map((m) => m * 60);
const zeitSchritt = (von, bis, anzahl) => ZEIT_SCHRITTE.find((s) => (bis - von) / s <= anzahl) || ZEIT_SCHRITTE[ZEIT_SCHRITTE.length - 1];
// Zeitmarken auf vollen Minuten oder Stunden der Ortszeit, höchstens etwa `anzahl` Stück.
function zeitMarken(von, bis, anzahl) {
  const schritt = zeitSchritt(von, bis, anzahl), marken = [];
  if (schritt < 3600) {
    const versatz = new Date(von * 1000).getTimezoneOffset() * 60;
    for (let z = Math.ceil((von - versatz) / schritt) * schritt + versatz; z <= bis; z += schritt) marken.push(z);
    return marken;
  }
  // Ab einer Stunde nach dem Kalender, damit die Marken auch über die Zeitumstellung auf runden Uhrzeiten bleiben.
  const start = new Date(von * 1000), tage = Math.max(1, schritt / 86400), stunde = Math.min(schritt / 3600, 24);
  for (let t = 0; ; t++) {
    const tag = new Date(start.getFullYear(), start.getMonth(), start.getDate() + t);
    if (tag.getTime() / 1000 > bis) return marken;
    // Mehrtagesschritte zählen ab einem festen Tag, sonst springen die Marken beim Nachführen.
    if (Date.UTC(tag.getFullYear(), tag.getMonth(), tag.getDate()) / 86400000 % tage) continue;
    for (let s = 0; s < 24; s += stunde) {
      const z = new Date(tag.getFullYear(), tag.getMonth(), tag.getDate(), s).getTime() / 1000;
      if (z >= von && z <= bis && z > (marken[marken.length - 1] || 0)) marken.push(z);
    }
  }
}
// Zusammenhängende Abschnitte gleicher Phase: [{phase, von, bis}]. Jeder reicht bis zum Beginn des nächsten.
function phasenAbschnitte(zeiten, phasen) {
  const teile = [], n = zeiten.length;
  for (let i = 0; i < n; i++) {
    const letzter = teile[teile.length - 1], p = (phasen || [])[i] || null;
    if (letzter && letzter.phase === p) { letzter.bis = zeiten[i]; continue; }
    if (letzter) letzter.bis = zeiten[i];
    teile.push({ phase: p, von: zeiten[i], bis: zeiten[i] });
  }
  return teile.filter((t) => t.phase !== null);
}
// Schwarz oder Weiß auf einer Farbe (#rrggbb), je nachdem, was den größeren Kontrast hat (immer mindestens 4,5:1).
function schriftAuf(hex) {
  const m = /^#([0-9a-f]{2})([0-9a-f]{2})([0-9a-f]{2})$/i.exec(hex);
  if (!m) return "#fff";
  const [r, g, b] = m.slice(1).map((w) => { const c = parseInt(w, 16) / 255; return c <= 0.03928 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4; });
  return 1.05 / (0.2126 * r + 0.7152 * g + 0.0722 * b + 0.05) >= 4.5 ? "#fff" : "#000";
}
// ---- Ereignisse: Türöffnungen [von, bis] und Auflagen {zeit, art} ----
const auflageName = (a) => a.art === "nachlegen" ? "Nachgelegt" : a.art === "briketts" ? "Briketts" : "Auflage";
const tuerText = ([von, bis]) => { const s = Math.max(1, Math.round(bis - von)); return `Tür offen ${s < 90 ? `${s} s` : `${Math.round(s / 60)} min`}`; };
// Was zum Messpunkt i gehört: auch eine Öffnung von wenigen Sekunden zwischen zwei Punkten. toleranz (in Sekunden)
// ist die Treffbreite auf dem Bildschirm: Mit dem Finger trifft niemand einen einzelnen Punkt.
function ereignisTexte(zeiten, i, tueren, auflagen, toleranz = 0) {
  const z = zeiten[i], bei = (e) => naechsterIndex(zeiten, e) === i || Math.abs(e - z) <= toleranz;
  return [...(tueren || []).filter((t) => bei(t[0]) || (z >= t[0] - toleranz && z <= t[1] + toleranz)).map(tuerText),
    ...(auflagen || []).filter((a) => bei(a.zeit)).map(auflageName)];
}
const uhrKurz = (z) => new Date(z * 1000).toLocaleTimeString("de-DE", { hour: "2-digit", minute: "2-digit" });
const datumKurz = (z) => new Date(z * 1000).toLocaleDateString("de-DE", { day: "2-digit", month: "2-digit" });
const tagUhr = (z) => `${["So", "Mo", "Di", "Mi", "Do", "Fr", "Sa"][new Date(z * 1000).getDay()]} ${datumKurz(z)} ${uhrKurz(z)}`;
// Beschriftung der Zeitachse: ab Tagesschritten das Datum, sonst die Uhrzeit, um Mitternacht bei mehr als einem Tag das Datum.
function zeitText(z, schritt, spanne) {
  const d = new Date(z * 1000);
  return schritt >= 86400 || (spanne > 86401 && !d.getHours() && !d.getMinutes()) ? datumKurz(z) : uhrKurz(z);
}
// Bei langen Zeiträumen fallen viele Ereignisse auf eine Stelle: dann nur noch zählen.
function ereignisseKurz(texte) {
  if (texte.length <= 2) return texte;
  const zahlen = new Map();
  for (const t of texte) { const n = t.startsWith("Tür") ? "Tür offen" : t; zahlen.set(n, (zahlen.get(n) || 0) + 1); }
  return [...zahlen].map(([n, anzahl]) => `${anzahl}× ${n}`);
}

// ---- Grafik ------------------------------------------------------------
const GRAFIK_HALTEN_MS = 350;       // So lange ruhig halten führt das Fadenkreuz auch ohne Wischen.
const GRAFIK_NACHLAUF_MS = 1800;    // So lange bleibt der Wert nach dem Loslassen stehen.
let grafikNr = 0;
let grafikOffen = null;             // zuletzt gebaute Grafik, für den Wechsel zwischen hell und dunkel
matchMedia("(prefers-color-scheme: dark)").addEventListener("change", () => { if (grafikOffen && grafikOffen.isConnected) grafikOffen.neuZeichnen(); });
let grafikMass = null;
function textBreite(text, schrift) {
  grafikMass = grafikMass || document.createElement("canvas").getContext("2d");
  grafikMass.font = schrift;
  return grafikMass.measureText(text).width;
}
/* Ablesezeile und Grafik in echten Pixeln. Liefert ein Element mit setzen(daten, optionen), melden(text), neuZeichnen().
   Optionen (alle frei): reihen; von/bis als Zeitraum statt des Datenbereichs; tuer (Band aus d.tuer); leer (Hinweis ohne Daten);
   tueren [[von, bis]] als Band und auflagen [{zeit, art}] als Linie mit Dreieck;
   bezug(zeit, istLetzter) → Text neben der Uhrzeit; marker [{zeit, text, titel}]; zusatz(g) zeichnet eigene Ebenen;
   tipp(zeit) beim Antippen einer freien Stelle (oder Eingabetaste); griff(g, x, y, ziel, finger) → null oder
   {zeit, ziehen(zeit), fertig(zeit), antippen(), abbruch()};
   ueberlagert: alle Reihen in einem Feld, je Gruppe eine Skala (ACHSEN). */
function grafik(daten, optionen = {}) {
  const NS = "http://www.w3.org/2000/svg", nr = ++grafikNr;
  const s = (tag, a, text) => { const e = document.createElementNS(NS, tag); for (const k in a) e.setAttribute(k, a[k]); if (text !== undefined) e.textContent = text; return e; };
  let d = daten || {}, o = optionen;
  let breite = 0, bild = null;              // bild: Maße und Elemente der gezeichneten Grafik
  let wahl = null;                          // gewählte Zeit, null = neuester Wert
  let achseWahl = null;                     // schmal und überlagert: Gruppe der rechten Achse
  try { achseWahl = localStorage.getItem(VERLAUF_ACHSE_KEY); } catch (_) { /* Speicher gesperrt */ }
  let finger = null, wartend = null, takt = 0, zeigerX = 0, uhrHalten = 0, uhrNachlauf = 0, uhrSprache = 0;

  const aUhr = h("b", { klasse: "ablese-uhr" }), aBezug = h("span", { klasse: "ablese-bezug" });
  const aPunkt = h("i", {}), aName = h("span", {}), aPhase = h("span", { klasse: "ablese-phase" }, aPunkt, aName);
  const aFelder = h("div", { klasse: "ablese-felder" });
  const ablese = h("div", { klasse: "ablese", "aria-hidden": "true" }, h("div", { klasse: "ablese-kopf" }, aUhr, aBezug, aPhase), aFelder);
  const buehne = h("div", { klasse: "grafik-buehne", tabindex: "0", role: "slider", "aria-orientation": "horizontal", "aria-valuemin": "0" });
  const hinweis = h("p", { klasse: "grafik-hinweis leise" });
  const rahmen = h("div", { klasse: "grafik" }, ablese, buehne, hinweis);

  const zeiten = () => d.zeit || [];
  const aktiveReihen = () => (o.reihen || REIHEN).filter((r) => reiheDa(d, r));
  const schmal = () => (breite || innerWidth - 60) < 560;
  const aufbau = () => {
    const an = aktiveReihen(), sch = schmal() ? 0 : 1, tuer = (!!o.tuer && (d.tuer || []).includes(1)) || (o.tueren || []).length > 0;
    let y = 22 + (tuer ? 9 : 0);
    if (o.ueberlagert) {
      const oben = y + 24, unten = oben + UEBERLAGERT_HOEHE[sch];
      const felder = ACHSEN.map((f) => ({ ...f, oben, unten, reihen: an.filter((r) => achseVon(r) === f.k) })).filter((f) => f.reihen.length);
      const rechte = felder.slice(1);
      // Schmal passt nur eine rechte Achse. Eine gemerkte, gerade nicht mögliche Wahl bleibt gemerkt.
      const gewaehlt = sch ? null : rechte.find((f) => f.k === achseWahl) || rechte[0];
      const achsen = sch ? rechte : rechte.filter((f) => f === gewaehlt);
      return { an, felder, achsen, gewaehlt, tuer, plotUnten: unten, gesamt: unten + 26, rand: achsen.length ? achsen.length * 36 + 4 : 10 };
    }
    const felder = GRAFIK_FELDER.filter((f) => an.some((r) => r.feld === f.k)).map((f) => {
      const oben = y + 24, hoehe = f.hoehe[sch]; y = oben + hoehe;
      return { ...f, oben, unten: y, reihen: an.filter((r) => r.feld === f.k) };
    });
    return { an, felder, tuer, plotUnten: y, gesamt: y + 26, rand: 10 };
  };
  const hinweisText = () => {
    const n = zeiten().length;
    if (n === 0) return o.leer || "Für diesen Zeitraum liegen noch keine Daten vor.";
    if (aktiveReihen().length === 0) return REIHEN.some((r) => reiheDa(d, r)) ? "Alle Linien sind ausgeblendet. Tippe unten auf einen Namen, um sie zu zeigen." : "In diesem Zeitraum gibt es keine Messwerte.";
    if (n === 1) return `In diesem Zeitraum gibt es erst einen Messwert von ${uhrKurz(zeiten()[0])} Uhr.`;
    return "";
  };

  // ---- Ablesezeile ----
  let ableseFelder = [];
  const achseNehmen = (k) => {
    achseWahl = k;
    try { localStorage.setItem(VERLAUF_ACHSE_KEY, k); } catch (_) { /* Speicher gesperrt */ }
    zeichnen();
  };
  const ableseBauen = ({ an, felder, gewaehlt }) => {
    const fokus = aFelder.contains(document.activeElement) ? document.activeElement.dataset.k : null;
    const haupt = an.filter((r) => !an.some((q) => q.k === r.zu));
    ableseFelder = haupt.map((r) => ({ r, unter: an.find((q) => q.zu === r.k), wert: h("span", {}), klein: h("div", { klasse: "ablese-unter" }) }));
    aFelder.classList.toggle("vier", haupt.length === 4);
    aFelder.replaceChildren(...ableseFelder.map((f) => h("div", { klasse: "ablese-feld", stil: `--c:var(${f.r.farbe})` },
      h("div", { klasse: "ablese-name" }, h("i", { klasse: f.r.strich ? "gestrichelt" : "" }), f.r.kurz && !f.r.zu ? f.r.kurz : f.r.name),
      h("div", { klasse: "ablese-wert" }, f.wert, h("small", {}, f.r.einheit)), f.unter && f.klein)));
    // Schmal wählt Antippen die Gruppe der rechten Achse; die Gruppe links ist immer zu sehen.
    if (!gewaehlt) { ablese.setAttribute("aria-hidden", "true"); return; }
    ablese.removeAttribute("aria-hidden");
    haupt.forEach((r, i) => {
      const el = aFelder.children[i], k = achseVon(r);
      if (k === felder[0].k) return;
      el.classList.add("waehlbar"); el.classList.toggle("gewaehlt", k === gewaehlt.k);
      el.setAttribute("role", "button"); el.setAttribute("tabindex", "0"); el.setAttribute("data-k", r.k);
      el.setAttribute("aria-pressed", String(k === gewaehlt.k)); el.setAttribute("title", "Skala rechts zeigen");
      el.addEventListener("click", () => achseNehmen(k));
      el.addEventListener("keydown", (e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); achseNehmen(k); } });
      if (r.k === fokus) el.focus({ preventScroll: true });
    });
  };
  // Über 24 h steht der Tag dabei. Nur beim gewählten Zeitraum, das Einmessen bleibt wie es ist.
  const lang = () => !!bild && o.von !== undefined && bild.bis - bild.von > 86401;
  const zeitName = (z) => lang() ? tagUhr(z) : uhrKurz(z);
  const ereignisse = (i) => {
    const t = ereignisTexte(zeiten(), i, o.tueren, o.auflagen,
      bild ? 5 * (bild.bis - bild.von) / (bild.rechts - bild.links) : 0);   // 5 px nach beiden Seiten
    return lang() ? ereignisseKurz(t) : t;
  };
  const werteText = (i) => [zeitName(zeiten()[i]), (d.phase || [])[i], ...ereignisse(i), ...aktiveReihen().map((r) => { const v = (d[r.k] || [])[i]; return v === null || v === undefined ? null : `${r.name} ${zahl(v, r.stellen || 0)} ${r.einheit}`; })].filter(Boolean).join(", ");
  const ansagen = () => {
    const i = index();
    if (i < 0) return;
    buehne.setAttribute("aria-valuenow", i); buehne.setAttribute("aria-valuetext", werteText(i));
  };
  // Für Screenreader erst, wenn die Auswahl kurz steht: Sonst liest er jeden überfahrenen Punkt vor.
  const spaeterAnsagen = () => { clearTimeout(uhrSprache); uhrSprache = setTimeout(ansagen, 250); };
  const index = () => wahl === null ? zeiten().length - 1 : naechsterIndex(zeiten(), wahl);
  const zeigen = () => {
    const i = index();
    if (!bild || i < 0) return;
    const z = zeiten()[i], fest = wahl !== null, phase = (d.phase || [])[i], heute = new Date().toDateString() === new Date(z * 1000).toDateString();
    ablese.classList.toggle("aktiv", fest);
    ablese.classList.toggle("lang", lang());
    aUhr.textContent = lang() ? tagUhr(z) : (o.bezug || heute ? "" : new Date(z * 1000).toLocaleDateString("de-DE", { weekday: "short" }) + " ") + uhrKurz(z);
    aBezug.textContent = o.bezug ? o.bezug(z, i === zeiten().length - 1) : "";
    aName.textContent = phase || "–";
    aPunkt.style.background = `var(${PHASE_FARBE[phase] || "--standby"})`;
    for (const f of ableseFelder) {
      f.wert.textContent = zahl((d[f.r.k] || [])[i], f.r.stellen || 0);
      f.klein.textContent = f.unter ? `${f.unter.kurz || f.unter.name} ${zahl((d[f.unter.k] || [])[i], f.unter.stellen || 0)}` : "";
    }
    const px = bild.x(z);
    for (const p of bild.punkte) {
      const v = d[p.r.k][i], da = v !== null && v !== undefined;
      p.el.setAttribute("visibility", da ? "visible" : "hidden");
      if (da) p.el.setAttribute("transform", `translate(${px.toFixed(1)} ${p.y(v).toFixed(1)})`);
    }
    bild.faden.setAttribute("visibility", fest ? "visible" : "hidden");
    const fahnentext = [zeitName(z), ...ereignisse(i)].join(" · ");
    const halb = Math.min(Math.max(23, Math.ceil(textBreite(fahnentext, "600 12px system-ui, sans-serif") / 2) + 7), breite / 2);
    const fx = Math.min(Math.max(px, halb), breite - halb);   // Mitte der Zeitfahne, Marken darunter weichen ihr aus
    for (const m of bild.zeitTexte) m.el.setAttribute("visibility", fest && Math.abs(m.xm - fx) < halb + 19 ? "hidden" : "visible");
    if (fest) {
      bild.linie.setAttribute("transform", `translate(${px.toFixed(1)} 0)`);
      bild.linie.setAttribute("visibility", finger && finger.griff ? "hidden" : "inherit");
      bild.fahne.setAttribute("transform", `translate(${fx.toFixed(1)} 0)`);
      bild.fahnenKasten.setAttribute("x", -halb); bild.fahnenKasten.setAttribute("width", 2 * halb);
      bild.fahnenText.textContent = fahnentext;
    }
  };
  const waehlen = (z) => { wahl = z; zeigen(); spaeterAnsagen(); };
  const loslassen = () => { clearTimeout(uhrNachlauf); if (wahl === null) return; wahl = null; zeigen(); spaeterAnsagen(); };

  // ---- Zeichnen ----
  const zeichnen = () => {
    const text = hinweisText(), a = aufbau();
    rahmen.classList.toggle("ohne-daten", !!text);
    hinweis.textContent = text;
    buehne.style.height = `${a.gesamt}px`;
    bild = null;
    if (text) return;
    ableseBauen(a);
    buehne.setAttribute("aria-valuemax", zeiten().length - 1);
    buehne.setAttribute("aria-label", `Verlauf: ${a.an.map((r) => r.name).join(", ")}. Pfeiltasten wählen den Zeitpunkt.`);
    if (!breite) return;        // Die Breite meldet der ResizeObserver, noch vor dem ersten Bild.
    const zs = zeiten(), n = zs.length, L = 34, R = a.rand;
    const von = o.von === undefined ? zs[0] : Math.min(o.von, zs[n - 1]), bis = Math.max(o.bis === undefined ? zs[n - 1] : o.bis, von + 1);
    const breit = breite - L - R, x = (z) => L + (z - von) / (bis - von) * breit;
    const svg = s("svg", { width: breite, height: a.gesamt, "aria-hidden": "true", focusable: "false" });
    const g = { s, x, von, bis, links: L, rechts: breite - R, oben: a.felder[0].oben, unten: a.plotUnten, ersteUnten: a.felder[0].unten,
      zeitAus: (px) => Math.min(Math.max(von + (px - L) / breit * (bis - von), von), bis), ebene: s("g", {}), schmal: schmal() };
    const clip = `grafik-${nr}`, defs = s("defs", {}), cp = s("clipPath", { id: clip });
    cp.append(s("rect", { x: L - 2, y: 0, width: breit + 4, height: a.gesamt })); defs.append(cp); svg.append(defs);

    // Phasenband mit Namen, wo sie hineinpassen
    const band = s("g", { "clip-path": `url(#${clip})` });
    for (const p of phasenAbschnitte(zs, d.phase)) {
      const x0 = Math.max(x(p.von), L), x1 = Math.min(x(p.bis), breite - R), w = x1 - x0;
      if (w <= 0) continue;
      const name = PHASE_FARBE[p.phase] || "--standby";
      band.append(s("rect", { x: x0, y: 0, width: Math.max(w - 1, 1), height: 20, rx: w > 8 ? 3 : 0, style: `fill:var(${name})` }));
      if (w > 24 && textBreite(p.phase, "600 11px system-ui, sans-serif") + 8 <= w) band.append(s("text", { x: x0 + (w - 1) / 2, y: 14, "text-anchor": "middle", class: "phase-text", fill: schriftAuf(farbe(name)) }, p.phase));
    }
    if (o.tuer && d.tuer) for (let i = 0; i < n; i++) if (d.tuer[i] === 1 && d.tuer[i - 1] !== 1) {
      let j = i; while (j + 1 < n && d.tuer[j + 1] === 1) j++;
      band.append(s("rect", { x: x(zs[i]), y: 23, width: Math.max(x(zs[Math.min(j + 1, n - 1)]) - x(zs[i]), 2), height: 5, style: "fill:var(--tuer)" }));
    }
    for (const [t0, t1] of o.tueren || []) {
      if (t1 < von || t0 > bis) continue;
      const w = Math.max(x(Math.min(t1, bis)) - x(Math.max(t0, von)), 3);       // wenige Sekunden bleiben sichtbar
      const x0 = Math.min(x(Math.max(t0, von)), breite - R - w);
      const r = s("rect", { x: x0.toFixed(1), y: 22, width: w.toFixed(1), height: 7, class: "tuer-band" });
      r.append(s("title", {}, `${tuerText([t0, t1])}, ${uhrKurz(t0)}`));
      band.append(r);
    }
    svg.append(band);

    // Zeitachse
    const anzahl = Math.max(2, Math.floor(breit / 62)), zeitAbstand = zeitSchritt(von, bis, anzahl);
    const zeitTexte = [];
    for (const z of zeitMarken(von, bis, anzahl)) {
      const xm = x(z), text = zeitText(z, zeitAbstand, bis - von);
      for (const f of o.ueberlagert ? a.felder.slice(0, 1) : a.felder) svg.append(s("line", { x1: xm, x2: xm, y1: f.oben, y2: f.unten, class: "gitter" }));
      if (xm > L + 12 && xm < breite - (text.includes(":") ? 16 : 19)) { const el = s("text", { x: xm, y: a.plotUnten + 18, "text-anchor": "middle" }, text); zeitTexte.push({ xm, el }); svg.append(el); }
    }

    const linien = s("g", { "clip-path": `url(#${clip})` }), punkte = [];
    // Überlagert von hinten nach vorn, damit Abgas obenauf liegt.
    for (const f of o.ueberlagert ? [...a.felder].reverse() : a.felder) {
      const werte = f.reihen.flatMap((r) => reihenWerte(d, r.k));
      const sk = o.ueberlagert ? skalaBereich(f.k, werte) : f.fest || achseRund(Math.min(0, ...werte), Math.max(f.spanne, ...werte), f.marken);
      const y = (v) => f.unten - (v - sk.von) / (sk.bis - sk.von) * (f.unten - f.oben);
      const links = !o.ueberlagert || f.k === a.felder[0].k;
      const platz = o.ueberlagert ? a.achsen.findIndex((q) => q.k === f.k) : -1;    // Nummer der rechten Achse
      if (!o.ueberlagert) svg.append(s("text", { x: L, y: f.oben - 8, class: "feld-titel" }, `${f.titel(f.reihen)} in ${f.einheit}`));
      if (links || platz >= 0) {
        const mix = `color-mix(in srgb, var(${f.reihen[0].farbe}) 75%, var(--fg))`;      // nur Pumpe gezeigt: deren Farbe
        const x0 = breite - R + platz * 36;       // Beginn der rechten Achse
        const tx = links ? L - 7 : x0 + 7;
        const beschriftung = (ya, text, klasse) => {
          const p = { x: tx, y: ya, "text-anchor": links ? "end" : "start" };
          if (o.ueberlagert) p.style = `fill:${mix}`;
          if (klasse) p.class = klasse;
          svg.append(s("text", p, text));
        };
        if (o.ueberlagert) beschriftung(f.oben - 10, f.einheit, "achse-einheit");
        for (let v = sk.von; v <= sk.bis + sk.schritt / 2; v += sk.schritt) {
          if (links) svg.append(s("line", { x1: L, x2: breite - R, y1: y(v), y2: y(v), class: Math.abs(v) < sk.schritt / 1e6 ? "gitter null" : "gitter" }));
          else svg.append(s("line", { x1: x0, x2: x0 + 4, y1: y(v), y2: y(v), style: `stroke:${mix}` }));
          beschriftung(y(v) + 4, zahl(Math.abs(v) < 1e-9 ? 0 : v, sk.schritt >= 1 ? 0 : 1));
        }
      }
      for (const r of [...f.reihen].reverse()) {
        const teile = [];       // Abschnitte ohne Lücke
        let teil = null;
        d[r.k].forEach((v, i) => {
          if (v === null || v === undefined) { teil = null; return; }
          const px = x(zs[i]).toFixed(1), py = y(v).toFixed(1);
          if (!teil) { teil = { x0: px, x1: px, p: `M${px} ${py}h0` }; teile.push(teil); }
          else { teil.p += r.stufe ? `H${px}V${py}` : `L${px} ${py}`; teil.x1 = px; }
        });
        const farbeR = `var(${r.farbe})`;
        if (r.flaeche && (!o.ueberlagert || r.k === "t")) linien.append(s("path", { d: teile.map((t) => `${t.p}L${t.x1} ${y(Math.max(sk.von, 0)).toFixed(1)}H${t.x0}Z`).join(""), style: `fill:${farbeR}`, class: "wertflaeche" }));
        const p = { d: teile.map((t) => t.p).join(""), class: "wertlinie", "stroke-width": r.breite, style: `stroke:${farbeR}` };
        if (r.strich) { p["stroke-dasharray"] = r.strich; p["stroke-linecap"] = "butt"; }
        linien.append(s("path", p));
        punkte.push({ r, y, el: s("circle", { r: r.zu ? 3.5 : 4.5, class: "wertpunkt", style: `fill:${farbeR}` }) });
      }
    }
    // Ereignisse: dünne Striche, die Schrift entfällt, wo zwei sich überdecken würden
    let letzteMarke = -99;
    const schrift = s("g", {});      // über den Punkten, sonst durchkreuzen deren Striche den Text
    for (const m of [...(o.marker || [])].sort((p, q) => p.zeit - q.zeit)) {
      if (m.zeit < von || m.zeit > bis) continue;
      const xm = x(m.zeit), y0 = a.felder[0].unten - 6, e = s("g", {});
      e.append(s("line", { x1: xm, x2: xm, y1: a.felder[0].oben, y2: a.plotUnten, class: "ereignis" }));
      if (m.text && xm - letzteMarke >= 13) { letzteMarke = xm; schrift.append(s("text", { x: xm, y: y0, dy: xm > breite - R - 14 ? -4 : 10, transform: `rotate(-90 ${xm.toFixed(1)} ${y0})`, class: "marke-text" }, m.text)); }
      if (m.titel) e.append(s("title", {}, m.titel));
      svg.append(e);
    }
    // Auflagen: durchgezogene Linie mit Dreieck, der Text entfällt, wenn es eng wird.
    let letzteAuflage = -99;
    for (const m of [...(o.auflagen || [])].sort((p, q) => p.zeit - q.zeit)) {
      if (m.zeit < von || m.zeit > bis) continue;
      const xm = x(m.zeit), oben = a.felder[0].oben, y0 = a.felder[0].unten - 6, e = s("g", { class: "auflage" });
      e.append(s("line", { x1: xm, x2: xm, y1: oben, y2: a.plotUnten }), s("path", { d: `M${(xm - 5).toFixed(1)} ${oben - 6}h10l-5 8z` }),
        s("title", {}, `${auflageName(m)}, ${uhrKurz(m.zeit)}`));
      if (xm - letzteAuflage >= 13) {
        letzteAuflage = xm;
        schrift.append(s("text", { x: xm, y: y0, dy: xm > breite - R - 14 ? -4 : 11, transform: `rotate(-90 ${xm.toFixed(1)} ${y0})`, class: "marke-text" }, auflageName(m)));
      }
      svg.append(e);
    }
    svg.append(linien);
    const linie = s("line", { x1: 0, x2: 0, y1: 20, y2: a.plotUnten, class: "faden" }), fahnenText = s("text", { y: a.plotUnten + 18, "text-anchor": "middle" });
    const fahne = s("g", { class: "fahne" }), faden = s("g", { visibility: "hidden" });
    const fahnenKasten = s("rect", { x: -23, y: a.plotUnten + 4, width: 46, height: 20, rx: 4 });
    fahne.append(fahnenKasten, fahnenText);
    faden.append(linie, fahne);
    svg.append(faden, ...punkte.map((p) => p.el), g.ebene);
    if (o.zusatz) o.zusatz(g);
    svg.append(schrift);
    bild = { ...g, g, zeitTexte, punkte, faden, linie, fahne, fahnenText, fahnenKasten };
    buehne.replaceChildren(svg);
    zeigen();
    if (document.activeElement !== buehne) ansagen();      // Nachführen soll den Screenreader nicht sprechen lassen.
  };

  // ---- Finger und Maus ----
  // Ein Finger beginnt unentschieden. Waagerecht wischen oder ruhig halten führt das Fadenkreuz, dann ist das Scrollen
  // gesperrt. Senkrecht wischen gehört der Seite: Der Browser bricht mit pointercancel ab, und es war nichts zu sehen.
  const lokal = (clientX) => clientX - finger.links;
  const zeitAm = (clientX) => { const r = finger ? finger.links : buehne.getBoundingClientRect().left; return bild.zeitAus(clientX - r); };
  const griffZeit = () => bild.zeitAus(lokal(zeigerX) + finger.versatz);
  const schritt = () => {
    takt = 0;
    if (!bild) return;
    if (finger && finger.griff) { const z = griffZeit(); finger.griff.ziehen(z); waehlen(z); }
    else waehlen(zeitAm(zeigerX));
  };
  const planen = (clientX) => { zeigerX = clientX; if (!takt) takt = requestAnimationFrame(schritt); };
  const fuehren = () => { if (!finger || finger.fuehrt) return; finger.fuehrt = true; clearTimeout(uhrHalten); planen(zeigerX); };
  const entscheiden = (cx, cy) => {
    if (!finger || finger.fuehrt || finger.senkrecht) return;
    const dx = Math.abs(cx - finger.sx), dy = Math.abs(cy - finger.sy);
    if (Math.max(dx, dy) < 4) return;
    if (finger.maus || dx > dy) fuehren(); else { finger.senkrecht = true; clearTimeout(uhrHalten); }
  };
  const beenden = () => {
    clearTimeout(uhrHalten); if (takt) { cancelAnimationFrame(takt); takt = 0; }
    finger = null;
    if (wartend) { const w = wartend; wartend = null; setzen(...w); }
  };
  const abbrechen = () => {
    if (!finger) return;
    const { griff, fuehrt } = finger;
    if (griff && fuehrt) griff.abbruch();
    beenden(); loslassen();
  };
  buehne.addEventListener("pointerdown", (e) => {
    if (finger || !bild || (e.pointerType === "mouse" && e.button !== 0)) return;
    clearTimeout(uhrNachlauf);
    const r = buehne.getBoundingClientRect(), maus = e.pointerType === "mouse";
    finger = { id: e.pointerId, maus, sx: e.clientX, sy: e.clientY, links: r.left, beginn: e.timeStamp, fuehrt: false, senkrecht: false, griff: null, versatz: 0 };
    zeigerX = e.clientX;
    finger.griff = o.griff ? o.griff(bild.g, e.clientX - r.left, e.clientY - r.top, e.target, !maus) : null;
    if (finger.griff) finger.versatz = bild.x(finger.griff.zeit) - lokal(e.clientX);
    try { buehne.setPointerCapture(e.pointerId); } catch (_) { /* ohne Capture geht es auch */ }
    if (!maus) uhrHalten = setTimeout(fuehren, GRAFIK_HALTEN_MS);
  });
  buehne.addEventListener("pointermove", (e) => {
    if (!bild) return;
    if (!finger) { if (e.pointerType === "mouse") planen(e.clientX); return; }
    if (e.pointerId !== finger.id) return;
    zeigerX = e.clientX;
    entscheiden(e.clientX, e.clientY);
    if (finger.fuehrt || (finger.maus && !finger.griff)) planen(e.clientX);
  });
  buehne.addEventListener("pointerup", (e) => {
    if (!finger || e.pointerId !== finger.id) return;
    const f = finger, z = f.griff ? griffZeit() : zeitAm(e.clientX), kurz = !f.fuehrt && !f.senkrecht;
    const finden = o.tipp && !f.griff && kurz;
    if (f.fuehrt && !f.griff) waehlen(z);
    beenden();
    if (f.griff) { loslassen(); if (f.fuehrt) f.griff.fertig(z); else if (kurz) f.griff.antippen(); return; }
    if (finden) { o.tipp(z); return; }
    if (f.maus) return;
    if (kurz) waehlen(z);
    if (wahl !== null) uhrNachlauf = setTimeout(loslassen, GRAFIK_NACHLAUF_MS);
  });
  for (const art of ["pointercancel", "lostpointercapture"]) buehne.addEventListener(art, (e) => { if (finger && e.pointerId === finger.id) abbrechen(); });
  buehne.addEventListener("pointerleave", (e) => { if (e.pointerType === "mouse" && !finger) { if (takt) { cancelAnimationFrame(takt); takt = 0; } loslassen(); } });
  // touch-action allein reicht in WebKit nicht: Ein waagerecht begonnenes Wischen darf nicht mehr ins Scrollen kippen.
  buehne.addEventListener("touchmove", (e) => {
    if (!finger || e.touches.length !== 1) return;
    entscheiden(e.touches[0].clientX, e.touches[0].clientY);
    if (finger.fuehrt && e.cancelable) e.preventDefault();
  }, { passive: false });
  for (const art of ["selectstart", "dragstart"]) rahmen.addEventListener(art, (e) => e.preventDefault());
  // Langes Drücken öffnet am Handy kein Menü, die rechte Maustaste schon.
  buehne.addEventListener("contextmenu", (e) => { if (finger && !finger.maus || e.pointerType === "touch") e.preventDefault(); });

  // ---- Tastatur ----
  buehne.addEventListener("keydown", (e) => {
    if (!bild || e.ctrlKey || e.metaKey || e.altKey) return;
    const n = zeiten().length, i = index(), weit = Math.max(1, Math.round(n / 12));
    const ziel = { ArrowLeft: i - (e.shiftKey ? weit : 1), ArrowRight: i + (e.shiftKey ? weit : 1), PageDown: i - weit, PageUp: i + weit, Home: 0, End: n - 1 }[e.key];
    if (e.key === "Escape") { if (wahl === null) return; loslassen(); }
    else if (e.key === "Enter" && o.tipp && wahl !== null) { const z = zeiten()[i]; o.tipp(z); }
    else if (ziel !== undefined) { clearTimeout(uhrNachlauf); waehlen(zeiten()[Math.min(Math.max(ziel, 0), n - 1)]); }
    else return;
    e.preventDefault();
  });
  buehne.addEventListener("blur", () => { if (!finger) loslassen(); });

  // Neue Daten warten, solange ein Finger führt. Eine Auswahl bleibt auf ihrer Uhrzeit.
  function setzen(neu, opt) {
    if (finger) { wartend = [neu, opt]; return; }
    d = neu || {}; if (opt) o = opt;
    zeichnen();
  }
  rahmen.setzen = setzen;
  rahmen.neuZeichnen = () => setzen(d);
  rahmen.melden = (text) => { rahmen.classList.add("ohne-daten"); hinweis.textContent = text; bild = null; };
  grafikOffen = rahmen;
  new ResizeObserver(() => {
    const b = Math.floor(buehne.parentElement.clientWidth);
    // Die Ablesung bleibt beim Scrollen stehen, am Handy unter der mitlaufenden Navigation.
    const navi = document.querySelector(".navi");
    rahmen.style.setProperty("--ablese-oben", `${navi && innerWidth <= 720 ? navi.offsetHeight : 0}px`);
    if (b > 0 && b !== breite) { breite = b; if (finger) abbrechen(); if (!rahmen.classList.contains("ohne-daten")) zeichnen(); }
  }).observe(rahmen);
  zeichnen();
  return rahmen;
}
// Schalter für die Linien, zugleich Legende. Reihen ohne Daten kommen gar nicht vor.
const reihenSchalter = (reihen, istAn, umschalten) => reihen.map((r) => h("button", { type: "button", stil: `--c:var(${r.farbe})`, "data-k": r.k, "aria-pressed": String(istAn(r)),
  title: "Ein- oder ausblenden", onclick: () => umschalten(r) }, h("i", { klasse: r.zeichen || (r.strich ? "gestrichelt" : "") }), r.name));
// Schalter für die Ereignisse, gemerkt wie die Linien.
const EREIGNISSE = [
  { k: "tueren", name: "Tür offen", farbe: "--tuer", zeichen: "zeichen-tuer", bis: (t) => t[1], von: (t) => t[0] },
  { k: "auflagen", name: "Auflage", farbe: "--fg", zeichen: "zeichen-auflage", bis: (a) => a.zeit, von: (a) => a.zeit },
];
const ereignisDa = (d, e, von, bis) => ((d && d[e.k]) || []).some((x) => e.bis(x) >= von && e.von(x) <= bis);

// ---- Verlauf: Seite ----------------------------------------------------
const VERLAUF_STUNDEN = [1, 3, 6, 12];      // Feste Knöpfe, daneben ein freier Wert.
const VERLAUF_MIN_H = 0.25, VERLAUF_MAX_H = 720;    // wie MIN_STUNDEN und MAX_STUNDEN in web.py
let stunden = 3;
let freiEingabe = null;                     // {text, einheit}, solange der freie Zeitraum gilt
// Freie Eingabe: null = leer, false = ungültig, sonst Stunden. einheit: "h" oder "d".
function zeitraumLesen(text, einheit) {
  const t = String(text).trim();
  if (!t) return null;
  if (!/^(\d+([.,]\d*)?|[.,]\d+)$/.test(t)) return false;
  const h = Number(t.replace(",", ".")) * (einheit === "d" ? 24 : 1);
  return h >= VERLAUF_MIN_H && h <= VERLAUF_MAX_H ? h : false;
}
function zeitraumText(h) {
  const wert = (w) => w.toLocaleString("de-DE", { maximumFractionDigits: 2 });
  if (h === 1) return "der letzten Stunde";
  return h >= 48 && Number.isInteger(h / 12) ? `den letzten ${wert(h / 24)} Tagen` : `den letzten ${wert(h)} Stunden`;
}
// Lange Zeiträume ändern sich langsam und sind teuer zu lesen.
const nachfuehrTakt = (h) => h <= 12 ? 10000 : h <= 48 ? 60000 : 300000;
const VERLAUF_ANSICHT_KEY = "kamin.verlauf.ansicht";
const VERLAUF_ACHSE_KEY = "kamin.verlauf.achse";
let verlaufGetrennt = false;
try { verlaufGetrennt = localStorage.getItem(VERLAUF_ANSICHT_KEY) === "getrennt"; } catch (_) { /* Speicher gesperrt */ }
const VERLAUF_AUS_KEY = "kamin.verlauf.aus";
function verlaufAusLesen() {
  try { const w = JSON.parse(localStorage.getItem(VERLAUF_AUS_KEY)); if (Array.isArray(w)) return new Set(w); } catch (_) { /* Speicher gesperrt */ }
  return new Set(["klappe_ist"]);
}
function verlaufAusMerken() { try { localStorage.setItem(VERLAUF_AUS_KEY, JSON.stringify([...verlaufAus])); } catch (_) { /* Speicher gesperrt */ } }
const verlaufAus = verlaufAusLesen();
function verlaufBezug(z, istLetzter) {
  const alter = Math.max(0, Date.now() / 1000 - z);
  if (istLetzter && alter < 90) return "jetzt";
  return alter >= 172800 ? `vor ${Math.floor(alter / 86400)} Tagen` : `vor ${dauer(alter)}`;
}
// Lädt den offenen Verlauf neu, damit das Zeitfenster mitläuft; gesetzt von verlaufZeichnen.
let verlaufNachfuehren = null;
const VERLAUF_TAKT_MS = 10000;
async function verlaufZeichnen() {
  let daten = null, anfrage = 0;
  const legende = h("div", { klasse: "legende", role: "group", "aria-label": "Linien ein- und ausblenden" });
  const zeitwahl = h("div", { klasse: "zeitwahl", role: "group", "aria-label": "Zeitraum" }, VERLAUF_STUNDEN.map((n) => h("button", { type: "button", "data-n": n, "aria-label": n === 1 ? "1 Stunde" : `${n} Stunden`,
    onclick: () => {
      const gleich = stunden === n && daten;
      stunden = n; freiEingabe = null; feld.value = ""; ungueltig(false); zeitMarkieren();
      if (!gleich) laden();
    } }, `${n} h`)));
  const feld = h("input", { type: "text", inputmode: "decimal", autocomplete: "off", enterkeyhint: "done", placeholder: "frei", "aria-label": "Freier Zeitraum", "aria-describedby": "zeit-hinweis",
    onchange: () => freiNehmen(), onkeydown: (e) => { if (e.key === "Enter") { e.preventDefault(); freiNehmen(); } } });
  const einheit = h("select", { "aria-label": "Einheit des freien Zeitraums", onchange: () => freiNehmen() }, h("option", { value: "h" }, "Stunden"), h("option", { value: "d" }, "Tage"));
  if (freiEingabe) { feld.value = freiEingabe.text; einheit.value = freiEingabe.einheit; }
  const freiFeld = h("div", { klasse: "zeitfrei" }, feld, einheit);
  const zeitHinweis = h("p", { klasse: "zeit-hinweis warnung", id: "zeit-hinweis", role: "alert" });
  const ungueltig = (ja) => {
    if (ja) feld.setAttribute("aria-invalid", "true"); else feld.removeAttribute("aria-invalid");
    zeitHinweis.textContent = ja ? "Bitte 0,25 Stunden bis 30 Tage (720 Stunden) eingeben." : "";
  };
  const freiNehmen = () => {
    const wert = zeitraumLesen(feld.value, einheit.value);
    if (wert === false) return ungueltig(true);
    ungueltig(false);
    if (wert === null) return;
    const gleich = stunden === wert && daten;
    stunden = wert; freiEingabe = { text: feld.value.trim(), einheit: einheit.value }; zeitMarkieren();
    if (!gleich) laden();      // Enter meldet sich zweimal: als Taste und als Änderung.
  };
  const zeitMarkieren = () => {
    zeitwahl.querySelectorAll("button").forEach((b) => b.setAttribute("aria-pressed", String(!freiEingabe && +b.dataset.n === stunden)));
    freiFeld.classList.toggle("aktiv", !!freiEingabe);
  };
  const ansicht = h("div", { klasse: "zeitwahl ansichtwahl", role: "group", "aria-label": "Darstellung" }, [["Überlagert", false], ["Getrennt", true]].map(([name, getrennt]) => h("button", { type: "button",
    "aria-pressed": String(verlaufGetrennt === getrennt), onclick: (e) => {
      verlaufGetrennt = getrennt;
      try { localStorage.setItem(VERLAUF_ANSICHT_KEY, getrennt ? "getrennt" : "ueberlagert"); } catch (_) { /* Speicher gesperrt */ }
      for (const b of ansicht.children) b.setAttribute("aria-pressed", String(b === e.currentTarget));
      if (daten) zeichnen();
    } }, name)));
  const optionen = () => {
    const zs = daten.zeit || [], letzte = zs[zs.length - 1], jetzt = Date.now() / 1000, spanne = daten.stunden * 3600;
    // Immer der ganze gewählte Zeitraum bis jetzt. Geht die Uhr des Geräts falsch, zählt der letzte Messwert.
    const bis = letzte === undefined || (jetzt > letzte && jetzt - letzte < spanne) ? jetzt : letzte;
    return { reihen: REIHEN.filter((r) => !verlaufAus.has(r.k)), von: bis - spanne, bis, bezug: verlaufBezug, ueberlagert: !verlaufGetrennt,
      tueren: verlaufAus.has("tueren") ? [] : (daten.tueren || []).filter((t) => t[1] >= bis - spanne),
      auflagen: verlaufAus.has("auflagen") ? [] : daten.auflagen,
      leer: `In ${zeitraumText(daten.stunden)} gibt es keine Messwerte.` };
  };
  const bild = h("div", { klasse: "verlauf-laden leise" }, "Wird geladen …");
  const karte = h("div", { klasse: "karte verlauf-karte" }, bild, legende);
  let kurve = null;
  const zeichnen = () => {
    if (kurve) kurve.setzen(daten, optionen());
    else { kurve = grafik(daten, optionen()); bild.replaceWith(kurve); }
    const o = optionen();
    const da = [...REIHEN.filter((r) => reiheDa(daten, r)), ...EREIGNISSE.filter((e) => ereignisDa(daten, e, o.von, o.bis))], alt = [...legende.children];
    // Dieselben Schalter weiterverwenden: Das Nachführen darf weder Fokus noch Antippen stören.
    if (alt.length === da.length && alt.every((b, i) => b.dataset.k === da[i].k)) alt.forEach((b) => b.setAttribute("aria-pressed", String(!verlaufAus.has(b.dataset.k))));
    else legende.replaceChildren(...reihenSchalter(da, (r) => !verlaufAus.has(r.k), (r) => { if (verlaufAus.has(r.k)) verlaufAus.delete(r.k); else verlaufAus.add(r.k); verlaufAusMerken(); zeichnen(); }));
  };
  let laufend = 0, begonnen = 0;          // offene Abfragen und Beginn der letzten
  // still = Nachführen im Hintergrund: Bei einem Fehler bleibt die alte Grafik stehen.
  const laden = async (still = false) => {
    const nr = ++anfrage, n = stunden;
    if (!still) karte.classList.add("laedt");
    laufend++; begonnen = Date.now();
    try {
      const neu = await api(`api/verlauf?stunden=${n}`);
      if (nr !== anfrage || !karte.isConnected) return;
      daten = { ...neu, stunden: n }; zeichnen();
    } catch (f) {
      if (still || nr !== anfrage) return;
      daten = null;
      if (kurve) kurve.melden(f.message); else bild.textContent = f.message;
    } finally { laufend--; }
    if (nr === anfrage) karte.classList.remove("laedt");
  };
  // app.js ruft alle 10 s; etwas Spiel, damit der Zeitgeber nicht knapp einen Takt verpasst.
  verlaufNachfuehren = () => { if (!laufend && Date.now() - begonnen >= nachfuehrTakt(stunden) - 1500) laden(true); };
  zeitMarkieren();
  zeige(h("div", { klasse: "kopf verlauf-kopf" }, h("h1", {}, "Verlauf"), ansicht,
    h("div", { klasse: "verlauf-zeitraum" }, zeitwahl, freiFeld), zeitHinweis), karte);
  laden();
}

"use strict";
// Alles relativ, damit es hinter dem Ingress-Pfad von Home Assistant funktioniert.
const inhalt = document.getElementById("inhalt");
const STIL_FARBE = { standby: "--standby", tuer: "--tuer", anheizen: "--anheizen", abbrand: "--abbrand", ausbrand: "--ausbrand",
  nachlegen: "--nachlegen", glut: "--glut", abkuehlen: "--abkuehlen", fehler: "--fehler", wartung: "--wartung" };
const PHASE_FARBE = { "Standby": "--standby", "Tür offen": "--tuer", "Anheizen": "--anheizen", "Abbrand": "--abbrand", "Ausbrand": "--ausbrand",
  "Glut": "--glut", "Abkühlen": "--abkuehlen", "Anheizfehler": "--fehler", "Störung": "--fehler", "Wartung": "--wartung" };
const farbe = (name) => getComputedStyle(document.documentElement).getPropertyValue(name).trim();

function h(tag, eigenschaften, ...kinder) {
  const el = document.createElement(tag);
  for (const [k, v] of Object.entries(eigenschaften || {})) {
    if (v === undefined || v === null || v === false) continue;
    if (k.startsWith("on")) el.addEventListener(k.slice(2), v);
    else if (k === "klasse") el.className = v;
    else if (k === "stil") el.setAttribute("style", v);
    else if (k in el && k !== "list") el[k] = v;
    else el.setAttribute(k, v);
  }
  for (const kind of kinder.flat()) if (kind !== null && kind !== undefined && kind !== false) el.append(kind);
  return el;
}
// Seiten werden ganz neu gebaut. Aufgeklappte Teile und der Fokus überstehen das.
const aufgeklappt = new Map();      // "Seite|Überschrift" → offen, auch von Hand geschlossen bleibt geschlossen
const MIT_FOKUS = ["start", "kosten", "einstellungen", "regler"];
const fokusSchluessel = (el) => el.dataset.k || [el.closest("[role=group]")?.getAttribute("aria-label"), el.tagName, el.getAttribute("aria-label") || el.name || el.textContent].join("|");
const fokussierbare = () => [...inhalt.querySelectorAll("button, input, select, summary")];
const teile = () => [...inhalt.querySelectorAll("details:not(.unterteil)")].map((d) => [d, d.querySelector("summary").textContent]);
function zeige(...kinder) {
  const vorher = inhalt.dataset.seite;
  for (const [d, titel] of teile()) aufgeklappt.set(`${vorher}|${titel}`, d.open);
  let fokus = null;
  const aktiv = document.activeElement;
  if (vorher === seite && MIT_FOKUS.includes(seite) && inhalt.contains(aktiv)) {
    const k = fokusSchluessel(aktiv);
    fokus = { k, nr: fokussierbare().filter((el) => fokusSchluessel(el) === k).indexOf(aktiv) };
  }
  inhalt.replaceChildren(...kinder.flat().filter(Boolean));
  inhalt.dataset.seite = seite;
  for (const [d, titel] of teile()) if (aufgeklappt.has(`${seite}|${titel}`)) d.open = aufgeklappt.get(`${seite}|${titel}`);
  if (fokus) fokussierbare().filter((el) => fokusSchluessel(el) === fokus.k)[fokus.nr]?.focus({ preventScroll: true });
}
const zahl = (w, stellen = 0) => (w === null || w === undefined) ? "–" : Number(w).toLocaleString("de-DE", { maximumFractionDigits: stellen, minimumFractionDigits: stellen });
function dauer(s) { if (s === null || s === undefined) return "–"; s = Math.round(s); if (s < 90) return `${s} s`; const m = Math.round(s / 60); return m < 90 ? `${m} min` : `${Math.floor(m / 60)} h ${m % 60} min`; }
const uhr = (z) => new Date(z * 1000).toLocaleString("de-DE", { day: "2-digit", month: "2-digit", hour: "2-digit", minute: "2-digit" });

// 401 kommt nie von der App, sondern von Home Assistant: Die Ingress-Sitzung ist abgelaufen, meist weil die Seite
// lange im Hintergrund lag. Eine neue Sitzung legt nur die HA-Oberfläche an, deshalb wird sie neu geladen.
// Höchstens einmal je Minute, damit eine dauerhaft verweigerte Anmeldung keine Schleife auslöst.
const NEU_GELADEN_KEY = "kamin_abbrand_neu_geladen";
function sitzungErneuern() {
  if (document.hidden) return false;    // Beim Zurückkehren wird sofort neu abgefragt, dann greift es.
  let zuletzt = 0;
  try { zuletzt = Number(sessionStorage.getItem(NEU_GELADEN_KEY)) || 0; } catch (_) { /* Speicher gesperrt */ }
  if (Date.now() - zuletzt < 60000) return false;
  try { sessionStorage.setItem(NEU_GELADEN_KEY, String(Date.now())); } catch (_) { return false; }
  try { window.top.location.reload(); } catch (_) { location.reload(); }
  return true;
}
async function api(pfad, inhaltDaten) {
  const antwort = await fetch(pfad, inhaltDaten === undefined ? {} : { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(inhaltDaten) });
  if (antwort.status === 401) {
    throw new Error(sitzungErneuern() ? "Die Anmeldung bei Home Assistant ist abgelaufen, die Seite wird neu geladen …"
      : "Die Anmeldung bei Home Assistant ist abgelaufen. Bitte die Seite neu laden.");
  }
  const daten = await antwort.json().catch(() => ({}));
  if (!antwort.ok) { const f = new Error(daten.fehler || `Fehler ${antwort.status}`); f.daten = daten; throw f; }
  return daten;
}
let toastUhr;
function toast(text) { const t = document.getElementById("toast"); t.textContent = text; t.classList.add("zeigen"); clearTimeout(toastUhr); toastUhr = setTimeout(() => t.classList.remove("zeigen"), 3200); }
const melden = (f) => toast(f.message || String(f));

// Ein Schieber mit Pfeiltasten feuert je Schritt ein change. Parallel gesendet, kamen die Werte in beliebiger
// Reihenfolge an und ein Zwischenwert blieb stehen (22.11.: Vorhalt 0,30 statt 0,25). Deshalb je Schlüssel eine
// Reihe: immer nur eine Anfrage unterwegs, wartende Zwischenstände entfallen, sobald ein neuerer kommt.
// Ein entfallener Aufruf löst mit null auf, ohne zu senden.
const reihen = new Map();
function inReihe(schluessel, aufgabe) {
  let reihe = reihen.get(schluessel);
  if (!reihe) { reihe = { kette: Promise.resolve(), nr: 0 }; reihen.set(schluessel, reihe); }
  const nr = ++reihe.nr;
  reihe.kette = reihe.kette.catch(() => {}).then(() => (nr === reihe.nr ? aufgabe() : null));
  return reihe.kette;
}

// ---- Regelung ein und aus ----------------------------------------------
// Intern heißen die Modi „betrieb“, „lauschen“ und „stoerung“. Ob die Regelung erlaubt ist, entscheidet der Server.
let modus = null;
let ausschaltenFragen = false;
const bestaetigung = { co_melder: false, hersteller: false, verantwortung: false, ohne_watchdog: false };
const BESTAETIGUNG_TEXTE = [
  ["co_melder", "Im Aufstellraum hängt ein funktionierender CO-Melder."],
  ["hersteller", "Der Betrieb ist mit dem Ofenhersteller oder dem Schornsteinfeger geklärt."],
  ["verantwortung", "Ich nutze die Steuerung auf eigene Verantwortung. Eine falsche Klappenstellung kann das Feuer ersticken, dabei entsteht Kohlenmonoxid."]];
const imBetrieb = () => modus === "betrieb";
const automationAn = (b) => Boolean(b.automation && b.automation.an);
// Wer stellt die Klappe, wenn die App es nicht tut? Nur sagen, was die App weiß.
const werStellt = (b) => automationAn(b)
  ? `In Home Assistant ist deine Automation ${b.automation.id} eingeschaltet, sie stellt die Klappe.`
  : "Die App zeigt nur an und stellt die Klappe nicht.";
// Im Normalfall leer. Auf der Startseite steht die Störung in ihrer Karte, auf Service beides.
function bannerZeigen(s) {
  modus = s.modus;
  const b = document.getElementById("banner"), st = s.modus === "stoerung";
  const aus = s.modus === "lauschen" && s.betrieb.motorisiert && seite === "start";
  const text = st && seite !== "start" && seite !== "service" ? ["Störung.", " Die Regelung ist aus, die Klappe steht fest. ", "start", "Zur Startseite"]
    : aus ? ["Die Regelung ist aus.", ` ${werStellt(s.betrieb)} `, "service", "Regelung einschalten"] : null;
  const stand = text ? text.join("|") : "";
  if (b.dataset.stand === stand) return;
  b.dataset.stand = stand;
  b.hidden = !text;
  b.classList.toggle("stoerung", st);
  b.replaceChildren(...(text ? [h("b", {}, text[0]), text[1], h("button", { klasse: "textknopf", onclick: () => gehe(text[2]) }, text[3])] : []));
}
function haken(name, text) {
  return h("label", { klasse: "schalter" }, h("input", { type: "checkbox", name, checked: bestaetigung[name], onchange: (e) => { bestaetigung[name] = e.target.checked; } }), h("span", {}, text));
}
async function betriebSenden(ziel) {
  try {
    const antwort = await api("api/betrieb", ziel === "betrieb" ? { modus: ziel, bestaetigung } : { modus: ziel });
    ausschaltenFragen = false;
    toast(ziel === "betrieb" ? "Die Regelung ist eingeschaltet." : antwort.klappe_offen ? "Die Regelung ist aus, die Klappe steht auf 100 %." : "Die Regelung ist aus. Die Klappe konnte nicht geöffnet werden, bitte prüfen!");
  } catch (f) {
    melden(f.daten && f.daten.offen && f.daten.offen.length ? { message: `Noch nicht möglich: ${f.daten.offen.map((p) => p.text).join(" ")}` } : f);
  }
  aktualisieren();
}
// Offene Bedingungen, nötige Bestätigungen und der Knopf. Was sich hier abhaken lässt, steht nicht doppelt in der Liste.
function einschaltenTeil(b, text) {
  const watchdog = !b.watchdog_zugewiesen && !b.ohne_watchdog_bestaetigt;
  const offen = b.offene_punkte.filter((p) => !["bestaetigung", "watchdog"].includes(p.schluessel));
  return [
    offen.length > 0 && h("div", { klasse: "betrieb-frage" }, h("b", {}, "Das fehlt noch:"), h("ul", { klasse: "betrieb-liste" }, offen.map((p) => h("li", {}, p.text)))),
    (!b.bestaetigt || watchdog) && h("div", { klasse: "betrieb-frage" }, h("b", {}, "Vorher einmal bestätigen"),
      !b.bestaetigt && BESTAETIGUNG_TEXTE.map(([n, t]) => haken(n, t)),
      watchdog && haken("ohne_watchdog", "Es ist kein Watchdog zugewiesen. Ich bestätige, dass die Klappe bei einem Ausfall nicht schließen kann.")),
    h("p", { stil: "margin-top:12px" }, h("button", { klasse: "haupt", name: "einschalten", onclick: () => betriebSenden("betrieb") }, text))];
}
const stoerungText = (st) => h("p", { klasse: "warnung", stil: "margin-top:8px" },
  `${st.grund} ${st.klappe_steht ? `Die Klappe steht fest auf ${zahl(st.klappe)} %.` : "Die Klappe ließ sich nicht stellen, bitte am Ofen prüfen!"}`);
// Startseite: nur nach einer Störung.
function stoerungKarte(s) {
  const st = s.betrieb.stoerstellung;
  return st && h("div", { klasse: "karte", stil: "--farbe:var(--fehler)" },
    h("h2", {}, "Störung, die Regelung ist aus"), h("div", { klasse: "leise" }, `Seit ${uhr(st.zeit)}`),
    stoerungText(st), h("p", { klasse: "leise", stil: "margin-top:8px" }, "Kläre zuerst die Ursache."),
    einschaltenTeil(s.betrieb, "Regelung wieder einschalten"));
}
// Service: Regelung ein- und ausschalten.
function regelungKarte(s) {
  const b = s.betrieb, aktiv = s.modus === "betrieb", st = b.stoerstellung;
  if (!aktiv && !st && !b.motorisiert) return h("div", { klasse: "karte" }, h("h2", {}, "Regelung"),
    h("p", {}, "Unter Anlage ist keine Klappe mit Motor eingetragen. Die App zeigt deshalb nur an. "), h("button", { klasse: "textknopf", onclick: () => gehe("anlage") }, "Zur Anlage"));
  const ausschalten = ausschaltenFragen
    ? h("div", { klasse: "betrieb-frage" },
        h("p", {}, "Die Klappe fährt auf 100 % und bleibt dort. Die App zeigt danach nur noch an.", b.automation && ` Deine Automation ${b.automation.id} schaltet die App nicht ein.`),
        h("p", { klasse: "hand-zeile" }, h("button", { klasse: "haupt", name: "ausschalten", onclick: () => betriebSenden("lauschen") }, "Regelung ausschalten"),
          h("button", { klasse: "neben", name: "abbrechen", onclick: () => { ausschaltenFragen = false; aktualisieren(); } }, "Abbrechen")))
    : h("p", { stil: "margin-top:12px" }, h("button", { klasse: st ? "textknopf" : "neben", name: "ausschalten-fragen", onclick: () => { ausschaltenFragen = true; aktualisieren(); } }, st ? "Nicht wieder einschalten, Klappe ganz öffnen" : "Regelung ausschalten"));
  return h("div", { klasse: "karte", stil: st || b.stoerung ? "--farbe:var(--fehler)" : null },
    h("h2", {}, "Regelung"),
    h("p", {}, h("b", {}, aktiv ? "Eingeschaltet." : "Ausgeschaltet."), " ", aktiv ? "Die App stellt die Klappe." : st ? `Störung seit ${uhr(st.zeit)}.` : werStellt(b)),
    aktiv && b.anlaufschutz && h("p", { klasse: "leise", stil: "margin-top:8px" }, "Anlaufschutz: Die Klappe bleibt offen, bis der Ofen eingeordnet oder kalt ist."),
    b.stoerung && h("p", { klasse: "warnung", stil: "margin-top:8px" }, b.stoerung),
    st && stoerungText(st),
    !aktiv && !st && automationAn(b) && h("p", { klasse: "leise", stil: "margin-top:8px" }, "Beim Einschalten schaltet die App sie aus."),
    !aktiv && einschaltenTeil(b, st ? "Regelung wieder einschalten" : "Regelung einschalten"),
    (aktiv || st) && ausschalten);
}
// Im 5-s-Takt nur neu zeichnen, wenn sich etwas geändert hat; Haken und Fokus bleiben.
function regelungAuffrischen(s) {
  const platz = document.getElementById("regelung");
  if (!platz) return;
  if (s.modus === "lauschen") ausschaltenFragen = false;
  const stand = JSON.stringify([s.modus, s.betrieb, ausschaltenFragen]);
  if (platz.dataset.stand === stand) return;
  const fokus = platz.contains(document.activeElement) ? document.activeElement.name : null;
  platz.dataset.stand = stand;
  platz.replaceChildren(regelungKarte(s));
  if (fokus) { const ziel = platz.querySelector(`[name="${fokus}"]`) || platz.querySelector("button"); if (ziel) ziel.focus(); }
}

// ---- Handbetrieb (Test und Wartung) ----------------------------------
let handEntwurf = null;   // Schieberwert, solange er noch nicht gesendet ist
let handDauer = null;     // gewählte Dauer vor dem Einschalten
// Nur die Schritte des Klappenschiebers laufen über die Reihe; Knöpfe senden sofort und entfallen nie.
async function handSenden(daten, text, schieber = false) {
  let gesendet = true;
  const senden = () => api("api/hand", daten);
  try { gesendet = (await (schieber ? inReihe("hand-klappe", senden) : senden())) !== null; if (gesendet && text) toast(text); }
  catch (f) { melden(f); }
  if (!gesendet) return;      // ein neuerer Stand ist unterwegs und zeichnet danach neu
  handEntwurf = null; handDauer = null; aktualisieren();
}
function handKarte(s) {
  const d = s.hand;
  if (!d || !d.motorisiert) return null;
  const klappe = handEntwurf ?? d.klappe;
  const gesperrt = !d.moeglich;
  const gewaehlt = handDauer ?? d.dauer_min;
  const dauerKnopf = (m) => h("button", { type: "button", "aria-pressed": String(gewaehlt === m), disabled: gesperrt,
    onclick: () => { handDauer = m; if (d.aktiv) handSenden({ an: true, dauer_min: m }, `Handbetrieb läuft jetzt ${m} min`); else aktualisieren(); } }, `${m} min`);
  const schnell = (w) => h("button", { type: "button", klasse: "neben", disabled: gesperrt,
    onclick: () => handSenden({ an: d.aktiv, klappe: w }, `Klappe im Handbetrieb ${w} %`) }, `${w} %`);
  const anzeige = h("b", {}, `${zahl(klappe)} %`);
  return h("div", { klasse: "karte hand", stil: d.aktiv ? "--farbe:var(--wartung)" : null },
    h("div", { klasse: "betrieb-kopf" },
      h("div", {}, h("h2", {}, "Handbetrieb"),
        h("div", { klasse: "leise" }, d.aktiv ? `Klappe steht von Hand auf ${zahl(d.klappe)} %, noch ${dauer(d.rest_s)}.` : "Für Klappentest und Wartung. Endet von selbst.")),
      h("div", { klasse: "umschalter", role: "group", "aria-label": "Handbetrieb" },
        h("button", { type: "button", "aria-pressed": String(!d.aktiv), onclick: () => d.aktiv && handSenden({ an: false }, "Handbetrieb aus, die Automatik übernimmt.") }, "Automatik"),
        h("button", { type: "button", "aria-pressed": String(d.aktiv), disabled: gesperrt, onclick: () => !d.aktiv && handSenden({ an: true, dauer_min: gewaehlt, klappe }, `Handbetrieb an für ${gewaehlt} min`) }, "Hand"))),
    gesperrt && h("p", { klasse: "leise", stil: "margin-top:8px" }, d.grund),
    d.ha_an && h("p", { klasse: "leise", stil: "margin-top:8px" }, "Der Handbetrieb in Home Assistant ist eingeschaltet."),
    h("div", { klasse: "hand-zeile" },
      h("span", { klasse: "etikett" }, "Klappe"),
      h("input", { type: "range", min: 0, max: 100, step: 5, value: klappe, disabled: gesperrt, "aria-label": "Klappe im Handbetrieb in Prozent",
        oninput: (e) => { handEntwurf = +e.target.value; anzeige.textContent = `${handEntwurf} %`; },
        onchange: (e) => handSenden({ an: d.aktiv, klappe: +e.target.value }, `Klappe ${e.target.value} %`, true) }),
      anzeige),
    h("div", { klasse: "hand-zeile" }, [0, 50, 100].map(schnell)),
    h("div", { klasse: "hand-zeile" },
      h("span", { klasse: "etikett" }, "Dauer"),
      h("div", { klasse: "umschalter", role: "group", "aria-label": "Dauer des Handbetriebs" }, d.dauern_min.map(dauerKnopf)),
      d.aktiv && h("button", { type: "button", klasse: "neben", onclick: () => handSenden({ an: true }, `Handbetrieb läuft wieder ${d.dauer_min} min`) }, "Verlängern")));
}

// ---- Holz liegt noch drin ------------------------------------------------
async function restholzSenden(an) {
  try { await api("api/restholz", { an }); toast(an ? "Die Klappe bleibt offen." : "Gelöst, die Automatik übernimmt."); } catch (f) { melden(f); }
  aktualisieren();
}
function restholzKarte(s) {
  if (!s.hand || !s.hand.motorisiert) return null;
  if (!s.restholz && !["Abbrand", "Ausbrand", "Glut", "Abkühlen"].includes(s.phase)) return null;
  return h("div", { klasse: "karte", stil: s.restholz ? "--farbe:var(--warn)" : null },
    h("button", { type: "button", "data-k": "restholz", klasse: s.restholz ? "haupt" : "neben", "aria-pressed": String(s.restholz), disabled: !s.restholz && !s.restholz_moeglich,
      onclick: () => restholzSenden(!s.restholz) }, s.restholz ? "Holz liegt noch drin: an – lösen" : "Holz liegt noch drin"),
    h("p", { klasse: "leise", stil: "margin-top:8px" }, s.restholz || s.restholz_moeglich ? "Klappe bleibt offen, bis du nachlegst oder den Knopf löst."
      : "Geht nur, wenn die Regelung der App eingeschaltet ist."));
}

// ---- Briketts zur Glut dazulegen ---------------------------------------
let brikettLaeuft = false;     // Doppeltes Antippen sendet nur einmal.
async function brikettSenden(an) {
  if (brikettLaeuft) return;
  brikettLaeuft = true;
  try { await api("api/briketts_dazu", { an }); toast(an ? "Vorgemerkt. Lege die Briketts zur Glut." : "Abgebrochen."); } catch (f) { melden(f); }
  brikettLaeuft = false;
  aktualisieren();
}
// Ohne s.zugabe (ältere App) und ohne Klappe mit Motor gibt es keine Karte.
function brikettKarte(s) {
  const z = s.zugabe;
  if (!z || !s.hand || !s.hand.motorisiert || !(z.moeglich || z.aktiv)) return null;
  const knopf = (an, klasse, text) => h("button", { type: "button", klasse, "data-k": "briketts", onclick: () => brikettSenden(an) }, text);
  const satz = (text) => h("p", { klasse: "leise", stil: "margin-top:8px" }, text);
  const karte = (...kinder) => h("div", { klasse: "karte", stil: z.aktiv ? "--farbe:var(--warn)" : null }, ...kinder);
  if (!z.aktiv) return karte(knopf(true, "neben", "Briketts zur Glut dazulegen"),
    satz("Vor dem Öffnen der Tür drücken. Der Abbrand läuft weiter, die Glut hält länger."));
  if (!z.drin) return karte(h("h2", {}, "Jetzt Briketts einlegen"),
    z.scharf_bis && h("p", { stil: "margin-bottom:10px" }, `Bis ${uhrKurz(z.scharf_bis)} Uhr gilt die nächste Türöffnung als Zugabe.`),
    knopf(false, "neben", "Abbrechen"), satz("Abbrechen geht nur, solange noch keine Briketts eingelegt sind."));
  return karte(h("p", { stil: z.moeglich ? "margin-bottom:10px" : null },
    h("b", {}, z.seit ? `Briketts seit ${uhrKurz(z.seit)} Uhr im Feuer` : "Briketts im Feuer"), `, Klappe in der Glut mindestens ${zahl(z.klappe)} %.`),
    z.moeglich && knopf(true, "neben", "Weitere Briketts dazulegen"));
}

// ---- Start -------------------------------------------------------------
let infoOffen = false;
function wertKarte(titel, gross, einheit, zusatz, balken) {
  return h("div", { klasse: "karte wert" }, h("div", { klasse: "etikett" }, titel),
    h("div", { klasse: "gross" }, gross, h("small", {}, einheit)),
    zusatz && h("div", { klasse: "leise" }, zusatz),
    balken !== undefined && h("div", { klasse: "balken" }, h("i", { stil: `width:${Math.min(Math.max(balken || 0, 0), 100)}%` })));
}
async function quittieren() {
  try {
    const d = await api("api/quittieren", {});
    toast(d.fehler_offen ? `Noch nicht quittiert: ${d.phase}. Ursache prüfen.` : `Quittiert, weiter mit ${d.phase}.`);
  } catch (f) { melden(f); }
  aktualisieren();
}
// Ansicht der Startseite: Einfach zeigt das Wichtigste, Experte auch die Werte des Reglers.
const ANSICHT_KEY = "kamin_ansicht";
function ansichtLesen() {
  try { return localStorage.getItem(ANSICHT_KEY) === "experte" ? "experte" : "einfach"; } catch (_) { return "einfach"; }
}
let ansicht = ansichtLesen();
function ansichtWaehlen(neu) {
  ansicht = neu;
  try { localStorage.setItem(ANSICHT_KEY, neu); } catch (_) { /* Speicher gesperrt */ }
  aktualisieren();
}
function ansichtUmschalter() {
  return h("div", { klasse: "ansicht-wahl" }, h("div", { klasse: "modus", role: "group", "aria-label": "Ansicht" },
    [["einfach", "Einfach"], ["experte", "Experte"]].map(([w, text]) => h("button", { type: "button", "aria-pressed": String(ansicht === w), onclick: () => ansicht !== w && ansichtWaehlen(w) }, text))));
}
// Regelung aus und keine Automation an: Die gerechnete Stellung ist nicht die der Klappe.
function klappeKarte(s) {
  if (s.modus !== "lauschen" || automationAn(s.betrieb)) return null;
  return s.klappe_ist !== null ? wertKarte("Klappe", zahl(s.klappe_ist), "%", "Iststellung", s.klappe_ist)
    : wertKarte("Klappe", zahl(s.klappe_soll), "%", "nur berechnet", s.klappe_soll);
}
function pumpeKarte(s) {
  if (s.pumpe === null && s.pumpe_stellsignal === null) return null;
  const lauf = s.pumpe === null ? null : s.pumpe ? "läuft" : "steht";
  if (s.pumpe_stellsignal === null) return wertKarte("Pumpe", lauf, "");
  return wertKarte("Pumpe", zahl(s.pumpe_stellsignal, 1), "%", lauf, s.pumpe_stellsignal);
}
async function brennstoffWaehlen(brennstoff) {
  try { await api("api/brennstoff", { brennstoff }); toast(`Brennstoff ${brennstoff}`); aktualisieren(); } catch (f) { melden(f); }
}
async function leistungWaehlen(modus) {
  try { const d = await api("api/leistung", { modus }); toast(`Leistung ${modus}: Ziel ${zahl(d.ziel)} °C`); aktualisieren(); } catch (f) { melden(f); }
}
function startZeichnen(s) {
  const experte = ansicht === "experte";
  const farbName = STIL_FARBE[s.stil] || "--standby", f = `var(${farbName})`;
  const karte = h("div", { klasse: "karte", stil: `--farbe:${f}` },
    h("div", { klasse: "status" },
      h("div", { klasse: "punkt" + (s.blinkt ? " blinkt" : "") }),
      h("div", {}, h("h1", {}, s.stil === "nachlegen" ? "Nachlegen" : (s.phase || "Keine Daten")),
        h("div", { klasse: "satz" }, s.satz),
        s.seit_s !== null && h("div", { klasse: "leise" }, `seit ${dauer(s.seit_s)}`)),
      s.info && h("button", { klasse: "infoknopf", title: "Was bedeutet das?", "aria-expanded": String(infoOffen), onclick: () => { infoOffen = !infoOffen; aktualisieren(); } }, "i")),
    infoOffen && s.info && h("div", { klasse: "infotext" }, s.info),
    s.fortschritt !== null && [h("div", { klasse: "fortschritt" }, h("i", { stil: `width:${s.fortschritt}%` })), h("div", { klasse: "leise" }, `Anheizen: ${s.fortschritt} % bis zum Abbrand`)]);

  const werte = h("div", { klasse: "raster" },
    wertKarte("Abgastemperatur", zahl(s.abgas), "°C", s.ziel_wirksam < s.ziel ? `Ziel ${zahl(s.ziel_wirksam)} °C (diese Auflage)` : `Ziel ${zahl(s.ziel)} °C`, s.abgas !== null ? s.abgas / Math.max(s.ziel * 1.4, 1) * 100 : 0),
    klappeKarte(s) || wertKarte("Klappe", zahl(s.klappe_soll), "%", (s.hand && s.hand.aktiv ? "Handbetrieb · " : "") + (s.klappe_ist !== null ? `Iststellung ${zahl(s.klappe_ist)} %` : "Sollstellung"), s.klappe_soll),
    s.zug !== null && wertKarte("Kaminzug", zahl(s.zug, 1), "Pa"),
    s.twt !== null && wertKarte("Wärmetauscher", zahl(s.twt, 1), "°C"),
    s.puffer_unten !== null && wertKarte("Puffer unten", zahl(s.puffer_unten, 1), "°C"),
    pumpeKarte(s),
    s.reinigung && wertKarte("Reinigung Wärmetauscher", s.reinigung.faellig ? "fällig" : zahl(s.reinigung.rest_h, 0), s.reinigung.faellig ? "" : "h",
      `${zahl(s.reinigung.gefahren_h, 0)} von ${zahl(s.reinigung.intervall_h, 0)} Brennstunden`, s.reinigung.gefahren_h / Math.max(s.reinigung.intervall_h, 1) * 100),
    experte && s.gradient !== null && s.gradient !== undefined && wertKarte("Gradient", zahl(s.gradient, 1), "K/min"),
    experte && s.i_anteil !== null && wertKarte("I-Anteil", zahl(s.i_anteil, 1), "%", "Integralanteil des Reglers"),
    experte && s.feuer && s.lernen && s.lernen.lern_ziel !== undefined && wertKarte("Gelerntes Ziel", zahl(s.lernen.lern_ziel), "°C",
      `aus der Spitze ${zahl(s.lernen.lern_spitze)} °C · führt den Regler im Abbrand, wenn „Ziel je Auflage“ an ist`),
    experte && s.feuer && s.t_maximum !== null && wertKarte("T-Maximum Phase", zahl(s.t_maximum), "°C", s.phase_seit !== null ? `Phase seit ${new Date(s.phase_seit * 1000).toLocaleTimeString("de-DE", { hour: "2-digit", minute: "2-digit" })} Uhr` : null));

  const ad = s.abbrand_dauer;
  const kennzahl = (titel, wert) => h("div", {}, h("div", { klasse: "etikett" }, titel), h("b", {}, wert));
  const minuten = (m) => m === null || m === undefined ? "–" : dauer(m * 60);
  const dauerKarte = ad && h("div", { klasse: "karte" }, h("h2", {}, "Abbrand-Dauer"),
    h("div", { klasse: "vorschlag" },
      kennzahl("Aktueller Abbrand", ad.aktuell_min === null ? "läuft nicht" : minuten(ad.aktuell_min)),
      kennzahl("Letzter Abbrand", minuten(ad.letzte_min)),
      kennzahl("Ø heute", minuten(ad.schnitt_heute_min)),
      kennzahl("Abbrände heute", zahl(ad.anzahl_heute)),
      kennzahl("Ø gesamt", minuten(ad.schnitt_gesamt_min)),
      kennzahl("Abbrände gesamt", zahl(ad.anzahl_gesamt)),
      ad.nachlegen_aktuell !== null && ad.nachlegen_aktuell !== undefined
        ? kennzahl("Nachgelegt (laufend)", zahl(ad.nachlegen_aktuell))
        : kennzahl("Nachgelegt (letzter)", ad.nachlegen_letzte === null || ad.nachlegen_letzte === undefined ? "–" : zahl(ad.nachlegen_letzte))),
    h("p", { klasse: "leise" }, `Ein Abbrand endet unter ${zahl(ad.t_glut)} °C oder beim nächsten Nachlegen mit Anheizen. Nachlegen im heißen Abbrand setzt ihn fort. Fehlstarts zählen nicht; mit Türkontakt zählt ein Feuer auch dann, wenn das Abgas nach dem Nachlegen deutlich steigt, ohne den Abbrand zu erreichen.`));
  const fehlerKarte = s.modus === "betrieb" && (s.stoerung || s.klappe_folgt_nicht || s.betrieb.stoerung) && h("div", { klasse: "karte", stil: "--farbe:var(--fehler)" },
    h("h2", {}, "Fehler quittieren"),
    h("p", {}, "Ursache beheben, dann quittieren. Ist der Ofen kalt, geht die Steuerung zurück in Standby, sonst in die passende Phase. Besteht der Fehler weiter, meldet er sich wieder."),
    h("p", { stil: "margin-top:10px" }, h("button", { klasse: "haupt", onclick: quittieren }, "Fehler quittieren")));
  const klappeWarnung = s.klappe_folgt_nicht && h("div", { klasse: "karte", stil: "--farbe:var(--fehler)" }, h("h2", {}, "Klappe folgt nicht"),
    h("p", {}, "Die Rückmeldung passt nicht zur Sollstellung. Bitte Antrieb, Verdrahtung und Rückmeldung prüfen."));

  const fu = s.fuehler;
  const FUEHLER_TEXT = fu && { lernt: `lernt noch (${zahl(fu.proben)} von ${fu.proben_noetig} Messungen bei kaltem Ofen)`, ok: "in Ordnung", korrigiert: `Versatz ${zahl(fu.versatz, 1)} K, wird ausgeglichen`, auffaellig: "bitte prüfen" };
  const fuehlerKarte = fu && (experte || fu.hinweise.length > 0) && h("div", { klasse: "karte", stil: fu.hinweise.length ? "--farbe:var(--fehler)" : null },
    h("h2", {}, "Abgasfühler"),
    fu.hinweise.map((t) => h("p", { klasse: "warnung" }, t)),
    fu.ueberbrueckt && h("p", { klasse: "warnung" }, "Der Fühler liefert gerade nichts. Die App rechnet kurz mit dem letzten Wert weiter."),
    h("p", {}, `Genauigkeit: ${FUEHLER_TEXT[fu.zustand]}`),
    h("p", {}, fu.drift === null ? `Verschmutzung: lernt noch (${zahl(fu.abbraende)} von ${fu.abbraende_noetig} Abbränden)` : `Verschmutzung: ${zahl(fu.drift * 100)} % des gelernten Werts (unter 70 % oder über 140 % meldet sich die App)`),
    h("p", { klasse: "leise" }, "Bei kaltem Ofen vergleicht die App den Fühler mit dem Wärmetauscher, im Abbrand mit der Wasserleistung."),
    h("p", { stil: "margin-top:8px" }, h("button", { klasse: "textknopf", onclick: async () => { if (!confirm("Fühler getauscht oder umgebaut? Die App lernt die Vergleichswerte dann neu.")) return; try { await api("api/fuehler/neu_lernen", {}); toast("Die App lernt den Fühler neu."); aktualisieren(); } catch (f2) { melden(f2); } } }, "Fühler getauscht: neu lernen")));
  const band = h("div", { klasse: "karte", stil: `--farbe:${f};--auf-farbe:${schriftAuf(farbe(farbName))}` }, h("div", { klasse: "etikett" }, "Ablauf"),
    h("div", { klasse: "band" }, s.phasenband.map((p) => h("span", { klasse: p === s.phase ? "aktiv" : "" }, p))));

  const app = s.app.neu;
  const leistungKarte = h("div", { klasse: "karte" }, h("div", { klasse: "zeile" },
    h("div", {}, h("div", { klasse: "etikett" }, "Leistung"),
      h("div", { klasse: "modus", role: "group", "aria-label": "Leistung" }, ["Eco", "Normal", "Power"].map((m) => h("button", { type: "button", "aria-pressed": String(m === s.leistung), onclick: () => leistungWaehlen(m) }, m))),
      h("div", { klasse: "leise", stil: "margin-top:4px" }, `Ziel ${zahl(s.ziel)} °C`, s.leistung_eigen && s.leistung_live && automationAn(s.betrieb) && s.leistung_live !== s.leistung ? ` · deine Automation läuft auf ${s.leistung_live}` : "", s.betrieb.stoerstellung ? " · wirkt nach dem Wiedereinschalten" : s.modus !== "betrieb" && s.betrieb.motorisiert ? " · wirkt erst bei eingeschalteter Regelung" : "")),
    h("div", {}, h("div", { klasse: "etikett" }, "Brennstoff"),
      h("div", { klasse: "modus", role: "group", "aria-label": "Brennstoff" }, ["Holz", "Briketts"].map((b) => h("button", { type: "button", "aria-pressed": String(b === s.brennstoff), onclick: () => brennstoffWaehlen(b) }, b))),
      h("div", { klasse: "leise", stil: "margin-top:4px" }, s.brikett_nachlauf_bis ? `Briketts glühen nach: Klappe offen bis mind. ${uhrzeit(s.brikett_nachlauf_bis)}` : "jederzeit umstellbar")),
    h("div", {}, h("div", { klasse: "etikett" }, s.betrieb.stoerstellung ? "Die App hält" : s.modus === "betrieb" ? "Die App steuert" : "Die App würde jetzt"), s.betrieb.stoerstellung ? h("div", {}, `Störstellung, Klappe ${zahl(s.betrieb.stoerstellung.klappe)} %`) : app ? h("div", {}, `${app.phase}, Klappe ${app.klappe} %`) : h("div", { klasse: "leise" }, "noch keine Berechnung")),
    s.tuerkontakt_vorhanden && s.tuer_offen !== null && h("div", {}, h("div", { klasse: "etikett" }, "Tür"), h("div", {}, s.tuer_offen ? "offen" : "geschlossen")),
    s.lueftung_frei !== null && h("div", {}, h("div", { klasse: "etikett" }, "Lüftung"), h("div", {}, s.lueftung_frei ? "frei" : "gesperrt"))));

  const r = s.reinigung;
  const reinigung = r && (r.faellig || r.bald) && h("div", { klasse: "karte", stil: `--farbe:var(${r.faellig ? "--fehler" : "--nachlegen"})` },
    h("h2", {}, r.faellig ? "Wärmetauscher reinigen" : "Reinigung bald fällig"),
    h("p", {}, r.faellig ? `Seit der letzten Reinigung ${zahl(r.gefahren_h, 0)} Brennstunden, eingestellt sind ${zahl(r.intervall_h, 0)}.`
      : `Noch etwa ${zahl(r.rest_h, 0)} von ${zahl(r.intervall_h, 0)} Brennstunden.`),
    h("p", { klasse: "leise" }, "Wenn du gereinigt hast, bestätige es. Dann beginnt die Zählung neu."),
    h("p", { stil: "margin-top:10px" }, h("button", { klasse: "haupt", onclick: async () => { try { await api("api/reinigung/bestaetigen", {}); toast("Reinigung gespeichert."); aktualisieren(); } catch (f) { melden(f); } } }, "Gereinigt")));
  const wa = s.wasser;
  const WASSER_FARBE = { ok: "--ok", hinweis: "--nachlegen", warnung: "--warn", alarm: "--fehler" };
  const WASSER_TITEL = { ok: "Wasserseite in Ordnung", hinweis: "Wasserseite: Hinweis", warnung: "Wasserseite: Warnung", alarm: "Wasserseite: Alarm" };
  const wasser = wa && (wa.stufe !== "ok" || wa.leistung_kw !== null || wa.energie_heute_kwh !== null || wa.leistung_problem || wa.energie_problem) &&
    h("div", { klasse: "karte", stil: `--farbe:var(${WASSER_FARBE[wa.stufe]})` },
      h("h2", {}, WASSER_TITEL[wa.stufe]),
      wa.befunde.map((b) => h("div", { klasse: "meldung" }, h("span", { klasse: "chip" }, b.stufe === "alarm" ? "Alarm" : b.stufe === "warnung" ? "Warnung" : "Hinweis"), " ", b.text,
        b.wert !== null && h("span", { klasse: "leise" }, ` (jetzt ${zahl(b.wert, 1)} °C)`))),
      (wa.leistung_kw !== null || wa.energie_heute_kwh !== null) && h("div", { klasse: "raster", stil: "margin-top:8px" },
        wa.leistung_kw !== null && wertKarte("Wärmeleistung", zahl(wa.leistung_kw, 1), "kW"),
        wa.energie_heute_kwh !== null && wertKarte("Wärme heute", zahl(wa.energie_heute_kwh, 1), "kWh")),
      wa.leistung_problem && h("div", { klasse: "warnung" }, `Leistung: ${wa.leistung_problem}`),
      wa.energie_problem && h("div", { klasse: "warnung" }, `Energie: ${wa.energie_problem}`),
      h("p", { klasse: "leise", stil: "margin-top:8px" }, "Die App beobachtet nur und schaltet auf der Wasserseite nichts. Sie ersetzt keine Sicherheitseinrichtung."));
  const fehlt = s.fehlende_pflicht.length > 0 && h("div", { klasse: "karte" }, h("h2", {}, "Noch einzurichten"),
    h("p", {}, `Bitte unter Ein-/Ausgänge zuweisen: ${s.fehlende_pflicht.join(", ")}.`),
    h("p", { stil: "margin-top:10px" }, h("button", { klasse: "haupt", onclick: () => gehe("eingaenge") }, "Jetzt zuweisen")));
  const einrichtung = s.einrichtung.length > 0 && h("div", { klasse: "karte" }, h("h2", {}, "Einrichtung noch nicht fertig"),
    h("p", { klasse: "leise" }, `${s.einrichtung.length === 1 ? "Eine Angabe fehlt" : `${s.einrichtung.length} Angaben fehlen`} noch. Ofenart, Puffer und Wärmeerzeuger stehen unter Anlage, die Sensoren unter Ein-/Ausgänge.`),
    h("p", { stil: "margin-top:10px" }, h("button", { klasse: "textknopf", onclick: () => gehe("anlage") }, "Zur Anlage"), " ", h("button", { klasse: "textknopf", onclick: () => gehe("eingaenge") }, "Zu den Ein-/Ausgängen")));
  zeige(...[ansichtUmschalter(), einmessenStartKarte(s), stoerungKarte(s), fehlt, einrichtung, fehlerKarte, klappeWarnung, wasser, fuehlerKarte, reinigung, leistungKarte, karte, restholzKarte(s), brikettKarte(s), werte, dauerKarte, band, handKarte(s)].filter(Boolean));
}

// ---- Kosten ------------------------------------------------------------
let kostenMenge = 1000;
const euro = (w, waehrung, stellen = 2) => w === null || w === undefined ? "–" : `${zahl(w, stellen)} ${waehrung}`;
const ART_TEXT = { gemessen: "gemessen", schaetzung: "Schätzung", gemischt: "teils gemessen, teils geschätzt", modell: "Schätzung", keine: "noch keine Daten" };
const artChip = (art) => art && h("span", { klasse: "chip" + (art === "gemessen" ? " eigen" : "") }, ART_TEXT[art] || art);
async function kostenSenden(daten, text) {
  try { await api("api/wirtschaft", daten); toast(text); kostenZeichnen(); } catch (f) { melden(f); }
}
function vergleichKarte(d) {
  const v = d.vergleich, w = d.waehrung, holz = v.zeilen.find((z) => z.schluessel === "holz");
  const menge = h("input", { type: "number", min: 1, step: "any", value: kostenMenge, inputmode: "decimal", "aria-label": "Nutzwärme in kWh",
    onchange: (e) => { const x = Number(e.target.value); if (x > 0) { kostenMenge = x; kostenZeichnen(); } else { toast("Bitte eine Menge über 0 eingeben."); e.target.value = kostenMenge; } } });
  const zeile = (z) => h("tr", {}, h("th", { scope: "row" }, z.titel, z.kostenlos && h("span", { klasse: "chip" }, "kostenlos")),
    h("td", {}, zahl(z.je_kwh, 4)), h("td", {}, zahl(z.kosten, 2)),
    h("td", {}, z.schluessel === "holz" || z.differenz === null ? "–" : `${z.differenz > 0 ? "+" : ""}${zahl(z.differenz, 2)}`));
  return [h("div", { klasse: "karte" }, h("h2", {}, "Brennstoffvergleich"),
      h("p", { klasse: "leise" }, "Was kostet dieselbe Nutzwärme mit Holz und mit deinen anderen Wärmeerzeugern? Der günstigste steht oben."),
      h("div", { klasse: "angaben", stil: "margin:8px 0" }, angabe("Nutzwärme", menge, h("span", { klasse: "leise" }, "kWh"))),
      v.zeilen.length > 0 ? h("div", { klasse: "matrix" }, h("table", { klasse: "kosten" },
        h("thead", {}, h("tr", {}, h("th", {}, "Wärmequelle"), h("th", {}, `${w}/kWh`), h("th", {}, `Summe ${w}`), h("th", {}, holz ? `Diff. ${w}` : ""))),
        h("tbody", {}, v.zeilen.map(zeile)))) : h("p", {}, "Noch nichts zu vergleichen."),
      holz && v.zeilen.length > 1 && h("p", { klasse: "leise", stil: "margin-top:8px" }, `Summe: Kosten für ${zahl(v.menge_kwh)} kWh Nutzwärme. Diff.: Unterschied zu Holz, plus heißt teurer, minus günstiger.`)),
    v.fehlt.length > 0 && h("div", { klasse: "karte" }, h("h2", {}, "Nicht im Vergleich"),
      v.fehlt.map((f) => h("div", { klasse: "meldung" }, h("b", {}, `${f.titel}: `), f.grund))),
    d.hinweise.length > 0 && h("div", { klasse: "karte" }, h("h2", {}, "Das fehlt noch"), d.hinweise.map((x) => h("div", { klasse: "meldung" }, x.text)),
      h("p", { stil: "margin-top:10px" }, h("button", { klasse: "neben", onclick: () => gehe("anlage") }, "Zur Anlage")))];
}
const AMORT_TITEL = { amortisiert: "Eingespielt", prognose: "Auf dem Weg", keine_amortisation: "Keine Amortisation", zu_wenig_daten: "Noch zu wenig Daten", unbekannt: "Noch nicht berechenbar" };
function amortisationKarte(d) {
  const a = d.amortisation, w = d.waehrung;
  const wert = (t, x) => h("div", {}, h("div", { klasse: "etikett" }, t), h("b", {}, x));
  const farbe_ = a.status === "keine_amortisation" ? "--fehler" : a.status === "amortisiert" ? "--ok" : "--abbrand";
  const tage = a.tage_gemessen + a.tage_modell;
  return h("div", { klasse: "karte", stil: `--farbe:var(${farbe_})` },
    h("div", { klasse: "zeile" }, h("h2", {}, "Amortisation"), artChip(a.art)),
    h("p", {}, h("b", {}, AMORT_TITEL[a.status] || a.status), a.hinweis && ` – ${a.hinweis}`),
    a.prozent !== null && [h("div", { klasse: "fortschritt" }, h("i", { stil: `width:${a.prozent}%` })), h("div", { klasse: "leise" }, `${zahl(a.prozent, 1)} % der Investition eingespielt`)],
    h("div", { klasse: "vorschlag", stil: "margin-top:10px" },
      wert("Netto bisher", euro(a.netto_eur, w, 0)), a.rest_eur !== null && wert("Noch offen", euro(a.rest_eur, w, 0)),
      a.prognose_jahre !== null && wert("Prognose", `${zahl(a.prognose_jahre, 1)} Jahre`), a.jahresertrag_eur != null && wert("Ertrag je Jahr", euro(a.jahresertrag_eur, w, 0)), wert("Kaminwärme", `${zahl(a.kaminwaerme_kwh, 0)} kWh`)),
    h("p", { klasse: "leise", stil: "margin-top:8px" }, `Netto = Einsparung ${euro(a.einsparung_eur, w, 0)} − Brennstoff ${euro(a.holz_eur, w, 0)} − laufende Kosten ${euro(a.laufend_eur, w, 0)}. ` +
      (tage ? `Kamintage: ${a.tage_gemessen} gemessen, ${a.tage_modell} geschätzt.` : "") +
      (a.tage_unvollstaendig ? ` Bei ${a.tage_unvollstaendig} Tagen fehlt ein Preis, sie zählen ohne Einsparung.` : "")),
    a.art === "schaetzung" && h("p", { klasse: "leise" }, "Geschätzt heißt: aus dem Holz und deinen Nutzungsgraden gerechnet. Mit Energiezähler, Außentemperatur und Referenz wird gemessen."),
    d.amortisation_hinweise.map((x) => h("div", { klasse: "meldung" }, x.text)));
}
function heuteKarte(d) {
  const n = d.heute_auflagen;
  return h("div", { klasse: "karte" }, h("h2", {}, "Auflagen heute"),
    h("div", { klasse: "zeile" },
      h("div", {}, h("b", { stil: "font-size:1.6rem" }, String(n)), h("div", { klasse: "leise" }, d.kg_je_auflage ? `je ${zahl(d.kg_je_auflage, 1)} kg Holz` : d.holz && d.holz.quelle === "waerme" ? "Holz je Auflage fehlt (unter Anlage)" : "Holz je Auflage fehlt (unter Anlage), die Holzkosten bleiben leer")),
      h("div", { klasse: "umschalter", role: "group", "aria-label": "Auflagen korrigieren" },
        h("button", { type: "button", disabled: n === 0, "aria-label": "Eine Auflage weniger", onclick: () => kostenSenden({ aktion: "auflage", delta: -1 }, "Auflage abgezogen.") }, "−"),
        h("button", { type: "button", "aria-label": "Eine Auflage mehr", onclick: () => kostenSenden({ aktion: "auflage", delta: 1 }, "Auflage nachgetragen.") }, "+"))),
    h("p", { klasse: "leise", stil: "margin-top:8px" }, "Die App zählt, wenn das Feuer vom Anheizen in den Abbrand geht. Hat sie eine verpasst oder doppelt gezählt, korrigierst du hier."));
}
// ---- Holzmenge ---------------------------------------------------------
// Die Seite wird nach jeder Aktion neu gezeichnet. Ungespeicherte Eingaben und aufgeklappte Teile bleiben hier stehen.
let holzEntwurf = {};        // nur die geänderten Felder von „Holz einstellen“
let holzOffen = false, wiegenOffen = false, wiegenKg = "";
const HEIZWERT_QUELLE = { holzart: "aus Holzart und Feuchte", anlage: "Angabe unter Anlage", vorgabe: "Vorgabe" };
const GEWICHT_QUELLE = { anlage: "Angabe unter Anlage", holzart: "aus der Holzart", vorgabe: "Vorgabe" };
const mitEinheit = (x, einheit, stellen = 0) => x === null || x === undefined ? "–" : `${zahl(x, stellen)} ${einheit}`;
const tagText = (z) => new Date(typeof z === "number" ? z * 1000 : z).toLocaleDateString("de-DE", { day: "2-digit", month: "2-digit", year: "numeric" });
async function holzSenden(daten, text, danach) {
  try { await api("api/wirtschaft", daten); if (danach) danach(); toast(text); kostenZeichnen(); } catch (f) { melden(f); }
}
function holzWerte(x) {
  if (!x.zaehler) return h("p", { stil: "margin-top:8px" }, "Dafür ist ein Wärmemengenzähler nötig. Du weist ihn unter ", h("button", { klasse: "textknopf", onclick: () => gehe("eingaenge") }, "Ein-/Ausgänge"), " zu.");
  const wert = (t, gross, zusatz) => h("div", {}, h("div", { klasse: "etikett" }, t), h("b", {}, gross), zusatz && h("div", { klasse: "leise" }, zusatz));
  const z = x.tage30;
  return [h("div", { klasse: "vorschlag" },
      wert("Heute", mitEinheit(x.heute && x.heute.kg, "kg", 1)),
      wert("30 Tage", mitEinheit(z && z.kg, "kg")),
      wert("Gesamt", mitEinheit(x.gesamt && x.gesamt.kg, "kg"), x.gesamt && mitEinheit(x.gesamt.rm, "rm", 2)),
      wert("Mittel je Auflage", mitEinheit(z && z.kg_je_auflage, "kg", 1), "30 Tage")),
    z && z.kg_nach_auflagen > 0 && h("p", { klasse: "leise" }, `Zum Vergleich: Nach Auflagen gerechnet wären es in 30 Tagen ${zahl(z.kg_nach_auflagen)} kg.`)];
}
function holzSicherheit(x) {
  const l = x.letzte_wiegung;
  const stand = !x.gewogen ? "Die Menge ist grob, etwa ±25 %. Wiegen macht es genauer."
    : l ? `Die Menge ist kalibriert am ${tagText(l.bis)}, mit ${zahl(l.kg, 1)} kg.` : "Die Menge ist durch Wiegen kalibriert.";
  return h("p", { klasse: "leise", stil: "margin-top:8px" }, `${stand} Je Auflage gibt es keine Menge: Die Wärme läuft nach und vermischt sich mit der nächsten Auflage.`);
}
function holzEinstellen(x) {
  const wert = (name) => name in holzEntwurf ? holzEntwurf[name] : x[name];
  const art = klappliste(wert("art") ?? "", [["", "wie unter Anlage"], ...x.arten.map((a) => [a.schluessel, a.titel])], "Holzart", (w) => { holzEntwurf.art = w || null; });
  const feuchte = h("input", { type: "number", min: 0, step: "any", inputmode: "decimal", value: wert("feuchte") ?? "", placeholder: String(x.feuchte_vorgabe), "aria-label": "Holzfeuchte in Prozent",
    oninput: (e) => { holzEntwurf.feuchte = e.target.value === "" ? null : Number(e.target.value); } });
  const quelle = klappliste(wert("quelle"), [["auflagen", "Auflagen × kg"], ["waerme", "gemessener Wärme"]], "Holzkosten aus", (w) => { holzEntwurf.quelle = w; });
  quelle.options[1].disabled = !x.zaehler;
  const rm = x.kg_je_rm_holzart;
  const abweichend = rm !== null && rm !== undefined && zahl(rm) !== zahl(x.kg_je_rm);
  return h("details", { klasse: "unterteil", open: holzOffen, ontoggle: (e) => { holzOffen = e.target.open; } }, h("summary", {}, "Holz einstellen"),
    h("div", { klasse: "angaben" }, angabe("Holzart", art), angabe("Holzfeuchte (wie am Messgerät)", feuchte, h("span", { klasse: "leise" }, "%")), angabe("Holzkosten aus", quelle)),
    x.zu_feucht && h("p", { klasse: "warnung" }, "Das Holz ist zu feucht: Über 25 % ist nach der 1. BImSchV nicht zulässig."),
    h("p", { klasse: "leise", stil: "margin-top:8px" }, `Heizwert: ${zahl(x.heizwert, 1)} kWh/kg (${HEIZWERT_QUELLE[x.heizwert_quelle] || x.heizwert_quelle}).`),
    h("p", { klasse: "leise" }, `Gewicht je Raummeter: ${zahl(x.kg_je_rm)} kg (${GEWICHT_QUELLE[x.kg_je_rm_quelle] || x.kg_je_rm_quelle}).` + (abweichend ? ` Für die Holzart wären es ${zahl(rm)} kg.` : "")),
    h("p", { klasse: "leise", stil: "margin-top:8px" }, "Die Wahl der Kostengrundlage gilt ab heute, frühere Tage bleiben." + (x.zaehler ? "" : " „Gemessene Wärme“ braucht einen Wärmemengenzähler.")),
    h("div", { klasse: "knopfzeile" }, h("button", { klasse: "haupt", onclick: () => holzSenden({ aktion: "holz", werte: { ...holzEntwurf } }, "Gespeichert.", () => { holzEntwurf = {}; }) }, "Speichern")));
}
function holzWiegen(x) {
  const lauf = x.wiegung, l = x.letzte_wiegung;
  // Ohne Zähler lässt sich nichts neu wiegen; laufende oder alte Kalibrierung bleibt bedienbar.
  if (!x.zaehler && !lauf && !l && !x.gewogen) return null;
  const abbrechen = () => confirm("Wiegung abbrechen? Die bisher gezählte Wärme und die Auflagen dieser Wiegung entfallen.")
    && holzSenden({ aktion: "wiegung_abbrechen" }, "Wiegung abgebrochen.", () => { wiegenKg = ""; });
  const knopfAbbrechen = h("button", { klasse: "neben", onclick: abbrechen }, "Abbrechen");
  const beenden = () => {
    const kg = Number(wiegenKg);
    if (!(kg > 0)) return toast("Bitte das gewogene Holz in kg eintragen.");
    holzSenden({ aktion: "wiegung_beenden", kg }, "Wiegung übernommen.", () => { wiegenKg = ""; });
  };
  const laeuft = lauf && [
    h("p", { stil: "margin-top:12px" }, h("b", {}, "Wiegung läuft"), ` seit ${uhr(lauf.seit)}: ${zahl(lauf.kwh, 1)} kWh, ${zahl(lauf.auflagen)} Auflagen.`),
    ...(lauf.ungueltig ? [h("p", { klasse: "warnung" }, lauf.ungueltig), h("div", { klasse: "knopfzeile" }, knopfAbbrechen)]
      : [h("div", { klasse: "angaben" }, angabe("Gewogenes Holz", h("input", { type: "number", min: 0, step: "any", inputmode: "decimal", value: wiegenKg, "aria-label": "Gewogenes Holz in kg",
            oninput: (e) => { wiegenKg = e.target.value; } }), h("span", { klasse: "leise" }, "kg"))),
          h("div", { klasse: "knopfzeile" }, h("button", { klasse: "haupt", onclick: beenden }, "Beenden und übernehmen"), knopfAbbrechen)])];
  return h("details", { klasse: "unterteil", open: Boolean(lauf) || wiegenOffen, ontoggle: (e) => { wiegenOffen = e.target.open; } }, h("summary", {}, "Durch Wiegen kalibrieren"),
    h("ol", { klasse: "schritte" },
      h("li", {}, "Bei kaltem Ofen die Wiegung starten."),
      h("li", {}, "Jedes Holz vor dem Auflegen wiegen und zusammenzählen. Keine Briketts."),
      h("li", {}, `Nach einigen Heiztagen bei kaltem Ofen die Summe eintragen und beenden. Mindestens ${zahl(x.wiegen_min_kg)} kg, besser 20 kg.`)),
    laeuft || (x.zaehler && h("div", { klasse: "knopfzeile" }, h("button", { klasse: "neben", onclick: () => holzSenden({ aktion: "wiegung_starten" }, "Wiegung gestartet.", () => { wiegenKg = ""; }) }, "Wiegung starten"))),
    (x.gewogen || l) && h("div", { klasse: "betrieb-frage" },
      h("p", {}, h("b", {}, "Letzte Wiegung"), l ? ` vom ${tagText(l.bis)}: ${zahl(l.kg, 1)} kg, ${zahl(l.kwh, 1)} kWh.` : ""),
      h("p", { klasse: "leise" }, `Im Wasser landen ${zahl(x.wasseranteil * 100)} % der Holzenergie, ${zahl(x.kwh_je_kg, 1)} kWh je kg.`),
      h("button", { klasse: "textknopf", onclick: () => confirm("Kalibrierung löschen? Dann rechnet die App wieder mit dem Vorgabewert.")
        && holzSenden({ aktion: "wiegung_verwerfen" }, "Kalibrierung gelöscht.") }, "Kalibrierung löschen")));
}
function holzmengeKarte(d) {
  const x = d.holz;
  return h("div", { klasse: "karte" },
    h("div", { klasse: "zeile" }, h("h2", {}, "Holzmenge"), artChip("schaetzung")),
    holzWerte(x), x.zaehler && holzSicherheit(x), holzEinstellen(x), holzWiegen(x));
}
function tageKarte(d) {
  if (d.tage.length === 0) return h("div", { klasse: "karte" }, h("h2", {}, "Tageswerte"), h("p", { klasse: "leise" }, "Noch keine Tage gebucht. Die Buchführung beginnt mit dem nächsten Takt der App."));
  const w = d.waehrung;
  const zeile = (t) => h("tr", {}, h("th", { scope: "row" }, new Date(t.tag).toLocaleDateString("de-DE", { day: "2-digit", month: "2-digit" }), t.vorlaeufig && h("span", { klasse: "chip" }, "heute")),
    h("td", {}, zahl(t.auflagen), t.brikett_auflagen ? ` (${zahl(t.brikett_auflagen)} B)` : ""), h("td", {}, zahl(t.kaminwaerme_kwh, 0)), h("td", {}, zahl(t.holz_kg_waerme, 1)), h("td", {}, zahl(t.holz_eur + (t.brikett_eur || 0), 2)),
    h("td", {}, t.einsparung_eur === null ? "–" : zahl(t.einsparung_eur, 2)), h("td", {}, t.art ? (t.art === "gemessen" ? "gemessen" : "geschätzt") : "–"));
  return h("div", { klasse: "karte" }, h("h2", {}, "Tageswerte"),
    h("div", { klasse: "matrix" }, h("table", { klasse: "kosten tage" },
      h("thead", {}, h("tr", {}, h("th", {}, "Tag"), h("th", {}, "Aufl."), h("th", {}, "kWh"), h("th", {}, "Holz kg"), h("th", {}, `Brennst. ${w}`), h("th", {}, `Spart ${w}`), h("th", {}, "Art"))),
      h("tbody", {}, d.tage.map(zeile)))),
    h("p", { klasse: "leise", stil: "margin-top:8px" }, "Aufl. zählt alle Auflagen, „B“ davon die mit Briketts. kWh ist die Kaminwärme. „Holz kg“ ist aus der Wasserwärme geschätzt und fehlt, wenn der Zähler den Tag nicht ganz gesehen hat. Gemessen wird ein Tag erst nach Mitternacht, heute gilt die Schätzung. Das Geld wird zum Preis des Tages gebucht."));
}
function einstellungenKarte(d) {
  const e = d.einstellungen, w = d.waehrung, werte = Object.fromEntries(Object.entries(e).map(([n, x]) => [n, x.wert]));
  const feld = (name, einheit, hilfe) => zahlAngabe(werte, name, e[name].titel + (hilfe ? ` (${hilfe})` : ""), einheit, e[name].vorgabe ?? "leer");
  const saldo = { ...d.saldo };
  const r = d.referenz;
  return [h("details", { klasse: "karte" }, h("summary", {}, "Amortisation einstellen"),
      h("div", { klasse: "angaben", stil: "margin-top:10px" }, feld("investition", w), feld("laufende_kosten_jahr", `${w}/Jahr`, "z. B. Schornsteinfeger, Wartung"), feld("jahreswaerme_kwh", "kWh", "für die Prognose"),
        feld("brikett_kg_je_auflage", "kg", "Arena Aqua 2.0: höchstens 2,12 kg"), e.brikett_kg_zugabe && feld("brikett_kg_zugabe", "kg"), feld("brikett_eur_je_kg", `${w}/kg`, "Briketts")),
      h("h3", { stil: "margin-top:14px" }, "Referenz der bisherigen Heizung"),
      h("p", { klasse: "leise" }, "Verbrauch an einem Tag ohne Feuer: größter Wert aus a − b × Außentemperatur und Sockel, in kWh Endenergie je Tag. Ohne Referenz wird die Einsparung geschätzt."),
      h("div", { klasse: "angaben" }, feld("referenz_a", "kWh"), feld("referenz_b", "kWh/K"), feld("referenz_sockel", "kWh")),
      h("div", { klasse: "vorschlagbox" },
        h("b", {}, "Referenz lernen"), h("p", { klasse: "leise" }, r.ok ? `Vorschlag aus ${r.tage} Tagen ohne Feuer: a = ${zahl(r.a, 1)}, b = ${zahl(r.b, 2)}, Sockel = ${zahl(r.sockel, 1)}.` : r.grund),
        r.ok && h("button", { klasse: "neben", onclick: () => kostenSenden({ aktion: "referenz_uebernehmen" }, "Referenz übernommen.") }, "Vorschlag übernehmen")),
      h("h3", { stil: "margin-top:14px" }, "Aufteilung der Ofenwärme"),
      h("p", { klasse: "leise" }, "Mit Wärmemengenzähler gilt: Wasserwärme + Wasserwärme × Verhältnis × Anteil. Ohne Zähler rechnet die App aus dem Holz."),
      h("div", { klasse: "angaben" }, feld("raum_wasser_verhaeltnis", null), feld("aufstellraum_anteil", null)),
      h("div", { klasse: "leiste" }, h("button", { klasse: "haupt", onclick: () => kostenSenden({ aktion: "einstellungen", werte }, "Gespeichert.") }, "Speichern"))),
    h("details", { klasse: "karte" }, h("summary", {}, "Eröffnungssaldo"),
      h("p", { klasse: "leise", stil: "margin-top:10px" }, "Summen aus der Zeit vor der App, zum Beispiel aus deinen bisherigen Zählern. Sie gehen in die Amortisation ein."),
      h("div", { klasse: "angaben" }, Object.entries(d.saldo_felder).map(([n, t]) => zahlAngabe(saldo, n, t, n.endsWith("eur") ? w : n.endsWith("kwh") ? "kWh" : n === "holz_kg" ? "kg" : null, "0"))),
      h("div", { klasse: "leiste" }, h("button", { klasse: "haupt", onclick: () => kostenSenden({ aktion: "eroeffnung", werte: saldo }, "Eröffnungssaldo gespeichert.") }, "Speichern")))];
}
async function kostenZeichnen() {
  const d = await api(`api/wirtschaft?kwh=${encodeURIComponent(kostenMenge)}`);
  zeige(h("div", { klasse: "kopf" }, h("h1", {}, "Kosten"), h("p", { klasse: "leise" }, d.rechenhilfe)),
    d.amortisation && amortisationKarte(d), d.amortisation && heuteKarte(d), d.holz && holzmengeKarte(d), vergleichKarte(d), d.amortisation && tageKarte(d), d.amortisation && einstellungenKarte(d));
}

// ---- Anlage ------------------------------------------------------------
const EINHEIT_TEXT = { rm: "Raummeter", srm: "Schüttraummeter" };
const NUR_ENERGIE = ["kWh", "MWh"];
function angabe(titel, ...kinder) { return h("label", { klasse: "angabe" }, h("span", { klasse: "leise" }, titel), h("div", { klasse: "eingabe" }, kinder)); }
function klappliste(wert, einheiten, titel, beiWechsel) {
  return h("select", { "aria-label": titel, onchange: (e) => beiWechsel(e.target.value) }, einheiten.map(([w, t]) => h("option", { value: w, selected: w === wert }, t)));
}
function zahlAngabe(objekt, name, titel, einheit, vorgabe) {
  return angabe(titel, h("input", { type: "number", step: "any", value: objekt[name] ?? "", placeholder: vorgabe ?? "", "aria-label": titel, oninput: (e) => { objekt[name] = e.target.value === "" ? null : Number(e.target.value); } }), einheit && h("span", { klasse: "leise" }, einheit));
}
function rueckmeldungAngaben(p, r) {
  // Rückmeldung der Klappe: Messwert bei zu und auf, in der Einheit des Sensors. Leer heißt Vorgabe der Einheit.
  if (!r) return null;
  const einheit = r.einheit || "%";
  const vorgabe = r.vorgabe || [null, null];
  const jetzt = r.wert !== null && (r.prozent !== null
    ? `Jetzt ${zahl(r.wert, 2)} ${einheit} → ${zahl(r.prozent)} %`
    : `Jetzt ${zahl(r.wert, 2)} ${einheit}, ohne Werte für zu und auf nicht umrechenbar`);
  return h("div", { stil: "margin:0 0 12px" },
    h("div", { klasse: "etikett" }, "Rückmeldung der Klappe"),
    h("p", { klasse: "leise" }, `Welcher Messwert von ${r.entitaet} heißt zu und welcher auf? Leer lassen für die Vorgabe der Einheit. Ist zu größer als auf, gilt die Rückmeldung als invertiert.`),
    h("div", { klasse: "angaben" },
      zahlAngabe(p, "rueck_zu", "Rückmeldung bei zu (0 %)", einheit, vorgabe[0] !== null ? String(vorgabe[0]) : "eintragen"),
      zahlAngabe(p, "rueck_auf", "Rückmeldung bei auf (100 %)", einheit, vorgabe[1] !== null ? String(vorgabe[1]) : "eintragen")),
    jetzt && h("p", { klasse: "leise", stil: "margin-top:4px" }, jetzt, " (mit den gespeicherten Werten)"));
}
function jaNein(objekt, name, titel, hilfe, neu) {
  return h("label", { klasse: "schalter" }, h("input", { type: "checkbox", checked: objekt[name], onchange: (e) => { objekt[name] = e.target.checked; neu(); } }), h("span", {}, h("b", {}, titel), h("div", { klasse: "leise" }, hilfe)));
}
function hinweisKarte(hinweise, titel) {
  return hinweise.length > 0 && h("div", { klasse: "karte" }, h("h2", {}, titel), hinweise.map((x) => h("div", { klasse: "meldung" }, h("b", {}, `${x.bereich}: `), x.text)));
}
function preisAngabe(b, art, waehrung, neu) {
  const einheiten = art.preis_einheiten.map((e) => [e, `je ${EINHEIT_TEXT[e] || e}`]);
  return [zahlAngabe(b, "preis", `Preis (${waehrung})`, null, "leer: kein Vergleich"),
    angabe("Preis gilt", klappliste(b.preis_einheit, einheiten, `Einheit des Preises ${art.titel}`, (w) => { b.preis_einheit = w; neu(); }))];
}
function erzeugerZeile(e, p, d, staende, neu) {
  const art = d.katalog.arten.find((a) => a.schluessel === e.art);
  if (!art.kostenlos) e.preis_einheit ??= art.preis_einheiten[0];
  e.zaehler_einheit ??= art.zaehler_einheiten[0];
  const wechseln = (w) => {
    const a = d.katalog.arten.find((x) => x.schluessel === w);
    Object.assign(e, { art: w, preis: null, preis_einheit: a.preis_einheiten[0] ?? null, nutzungsgrad: null, heizwert: null, zustandszahl: null, kg_je_srm: null, zaehler_einheit: a.zaehler_einheiten[0] });
    neu();
  };
  const menge = !art.kostenlos && [e.preis_einheit, e.zaehler_einheit].some((x) => !NUR_ENERGIE.includes(x));
  const gas = art.zustandszahl !== null;
  const stand = staende.get(e);
  const aktuell = stand && stand.zaehler === e.zaehler ? stand : null;
  return h("div", { klasse: "erzeuger" },
    h("div", { klasse: "zeile" }, h("div", { stil: "flex:1;min-width:180px" }, klappliste(e.art, d.katalog.arten.map((a) => [a.schluessel, a.titel]), "Art des Wärmeerzeugers", wechseln)),
      h("button", { klasse: "textknopf", onclick: () => { p.erzeuger.splice(p.erzeuger.indexOf(e), 1); neu(); } }, "Entfernen")),
    h("div", { klasse: "angaben" },
      zahlAngabe(e, "anteil", "Anteil an der ersetzten Wärme", "%", p.erzeuger.length === 1 ? "100" : null),
      art.kostenlos ? h("p", { klasse: "leise" }, "Zählt als kostenlos.") : preisAngabe(e, art, p.waehrung, neu),
      art.nutzungsgrad !== null && zahlAngabe(e, "nutzungsgrad", art.jaz ? "Jahresarbeitszahl" : "Nutzungsgrad (0,90 = 90 %)", null, art.nutzungsgrad),
      menge && art.heizwert !== null && zahlAngabe(e, "heizwert", gas ? "Brennwert" : "Heizwert", `kWh/${art.heizwert_je}`, art.heizwert),
      menge && gas && zahlAngabe(e, "zustandszahl", "Zustandszahl", null, art.zustandszahl),
      e.preis_einheit === "srm" && zahlAngabe(e, "kg_je_srm", "Gewicht", "kg/srm", art.kg_je_srm)),
    h("div", { klasse: "angaben" },
      h("div", { klasse: "angabe" }, h("span", { klasse: "leise" }, "Zähler (optional)"), auswahlFeld({ schluessel: "zaehler", domains: d.katalog.zaehler_domains, titel: `Zähler ${art.titel}` }, e)),
      angabe("Zähler misst in", klappliste(e.zaehler_einheit, art.zaehler_einheiten.map((x) => [x, x]), `Einheit des Zählers ${art.titel}`, (w) => { e.zaehler_einheit = w; neu(); }))),
    aktuell && aktuell.wert !== null && h("div", { klasse: "aktuell" }, `Aktuell: ${aktuell.wert}${aktuell.einheit ? " " + aktuell.einheit : ""}${aktuell.kwh !== null ? ` = ${zahl(aktuell.kwh, 0)} kWh` : ""}`),
    aktuell && aktuell.warnung && h("div", { klasse: "warnung" }, aktuell.warnung));
}
function holzKarte(p, d, neu) {
  const art = d.katalog.holz;
  p.holz.preis_einheit ??= art.preis_einheiten[0];
  const einheit = p.holz.preis_einheit;
  return h("div", { klasse: "karte" }, h("h2", {}, "Holz im Ofen"), h("p", { klasse: "leise" }, "Ohne Preis bleibt der Vergleich leer."),
    h("div", { klasse: "angaben" }, preisAngabe(p.holz, art, p.waehrung, neu),
      einheit !== "kWh" && zahlAngabe(p.holz, "heizwert", "Heizwert", "kWh/kg", art.heizwert),
      einheit === "rm" && zahlAngabe(p.holz, "kg_je_rm", "Gewicht", "kg/rm", art.kg_je_rm),
      einheit === "srm" && zahlAngabe(p.holz, "kg_je_srm", "Gewicht", "kg/srm", art.kg_je_srm),
      zahlAngabe(p.holz, "nutzungsgrad_ofen", "Nutzungsgrad des Ofens (0,80 = 80 %)", null, art.nutzungsgrad),
      zahlAngabe(p.holz, "kg_je_auflage", "Holz je Auflage", "kg", "leer: nicht bekannt")));
}
function ofenUmschalter(p, neu) {
  const knopf = ([wert, text]) => h("button", { type: "button", "aria-pressed": String(p.ofen === wert), onclick: () => { if (p.ofen !== wert) { p.ofen = wert; neu(); } } }, text);
  return h("div", { klasse: "umschalter", role: "group", "aria-label": "Betriebsart des Ofens" },
    [["luftgefuehrt", "Normal (luftgeführt)"], ["wassergefuehrt", "Wassergeführt"]].map(knopf));
}
async function anlageZeichnen() {
  const d = await api("api/profil"), p = d.profil;
  const staende = new Map(p.erzeuger.map((e, i) => [e, { zaehler: e.zaehler, ...d.zaehler[i] }]));
  const neu = () => {
    const wasser = p.ofen === "wassergefuehrt";
    zeige(h("div", { klasse: "kopf" }, h("h1", {}, "Anlage"), h("p", { klasse: "leise" }, "Beschreibe deinen Ofen und deine übrige Heizung. Die App zeigt danach nur, was dazu passt.")),
      h("div", { klasse: "karte" }, h("h2", {}, "Betriebsart"), ofenUmschalter(p, neu),
        h("p", { klasse: "leise", stil: "margin-top:8px" }, wasser ? "Die App liest zusätzlich Wärmetauscher, Puffer und Pumpe." : "Wassergrenzen und Puffer entfallen. Bereits gespeicherte Werte bleiben erhalten.")),
      !d.verbunden && h("div", { klasse: "karte" }, "Keine Verbindung zu Home Assistant, die aktuellen Werte fehlen."),
      hinweisKarte(d.hinweise, "Das fehlt noch"),
      h("div", { klasse: "karte" }, h("h2", {}, "Ofen"),
        h("div", { klasse: "angaben", stil: "margin:0 0 12px" },
          angabe("Währungszeichen", h("input", { type: "text", maxLength: 5, value: p.waehrung, "aria-label": "Währungszeichen", oninput: (e) => { p.waehrung = e.target.value; }, onchange: neu }))),
        wasser && jaNein(p, "puffer", "Es gibt einen Pufferspeicher", "Dann lassen sich die Speicherfühler zuweisen.", neu),
        wasser && jaNein(p, "pumpe_extern", "Eine eigene Regelung schaltet die Pumpe", "Nur zur Info. Die App liest nur mit, ob die Pumpe läuft.", neu),
        wasser && h("div", { klasse: "angaben", stil: "margin:0 0 12px" }, zahlAngabe(p, "pumpe_laeuft_ab", "Pumpe läuft ab (Stellsignal)", "%", "5")),
        jaNein(p, "klappe_motorisiert", "Die Luftklappe hat einen Motor", "Ohne Motor entfallen Klappenstellung, Wartung und Handbetrieb.", neu),
        p.klappe_motorisiert && jaNein(p, "klappe_invertiert", "Klappe invertiert", "Der Antrieb schließt bei hohem Signal. Falsch eingestellt schließt die Klappe, wenn sie öffnen soll. Gibt es dafür noch einen Helfer in Home Assistant, gilt dessen Wert.", neu),
        p.klappe_motorisiert && h("div", { klasse: "angaben", stil: "margin:0 0 12px" }, zahlAngabe(p, "klappe_y0", "Startspannung bei einer Ausgabe als Licht (z. B. 2 bei 2-10-V-Antrieb)", "V", "0")),
        p.klappe_motorisiert && rueckmeldungAngaben(p, d.rueckmeldung),
        jaNein(p, "tuerkontakt", "Es gibt einen Türkontakt", "Ohne Türkontakt erkennt die App das Nachlegen nur am Temperaturanstieg. Gilt nur für die App.", neu)),
      h("div", { klasse: "karte" }, h("h2", {}, "Wärmeerzeuger"), h("p", { klasse: "leise" }, "Womit würdest du ohne den Ofen heizen? Beliebig viele, die Anteile müssen zusammen 100 % ergeben."),
        p.erzeuger.map((e) => erzeugerZeile(e, p, d, staende, neu)),
        h("p", { stil: "margin-top:12px" }, h("button", { klasse: "neben", onclick: () => { p.erzeuger.push({ art: "erdgas", anteil: null, preis: null }); neu(); } }, "Wärmeerzeuger hinzufügen"))),
      holzKarte(p, d, neu),
      imBetrieb() && h("p", { klasse: "warnung" }, "Nicht änderbar, solange die Regelung eingeschaltet ist. ", h("button", { klasse: "textknopf", onclick: () => gehe("service") }, "Ausschalten unter Service")),
      h("div", { klasse: "leiste" }, h("button", { klasse: "haupt", disabled: imBetrieb(), onclick: async () => {
        try { await api("api/profil", p); toast("Gespeichert. Das Anlagenprofil gilt sofort."); anlageZeichnen(); } catch (f) { melden(f); }
      } }, "Speichern")));
  };
  neu();
}

// ---- Ein-/Ausgänge -----------------------------------------------------
function auswahlFeld(rolle, stand) {
  const feld = h("input", { type: "text", value: stand[rolle.schluessel] || "", placeholder: "Suchen oder leer lassen", autocomplete: "off", role: "combobox", "aria-label": rolle.titel, "aria-expanded": "false" });
  const liste = h("ul", { klasse: "liste", role: "listbox", hidden: true });
  let treffer = [], markiert = -1, uhrSuche;
  const zu = () => { liste.hidden = true; feld.setAttribute("aria-expanded", "false"); markiert = -1; };
  const waehlen = (id) => { feld.value = id; stand[rolle.schluessel] = id; zu(); };
  const zeigen = () => {
    liste.replaceChildren(...treffer.map((t, i) => h("li", { role: "option", klasse: i === markiert ? "markiert" : "", onmousedown: (e) => { e.preventDefault(); waehlen(t.id); } }, t.name, h("small", {}, `${t.id} · ${t.wert}${t.einheit ? " " + t.einheit : ""}`))));
    liste.hidden = treffer.length === 0; feld.setAttribute("aria-expanded", String(!liste.hidden));
  };
  const suchen = async () => { try { treffer = await api(`api/katalog?domains=${rolle.domains.join(",")}&q=${encodeURIComponent(feld.value)}`); markiert = -1; if (document.activeElement === feld) zeigen(); } catch (f) { melden(f); } };
  feld.addEventListener("focus", suchen);
  feld.addEventListener("input", () => { stand[rolle.schluessel] = feld.value.trim(); clearTimeout(uhrSuche); uhrSuche = setTimeout(suchen, 150); });
  feld.addEventListener("blur", zu);
  feld.addEventListener("keydown", (e) => {
    if (e.key === "ArrowDown" || e.key === "ArrowUp") { e.preventDefault(); markiert = (markiert + (e.key === "ArrowDown" ? 1 : -1) + treffer.length) % Math.max(treffer.length, 1); zeigen(); }
    else if (e.key === "Enter" && markiert >= 0) { e.preventDefault(); waehlen(treffer[markiert].id); }
    else if (e.key === "Escape") zu();
  });
  return h("div", { klasse: "auswahl" }, feld, liste);
}
const STUFE_TEXT = { pflicht: "Pflicht", empfohlen: "Empfohlen", optional: "Optional", erweitert: "Erweitert" };
function rolleZeile(r, stand) {
  return h("div", { klasse: "rolle" },
    h("div", {}, h("span", { klasse: "titel" }, r.titel), " ", h("span", { klasse: `chip ${r.stufe}` }, STUFE_TEXT[r.stufe]), h("div", { klasse: "leise" }, r.hilfe)),
    h("div", {}, auswahlFeld(r, stand),
      r.entitaet && r.wert !== null && h("div", { klasse: "aktuell" }, `${r.name || r.entitaet}: ${r.wert}${r.wert_einheit ? " " + r.wert_einheit : ""}${r.umgerechnet !== undefined && r.umgerechnet !== null ? ` → ${r.umgerechnet} %` : ""}${r.alter_s !== null ? ` · vor ${dauer(r.alter_s)}` : ""}`),
      r.warnung && h("div", { klasse: "warnung" }, r.warnung)));
}
async function eingaengeZeichnen() {
  const d = await api("api/rollen"), stand = {};
  d.rollen.forEach((r) => { if (r.entitaet) stand[r.schluessel] = r.entitaet; });
  const nach = (f) => d.rollen.filter((r) => r.sichtbar && f(r)).map((r) => rolleZeile(r, stand));
  const ueber = d.rollen.filter((r) => !r.sichtbar && r.entitaet);
  const offen = d.hinweise.filter((x) => x.bereich !== "Kosten");
  zeige(h("div", { klasse: "kopf" }, h("h1", {}, "Ein-/Ausgänge"), h("p", { klasse: "leise" }, "Hier legst du fest, welche Sensoren und Schalter aus Home Assistant die App verwendet. Welche das sind, richtet sich nach der ", h("button", { klasse: "textknopf", onclick: () => gehe("anlage") }, "Beschreibung deiner Anlage"), ".")),
    !d.verbunden && h("div", { klasse: "karte" }, "Keine Verbindung zu Home Assistant, die aktuellen Werte fehlen."),
    hinweisKarte(offen, "Das fehlt noch"),
    h("div", { klasse: "karte" }, h("h2", {}, "Eingänge"), nach((r) => r.art === "eingang" && r.stufe !== "erweitert")),
    h("div", { klasse: "karte" }, h("h2", {}, "Ausgänge"), h("p", { klasse: "leise" }, imBetrieb() ? "Die App schaltet diese Ausgänge." : "Die App schaltet sie erst, wenn die Regelung eingeschaltet ist."), nach((r) => r.art === "ausgang")),
    h("details", { klasse: "karte" }, h("summary", {}, "Erweitert"), nach((r) => r.stufe === "erweitert")),
    ueber.length > 0 && h("details", { klasse: "karte" }, h("summary", {}, "Zugewiesen, passt aber nicht zur Anlage"), h("p", { klasse: "leise" }, "Diese Zuweisungen bleiben gespeichert. Zum Entfernen das Feld leeren und speichern."), ueber.map((r) => rolleZeile(r, stand))),
    imBetrieb() && h("p", { klasse: "warnung" }, "Nicht änderbar, solange die Regelung eingeschaltet ist. ", h("button", { klasse: "textknopf", onclick: () => gehe("service") }, "Ausschalten unter Service")),
    h("div", { klasse: "leiste" }, h("button", { klasse: "haupt", disabled: imBetrieb(), onclick: async () => {
      try { await api("api/rollen", { rollen: stand, tuerkontakt_vorhanden: d.tuerkontakt_vorhanden }); toast("Gespeichert. Die Zuweisung gilt sofort."); eingaengeZeichnen(); } catch (f) { melden(f); }
    } }, "Speichern")));
}

// ---- Einstellungen -----------------------------------------------------
// Manche Werte gelten erst nach Rückfrage (Mindestklappe unter 5 %). Die App protokolliert die Bestätigung.
function setzen(name, wert) { return inReihe(`parameter:${name}`, () => senden(name, wert)); }
async function senden(name, wert) {
  try { await api("api/parameter", { name, wert }); }
  catch (f) {
    if (!f.daten || !f.daten.rueckfrage) throw f;
    if (!confirm(f.daten.rueckfrage)) throw new Error("Nicht geändert.");
    await api("api/parameter", { name, wert, bestaetigt: true });
  }
}
function wahlFeld(f, neu) {
  const liste = h("select", { "aria-label": f.titel, onchange: async (e) => { try { await setzen(f.name, Number(e.target.value)); toast(`${f.titel} gespeichert`); neu(); } catch (x) { melden(x); neu(); } } },
    f.auswahl.map(([wert, text]) => h("option", { value: wert, selected: Number(f.wert) === wert }, text)));
  return h("div", { klasse: "feld auswahl" },
    h("div", {}, h("b", {}, f.titel), h("div", { klasse: "leise" }, f.hilfe)),
    h("div", { klasse: "eingabe" }, liste),
    h("div", { klasse: "unten" }, h("span", { klasse: "chip" + (f.eigen ? " eigen" : "") }, f.quelle)));
}
function feldZeile(f, neu) {
  if (f.auswahl) return wahlFeld(f, neu);
  const eingabe = h("input", { type: "number", min: f.minimum, max: f.maximum, step: f.schritt, value: f.wert, "aria-label": f.titel, onchange: async (e) => { try { await setzen(f.name, e.target.value === "" ? null : Number(e.target.value)); toast(`${f.titel} gespeichert`); neu(); } catch (x) { melden(x); neu(); } } });
  return h("div", { klasse: "feld" },
    h("div", {}, h("b", {}, f.titel), h("div", { klasse: "leise" }, f.hilfe)),
    h("div", { klasse: "eingabe" }, eingabe, h("span", { klasse: "leise" }, f.einheit)),
    h("div", { klasse: "unten" }, h("span", { klasse: "chip" + (f.eigen ? " eigen" : "") }, f.quelle),
      f.eigen && f.live !== null && h("span", { klasse: "leise" }, `Helfer in Home Assistant: ${zahl(f.live, Number.isInteger(f.live) ? 0 : 2)} ${f.einheit}`),
      f.eigen && f.vorgabe !== null && f.vorgabe !== undefined && h("span", { klasse: "leise" }, `Vorgabe: ${zahl(f.vorgabe, Number.isInteger(f.vorgabe) ? 0 : 2)} ${f.einheit}`),
      f.eigen && h("button", { klasse: "textknopf", "data-k": `zurueck:${f.name}`, onclick: async () => { try { await setzen(f.name, null); toast("Zurückgesetzt"); } catch (x) { melden(x); } neu(); } }, "Zurücksetzen")),
    f.rueckfrage_bestaetigt && h("p", { klasse: "warnung" }, `Unter ${zahl(f.rueckfrage_unter, 0)} ${f.einheit} am ${uhr(f.rueckfrage_bestaetigt.zeit)} bestätigt.`));
}
async function einstellungenZeichnen() {
  const d = await api("api/parameter");
  zeige(h("div", { klasse: "kopf" }, h("h1", {}, "Einstellungen"), h("p", { klasse: "leise" }, imBetrieb() ? "Änderungen wirken sofort auf die Klappe." : "Die Regelung ist aus: Änderungen wirken nur auf die Berechnung, nicht auf den Ofen.")),
    d.themen.map((t, i) => h("details", { klasse: "karte", open: i === 0 }, h("summary", {}, t.titel), t.felder.map((f) => feldZeile(f, einstellungenZeichnen)))));
}

// ---- Regler ------------------------------------------------------------
function schieber(f) {
  const anzeige = h("b", {}, `${zahl(f.wert, 2)} ${f.einheit}`);
  return h("div", { klasse: "schieber" }, h("div", { klasse: "zeile" }, h("span", {}, f.titel, " ", h("span", { klasse: "chip" + (f.eigen ? " eigen" : "") }, f.quelle)), anzeige),
    h("div", { klasse: "leise" }, f.hilfe),
    h("input", { type: "range", min: f.minimum, max: f.maximum, step: f.schritt, value: f.wert, "aria-label": f.titel,
      oninput: (e) => { anzeige.textContent = `${zahl(e.target.value, 2)} ${f.einheit}`; },
      onchange: async (e) => { try { await setzen(f.name, Number(e.target.value)); toast(`${f.titel} gilt ab sofort für die App`); } catch (x) { melden(x); reglerZeichnen(); } } }),
    f.eigen && h("button", { klasse: "textknopf", "data-k": `zurueck:${f.name}`, onclick: async () => { try { await setzen(f.name, null); } catch (x) { melden(x); } reglerZeichnen(); } }, `Zurücksetzen auf ${zahl(f.live, 2)}`));
}
function vorschlagZeigen(v) {
  if (!v) return null;
  if (!v.ok) return h("p", { klasse: v.grund.startsWith("Regelkreis ruhig") ? "leise" : "warnung" }, v.grund);
  const w = (t, x) => h("div", {}, h("div", { klasse: "etikett" }, t), h("b", {}, x));
  return h("div", {}, h("p", {}, v.grund), h("div", { klasse: "vorschlag" },
    w("Kp", zahl(v.kp, 2)), w("Tn", `${zahl(v.tn, 1)} min`), w("Kd", zahl(v.kd, 2)),
    v.periode_min !== null && w("Schwingung", `${zahl(v.periode_min, 1)} min, ±${zahl(v.amplitude_k, 0)} K`),
    v.wirksam !== null && w("Wirksam bisher", `${zahl(v.wirksam, 2)} %/K`)),
    h("button", { klasse: "haupt", onclick: async () => { try { await api("api/autotune/uebernehmen", {}); toast("Vorschlag für die App übernommen"); reglerZeichnen(); } catch (f) { melden(f); } } }, "Vorschlag übernehmen"));
}
function strategie2Karte(d) {
  const proz = Math.round(d.daempfung * 100);
  return h("div", { klasse: "karte" }, h("h2", {}, "Regelstrategie 2.0"),
    h("p", { klasse: "leise" }, "PI-Regler mit gerichtetem Vorhalt. Der Vorhalt wirkt nur, wenn sich das Abgas vom Ziel entfernt: Fällt es unter dem Ziel weiter, öffnet die Klappe früher, steigt es über dem Ziel weiter, schließt sie früher. Der Schwingungswächter beobachtet im Abbrand die Umkehrpunkte der Abgastemperatur. Pendelt sie regelmäßig (mindestens 8 K Hub, 1,3–10 min Periode), nimmt er die Verstärkung auf 70 % zurück, verlängert die Nachstellzeit und nimmt den Vorhalt noch stärker zurück, bis höchstens 30 %. Nach 15 min ohne Schwingung gibt er schrittweise wieder frei."),
    h("div", { klasse: "vorschlag" },
      h("div", {}, h("div", { klasse: "etikett" }, "Dämpfung"), h("b", {}, `${proz} %`)),
      h("div", {}, h("div", { klasse: "etikett" }, "Wirksam Kp"), h("b", {}, `${zahl(d.regler2[0].wert * d.daempfung, 2)} %/K`)),
      h("div", {}, h("div", { klasse: "etikett" }, "Wirksam Tn"), h("b", {}, `${zahl(d.regler2[1].wert / Math.sqrt(d.daempfung), 1)} min`)),
      h("div", {}, h("div", { klasse: "etikett" }, "Wirksam Vorhalt fallend / steigend"), h("b", {}, `${zahl(d.regler2[2].wert * d.daempfung ** 2, 2)} / ${zahl(d.regler2[3].wert * d.daempfung ** 2, 2)}`)),
      d.gedaempft && h("div", {}, h("div", { klasse: "etikett" }, "Zuletzt gedämpft"), h("b", {}, uhr(d.gedaempft)))),
    d.regler2.map(schieber),
    proz < 100 && h("button", { klasse: "textknopf", onclick: async () => { try { await api("api/daempfung/zuruecksetzen", {}); toast("Dämpfung auf 100 % zurückgesetzt"); reglerZeichnen(); } catch (f) { melden(f); } } }, "Dämpfung auf 100 % zurücksetzen"));
}
async function reglerZeichnen() {
  const d = await api("api/parameter");
  const ergebnis = h("div", { stil: "margin-top:12px" }, vorschlagZeigen(d.vorschlag));
  const knopf = h("button", { klasse: "neben", onclick: async () => { knopf.disabled = true; knopf.textContent = "Wird berechnet …"; try { ergebnis.replaceChildren(vorschlagZeigen(await api("api/autotune/verlauf", {}))); } catch (f) { melden(f); } knopf.disabled = false; knopf.textContent = "Aus dem Verlauf berechnen"; } }, "Aus dem Verlauf berechnen");
  zeige(h("div", { klasse: "kopf" }, h("h1", {}, "Regler"), h("p", { klasse: "leise" }, imBetrieb() ? "Diese Werte wirken direkt auf die Klappe." : "Die Regelung ist aus: Die Werte wirken nur auf die Berechnung. Wie der Ofen reagiert, zeigt sich erst bei eingeschalteter Regelung.")),
    h("div", { klasse: "karte" }, wahlFeld(d.strategie_feld, reglerZeichnen),
      h("p", { klasse: "leise" }, "Was die Werte bewirken und was die Begriffe heißen, steht in der Dokumentation der App (Einstellungen → Apps → Kamin Abbrand → Dokumentation), Abschnitt „Regelung und Parameter erklärt“.")),
    d.strategie === 2 ? strategie2Karte(d) : h("div", { klasse: "karte" }, h("p", { klasse: "leise" }, "Regelstrategie: Klassisch (PI mit Vorhalt)."), d.regler.map(schieber)),
    d.strategie !== 2 && h("div", { klasse: "karte" }, h("h2", {}, "Auto-Tune aus dem Verlauf"), h("p", { klasse: "leise" }, "Prüft den geregelten Abbrand seit der letzten Regleränderung (höchstens sieben Tage) auf Schwingungen. Schwingt die Abgastemperatur, senkt der Vorschlag die wirksame Verstärkung und schaltet den D-Anteil ab. Ist der Regelkreis ruhig, bleibt alles, wie es ist. Den Vorschlag bestätigst du."), h("p", { stil: "margin-top:10px" }, knopf), ergebnis),
    d.strategie !== 2 && h("div", { klasse: "karte" }, h("h2", {}, "Auto-Tune mit Testlauf"), h("p", { klasse: "leise" }, "Aktive Streckenidentifikation nach dem Relaisverfahren: Die Zuluftklappe wird im Abbrand gezielt um ihre Arbeitsstellung verstellt. Aus der Reaktion der Abgastemperatur ermittelt die App Verstärkung und Totzeit der Regelstrecke und leitet daraus Reglerparameter ab."), h("p", { stil: "margin-top:10px" }, h("button", { klasse: "neben", disabled: true }, "Testlauf starten")), h("p", { klasse: "warnung" }, d.autotune_aktiv_gesperrt)));
}

// ---- Benachrichtigungen ------------------------------------------------
async function benachrichtigungenZeichnen() {
  const d = await api("api/benachrichtigungen");
  const wahl = new Map(d.arten.map((a) => [a.schluessel, new Set(d.zuordnung[a.schluessel] || [])]));
  const test = async (g, knopf) => {
    knopf.disabled = true;
    try { await api("api/benachrichtigungen/test", { dienst: g.dienst }); toast(`Testnachricht an ${g.name} gesendet`); } catch (f) { melden(f); }
    knopf.disabled = false;
  };
  const kopf = (g) => { const knopf = h("button", { klasse: "neben klein", type: "button", onclick: () => test(g, knopf) }, "Testnachricht");
    return h("th", { scope: "col" }, h("div", { klasse: "geraet" }, g.name), h("div", { klasse: "leise" }, g.fehlt ? "nicht gefunden" : g.dienst.replace("notify.", "")), knopf); };
  const zeile = (a) => h("tr", {}, h("th", { scope: "row" }, a.titel, a.dringend && h("span", { klasse: "chip", title: "Wird auch im Fokus-Modus zugestellt" }, "dringend"), h("div", { klasse: "leise" }, a.hilfe)),
    d.geraete.map((g) => h("td", {}, h("input", { type: "checkbox", checked: wahl.get(a.schluessel).has(g.dienst), "aria-label": `${a.titel} an ${g.name}`,
      onchange: (e) => { const m = wahl.get(a.schluessel); if (e.target.checked) m.add(g.dienst); else m.delete(g.dienst); } }))));
  zeige(h("div", { klasse: "kopf" }, h("h1", {}, "Benachrichtigungen"), h("p", { klasse: "leise" }, "Lege fest, welche Nachricht auf welches Gerät geht. Ohne Haken sendet die App nichts.")),
    !d.verbunden && h("div", { klasse: "karte" }, h("b", {}, "Keine Verbindung zu Home Assistant."), h("p", { klasse: "leise" }, "Die Geräteliste fehlt gerade. Deine gespeicherte Auswahl bleibt erhalten und gilt weiter.")),
    d.verbunden && d.geraete.length === 0 && h("div", { klasse: "karte" }, "Home Assistant bietet keine Geräte für Nachrichten an. Ist die Companion-App auf dem Handy eingerichtet?"),
    d.geraete.length > 0 && h("div", { klasse: "karte" }, h("div", { klasse: "matrix" }, h("table", {}, h("thead", {}, h("tr", {}, h("th", {}, "Nachricht"), d.geraete.map(kopf))), h("tbody", {}, d.arten.map(zeile))))),
    h("div", { klasse: "leiste" }, h("button", { klasse: "haupt", onclick: async () => {
      try { await api("api/benachrichtigungen", { zuordnung: Object.fromEntries([...wahl].map(([k, m]) => [k, [...m]])) }); toast("Gespeichert."); benachrichtigungenZeichnen(); } catch (f) { melden(f); }
    } }, "Speichern")));
}

// ---- Service -----------------------------------------------------------
async function serviceZeichnen() {
  ausschaltenFragen = false;
  const [d, s] = await Promise.all([api("api/service"), api("api/status")]);
  if (seite !== "service") return;
  const zeile = (a, b) => h("tr", {}, h("td", {}, a), h("td", {}, b));
  const tok = h("code", {}, "••••••••");
  const i = d.integration || {};
  zeige(h("div", { klasse: "kopf" }, h("h1", {}, "Service")),
    h("div", { id: "regelung" }),
    h("div", { klasse: "karte" }, h("table", { klasse: "kv" }, h("tbody", {},
      zeile("Version", d.version), zeile("Verbindung zu HA", d.verbunden ? "verbunden" : "getrennt"), zeile("App läuft seit", dauer(d.laeuft_s)),
      zeile("Betriebsstunden", `${zahl(d.betrieb_h, 1)} h`), zeile("Verlaufsdaten", `${zahl(d.verlauf_mb, 1)} MB`),
      Object.keys(d.fehler).length > 0 && zeile("Fehler", JSON.stringify(d.fehler))))),
    h("div", { klasse: "karte" }, h("h2", {}, "Integration in Home Assistant"), h("p", {}, i.text || "Noch kein Stand."),
      i.neustart_noetig && h("p", { klasse: "warnung" }, "Bitte Home Assistant einmal neu starten, dann erscheint die Integration."),
      h("table", { klasse: "kv", stil: "margin-top:8px" }, h("tbody", {}, zeile("Automatisch angeboten", i.discovery ? "ja" : "nein, bitte von Hand hinzufügen"), zeile("Adresse", `${d.host}:${d.port}`),
        zeile("Token", h("span", {}, tok, " ", h("button", { klasse: "textknopf", onclick: () => { tok.textContent = d.token; } }, "anzeigen")))))),
    h("div", { klasse: "karte" }, h("h2", {}, "Letzte Meldungen"), d.meldungen.length ? d.meldungen.map((m) => h("div", { klasse: "meldung" }, h("time", {}, uhr(m.zeit)), m.text)) : h("p", { klasse: "leise" }, "Noch keine Meldungen seit dem Start.")),
    h("div", { klasse: "karte" }, h("h2", {}, "Letzte Änderungen"), d.aenderungen.length ? d.aenderungen.map((m) => h("div", { klasse: "meldung" }, h("time", {}, uhr(m.zeit)), `${m.was}: ${m.was === "rueckfrage_bestaetigt" && m.neu ? `${m.neu.feld} auf ${m.neu.wert} bestätigt` : typeof m.neu === "object" && m.neu !== null ? "geändert" : `${m.alt ?? "Vorgabe"} → ${m.neu ?? "Vorgabe"}`}`)) : h("p", { klasse: "leise" }, "Noch keine Änderungen.")));
  regelungAuffrischen(s);
}

// ---- Rahmen ------------------------------------------------------------
const SEITEN = { start: null, verlauf: verlaufZeichnen, kosten: kostenZeichnen, anlage: anlageZeichnen, eingaenge: eingaengeZeichnen, einstellungen: einstellungenZeichnen, regler: reglerZeichnen,
  einmessen: () => { einmessenOffen = null; return einmessenZeichnen(); }, benachrichtigungen: benachrichtigungenZeichnen, service: serviceZeichnen };
// Unterreiter von „Einstellungen“ in Anzeigereihenfolge; „einstellungen“ selbst ist der Reiter Parameter.
const UNTERREITER = [["einstellungen", "Parameter"], ["anlage", "Anlage"], ["eingaenge", "Ein-/Ausgänge"], ["regler", "Regler"], ["einmessen", "Einmessen"], ["benachrichtigungen", "Benachrichtigungen"]];
const imUnterreiter = (name) => UNTERREITER.some(([k]) => k === name);
let seite = "start";
// Solange in der Startseite ein Finger, die Maus oder die Leertaste drückt, bleibt sie stehen: Ein Neubau würde das
// Antippen schlucken und das Ziehen am Schieber abbrechen. Der neueste Stand wird nach dem Loslassen nachgeholt.
let gedrueckt = false, wartend = null;
function startAuffrischen(s) {
  if (gedrueckt) { wartend = s; return; }
  wartend = null;
  startZeichnen(s);
}
function loslassen() {
  if (!gedrueckt) return;
  gedrueckt = false;
  // Etwas später: Beim Antippen kommt der Klick erst nach dem Loslassen und braucht den alten Knopf.
  setTimeout(() => { if (!gedrueckt && wartend && seite === "start") startAuffrischen(wartend); }, 300);
}
inhalt.addEventListener("pointerdown", () => { gedrueckt = true; });
inhalt.addEventListener("keydown", (e) => { if (e.key === " ") gedrueckt = true; });
for (const art of ["pointerup", "pointercancel", "keyup"]) window.addEventListener(art, loslassen, true);
window.addEventListener("pointermove", (e) => { if (!e.buttons) loslassen(); }, true);     // außerhalb losgelassen
window.addEventListener("blur", loslassen);
// Eine verspätete Antwort darf keinen neueren Stand überschreiben.
let abfrageNr = 0, gezeigteNr = 0;
async function aktualisieren() {
  const nr = ++abfrageNr;
  try {
    const s = await api("api/status");
    if (nr < gezeigteNr) return;
    gezeigteNr = nr;
    bannerZeigen(s); if (seite === "start") startAuffrischen(s); else if (seite === "service") regelungAuffrischen(s); else if (seite === "einmessen") einmessenAuffrischen(s);
  } catch (f) { if (nr >= gezeigteNr && seite === "start" && !gedrueckt) zeige(h("div", { klasse: "karte" }, `Keine Daten: ${f.message}`)); }
}
async function gehe(name) {
  if (einmessenOffen !== null && einmessenGeaendert) {
    if (!confirm("Die geänderten Punkte sind noch nicht gespeichert. Trotzdem wechseln?")) return;
    einmessenGeaendert = false;
  }
  seite = SEITEN.hasOwnProperty(name) ? name : "start";
  location.hash = seite;
  const haupt = imUnterreiter(seite) ? "einstellungen" : seite;
  document.querySelectorAll(".navi button").forEach((b) => { if (b.dataset.seite === haupt) b.setAttribute("aria-current", "page"); else b.removeAttribute("aria-current"); });
  const unter = document.getElementById("unter");
  unter.hidden = !imUnterreiter(seite);
  unter.replaceChildren(...UNTERREITER.map(([k, t]) => h("button", { type: "button", "aria-current": k === seite ? "page" : false, onclick: () => gehe(k) }, t)));
  const aktiv = unter.querySelector('[aria-current]'); if (aktiv && aktiv.scrollIntoView) aktiv.scrollIntoView({ block: "nearest", inline: "center" });
  if (seite === "start") return aktualisieren();
  aktualisieren();      // Banner gleich zur neuen Seite passend
  try { await SEITEN[seite](); } catch (f) { zeige(h("div", { klasse: "karte" }, f.message)); }
}
document.querySelectorAll(".navi button").forEach((b) => b.addEventListener("click", () => gehe(b.dataset.seite)));
aktualisieren().finally(() => gehe(location.hash.slice(1) || "start"));
// Die Schrift im Ablaufband hängt an der Farbe, also auch an hell oder dunkel.
matchMedia("(prefers-color-scheme: dark)").addEventListener("change", () => { if (seite === "start") aktualisieren(); });
// Im Hintergrund nicht abfragen; beim Zurückkehren sofort, damit eine abgelaufene Sitzung gleich erneuert wird.
setInterval(() => { if (!document.hidden) aktualisieren(); }, 5000);
const verlaufTakt = () => { if (!document.hidden && seite === "verlauf" && verlaufNachfuehren) verlaufNachfuehren(); };
setInterval(verlaufTakt, VERLAUF_TAKT_MS);
document.addEventListener("visibilitychange", () => { if (!document.hidden) { aktualisieren(); verlaufTakt(); } });

/* Kontor – Kern der Oberfläche (oberflaeche.md): DOM-Hilfen, REST-Zugriff, Darstellung von Werten,
 * Stammdaten, Meldungen, Ebenen (Dialoge/Menüs) und Rückgängig über das Änderungsprotokoll (11, E-142).
 * Beträge sind ganze Cent; Umrechnungen nur mit Ganzzahlarithmetik. Texte aus dem Buchbestand werden
 * ausschließlich als Text gesetzt (textContent/Attribute), nie als HTML.
 */

// ------------------------------------------------------------------ DOM
export function h(tag, attrs, ...kinder) {
  const el = document.createElement(tag);
  if (attrs) {
    for (const [k, v] of Object.entries(attrs)) {
      if (v === null || v === undefined || v === false) continue;
      if (k === "class") el.className = v;
      else if (k === "tid") el.dataset.testid = v;
      else if (k.startsWith("on") && typeof v === "function") el.addEventListener(k.slice(2), v);
      else if (k === "value") el.value = v;
      else if (k === "checked") el.checked = !!v;
      else if (k === "selected") el.selected = !!v;
      else if (k === "stil") { for (const [p, w] of Object.entries(v)) el.style.setProperty(p, w); }
      else el.setAttribute(k, v === true ? "" : String(v));
    }
  }
  anhaengen(el, kinder);
  return el;
}

/** Sichtbarer Text. Leere Werte (null, undefined, false) erscheinen nicht als Wörter; echte Texte bleiben
 *  unverändert, auch wenn sie „None“ oder „null“ enthalten (D-170, berichtigt D-168). */
export function sichtbar(wert) {
  if (wert === null || wert === undefined || wert === false) return "";
  return String(wert);
}

export function anhaengen(el, kinder) {
  for (const kind of [kinder].flat(Infinity)) {
    if (kind === null || kind === undefined || kind === false) continue;
    if (kind instanceof Node) { el.append(kind); continue; }
    const text = sichtbar(kind);
    if (text.trim() === "") continue;
    el.append(document.createTextNode(text));
  }
  return el;
}

/** Symbol aus symbole.css; für Vorleser unsichtbar, der Knopf braucht also einen eigenen Namen (D-362). */
export const sym = (name, klasse) => h("span", { class: `sym sym-${name}${klasse ? ` ${klasse}` : ""}`, "aria-hidden": "true" });
export const $ = (sel, wurzel) => (wurzel || document).querySelector(sel);
export const tid = (x, wurzel) => (wurzel || document).querySelector(`[data-testid="${x}"]`);

let zaehler = 0;
export const neueId = (praefix) => `${praefix}-${++zaehler}`;

export function istTexteingabe(el) {
  if (!el || !el.tagName) return false;
  if (el.isContentEditable) return true;
  const t = el.tagName;
  if (t === "TEXTAREA" || t === "SELECT") return true;
  if (t !== "INPUT") return false;
  return !["checkbox", "radio", "button", "submit", "reset", "file", "range", "color"].includes(el.type);
}

// ------------------------------------------------------------------ Werte (5)
const NBSP = " ";

/** Cent → „-1.234,56 €“ wie Intl.NumberFormat("de-DE", EUR), nur mit Ganzzahlen. */
// D-367: Im Datenschutzmodus liefert der Server statt geschützter Beträge diesen Text (datenschutz.md). Wer damit rechnet,
// bekommt NaN oder einen Text, der ihn enthält; beides gilt weiter als verdeckt und erscheint nie als Zahl.
const VERDECKT = "verdeckt";
export const istVerdeckt = (cent) => Number.isNaN(cent) || (typeof cent === "string" && cent.includes(VERDECKT));

export function betragText(cent) {
  if (cent === null || cent === undefined) return "";
  if (istVerdeckt(cent)) return VERDECKT;
  const neg = cent < 0;
  const abs = Math.abs(cent);
  const euro = Math.trunc(abs / 100);
  const rest = abs % 100;
  const gruppen = String(euro).replace(/\B(?=(\d{3})+(?!\d))/g, ".");
  return (neg ? "-" : "") + gruppen + "," + String(rest).padStart(2, "0") + NBSP + "€";
}

/** Betragseingabe „[-]Ziffern[,Ziffern]“ (Tausenderpunkte erlaubt) → Cent; ungültig → null, leer → "". */
// D-335: Beträge dürfen Rechnungen sein („12,50*3“, „100-20,5“); exakt in Cent, siehe betrag.js
export { betragLesen, istRechnung } from "./betrag.js";

/** Cent → Eingabetext „-12,34“ (ohne Tausenderpunkte). */
export function betragEingabe(cent) {
  if (cent === null || cent === undefined || cent === "") return "";
  const neg = cent < 0;
  const abs = Math.abs(cent);
  return (neg ? "-" : "") + Math.trunc(abs / 100) + "," + String(abs % 100).padStart(2, "0");
}

export function betragEl(tag, cent, attrs) {
  if (istVerdeckt(cent)) {   // die verschwommene Zahl ist eine feste Attrappe aus dem Stylesheet
    return h(tag, { ...(attrs || {}), class: `${attrs && attrs.class ? `${attrs.class} ` : ""}betrag geschuetzt`, "data-betrag": VERDECKT,
      title: "Verdeckt. Antippen für die volle Anzeige" }, h("span", { class: "geschuetzt-wert" }, h("span", { class: "nur-vorleser" }, VERDECKT)));
  }
  const klasse = (attrs && attrs.class ? attrs.class + " " : "") + "betrag" + (cent < 0 ? " negativ" : "");
  return h(tag, { ...(attrs || {}), class: klasse, "data-betrag": String(cent) }, betragText(cent));
}

/** Platzhalter für einen ganzen Bereich, den der Server im Datenschutzmodus nicht liefert; Antippen fragt nach der Sperr-PIN. */
export const geschuetzteFlaeche = (text) => h("button", { type: "button", class: "geschuetzt geschuetzt-flaeche", tid: "geschuetzt-flaeche" },
  h("span", { class: "geschuetzt-bild", "aria-hidden": "true" }),
  h("span", { class: "geschuetzt-hinweis" }, sym("schloss"), h("span", null, text || "Im Datenschutzmodus verdeckt. Antippen für die volle Anzeige.")));
export const istDatenschutz = (e) => !!e && e.code === "datenschutz_gesperrt";

export function datumText(iso) {
  if (!iso) return "";
  const [j, m, t] = iso.slice(0, 10).split("-");
  return `${t}.${m}.${j}`;
}

export function datumEl(tag, iso, attrs) {
  return h(tag, { ...(attrs || {}), "data-datum": iso ? iso.slice(0, 10) : "" }, datumText(iso));
}

const zwei = (n) => String(n).padStart(2, "0");

export function zeitText(wert) {
  if (!wert) return "";
  const d = new Date(wert);
  if (Number.isNaN(d.getTime())) return wert;
  return `${zwei(d.getDate())}.${zwei(d.getMonth() + 1)}.${d.getFullYear()} ${zwei(d.getHours())}:${zwei(d.getMinutes())}`;
}

export function zeitEl(tag, wert, attrs) {
  return h(tag, { ...(attrs || {}), "data-zeitpunkt": wert || "" }, zeitText(wert));
}

// ---------------------------------------------------------------- Empfängernamen in der Anzeige (D-177)
/** Abkürzungen und Rechtsformen in ihrer üblichen Schreibweise (Schlüssel in Großbuchstaben). */
const NAME_FEST = new Map(["GmbH", "mbH", "AG", "KG", "KGaA", "SE", "UG", "OHG", "GbR", "e.V.", "eG", "Co.", "Co", "Inc.",
  "Ltd.", "Ltd", "S.A.", "S.A", "R.L.", "S.à.r.l.", "SARL", "B.V.", "DE", "EU", "USA", "UK", "ADAC", "AOK", "BKK", "DAK", "HUK", "BMW", "VW", "DB",
  "BVG", "HVV", "MVG", "KVB", "VRR", "DKB", "ING", "DHL", "DPD", "GLS", "UPS", "OBI", "REWE", "IKEA", "EDEKA", "ALDI",
  "LIDL", "dm", "C&A", "H&M", "TK", "IBAN", "PIN", "ARD", "ZDF", "GEZ", "II", "III", "IV"].map((w) => [w.toUpperCase(), w === "R.L." ? "r.l." : w]));
/** Kleine Wörter mitten im Namen bleiben klein („Cafe am Markt“). */
const NAME_KLEIN = new Set(["am", "an", "auf", "aus", "bei", "beim", "das", "dem", "den", "der", "des", "die", "für",
  "im", "in", "mit", "und", "u.", "von", "vom", "zu", "zum", "zur", "of", "the", "and"]);

function nameTeil(teil, ersterTeil) {
  const fest = NAME_FEST.get(teil.toUpperCase());
  if (fest) return fest;
  if (teil.replace(/[^A-Za-zÄÖÜäöüßÀ-ÿ]/g, "").length < 2) return teil;
  const klein = teil.toLowerCase();
  if (!ersterTeil && NAME_KLEIN.has(klein)) return klein;
  return klein.replace(/[a-zäöüßà-ÿ]/, (c) => c.toUpperCase());
}

/** Empfängername lesbar: Namen ganz in Groß- oder ganz in Kleinbuchstaben werden normal geschrieben
 *  („AMAZON“/„amazon“ → „Amazon“, bekannte Abkürzungen und Rechtsformen in üblicher Form). Gemischt geschriebene
 *  Namen („eBay GmbH“, „Café Bohne“) hat jemand bewusst so erfasst; sie bleiben unverändert. Nur Anzeige. */
export function nameAnzeige(name) {
  if (!name) return name;
  const buchstaben = String(name).replace(/[^A-Za-zÄÖÜäöüßÀ-ÿ]/g, "");
  if (buchstaben !== buchstaben.toUpperCase() && buchstaben !== buchstaben.toLowerCase()) return name;
  let erster = true;
  return String(name).replace(/[^\s\-/]+/g, (teil) => {
    const aus = nameTeil(teil, erster);
    erster = false;
    return aus;
  });
}

export const STATUS_TEXT = { importiert: "Importiert", vorlaeufig: "Vorläufig", bestaetigt: "Bestätigt",
  abgeglichen: "Abgeglichen" };
/** Haushalt: ein Passwort, die Personen aus der Konfiguration (`KONTOR_BENUTZER`, D-324) in ihrer Reihenfolge.
 *  Die Bestätigung einer Buchung trägt den Namen. Gefüllt beim Start mit `personenLaden()`; leer = keine Personen. */
export const PERSONEN = [];
export async function personenLaden() {
  const r = await api("GET", "/api/benutzer");
  PERSONEN.splice(0, PERSONEN.length, ...((r && r.benutzer) || []));
}
/** Farbe einer Person für ihre Tags (D-324): Platz in der Liste, nach acht Farben von vorn; null für Unbekannte. */
export const personFarbe = (name) => { const i = PERSONEN.indexOf(name); return i < 0 ? null : String(i % 8); };
/** Hinweis, wenn eine Aktion eine Person braucht und keine gewählt ist. */
export const ohnePersonText = () => (PERSONEN.length ? "Bitte oben rechts wählen, wer du bist."
  : "Bestätigen mit Namen ist nicht eingerichtet (KONTOR_BENUTZER in der Umgebungsdatei).");
/** Tag der Bestätigung durch eine Person: „<Name>-Bestätigt“ (D-262, vorher „B-<Name>“). */
export const personTag = (name) => `${name}-Bestätigt`;
/** Person zu einem Bestätigungs-Tag oder null. */
export const personVonTag = (tagName) => PERSONEN.find((p) => personTag(p) === tagName) || null;
const PERSON_SCHLUESSEL = "kontor.person";
let personImSpeicher = "";   // ohne Browser-Speicher gilt die Wahl bis zum Neuladen (M17 1.6, D-170)
export function personLesen() {
  if (PERSONEN.length === 1) return PERSONEN[0];   // D-324: genau eine Person gilt ohne Rückfrage
  try {
    const w = localStorage.getItem(PERSON_SCHLUESSEL);
    if (PERSONEN.includes(w)) return w;
  } catch { /* ohne Speicher */ }
  return personImSpeicher;
}
/** Tag mit diesem Namen: aus dem Stamm (`finden` wählt ihn, sonst der gleiche Name) oder neu angelegt. Ein neuer Tag
 *  steht sofort im Stamm, damit die nächste eingereihte Aktion ihn kennt, bevor neu geladen ist (D-290). */
export async function tagHolen(name, finden) {
  const suchen = finden || ((n) => stamm.tags.find((x) => x.name === n));
  let t = suchen(name);
  if (!t) {
    t = await api("POST", "/api/tags", { name });
    if (!stamm.tags.some((x) => x.id === t.id)) stamm.tags.push(t);
  }
  return t;
}

/** D-272: Wer von Hand zuordnet, bestätigt – das Tag der oben rechts gewählten Person kommt an die Buchungen.
 *  Innerhalb von `aktion()` aufrufen (ein Rückgängig-Schritt mit der Zuordnung); ohne gewählte Person ohne Wirkung. */
export async function personBestaetigt(ids) {
  const name = personLesen();
  if (!name || !ids || !ids.length) return;
  const t = await tagHolen(personTag(name));
  await api("POST", "/api/buchungen/mehrfach/tags", {
    buchung_ids: ids.slice().sort((a, b) => a - b), hinzufuegen: [t.id], entfernen: [] });
}
export function personSchreiben(name) {
  if (!PERSONEN.includes(name)) return;
  personImSpeicher = name;
  try { localStorage.setItem(PERSON_SCHLUESSEL, name); } catch { /* ohne Speicher */ }
}
export function personLoeschen() {
  personImSpeicher = "";
  try { localStorage.removeItem(PERSON_SCHLUESSEL); } catch { /* ohne Speicher */ }
}
export const ART_TEXT = { girokonto: "Girokonto", sparkonto: "Sparkonto", kreditkonto: "Kreditkonto",
  aufwand: "Ausgaben", ertrag: "Einnahmen", eigenkapital: "Eigenkapital" };
export const BESTAND = new Set(["girokonto", "sparkonto", "kreditkonto"]);

/** D-312: Vorzeichen der Anzeige eines Kontos. Kreditkonten zeigen Beträge umgedreht (Abbuchung positiv, Schulden
 *  als positiver Kontostand); gespeichert wird unverändert. Seit D-317 auch in der Finanzübersicht; nur deren Summe
 *  der Bestandskonten rechnet mit dem gespeicherten Saldo (Schulden mindern das Vermögen). */
export function vorzeichen(konto) {
  return konto && konto.art === "kreditkonto" ? -1 : 1;
}

/** D-312: „Vorname Nachname“ des Kontoinhabers oder "". */
export function inhaberText(konto) {
  const i = konto && konto.inhaber;
  return i ? [i.vorname, i.nachname].filter(Boolean).join(" ") : "";
}

/** Normalisierung für Befehlspalette und Kategorie-Auswahl (12.3). */
export function normalisieren(text) {
  return String(text)
    .replace(/ä/g, "ae").replace(/ö/g, "oe").replace(/ü/g, "ue")
    .replace(/Ä/g, "Ae").replace(/Ö/g, "Oe").replace(/Ü/g, "Ue")
    .replace(/ß/g, "ss").replace(/ẞ/g, "SS")
    .normalize("NFKD").replace(/\p{M}/gu, "")
    .toLowerCase();
}

export function passt(eingabe, beschriftung) {
  const woerter = normalisieren(eingabe).split(/\s+/).filter(Boolean);
  const ziel = normalisieren(beschriftung);
  return woerter.every((w) => ziel.includes(w));
}

export const nachName = (a, b) => a.name.localeCompare(b.name, "de");

// ------------------------------------------------------------------ REST (1 Nr. 2, 19)
export class ApiFehler extends Error {
  constructor(status, fehler) {
    super(fehler && fehler.meldung ? fehler.meldung : `Die Anfrage ist fehlgeschlagen (HTTP ${status}).`);
    this.status = status;
    this.code = fehler ? fehler.code : "unbekannt";
    this.details = fehler ? fehler.details : null;
  }
}

export class OfflineFehler extends Error {
  constructor() { super("Keine Verbindung zum Server (offline)."); this.offline = true; }
}

export const anmeldung = { aktiv: false, csrf: null, geladen: false };
// D-351: Zeitpunkt (Date.now) der letzten erfolgreichen Datenantwort des Servers. Der Server sperrt ein Gerät nach
// der Frist ohne Anfrage; liegt die letzte bestätigte Antwort länger zurück, gilt das Gerät auch hier als gesperrt.
// Die Antworten unter /api/geraet zählen nicht (sie kommen auch gesperrt); die Gerätesperre setzt `kontakt` selbst.
// D-374: Es zählt das Absenden der Anfrage wie beim Server, nicht das Eintreffen: Eine Antwort, die nach dem Ruhezustand des
// Geräts verarbeitet wird, darf die Frist nicht neu beginnen lassen.
export const serverKontakt = { zeit: Date.now(), bestaetigt(gesendet) { this.zeit = Math.max(this.zeit, gesendet); } };
const offlineBeobachter = [];
export const beiOffline = (f) => offlineBeobachter.push(f);

export async function anmeldungLaden() {
  const r = await fetchSicher("/api/anmeldung", { cache: "no-store", credentials: "same-origin" });
  const d = await r.json();
  anmeldung.aktiv = !!d.aktiv;
  anmeldung.csrf = d.csrf_token || null;
  anmeldung.geladen = true;
  if (d.aktiv && !d.angemeldet) zurAnmeldung();
  return d;
}

export function zurAnmeldung() {
  const hier = location.pathname + location.search;
  // kodiert wie sicherheit.md 3.2: alles außer A–Z a–z 0–9 - . _ ~ / prozentkodiert (oberflaeche.md 19)
  const weiter = encodeURIComponent(hier.startsWith("/") ? hier : "/").replace(/%2F/g, "/")
    .replace(/[!'()*]/g, (c) => "%" + c.charCodeAt(0).toString(16).toUpperCase());
  location.assign("/anmelden?weiter=" + weiter);
}

async function fetchSicher(pfad, opt) {
  try {
    return await fetch(pfad, opt);
  } catch (e) {
    for (const f of offlineBeobachter) f();
    throw new OfflineFehler();
  }
}

/** REST-Aufruf; schreibende Anfragen tragen bei aktiver Anmeldung X-Kontor-CSRF (sicherheit.md 4.6). */
export async function api(methode, pfad, koerper, optionen) {
  const o = optionen || {};
  for (let versuch = 0; ; versuch++) {
    const opt = { method: methode, headers: {}, credentials: "same-origin", cache: "no-store" };
    if (o.keepalive) opt.keepalive = true;   // D-345: Meldung beim Verlassen der Seite
    if (o.formular) opt.body = o.formular;
    else if (koerper !== undefined) {
      opt.headers["Content-Type"] = "application/json";
      opt.body = JSON.stringify(koerper);
    }
    if (anmeldung.csrf && methode !== "GET" && methode !== "HEAD") opt.headers["X-Kontor-CSRF"] = anmeldung.csrf;
    const gesendet = Date.now();
    const r = await fetchSicher(pfad, opt);
    if (r.status === 401 && !pfad.startsWith("/api/anmeldung")) {
      zurAnmeldung();
      throw new ApiFehler(401, { code: "nicht_angemeldet", meldung: "Die Sitzung ist abgelaufen. Bitte neu anmelden." });
    }
    if (o.roh) {
      if (!r.ok) throw new ApiFehler(r.status, await fehlerLesen(r));
      return r;
    }
    if (r.status === 204) return null;
    let daten = null;
    try { daten = await r.json(); } catch (e) { daten = null; }
    if (r.status === 423 && daten && daten.fehler && daten.fehler.code === "geraet_gesperrt") {
      window.dispatchEvent(new Event("kontor-geraet-gesperrt"));   // D-345: Sperrseite zeigen
    }
    if (r.status === 403 && daten && daten.fehler && daten.fehler.code === "csrf_ungueltig" && versuch === 0) {
      await anmeldungLaden();          // 19: Status einmal neu lesen, Anfrage einmal wiederholen
      continue;
    }
    if (!r.ok) throw new ApiFehler(r.status, daten && daten.fehler);
    if (!pfad.startsWith("/api/geraet")) serverKontakt.bestaetigt(gesendet);
    return daten;
  }
}

async function fehlerLesen(r) {
  try { return (await r.json()).fehler; } catch (e) { return null; }
}

export function abfrage(params) {
  const u = new URLSearchParams();
  for (const [k, v] of Object.entries(params)) {
    if (v === null || v === undefined || v === "") continue;
    if (Array.isArray(v)) v.forEach((x) => u.append(k, String(x)));
    else u.append(k, v === true ? "true" : v === false ? "false" : String(v));
  }
  const s = u.toString();
  return s ? "?" + s : "";
}

// ------------------------------------------------------------------ Stammdaten
export const stamm = { konten: [], tags: [], empfaenger: [], empfaengerFolge: [], postfaecher: [] };
/** D-369: Ohne Postfach zeigt die Oberfläche nichts, was von abgerufenen Mails lebt. */
export const mitMail = () => stamm.postfaecher.length > 0;

export async function stammLaden() {
  const [konten, tags, empfaenger, postfaecher] = await Promise.all([
    api("GET", "/api/konten"), api("GET", "/api/tags"), api("GET", "/api/empfaenger"),
    api("GET", "/api/mail/postfaecher").catch(() => stamm.postfaecher)]);   // Beiwerk: hält die Seite nicht auf
  stamm.konten = konten;
  stamm.tags = tags;
  stamm.empfaenger = empfaenger.slice().sort(nachName);
  stamm.postfaecher = postfaecher;
  tid("navlink-mail").hidden = !mitMail();
  stamm.empfaengerFolge = empfaenger;   // Reihenfolge der Antwort (oberflaeche.md 23.2)
  return stamm;
}

export const kontoNach = (id) => stamm.konten.find((k) => k.id === id);

export function kontoPfad(k) {
  if (!k) return "";
  const teile = [];
  const gesehen = new Set();
  let x = k;
  while (x && !gesehen.has(x.id)) {
    gesehen.add(x.id);
    teile.unshift(x.name);
    x = x.eltern_id ? kontoNach(x.eltern_id) : null;
  }
  return teile.join(" › ");
}

export const pfadVon = (id) => kontoPfad(kontoNach(id));

/** Pfad eines Kontos für Ausdrücke (Filter, Regeln): mit „:“ getrennt wie die kanonische Form des Servers (D-301).
 *  `kontoPfad` mit „ › “ ist nur für die Anzeige. */
export function ausdruckPfad(k) {
  if (!k) return "";
  const teile = [];
  const gesehen = new Set();
  let x = k;
  while (x && !gesehen.has(x.id)) {
    gesehen.add(x.id);
    teile.unshift(x.name);
    x = x.eltern_id ? kontoNach(x.eltern_id) : null;
  }
  return teile.join(":");
}

/** Konten als Baum in Tiefensuche (Geschwister nach Name, localeCompare deutsch), je mit Ebene ab 1. */
export function baumFolge(konten) {
  const ids = new Set(konten.map((k) => k.id));
  const kinder = new Map();
  for (const k of konten) {
    const e = k.eltern_id && ids.has(k.eltern_id) ? k.eltern_id : 0;
    if (!kinder.has(e)) kinder.set(e, []);
    kinder.get(e).push(k);
  }
  const aus = [];
  const besuche = (e, ebene) => {
    for (const k of (kinder.get(e) || []).sort(nachName)) {
      aus.push({ konto: k, ebene, kinder: (kinder.get(k.id) || []).length });
      besuche(k.id, ebene + 1);
    }
  };
  besuche(0, 1);
  return aus;
}

/** Ziel beim Anhängen von Dokumenten: Liste von Buchungs-IDs oder `{ erwartung: id }` für eine geplante Zahlung (D-360). */
export const dokumentZiel = (z) => (Array.isArray(z)
  ? { leer: !z.length, anzahl: z.length, abfrage: z.map((b) => `buchung_id=${b}`).join("&"), koerper: { buchung_ids: z } }
  : { leer: false, anzahl: 1, abfrage: `erwartung_id=${z.erwartung}`, koerper: { erwartung_id: z.erwartung } });

export const kategorien = () => baumFolge(stamm.konten.filter((k) => k.art === "aufwand" || k.art === "ertrag"));

/** Klasse eines Kontos (datenmodell.md 2): Bestand, Aufwand, Ertrag, Eigenkapital. */
export const klasse = (k) => (BESTAND.has(k.art) ? "bestand" : k.art);

// ------------------------------------------------------------------ Tabellen mobil als Karten (D-141)
/**
 * Bereitet eine Tabelle für die Kartenansicht im mobilen Layout vor: jede Zelle bekommt eine Rolle (`data-mk`) und
 * als Beschriftung die Spaltenüberschrift (`data-label`). Rollen je Spalte: titel, betrag, info (mit Beschriftung),
 * info- (ohne), zeile (ganze Breite), aktion (oben rechts), aktion2 (unten rechts), auswahl (links), weg (ausgeblendet);
 * „info:Text“ setzt eine eigene Beschriftung. Wirkt nur über CSS unter data-layout="mobil"; Desktop bleibt gleich.
 */
export function mobilKarten(tabelle, rollen) {
  tabelle.classList.add("mobil-karten");
  const koepfe = [...tabelle.querySelectorAll("thead th")].map((th) => th.textContent.trim());
  for (const tr of tabelle.querySelectorAll(":scope > tbody > tr, :scope > tfoot > tr")) {
    if (tr.dataset.mkFertig) continue;
    tr.dataset.mkFertig = "ja";
    let i = 0;
    for (const zelle of tr.children) {
      const [rolle, eigen] = (rollen[i] || "info").split(":");
      zelle.dataset.mk = rolle;
      const label = eigen !== undefined ? eigen : koepfe[i];
      if (label && rolle === "info") zelle.dataset.label = label;
      i += Number(zelle.getAttribute("colspan") || 1);
    }
  }
  return tabelle;
}

// ------------------------------------------------------------------ Ebenen (Menü, Dialog, Palette, Menü mobil)
export const ebenen = [];

export function ebeneOeffnen(ebene) {
  ebenen.push(ebene);
  return ebene;
}

export function ebeneSchliessen(ebene) {
  const i = ebenen.indexOf(ebene);
  if (i >= 0) ebenen.splice(i, 1);
}

export const obersteEbene = () => ebenen[ebenen.length - 1] || null;
export const dialogOffen = () => ebenen.some((e) => e.art === "dialog");

// ------------------------------------------------------------------ Meldungen (4.3)
const MAX_MELDUNGEN = 3;

export function melde(art, text, extra) {
  const box = tid("meldungen");
  const attrs = { class: "meldung meldung-" + art + (extra && extra.bleibt ? " meldung-bleibt" : ""), tid: "meldung", "data-art": art };
  if (art === "fehler") attrs.role = "alert";
  const el = h("div", attrs, h("span", { class: "meldung-text" }, text));
  if (extra && extra.link) {
    el.append(" ", h("a", { href: extra.link.href, tid: extra.link.tid }, extra.link.text));
  }
  if (extra && extra.rueckgaengig) {
    el.append(h("button", { type: "button", class: "meldung-knopf", tid: "meldung-rueckgaengig",
      onclick: () => { el.remove(); rueckgaengig(); } }, "Rückgängig"));
  }
  if (extra && extra.knopf) {
    el.append(h("button", { type: "button", class: "meldung-knopf", tid: extra.knopf.tid, onclick: extra.knopf.tun }, extra.knopf.text));
  }
  el.append(h("button", { type: "button", class: "meldung-knopf", tid: "meldung-schliessen",
    "aria-label": "Meldung schließen", onclick: () => el.remove() }, "×"));
  box.append(el);
  while (box.querySelectorAll('[data-testid="meldung"]').length > MAX_MELDUNGEN) box.firstElementChild.remove();
  const dauer = art === "fehler" ? 10000 : (extra && (extra.link || extra.rueckgaengig)) ? 12000 : 6000;
  if (!(extra && extra.bleibt)) setTimeout(() => el.remove(), dauer);
  return el;
}

export function fehlerMelden(e) {
  if (e && e.offline) return;           // der Offline-Hinweis genügt (18)
  if (e && e.status === 401) return;    // Weiterleitung zur Anmeldung läuft
  if (e && e.code === "geraet_gesperrt") return;   // D-345: die Sperrseite erscheint
  if (istDatenschutz(e)) {   // D-367: nach der Sperr-PIN fragen (haupt.js)
    window.dispatchEvent(new CustomEvent("kontor-volle-anzeige", { detail: e.message }));
    return;
  }
  melde("fehler", fehlerText(e));
}

/** Meldung eines Fehlers samt Einzelheiten der Validierung („Name: 1–200 Zeichen“), damit „Die Anfrage ist
 *  ungültig.“ nie allein steht (D-214). Die Einzelheiten nennen nur Feld und Regel, nie übergebene Werte. */
export function fehlerText(e) {
  const text = e && e.message ? e.message : String(e);
  if (!e || e.code !== "validierung" || !Array.isArray(e.details)) return text;
  const teile = e.details.filter((x) => x && x.meldung).map((x) => {
    const ort = Array.isArray(x.ort) ? x.ort.filter((o) => o !== "body" && o !== "query") : [];
    const feld = ort.join(".").replace(/_/g, " ");
    return feld ? `${feld.charAt(0).toUpperCase()}${feld.slice(1)}: ${x.meldung}` : x.meldung;
  });
  return teile.length ? `${text} ${teile.join(" ")}` : text;
}

// ------------------------------------------------------------------ Seitenbezug (vom Router gesetzt)
export const oberflaeche = {
  neuLaden: async () => {},       // aktuelle Seite mit dem Stand des Servers neu zeigen
  benachrichtigungen: async () => {},
  bestandGeaendert: async () => {},   // D-284: übrige Tabs veraltet, Stand des Buchbestands neu merken
  gehe: (pfad) => { location.assign(pfad); },
  istMobil: () => false,
};

// ------------------------------------------------------------------ Rückgängig/Wiederholen (11)
const rueckStapel = [];
const vorStapel = [];

/** Stand des Rückgängig-Stapels (Höhe und oberster Eintrag): damit erkennt eine Stelle der Oberfläche, ob ihre eigene
 *  Änderung noch die letzte ist (Wisch-Bestätigung im Kontoblatt, D-278). */
export const stapelStand = () => ({ hoehe: rueckStapel.length, oben: rueckStapel[rueckStapel.length - 1] || null });

export function stapelAnzeigen() {
  const r = tid("rueckgaengig-knopf");
  const w = tid("wiederholen-knopf");
  if (r) r.disabled = rueckStapel.length === 0;
  if (w) w.disabled = vorStapel.length === 0;
}

export async function hoechsteAenderung() {
  const s = await api("GET", "/api/aenderungen?pro_seite=1");
  return s.eintraege.length ? s.eintraege[0].id : 0;
}

async function aenderungenSeit(m, lernregeln) {
  const ids = [];
  for (let seite = 1; seite < 100; seite++) {
    const s = await api("GET", `/api/aenderungen?pro_seite=100&seite=${seite}`);
    let fertig = s.eintraege.length === 0;
    for (const a of s.eintraege) {
      if (a.id <= m) { fertig = true; break; }
      if (lernregeln && a.aktion === "regel_automatisch") lernregeln.push(a);
      if (!(a.gruppe || "").startsWith("sync:")) ids.push(a.id);
    }
    if (fertig || seite * 100 >= s.gesamt) break;
  }
  return ids.sort((a, b) => a - b);
}

/**
 * Eigene Operation mit Wirkung auf den Buchbestand: höchste Änderungs-ID vorher merken, ausführen, die neuen
 * Änderungen (ohne Gruppe „sync:“) als einen Eintrag auf den Rückgängig-Stapel legen, Stand neu zeigen.
 * Gibt das Ergebnis von `ausfuehren` zurück oder wirft den Fehler (nach der Fehlermeldung) weiter.
 */
/* Erfolgsmeldung mit „Rückgängig“ nach eigenen Änderungen (D-234): ausgeschaltet, bis sie in den Einstellungen
   dieses Browsers eingeschaltet wird. Rückgängig bleibt über die Kopfzeile und Strg+Z erreichbar. */
const ERFOLG_SCHLUESSEL = "kontor.meldung.erfolg";
export const erfolgsmeldung = {
  lesen() { try { return localStorage.getItem(ERFOLG_SCHLUESSEL) === "an"; } catch (e) { return false; } },
  setzen(an) {
    try { if (an) localStorage.setItem(ERFOLG_SCHLUESSEL, "an"); else localStorage.removeItem(ERFOLG_SCHLUESSEL); } catch (e) { /* ohne Speicher */ }
  },
};

export async function aktion(ausfuehren, optionen) {
  let gestapelt;
  const reif = new Promise((r) => { gestapelt = r; });   // erledigt, sobald der Stapel feststeht (D-122)
  laufendeAktionen.add(reif);
  try {
    return await aktionAusfuehren(ausfuehren, optionen || {}, () => { gestapelt(); laufendeAktionen.delete(reif); });
  } finally {
    gestapelt();
    laufendeAktionen.delete(reif);
  }
}

const laufendeAktionen = new Set();

async function aktionAusfuehren(ausfuehren, o, stapelFertig) {
  let m;
  try { m = await hoechsteAenderung(); } catch (e) { fehlerMelden(e); throw e; }
  let ergebnis;
  let fehler = null;
  try { ergebnis = await ausfuehren(); } catch (e) { fehler = e; }
  if (!fehler && o.danach) o.danach(ergebnis);       // z. B. Dialog schließen, bevor neu geladen wird
  const lernregeln = [];
  try {
    const neu = await aenderungenSeit(m, lernregeln);
    if (neu.length) {
      rueckStapel.push(neu);
      vorStapel.length = 0;
    }
  } catch (e) { /* Stapel bleibt unverändert */ }
  stapelAnzeigen();
  stapelFertig();
  if (fehler) {
    if (!o.stillBeiFehler) fehlerMelden(fehler);
  } else if (o.erfolg && erfolgsmeldung.lesen()) {
    melde("erfolg", typeof o.erfolg === "function" ? o.erfolg(ergebnis) : o.erfolg, { rueckgaengig: true });
  }
  // D-179: automatisch angelegte Regeln melden; Rückgängig nimmt sie zusammen mit der auslösenden Änderung zurück
  for (const a of lernregeln) {
    melde("hinweis", String(a.beschreibung || "Regel automatisch angelegt").replace(/ \(\d+ Objekte?\)$/, "") + ".",
      { link: { href: "/regeln", tid: "meldung-lernregel", text: "Ansehen" } });
  }
  if (!o.ohneNeuLaden) await neuLadenSicher();
  if (fehler) throw fehler;
  return ergebnis;
}

async function neuLadenSicher() {
  try { await oberflaeche.neuLaden(); } catch (e) { fehlerMelden(e); }
  try { await oberflaeche.benachrichtigungen(); } catch (e) { /* Zähler bleibt */ }
}

// Rückgängig/Wiederholen laufen nacheinander: ein Tastendruck während einer laufenden Anfrage wird eingereiht,
// nicht verworfen (D-122). Das Neuladen danach gehört nicht zur Kette.
let stapelKette = Promise.resolve();

function nacheinander(schritt) {
  const p = stapelKette.then(schritt);
  stapelKette = p.catch(() => {});
  return p;
}

async function stapelSchritt(von, nach, text) {
  if (laufendeAktionen.size) await Promise.all([...laufendeAktionen]);   // eben ausgelöste Änderung zuerst stapeln
  if (!von.length) {
    // D-302: Ältere Stände stehen in den Sicherungspunkten (das Protokoll reicht nur rund eine Stunde zurück)
    if (von === rueckStapel) melde("hinweis", "Es gibt nichts rückgängig zu machen.",
      { link: { href: "/sicherung", tid: "meldung-sicherung", text: "Ältere Stände: Sicherungspunkte" } });
    else melde("hinweis", "Es gibt nichts zu wiederholen.");
    return false;
  }
  const e = von.pop();
  try {
    const u = e.length === 1 ? await api("POST", `/api/aenderungen/${e[0]}/rueckgaengig`)
      : await api("POST", "/api/aenderungen/rueckgaengig", { aenderung_ids: e });
    nach.push([u.id]);
    melde("erfolg", text + u.beschreibung);
  } catch (f) {
    fehlerMelden(f);                    // 409 rueckgaengig_konflikt / bereits_rueckgaengig: Eintrag verworfen
  } finally {
    stapelAnzeigen();
  }
  return true;
}

export async function rueckgaengig() {
  if (await nacheinander(() => stapelSchritt(rueckStapel, vorStapel, "Rückgängig: "))) await neuLadenSicher();
}

export async function wiederholen() {
  if (await nacheinander(() => stapelSchritt(vorStapel, rueckStapel, "Wiederholt: "))) await neuLadenSicher();
}

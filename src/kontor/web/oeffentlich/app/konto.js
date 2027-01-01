/* Kontor – Kontoansicht (oberflaeche.md 7): Filter, Buchungsliste, Auswahl und Fokus, Mehrfachbearbeitung,
 * Inline-Bearbeitung, Kontextmenü, Drag and Drop auf Kategorien, Panels (15) und Gesten (16.4). */
import { PAYPAL_KONTO, zuPaypal } from "./paypal.js";
import { UMSATZ_KENNUNG, zuKontoumsaetzen } from "./kontoumsaetze.js";
import { sym,
  BESTAND, STATUS_TEXT, abfrage, aktion, anhaengen, api, baumFolge, betragEingabe, betragEl, betragLesen, betragText, datumEl,
  datumText, fehlerMelden, h, istDatenschutz, istVerdeckt, kategorien, klasse,
  kontoNach, ausdruckPfad, kontoPfad, melde, mitMail, nameAnzeige, neueId, oberflaeche, ohnePersonText, PERSONEN, personBestaetigt, personFarbe, personLesen, personTag, personVonTag, pfadVon,
  rueckgaengig, stamm, stapelStand, tagHolen, tid, vorzeichen, zeitText,
} from "./kern.js";
import {
  bestaetigen, dialog, dubletteDialog, erfassenDialog, feld, imDialog, kategorieAuswahl, kontextmenue, knopf, knopfLeiste,
  kontoEinstellungen, menuePosition, splitDialog, tagAuswahl,
} from "./ui.js";
import { kategorienBaum, langeBeruehrung, ziehbar } from "./baum.js";
import { warumAbschnitt } from "./lernerklaerung.js";
import { ablageEinrichten, betrachter, dateiWaehlen, detailsAbschnitt, mailDialog } from "./dokumente.js";
import { paperlessDialog } from "./paperless.js";
import { abgleichDialog } from "./belegregeln.js";
import { AusdruckEingabe, markiert, sprache } from "./ausdruck.js";
import { Baukasten, ausdruckFeld, baukastenAusBaum, regelEditor } from "./regeleditor.js";
import { zweckZerlegen } from "./zweck.js";
import { zahlungDialog } from "./erwartet.js";
import { teilenText } from "./teilen.js";
import { ketteAbschnitt, ketteFilterSinnvoll, ketteLoesen, kettePartner, ketteZeigen, kettenLagen, loesbar, verkettbar, verketten } from "./ketten.js";

const PRO_SEITE = 200;
const GRUPPE_SEITE = 500;          // Höchstwert der Buchungsliste; beim Gruppieren eine Seite statt vieler kleiner
const FENSTER_GRENZE = 100;        // darüber zeichnet das Blatt nur den sichtbaren Ausschnitt
const FENSTER_PUFFER = 12;
const MONATE = ["Januar", "Februar", "März", "April", "Mai", "Juni", "Juli", "August", "September", "Oktober", "November", "Dezember"];

// D-281: Zeitpunkt des letzten Rollens irgendeines Bereichs – wer mit wiederholtem Ansetzen schnell rollt, tippt nicht
let letztesRollen = -Infinity;
let rollenEigenBis = -Infinity;   // bis dahin stammt Rollen vom Markieren selbst (Zeile in den sichtbaren Bereich)
document.addEventListener("scroll", (e) => {
  // D-291: gemeint ist das Rollen der Ansicht. Die Trefferliste eines Fensters (Befehlspalette, Kategorieauswahl)
  // oder ein Menü sperren Doppeltipp und lange Berührung danach nicht.
  if (e.target instanceof Element && e.target.closest(".dialog-huelle, .kontextmenue")) return;
  const jetzt = performance.now();
  if (jetzt > rollenEigenBis) letztesRollen = jetzt;
}, { capture: true, passive: true });

function periodeText(schluessel) {
  if (/^\d{4}$/.test(schluessel)) return schluessel;
  if (/^\d{4}-\d{2}$/.test(schluessel)) {
    const name = MONATE[Number(schluessel.slice(5, 7)) - 1];
    return name ? `${name} ${schluessel.slice(0, 4)}` : schluessel;
  }
  const a = /^(\d{4})-(\d{2})-a([1-4])$/.exec(schluessel);
  if (a) {
    const [von, bis] = abschnittTage(Number(a[1]), Number(a[2]), Number(a[3]));
    const zwei = (n) => String(n).padStart(2, "0");
    return `${zwei(von)}.–${zwei(bis)}.${a[2]}.`;
  }
  return datumText(schluessel);
}

// D-211: vier feste Abschnitte je Monat (1.–7., 8.–14., 15.–21., 22.–Monatsende) zwischen Monat und Tag.
const ABSCHNITT_BEGINN = [1, 8, 15, 22];
function abschnittNr(tagImMonat) {
  return tagImMonat >= 22 ? 4 : tagImMonat >= 15 ? 3 : tagImMonat >= 8 ? 2 : 1;
}
function abschnittTage(jahr, monat, nr) {
  const letzter = new Date(Date.UTC(jahr, monat, 0)).getUTCDate();
  return [ABSCHNITT_BEGINN[nr - 1], nr === 4 ? letzter : ABSCHNITT_BEGINN[nr] - 1];
}
/** Schlüssel des Monatsabschnitts zu einem Tag `JJJJ-MM-TT`: `JJJJ-MM-a1` … `-a4`. */
function abschnittSchluessel(tag) {
  return `${tag.slice(0, 7)}-a${abschnittNr(Number(tag.slice(8, 10)) || 1)}`;
}

const WOCHENTAGE = ["So", "Mo", "Di", "Mi", "Do", "Fr", "Sa"];
function wochentag(iso) {
  const d = new Date(`${(iso || "").slice(0, 10)}T12:00:00Z`);
  return Number.isNaN(d.getTime()) ? "" : `${WOCHENTAGE[d.getUTCDay()]}, `;
}

/** D-354: Kommentar als Zeile für den Hinweis beim Zeigen. */
function kommentarKurz(k) {
  return `${k.person ? k.person + ", " : ""}${zeitText(k.erstellt_am)}:\n${k.text}`;
}

/** D-354: Kommentar mit Person, Zeit und Text (Einzelheiten, Fenster). */
function kommentarAnzeige(k) {
  return h("li", { class: "kommentar", tid: `kommentar-${k.id}` },
    h("div", { class: "kommentar-kopf" },
      k.person ? h("span", { class: "tag tag-person kommentar-person", "data-farbe": personFarbe(k.person) }, k.person) : null,
      h("span", { class: "kommentar-zeit", title: k.geaendert_am ? `bearbeitet ${zeitText(k.geaendert_am)}` : null },
        zeitText(k.erstellt_am) + (k.geaendert_am ? " · bearbeitet" : ""))),
    h("div", { class: "kommentar-inhalt" }, k.text));
}

/** Verwendungszweck gegliedert (zweck.js): Wichtiges sichtbar, technische Kennungen und Originaltext aufklappbar. */
const ZWECK_SICHTBAR = new Set(["karte", "zeitpunkt", "bestellung", "verfahren"]);
function zweckAnsicht(text) {
  if (!text) return h("span", { class: "leer" }, "–");
  const z = zweckZerlegen(text);
  const karte = z.angaben.find((a) => a.art === "karte");
  const kartenart = z.angaben.find((a) => a.art === "kartenart");
  const liste = (angaben) => h("dl", { class: "dk-angaben" }, angaben.flatMap((a) => [
    h("dt", null, a.name),
    h("dd", { class: a.mono ? "dk-mono" : null, title: a.wert },
      a.wert, a === karte && kartenart ? h("span", { class: "dk-kartenart" }, " · ", kartenart.wert) : null)]));
  const sichtbar = z.angaben.filter((a) => ZWECK_SICHTBAR.has(a.art) || (a === kartenart && !karte));
  const kennungen = z.angaben.filter((a) => !sichtbar.includes(a) && a !== kartenart);
  return h("div", { class: "dk-zweck" },
    z.arten.length ? h("div", { class: "dk-chips" }, z.arten.map((a) => h("span", { class: "dk-chip dk-art" }, a))) : null,
    z.texte.length ? h("div", { class: "dk-zweck-text" }, z.texte.map((t) => h("div", null, t))) : null,
    sichtbar.length ? liste(sichtbar) : null,
    kennungen.length ? h("details", { class: "dk-original klein" },
      h("summary", null, kennungen.length === 1 ? kennungen[0].name : `Referenzen (${kennungen.length})`), liste(kennungen)) : null,
    z.erkannt ? h("details", { class: "dk-original klein" }, h("summary", null, "Originaltext"),
      h("p", { class: "dk-mono" }, text)) : null);
}

// D-212: Tiefe der Gruppierung nach Datum; die gewählte Ebene ist die tiefste, alle darüber bleiben.
const EBENEN = ["jahr", "monat", "abschnitt", "tag"];
const EBENE_TEXT = { jahr: "Jahr", monat: "Monat", abschnitt: "Abschnitt", tag: "Tag" };
// Kennung des Knopfs je Tiefe; die volle Tiefe behält die bisherige Kennung `gruppierung-datum`.
const tiefeTid = (tiefe) => (tiefe === "tag" ? "gruppierung-datum" : `gruppierung-${tiefe}`);

/** Jahr → Monat → Abschnitt → Tag, höchstens bis `tiefe`. Jeder Knoten trägt die Buchungen seiner Periode. */
function datumBaum(eintraege, sortierung, tiefe = "tag") {
  const aufsteigend = sortierung === "datum";
  const cmp = (a, b) => (aufsteigend ? a.schluessel.localeCompare(b.schluessel) : b.schluessel.localeCompare(a.schluessel));
  const jahre = new Map();
  for (const b of eintraege) {
    const tag = String(b.datum || "").slice(0, 10);
    const jahrK = tag.slice(0, 4);
    const monatK = tag.slice(0, 7);
    let jahr = jahre.get(jahrK);
    if (!jahr) jahre.set(jahrK, (jahr = { schluessel: jahrK, monate: new Map(), buchungen: [] }));
    jahr.buchungen.push(b);
    let monat = jahr.monate.get(monatK);
    if (!monat) jahr.monate.set(monatK, (monat = { schluessel: monatK, abschnitte: new Map(), buchungen: [] }));
    monat.buchungen.push(b);
    const abschnittK = abschnittSchluessel(tag);
    let abschnitt = monat.abschnitte.get(abschnittK);
    if (!abschnitt) monat.abschnitte.set(abschnittK, (abschnitt = { schluessel: abschnittK, tage: new Map(), buchungen: [] }));
    abschnitt.buchungen.push(b);
    let t = abschnitt.tage.get(tag);
    if (!t) abschnitt.tage.set(tag, (t = { schluessel: tag, buchungen: [] }));
    t.buchungen.push(b);
  }
  const kuerzen = (knoten) => knoten.map((k) => (k.ebene === tiefe ? { ...k, kinder: [] } : { ...k, kinder: kuerzen(k.kinder) }));
  return kuerzen([...jahre.values()].sort(cmp).map((jahr) => ({
    schluessel: jahr.schluessel, ebene: "jahr", buchungen: jahr.buchungen,
    kinder: [...jahr.monate.values()].sort(cmp).map((monat) => ({
      schluessel: monat.schluessel, ebene: "monat", buchungen: monat.buchungen,
      kinder: [...monat.abschnitte.values()].sort(cmp).map((abschnitt) => ({
        schluessel: abschnitt.schluessel, ebene: "abschnitt", buchungen: abschnitt.buchungen,
        kinder: [...abschnitt.tage.values()].sort(cmp).map((tag) => ({
          schluessel: tag.schluessel, ebene: "tag", buchungen: tag.buchungen, kinder: [],
        })),
      })),
    })),
  })));
}

function periodenBilanz(buchungen) {
  let eingang = 0;
  let ausgang = 0;
  for (const b of buchungen) {
    const c = istVerdeckt(b.betrag) ? NaN : b.betrag || 0;   // D-367: verdeckt sind nur Eingänge
    if (!(c <= 0)) eingang += c;
    else if (c < 0) ausgang += c;
  }
  return { eingang, ausgang, summe: eingang + ausgang, anzahl: buchungen.length };
}

const WISCH_WEG = 80;     // Mindestweg einer Wischgeste (16.4)
const WISCH_QUER = 40;    // höchstens so weit senkrecht
const DOPPELTIPP_MS = 400;        // zweiter Tipp auf dieselbe Zeile in dieser Zeit öffnet die Einzelheiten (D-278)
const TIPP_RUHE_MS = 500;         // so lange nach dem letzten Rollen zählt ein Tipp nicht für den Doppeltipp (D-281)
const LANG_MS = 500;              // Dauer der langen Berührung (`langeBeruehrung` in baum.js)
const TIPP_ABSTAND = 24;          // höchstens so weit (px) liegen die beiden Tipps eines Doppeltipps auseinander
const WISCH_RUECK_MS = 3000;      // so lange bietet die Zeile nach dem Bestätigen „Rückgängig“ an (D-278)
const STATUS = ["importiert", "vorlaeufig", "bestaetigt", "abgeglichen"];
const PARAMETER = ["von", "bis", "betrag_min", "betrag_max", "empfaenger_id", "ohne_empfaenger", "verwendungszweck",
  "zweck_gleich", "zweck_aehnlich", "zweck_leer", "empfaenger_aehnlich",
  "suche", "kategorie_id", "unterkategorien", "unterkonten", "tag_id", "status", "sortierung", "filter"];
// Schnellauswahl Zeitraum des Filterausdrucks (D-185, Konzept 4.6.11): [Datumsangabe, Beschriftung]
const SCHNELL = [["heute", "Heute"], ["-7d", "7 Tage"], ["-30d", "30 Tage"], ["dieser_monat", "Dieser Monat"],
  ["letzter_monat", "Letzter Monat"], ["dieses_jahr", "Dieses Jahr"], ["letztes_jahr", "Letztes Jahr"]];
// Alte Einzelfilter, die es als Ausdruck nicht gibt: bleiben Parameter und erscheinen als Chips (D-194)
const ALTE_FILTER = { betrag_min: "Betrag ab", betrag_max: "Betrag bis", zweck_aehnlich: "Verwendungszweck ähnlich",
  empfaenger_aehnlich: "Empfänger ähnlich" };
const qText = (s) => JSON.stringify(String(s));

/** Einzelparameter früherer Adressen und Kontextmenüs (von, bis, empfaenger_id …) → Teile des Filterausdrucks. */
function alteFilterUebernehmen(f, istKategorie) {
  const teile = [];
  const nimm = (k, teil) => { if (teil) teile.push(teil); delete f[k]; };
  if (f.von) nimm("von", `datum >= ${f.von}`);
  if (f.bis) nimm("bis", `datum <= ${f.bis}`);
  if (f.empfaenger_id) {
    const e = stamm.empfaenger.find((x) => String(x.id) === f.empfaenger_id);
    if (e) nimm("empfaenger_id", `empf == ${qText(e.name)}`);
  }
  if (f.ohne_empfaenger) nimm("ohne_empfaenger", 'empf == ""');
  if (f.verwendungszweck) nimm("verwendungszweck", `${qText(f.verwendungszweck)} in vwz`);
  if (f.zweck_gleich) nimm("zweck_gleich", `vwz == ${qText(f.zweck_gleich)}`);
  if (f.zweck_leer) nimm("zweck_leer", 'vwz == ""');
  if (f.suche) nimm("suche", qText(f.suche));
  // D-250: in der Kontoansicht einer Kategorie bleibt ``kategorie_id`` der Filter ``filter-konto`` (22.2, E-274)
  if (f.kategorie_id && !f.unterkategorien && !istKategorie) {
    const k = kontoNach(Number(f.kategorie_id));
    if (k) nimm("kategorie_id", `${istKategorie ? "konto" : "kategorie"} == ${qText(ausdruckPfad(k))}`);
  }
  if (f.tag_id) {
    const tg = stamm.tags.find((x) => String(x.id) === f.tag_id);
    if (tg) nimm("tag_id", `${qText(tg.name)} in tags`);
  }
  if (f.status) nimm("status", `status in [${f.status.map(qText).join(", ")}]`);
  if (teile.length) {
    const alt = f.filter && /\bor\b|\|\|/.test(f.filter) ? `(${f.filter})` : f.filter;
    f.filter = [alt, ...teile].filter(Boolean).join(" and ");
  }
  return f;
}

const UNBESTAETIGT_TEIL = /^unbest(?:ä|ae)tigt(?:\s*==\s*true)?$/i;   // D-297
const OHNE_PARTNER_TEIL = /^not\s+verkettet$/i;   // D-377
const SCHNELL_TEIL = /^(?:datum|dt)\s+(?:in|==)\s+(?:heute|gestern|[+-]\d+[dwmqy]|diese_woche|letzte_woche|dieser_monat|letzter_monat|dieses_quartal|letztes_quartal|dieses_jahr|letztes_jahr|vorjahr)$/i;
// Tastaturkürzel des Kontoblatts (D-167, neu geordnet D-292): [Vortaste, Taste, Text, Wirkung, Bedingung]. Ohne
// Vortaste wirken sie auf die markierten Buchungen; „f“ führt zu den Filtern, „v“ zur Ansicht. Groß-/Kleinschreibung
// zählt: groß ist das Gegenstück oder die Variante, bei Zeiträumen immer „letzter“. Keine Satzzeichen. `u`/`d`
// (Markierung bewegen) und `h` (Hilfe) sind global (haupt.js). Bedingung (nur für die Tastaturhilfe): `eine` = genau
// eine Buchung, `person` = gewählte Person, `bestand` = nur in Bestandskonten.
const KUERZEL = [
  ["", "k", "Kategorie setzen…", (s) => s.mitZielen((ids, el) => s.kategorieWaehlen(ids, el))],
  ["", "t", "Tags…", (s) => s.mitZielen((ids, el) => s.tagsDialog(ids, el))],
  ["", "c", "Kommentar…", (s) => s.mitZielen((ids, el) => s.kommentarDialog(ids, el))],   // D-354
  ["", "y", "Verketten: markierte Buchungen gehören zusammen", (s) => s.mitZielen((ids) => verketten(s, ids))],   // D-377
  ["", "Y", "Aus der Kette lösen", (s) => s.mitZielen((ids) => ketteLoesen(s, ids))],
  ["", "s", "Status setzen…", (s) => s.mitZielen((ids, el) => s.statusWaehlen(ids, el))],
  ["", "b", "Als ich bestätigen / zurücknehmen", (s) => s.mitZielen((ids) => {
    const e = s.bestaetigenEintrag(ids);
    if (e) e.tun(); else melde("hinweis", ohnePersonText());
  }), "person"],
  ["", "p", "Als Sonderposten markieren / zurücknehmen", (s) => s.mitZielen((ids) => s.sonderpostenEintrag(ids).tun())],
  ["", "a", "Vorschlag annehmen", (s) => s.mitZielen((ids) => s.vorschlagTaste(ids, "annehmen"))],
  ["", "A", "Vorschlag ablehnen", (s) => s.mitZielen((ids) => s.vorschlagTaste(ids, "ablehnen"))],
  ["", "e", "Bearbeiten… (mehrere Felder)", (s) => s.mitZielen((ids, el) => s.mehrfachDialog(ids, el))],
  ["", "x", "Splitten…", (s) => s.mitZielen((ids, el) => s.splitten(ids, el))],
  ["", "X", "Als Dublette markieren…", (s) => s.mitZielen((ids, el) => {
    const d = s.dubletteFuer(ids);
    if (d) dubletteDialog(d, el); else melde("hinweis", "Dafür eine Buchung mit Verdacht oder genau zwei Buchungen markieren.");
  })],
  ["", "g", "Gehe zur Gegenbuchung", (s) => s.mitZielen((ids, el) => s.einzeln(ids, (b) => {
    const [x, y] = menuePosition(null, el);
    const e = s.gegenbuchungEintrag(b, x, y, el);
    if (e.aktiv) e.tun(); else melde("hinweis", "Die Buchung hat keine Gegenbuchung.");
  })), "eine"],
  ["", "m", "Dokument anhängen…", (s) => s.mitZielen((ids) => dateiWaehlen(ids))],
  ["", "l", "Aus Paperless wählen…", (s) => s.mitZielen((ids, el) => s.ausPaperless(ids, el))],   // D-370: l bis O
  ["", "L", "Mit Paperless abgleichen…", (s) => s.mitZielen((ids, el) => abgleichDialog(ids, el))],   // D-380
  ["", "i", "Dokumente ansehen", (s) => s.mitZielen((ids, el) => s.einzeln(ids, (b) => {
    if (b.belege && b.belege.length) betrachter(b.belege, 0, el); else melde("hinweis", "Die Buchung hat keine Dokumente.");
  })), "eine"],
  ["", "r", "Erstattung erwarten…", (s) => s.mitZielen((ids, el) => {
    const e = s.erstattungEintrag(ids, el);
    if (e.aktiv) e.tun(); else melde("hinweis", "Das geht nur mit Ausgaben eines Bankkontos.");
  })],
  ["", "z", "Teilen…", (s) => s.mitZielen((ids, el) => s.einzeln(ids, (b) => s.teilen(b, el))), "eine"],
  ["", "K", "Auf anderes Konto verschieben…", (s) => (s.istKategorie ? melde("hinweis", "Verschieben geht nur im Blatt eines Kontos.")
    : s.mitZielen((ids, el) => s.verschiebenDialog(ids, el))), "bestand"],
  ["", "V", "Vorzeichen umkehren", (s) => s.mitZielen((ids) => s.vorzeichenUmkehren(ids))],
  ["", "o", "Kontextmenü (alle Befehle)", (s) => s.mitZielen((ids, el) => s.menue(...menuePosition(null, el), el))],
  ["", "O", "erweitertes Kontextmenü", (s) => s.mitZielen((ids, el) => s.menue(...menuePosition(null, el), el, true))],
  ["", "M", "E-Mail anhängen…", (s) => s.mitZielen((ids, el) => mailDialog(ids, el)), "postfach"],
  ["", "n", "Neue Buchung erfassen", (s) => erfassenDialog(s.konto.id, tid("buchung-erfassen", s.seite))],
  ["f", "a", "Filterausdruck", (s) => { if (s.ausdruckEingabe) s.ausdruckEingabe.eingabe.focus(); }],
  ["f", "f", "Filter-Baukasten ein/aus", (s) => s.filterLeisteTaste()],
  ["f", "0", "alle Filter zurücksetzen", (s) => { const k = tid("filter-zuruecksetzen", s.filterLeiste); if (k) k.click(); }],
  ["f", "u", "mit Unterkonten/-kategorien ein/aus", (s) => s.unterkontenUmschalten()],
  ["f", "U", "mit Unterkategorien ein/aus", (s) => (s.istKategorie ? melde("hinweis", "In einer Kategorie gibt es diesen Filter nicht.")
    : s.filterSetzen("unterkategorien", s.filter.unterkategorien === "true" ? "" : "true").then(() => s.filterLeisteNeu())), "bestand"],
  ["f", "t", "Zeitraum: heute", (s) => s.zeitraumSetzen("heute")],
  ["f", "T", "Zeitraum: gestern", (s) => s.zeitraumSetzen("gestern")],
  ["f", "w", "Zeitraum: diese Woche", (s) => s.zeitraumSetzen("diese_woche")],
  ["f", "W", "Zeitraum: letzte Woche", (s) => s.zeitraumSetzen("letzte_woche")],
  ["f", "m", "Zeitraum: dieser Monat", (s) => s.zeitraumSetzen("dieser_monat")],
  ["f", "M", "Zeitraum: letzter Monat", (s) => s.zeitraumSetzen("letzter_monat")],
  ["f", "q", "Zeitraum: dieses Quartal", (s) => s.zeitraumSetzen("dieses_quartal")],
  ["f", "Q", "Zeitraum: letztes Quartal", (s) => s.zeitraumSetzen("letztes_quartal")],
  ["f", "y", "Zeitraum: dieses Jahr", (s) => s.zeitraumSetzen("dieses_jahr")],
  ["f", "Y", "Zeitraum: letztes Jahr", (s) => s.zeitraumSetzen("letztes_jahr")],
  ["f", "x", "Zeitraum entfernen", (s) => s.zeitraumSetzen(null)],
  ["f", "o", "offen: nur Buchungen, bei denen die Bestätigung fehlt (rot und gelb), ein/aus", (s) => s.unbestaetigtUmschalten()],
  ["f", "k", "ohne Partner: nur Buchungen, die zu keiner Kette gehören, ein/aus", (s) => s.ohnePartnerUmschalten()],   // D-377
  ["f", "e", "gleicher Empfänger wie die markierte Buchung", (s) => s.filterWieBuchung("km-filter-empfaenger"), "eine"],
  ["f", "E", "ähnlicher Empfänger", (s) => s.filterWieBuchung("km-filter-empfaenger-aehnlich"), "eine"],
  ["f", "z", "gleicher Verwendungszweck", (s) => s.filterWieBuchung("km-filter-zweck"), "eine"],
  ["f", "Z", "ähnlicher Verwendungszweck", (s) => s.filterWieBuchung("km-filter-zweck-aehnlich"), "eine"],
  ["f", "b", "gleicher Betrag (mit Vorzeichen)", (s) => s.filterWieBuchung("km-filter-betrag"), "eine"],
  ["f", "B", "gleicher Betrag (ohne Vorzeichen)", (s) => s.filterWieBuchung("km-filter-betrag-absolut"), "eine"],
  ["f", "p", "Zeitraum festschreiben (feste Daten statt „letzter Monat“)", async (s) => { if (await s.filterGueltig()) await s.festschreiben(); }],
  ["f", "r", "Filter als Regel speichern…", async (s) => { if (await s.filterGueltig()) await s.alsRegel(s.filterMenueKnopf); }],
  ["v", "g", "Gruppierung: nächste Tiefe (keine → Jahr → Monat → Abschnitt → Tag)", (s) => s.gruppierungWeiter()],
  ["v", "k", "alle Gruppen aufklappen", (s) => s.alleKlappen(false)],
  ["v", "K", "alle Gruppen zuklappen", (s) => s.alleKlappen(true)],
  ["v", "o", "Sortierspalte wechseln", (s) => s.sortierungWechseln(false)],
  ["v", "r", "Sortierrichtung umkehren", (s) => s.sortierungWechseln(true)],
  ["v", "s", "Spaltenbreiten an den Inhalt anpassen", (s) => s.spalteAnpassen(s.spalten.map(([f]) => f))],
  ["v", "a", "Spalten ein- und ausblenden…", (s) => s.spaltenMenue()],
  ["v", "b", "Spaltenbreite ändern (← → Breite, ↑ ↓ Spalte, Enter an den Inhalt, Esc fertig)", (s) => s.trennerFokus(0)],
  ["v", "0", "Spaltenbreiten zurücksetzen", (s) => s.spaltenZuruecksetzen()],
  ["v", "e", "Konto-Einstellungen…", (s) => kontoEinstellungen(s.konto, tid("konto-einstellungen-oeffnen", s.seite))],
  ["v", "p", "Nachweis als PDF (markierte Buchungen)", (s) => s.mitZielen((ids) => s.nachweisErstellen(ids)), "nachweis"],
];
const VORTASTEN = { f: "Filter", v: "Ansicht" };
const SONDERPOSTEN = "Sonderposten";   // D-300
const FOKUSSIERBAR = 'a[href], button:not([disabled]), input:not([disabled]), select:not([disabled]), textarea:not([disabled]), [tabindex]:not([tabindex="-1"])';

const BEDINGUNG_TEXT = {
  eine: "braucht genau eine markierte Buchung",
  person: "erst oben rechts wählen, wer du bist",
};

/** Fokus auf das erste sichtbare Bedienelement im Kopf einer Seite (D-292, `w a`). */
function kopfFokus(seite) {
  const kopf = seite && seite.querySelector(".seiten-kopf");
  const ziel = kopf ? [...kopf.querySelectorAll(FOKUSSIERBAR)].find((el) => el.getClientRects().length) : null;
  if (ziel) ziel.focus(); else melde("hinweis", "Hier gibt es keine Aktionen.");
}

/** Kürzel des Kontoblatts für Hilfe und Befehlspalette (D-292): { i, folge, gruppe, text, hinweis }. Mit `seite`
 *  fehlen Kürzel, die es dort nicht gibt (Unterkonten in einer Kategorie), und `hinweis` nennt, warum ein Kürzel
 *  gerade nicht wirkt (keine oder mehrere Buchungen markiert, keine Person gewählt). */
export function kontoKuerzel(seite) {
  const markiert = seite ? (seite.auswahl.size || (seite.fokusId !== null ? 1 : 0)) : 1;
  const liste = [];
  KUERZEL.forEach(([vor, taste, text, , bed], i) => {
    if (seite && bed === "bestand" && seite.istKategorie) return;
    if (seite && bed === "nachweis" && !seite.nachweisMoeglich) return;
    if (bed === "postfach" && !mitMail()) return;   // D-369
    if (bed === "person" && !PERSONEN.length) return;   // D-324: ohne Personen gibt es kein Bestätigen mit Namen
    let hinweis = "";
    if (seite && bed === "eine" && markiert !== 1) hinweis = BEDINGUNG_TEXT.eine;
    if (seite && bed === "person" && !personLesen()) hinweis = BEDINGUNG_TEXT.person;
    liste.push({ i, folge: vor ? `${vor} ${taste}` : taste, gruppe: vor ? VORTASTEN[vor] : "Markierte Buchungen", text, hinweis });
  });
  return liste;
}

const SPALTEN = [["datum", "Datum", true], ["empfaenger", "Empfänger", true], ["verwendungszweck", "Verwendungszweck"],
  ["kategorie", "Kategorie"], ["tags", "Tags"], ["status", "Status"], ["betrag", "Betrag", true],
  ["saldo", "Summe"]];   // D-322: Summe aller Buchungen bis zu dieser, unabhängig von Filtern
// M11 (oberflaeche.md 22.2): Kontoansicht einer Kategorie mit zusätzlicher Spalte „Konto“ nach „Kategorie“
const SPALTEN_KATEGORIE = [...SPALTEN.slice(0, 4), ["konto", "Konto"], ...SPALTEN.slice(4)];

// ------------------------------------------------------------------ Spaltenbreiten (D-130)
// Je Liste (Bestandskonto „konto“, Kategorie „kategorie“) die Breite jeder Spalte in Pixeln, im Browser gemerkt.
// Ohne gemerkte Breiten gilt das Raster aus app.css; das erste Ziehen legt alle Spalten auf ihre aktuelle Breite fest.
const SPALTEN_SCHLUESSEL = "kontor.spalten";
const SPALTE_MIN = 40;
const SPALTE_MAX = 1200;
const SPALTE_ERSATZ = 120;

function spaltenAlle() {
  try {
    const s = JSON.parse(localStorage.getItem(SPALTEN_SCHLUESSEL));
    return s && s.version === 1 && s.listen && typeof s.listen === "object" ? s : { version: 1, listen: {} };
  } catch (e) {
    return { version: 1, listen: {} };
  }
}

function spaltenLaden(variante) {
  const roh = spaltenAlle().listen[variante];
  const aus = {};
  if (roh && typeof roh === "object") {
    for (const [f, w] of Object.entries(roh)) if (Number.isInteger(w) && w >= SPALTE_MIN && w <= SPALTE_MAX) aus[f] = w;
  }
  return aus;
}

function spaltenSpeichern(variante, breiten) {
  const s = spaltenAlle();
  if (Object.keys(breiten).length) s.listen[variante] = { ...breiten }; else delete s.listen[variante];
  try { localStorage.setItem(SPALTEN_SCHLUESSEL, JSON.stringify(s)); } catch (e) { /* Speicher nicht verfügbar */ }
}

// Ausgeblendete Spalten (D-224): je Liste die Namen der ausgeblendeten Spalten, im Browser gemerkt. Die Zellen
// bleiben im Dokument und werden per CSS versteckt; das Raster entsteht dann aus den sichtbaren Spalten.
const SPALTEN_AUS_SCHLUESSEL = "kontor.spalten.aus";
const SPALTEN_RASTER = { datum: "6.5rem", empfaenger: "minmax(7rem, 1.2fr)", verwendungszweck: "minmax(8rem, 1.8fr)",
  kategorie: "minmax(9rem, 1.6fr)", konto: "minmax(7rem, 1.2fr)", tags: "minmax(4rem, .7fr)", status: "6.5rem",
  betrag: "var(--betrag-breite, 7.5rem)", saldo: "7.5rem" };

// D-318/D-319: Kontoblatt eines Kreditkontos (breite Liste) wie GnuCash mit „Tilgung“ und „Belastung“ in der Spalte
// Betrag. Der angezeigte Betrag (D-312) entscheidet: positiv = Belastung (erhöht die Schulden), negativ = Tilgung
// (mindert sie); beide ohne Vorzeichen.
const BETRAG_TEILE = [["tilgung", "Tilgung", "Mindert die Schulden: Rückzahlung, Erstattung"],
  ["belastung", "Belastung", "Erhöht die Schulden: Kartenzahlung, Auszahlung, Zinsen"]];

function betragTeile(cent) {
  if (istVerdeckt(cent)) return betragEl("span", cent);
  return BETRAG_TEILE.map(([teil]) => {
    const hier = teil === "belastung" ? cent > 0 : cent < 0;
    return h("span", { class: `betrag-teil betrag-${teil}`, "data-teil": teil }, hier ? betragText(Math.abs(cent)) : "");
  });
}

function spaltenAusAlle() {
  try {
    const s = JSON.parse(localStorage.getItem(SPALTEN_AUS_SCHLUESSEL));
    return s && typeof s === "object" && !Array.isArray(s) ? s : {};
  } catch (e) {
    return {};
  }
}

function spaltenAusLaden(variante, spalten) {
  const roh = spaltenAusAlle()[variante];
  const aus = new Set(Array.isArray(roh) ? roh.filter((f) => spalten.some(([x]) => x === f)) : []);
  if (aus.size >= spalten.length) aus.clear();   // mindestens eine Spalte bleibt sichtbar
  return aus;
}

function spaltenAusSpeichern(variante, aus) {
  const s = spaltenAusAlle();
  if (aus.size) s[variante] = [...aus]; else delete s[variante];
  try { localStorage.setItem(SPALTEN_AUS_SCHLUESSEL, JSON.stringify(s)); } catch (e) { /* Speicher nicht verfügbar */ }
}

const spalteBegrenzen = (w) => Math.min(SPALTE_MAX, Math.max(SPALTE_MIN, Math.round(w)));

// ------------------------------------------------------------------ Markierung der Zeilen (D-130, D-254)
const UNKATEGORISIERT = "kontor:unkategorisiert";

/** Bearbeitungsstand einer Buchung nach ihrem Status (D-254): importiert (rot), vorläufig (gelb), bestätigt und
 *  abgeglichen ohne Tönung auf dem kontrastreichen Grund; abgestimmte Buchungen zählen als abgeglichen. */
function markierung(b) {
  if (b.status === "abgeglichen" || b.abgestimmt) return "abgeglichen";
  return STATUS.includes(b.status) ? b.status : null;
}

const MAIL_GRUENDE = ["bestellung", "paypal", "rueckerstattung"];
const ERWARTUNG_ZUSTAENDE = ["offen", "erfuellt", "guthaben", "storniert", "erledigt"];
const GRUND_TEXT = { bestellung: "Bestellung", paypal: "PayPal-Zahlung", rueckerstattung: "Rückerstattung" };

function erwartungText(e) {
  return [GRUND_TEXT[e.grund] || e.grund, e.haendler, e.kennung].filter(Boolean).join(" ");
}

/** Erstattung einer Ausgabe für Marke und Einzelheiten (D-359): `stand` offen, ueberfaellig oder erstattet. */
function erstattungKurz(e) {
  const stand = e.ueberfaellig ? "ueberfaellig" : e.zustand === "offen" ? "offen" : "erstattet";
  const text = { offen: "Erstattung offen", ueberfaellig: "Erstattung überfällig", erstattet: "Erstattet" }[stand];
  return { id: e.id, stand, text: `${text}: ${e.haendler}, ${betragText(e.betrag)}${stand === "erstattet" ? "" : ` bis ${datumText(e.frist)}`}` };
}

// ------------------------------------------------------------------ Layout der Panels (15, E-141)
const LAYOUT_SCHLUESSEL = "kontor.layout";
const VORGABE = () => ({ version: 1, panels: {
  kategorien: { bereich: "links", position: 0, breite: 240, eingeklappt: false },
  details: { bereich: "rechts", position: 1, breite: 320, eingeklappt: false, hoehe: 260 } } });
const HOEHE_MIN = 120;
const HOEHE_MAX = 600;
const PANEL_TITEL = { kategorien: "Kategorien", details: "Einzelheiten" };
const BREITE_MIN = 160;
const BREITE_MAX = 600;

export function layoutLaden() {
  try {
    const l = JSON.parse(localStorage.getItem(LAYOUT_SCHLUESSEL));
    if (!l || l.version !== 1 || !l.panels) return VORGABE();
    for (const p of ["kategorien", "details"]) {
      const e = l.panels[p];
      // D-266: die Einzelheiten docken auch unten an
      if (!e || !(p === "details" ? ["links", "rechts", "unten"] : ["links", "rechts"]).includes(e.bereich)
        || !Number.isInteger(e.position) || !Number.isInteger(e.breite)
        || e.breite < BREITE_MIN || e.breite > BREITE_MAX || typeof e.eingeklappt !== "boolean") return VORGABE();
    }
    const hoehe = l.panels.details.hoehe;
    return { version: 1, panels: { kategorien: { ...l.panels.kategorien }, details: { ...l.panels.details,
      hoehe: Number.isInteger(hoehe) && hoehe >= HOEHE_MIN && hoehe <= HOEHE_MAX ? hoehe : 260 } } };
  } catch (e) {
    return VORGABE();
  }
}

const layoutSpeichern = (l) => {
  try { localStorage.setItem(LAYOUT_SCHLUESSEL, JSON.stringify(l)); } catch (e) { /* Speicher nicht verfügbar */ }
};

export function layoutZuruecksetzen() {
  try { localStorage.removeItem(LAYOUT_SCHLUESSEL); } catch (e) { /* Speicher nicht verfügbar */ }
}

// ------------------------------------------------------------------ Seite
export async function kontoSeite(seite, kontoId, suche) {
  const konto = await api("GET", `/api/konten/${kontoId}`);
  seite.dataset.kontoklasse = klasse(konto);   // 22.2
  const s = new Kontoansicht(seite, konto, suche);
  await s.start();
  aktiveAnsicht = s;
  return s;
}

// ------------------------------------------------------------------ Begründung „wiederkehrend“ (D-116)
let aktiveAnsicht = null;

/** Genau eine markierte Buchung der sichtbaren Kontoansicht oder null (für die Befehlspalette). */
export function markierteBuchung() {
  const s = aktiveAnsicht;
  if (!s || !s.seite || !s.seite.isConnected) return null;
  const ids = s.auswahlIds();
  return ids.length === 1 ? ids[0] : null;
}

const URTEIL_TEXT = {
  wiederkehrend: ["Ja", "Teil einer wiederkehrenden Serie"],
  zusaetzlich: ["Nein", "zusätzliche Zahlung neben einer wiederkehrenden Serie"],
  nicht_wiederkehrend: ["Nein", "nicht wiederkehrend"],
  ausgeschlossen: ["Nein", "wird bei der Erkennung nicht betrachtet"],
};
const ROLLE_TEXT = { glied: "Glied", zusaetzlich: "zusätzlich", vor_beginn: "vor Beginn", keine_serie: "–",
  anderer_betrag: "anderer Betrag" };
const FILTER_MODI = [["vorgabe", "wie Vorgabe"], ["toleranz", "Toleranz in Prozent"], ["mindestschwelle", "Mindestbetrag"],
  ["aus", "aus (jeder Betrag zählt)"]];

/** Kurzer Text zu einem Betragsfilter {modus, toleranz_prozent, mindestbetrag} (D-137). */
export function filterText(f) {
  if (f.modus === "toleranz") return `Toleranz ±${f.toleranz_prozent} %`;
  if (f.modus === "mindestschwelle") return `nur Beträge ab ${betragText(f.mindestbetrag)}`;
  return "aus (jeder Betrag zählt)";
}

/** Dialog: Betragsfilter eines Empfängers für wiederkehrende Buchungen (D-137). ``empfaenger`` = {id, name} oder
 * null (dann mit Auswahl des Empfängers). Speichern/Entfernen sind Änderungen am Buchbestand (Rückgängig). */
export async function wkFilterDialog(empfaenger, ausloeser) {
  const einst = await api("GET", "/api/wiederkehrend/einstellungen");
  const vorhanden = (id) => einst.empfaenger.find((x) => x.empfaenger.id === id) || null;
  const v = einst.vorgabe;
  dialog("wk-filter-dialog", empfaenger ? `Betragsfilter für „${empfaenger.name}“` : "Betragsfilter für einen Empfänger",
    (inhalt, d) => {
      const wahl = h("select", { tid: "wk-filter-empfaenger" }, stamm.empfaenger.map((e) => h("option", { value: String(e.id) }, e.name)));
      const modus = h("select", { tid: "wk-filter-modus" }, FILTER_MODI.map(([w, t]) => h("option", { value: w }, t)));
      const prozent = h("input", { type: "number", min: "0", max: "100", step: "1", tid: "wk-filter-toleranz", inputmode: "numeric" });
      const betrag = h("input", { type: "text", tid: "wk-filter-betrag", inputmode: "decimal", placeholder: "z. B. 2.500,00" });
      const fProzent = feld("Toleranz (%)", prozent);
      const fBetrag = feld("Mindestbetrag (€, ohne Vorzeichen)", betrag);
      const hinweis = h("p", { class: "wk-hinweis" });
      const laden = () => {
        const x = vorhanden(Number(wahl.value));
        modus.value = x ? x.modus : "vorgabe";
        prozent.value = x && x.toleranz_prozent !== null ? String(x.toleranz_prozent) : String(v.toleranz_prozent ?? 10);
        betrag.value = x && x.mindestbetrag !== null ? betragEingabe(x.mindestbetrag) : "";
        sichtbar();
      };
      const sichtbar = () => {
        fProzent.hidden = modus.value !== "toleranz";
        fBetrag.hidden = modus.value !== "mindestschwelle";
        hinweis.textContent = modus.value === "vorgabe" ? `Es gilt die Vorgabe aus den Einstellungen: ${filterText(v)}.`
          : modus.value === "mindestschwelle" ? "Kleinere Zahlungen dieses Empfängers (z. B. Erstattungen) werden übergangen."
          : modus.value === "toleranz" ? "Zahlungen, deren Betrag stärker vom vorigen Glied abweicht, werden übergangen." : "";
      };
      modus.addEventListener("change", sichtbar);
      wahl.addEventListener("change", laden);
      if (empfaenger) wahl.value = String(empfaenger.id);
      const ok = knopf("Speichern", { class: "knopf knopf-haupt", tid: "wk-filter-speichern" });
      ok.addEventListener("click", () => {
        const id = Number(wahl.value);
        let anfrage;
        if (modus.value === "vorgabe") {
          if (!vorhanden(id)) { d.schliessen(null); return; }
          anfrage = () => api("DELETE", `/api/empfaenger/${id}/wiederkehrend`);
        } else {
          const k = { modus: modus.value };
          if (modus.value === "toleranz") k.toleranz_prozent = Number(prozent.value);
          if (modus.value === "mindestschwelle") {
            const c = betragLesen(betrag.value);
            k.mindestbetrag = c === null || c === "" ? 0 : Math.abs(c);
          }
          anfrage = () => api("PUT", `/api/empfaenger/${id}/wiederkehrend`, k);
        }
        imDialog(d, ok, () => aktion(anfrage, { stillBeiFehler: true, danach: () => d.schliessen(true),
          erfolg: "Betragsfilter gespeichert." }));
      });
      inhalt.append(...[empfaenger ? null : feld("Empfänger", wahl), feld("Betragsfilter", modus), fProzent, fBetrag, hinweis,
        knopfLeiste(ok, knopf("Abbrechen", { onclick: () => d.schliessen(null) }))].filter(Boolean));
      laden();
    }, { ausloeser });
}
const RHYTHMUS = { monatlich: "Monatlich", vierteljaehrlich: "Vierteljährlich", jaehrlich: "Jährlich" };

/** Dialog mit Urteil und Kettenprotokoll je Konto und Rhythmus. */
export async function begruendungZeigen(buchungId, ausloeser) {
  let w;
  try { w = await api("GET", `/api/buchungen/${buchungId}/wiederkehrend`); } catch (e) { return; }
  const schritt = (sc) => {
    const betroffen = sc.von.buchung_id === buchungId || (sc.vorgaenger && sc.vorgaenger.buchung_id === buchungId)
      || sc.uebersprungen.some((u) => u.buchung_id === buchungId) || (sc.fremd && sc.fremd.buchung_id === buchungId);
    return h("li", { class: `wk-schritt wk-${sc.ergebnis}${betroffen ? " wk-betroffen" : ""}`, tid: "wk-schritt",
      "data-ergebnis": sc.ergebnis, "data-grund": sc.grund || null }, sc.text);
  };
  const rhythmus = (r, offen) => h("details", { class: "wk-rhythmus", tid: `wk-rhythmus-${r.rhythmus}`, open: offen || null },
    h("summary", null, `${RHYTHMUS[r.rhythmus]}: Kette mit ${r.laenge} ${r.laenge === 1 ? "Glied" : "Gliedern"}, `
      + `mindestens ${r.mindestanzahl} nötig – ${r.erfuellt ? "erfüllt" : "nicht erfüllt"}`),
    h("ol", { class: "wk-schritte" }, r.schritte.map(schritt)));
  const eintrag = (e) => h("section", { class: "wk-eintrag", tid: "wk-eintrag", "data-urteil": e.urteil },
    h("h3", null, e.gruppe),
    h("p", { tid: "wk-eintrag-text" }, e.text),
    h("p", { class: "wk-hinweis" }, `${e.gruppe_anzahl} Buchungen in dieser Gruppe; die Kette wird ab der jüngsten `
      + `Buchung vom ${datumText(e.juengste.datum)} rückwärts gebildet. Toleranz ±5 Tage.`),
    e.betragsfilter ? h("p", { class: "wk-hinweis", tid: "wk-betragsfilter", "data-modus": e.betragsfilter.modus,
      "data-quelle": e.betragsfilter.quelle }, e.betragsfilter_text) : null,
    h("details", { class: "wk-rhythmus", tid: "wk-buchungen" },
      h("summary", null, `Alle ${e.gruppe_anzahl} Buchungen der Gruppe`),
      h("table", { class: "wk-tabelle" },
        h("thead", null, h("tr", null, h("th", null, "Datum"), h("th", null, "Betrag"), h("th", null, "Rolle"))),
        h("tbody", null, e.buchungen.map((b) => h("tr", {
          class: `wk-rolle-${b.rolle}${b.buchung_id === buchungId ? " wk-betroffen" : ""}`,
          tid: "wk-buchung", "data-id": b.buchung_id, "data-rolle": b.rolle },
        h("td", null, datumText(b.datum)), betragEl("td", b.betrag),
        h("td", null, b.rolle === "glied" ? `Glied ${b.glied}` : ROLLE_TEXT[b.rolle],
          b.buchung_id === buchungId ? " (diese Buchung)" : "")))))),
    e.rhythmen.map((r, i) => rhythmus(r, i === e.rhythmen.length - 1)));
  dialog("wiederkehrend-begruendung", "Warum (nicht) wiederkehrend?", (inhalt, d) => {
    anhaengen(inhalt, [
      h("p", { class: "wk-urteil", tid: "wk-urteil", "data-urteil": w.urteil },
        h("strong", null, `Wiederkehrend? ${(URTEIL_TEXT[w.urteil] || [w.urteil])[0]}`),
        ` – ${(URTEIL_TEXT[w.urteil] || ["", ""])[1]}`),
      h("p", { class: "wk-hinweis" }, `Stand ${datumText(w.stichtag)}`),
      w.eintraege.length ? null : h("p", { tid: "wk-text" }, w.text),
      w.eintraege.map(eintrag),
      w.ausgeschlossen.map((a) => h("p", { class: "wk-hinweis", tid: "wk-ausgeschlossen" }, `${a.konto.name}: ${a.text}`)),
      knopfLeiste(knopf("Schließen", { tid: "wk-schliessen", onclick: () => d.schliessen(null) }),
        w.empfaenger ? knopf("Betragsfilter …", { tid: "wk-filter-oeffnen",
          "aria-label": `Betragsfilter für ${w.empfaenger.name}`, onclick: (ev) => {
            const knopfEl = ev.currentTarget;
            d.schliessen(null);
            wkFilterDialog(w.empfaenger, knopfEl.isConnected ? knopfEl : ausloeser);
          } }) : null)]);
  }, { ausloeser, klasse: "dialog-breit", schliessenKnopf: "wk-x",
    fokus: (box) => box.querySelector("[data-testid=wk-schliessen]") });
}

class Kontoansicht {
  constructor(seite, konto, suche) {
    this.seite = seite;
    this.konto = konto;
    this.istKategorie = klasse(konto) !== "bestand";   // 22.2: Kategorie oder technisches Konto
    this.vz = vorzeichen(konto);   // D-312: Vorzeichen der geladenen Beträge (Kreditkonto −1)
    // D-311: Nachweis als PDF im Kontoblatt eines Bankkontos und einer Kategorie (nicht „Unkategorisiert“)
    this.nachweisMoeglich = !this.istKategorie || konto.art === "aufwand" || konto.art === "ertrag";
    this.spalten = this.istKategorie ? SPALTEN_KATEGORIE : SPALTEN;
    // D-318: Kreditkonten merken ihre Spaltenbreiten getrennt (die Spalte Betrag ist dort doppelt so breit)
    this.spaltenVariante = this.istKategorie ? "kategorie" : this.vz < 0 ? "kredit" : "konto";
    this.breiten = spaltenLaden(this.spaltenVariante);
    this.spaltenAus = spaltenAusLaden(this.spaltenVariante, this.spalten);
    this.wiederkehrend = new Set();
    this.mailBestaetigt = new Map();
    this.titel = konto.name;
    this.filter = this.filterAusUrl(suche);
    this.gruppierung = this.gruppierungAusUrl(suche);
    this.tiefe = this.tiefeAusUrl(suche);
    this.zugeklappt = new Set();
    this.eintraege = [];
    this.vorweg = [];                     // D-289: vorweggenommene, vom Server noch nicht bestätigte Änderungen
    this.kette = Promise.resolve();       // die Anfragen dazu, nacheinander
    this.wartend = 0;                     // eingereihte, noch nicht begonnene Anfragen
    this.seite.dataset.ausstehend = "0";
    this.gesamt = 0;
    this.summe = 0;
    this.seiten = 1;
    this.auswahl = new Set();
    this.anker = null;
    this.fokusId = null;
    this.zeilen = new Map();
    this.verdachte = [];
    this.layout = layoutLaden();
    this.filterSichtbar = false;   // 23.1 (E-172): jede Kontoansicht beginnt eingeklappt, nicht gespeichert
    const ziel = new URLSearchParams(suche || "").get("buchung");   // Sprungziel (D-118), kein Filter
    this.sprungId = ziel && /^\d+$/.test(ziel) ? Number(ziel) : null;
  }

  // ---------------------------------------------------------------- Filter (7.1)
  filterAusUrl(suche) {
    const q = new URLSearchParams(suche || "");
    const f = {};
    for (const p of PARAMETER) {
      if (p === "status") { const st = q.getAll("status").filter((x) => STATUS.includes(x)); if (st.length) f.status = st; }
      else if (q.has(p) && q.get(p) !== "") f[p] = q.get(p);
    }
    for (const p of ["betrag_min", "betrag_max", "empfaenger_id", "kategorie_id", "tag_id"]) {
      if (f[p] !== undefined && !/^-?\d+$/.test(f[p])) delete f[p];
    }
    if (f.ohne_empfaenger !== undefined && f.ohne_empfaenger !== "true") delete f.ohne_empfaenger;
    if (f.zweck_leer !== undefined && f.zweck_leer !== "true") delete f.zweck_leer;
    for (const p of ["unterkategorien", "unterkonten"]) if (f[p] !== undefined && f[p] !== "true") delete f[p];
    if (this.istKategorie) delete f.unterkategorien;   // 22.2: entfällt in der Kategorieansicht
    const vorher = Object.keys(f).length;
    const aus = alteFilterUebernehmen(f, this.istKategorie);
    this.adresseUmschreiben = Object.keys(aus).length !== vorher || aus.filter !== (q.get("filter") || undefined);
    return aus;
  }

  gruppierungAusUrl(suche) {
    const g = new URLSearchParams(suche || "").get("gruppierung");
    return g === "datum" || g === "tag" || g === "monat" ? "datum" : "";
  }

  tiefeAusUrl(suche) {
    const t = new URLSearchParams(suche || "").get("tiefe");
    return EBENEN.includes(t) ? t : "tag";
  }

  get sortierung() { return this.filter.sortierung || "-datum"; }

  filterAnzahl() {
    const e = this.ausdruckEingabe && this.ausdruckEingabe.ergebnis;
    const teile = this.filter.filter ? Math.max(1, e && e.gueltig ? e.zusammenfassung.length : 1) : 0;
    return Object.keys(this.filter).filter((k) => k !== "sortierung" && k !== "filter").length + teile;
  }

  urlSchreiben() {
    const f = { ...this.filter };   // nur gesetzte Filter und eine gewählte Sortierung (7.1)
    if (this.gruppierung) f.gruppierung = this.gruppierung;   // Ansicht, kein Parameter der Buchungsliste
    if (this.gruppierung && this.tiefe !== "tag") f.tiefe = this.tiefe;   // D-212: volle Tiefe ist die Vorgabe
    history.replaceState(history.state, "", `/konten/${this.konto.id}${abfrage(f)}`);
    if (oberflaeche.urlGeaendert) oberflaeche.urlGeaendert();   // Tab merkt sich Filter und Sortierung
  }

  async filterSetzen(name, wert) {
    const neu = { ...this.filter };
    if (wert === null || wert === undefined || wert === "" || (Array.isArray(wert) && !wert.length)) delete neu[name];
    else neu[name] = wert;
    if (JSON.stringify(neu) === JSON.stringify(this.filter)) return;
    this.filter = neu;
    this.seiten = 1;
    this.urlSchreiben();
    await this.ladenMitAuswahl();   // D-271: die Auswahl bleibt über den Filterwechsel erhalten
  }

  /** D-271: Nach einem Filterwechsel bleibt die gewählte Buchung gewählt (soweit sie noch zur Liste gehört), steht
   *  möglichst in der Mitte, und die Liste hat den Fokus – außer es wird gerade in einem Eingabefeld getippt. */
  async ladenMitAuswahl() {
    const ids = [...this.auswahl];
    const ziel = this.fokusId !== null && (ids.includes(this.fokusId) || !ids.length) ? this.fokusId : (ids.length ? ids[0] : null);
    if (ziel !== null && !this.gruppierung) {
      try {   // Seite der gewählten Buchung in der neuen Liste erfragen, damit sie geladen wird
        const r = await api("GET", "/api/buchungen" + abfrage({ konto_id: this.konto.id, ...this.filter,
          sortierung: this.sortierung, ketten: "ja", pro_seite: 1, position_id: ziel, gruppierung: undefined }));
        if (Number.isInteger(r.position)) this.seiten = Math.floor(r.position / PRO_SEITE) + 1;
      } catch (e) { /* dann bleibt es bei der ersten Seite */ }
    }
    await this.laden();
    const tippt = () => {
      const a = document.activeElement;
      return !!a && (a.tagName === "INPUT" || a.tagName === "TEXTAREA" || a.tagName === "SELECT" || a.isContentEditable);
    };
    const mitDom = !tippt();
    const da = ziel !== null && this.eintraege.some((b) => b.id === ziel);
    if (!da) {
      const erste = this.eintraege[0];
      if (erste && mitDom) this.fokussieren(erste.id);   // Fokus in die Liste, ohne etwas auszuwählen
      return;
    }
    let geoeffnet = false;
    for (const k of this.periodeKette(ziel)) if (this.zugeklappt.delete(k)) geoeffnet = true;
    if (geoeffnet) this.listeZeichnen();
    if (!this.auswahl.size && !oberflaeche.istMobil()) this.auswahl.add(ziel);   // mobil nur markiert (D-281)
    if (this.anker === null) this.anker = ziel;
    if (this.virtual) this.slotZeigen(ziel, "center");
    this.fokussieren(ziel, mitDom);
    const z = this.zeilen.get(ziel);
    if (z && !this.virtual) {
      const links = this.listenSpalte ? this.listenSpalte.scrollLeft : 0;
      this.mittigRollen(z);
      if (this.listenSpalte) this.listenSpalte.scrollLeft = links;
    }
    if (mitDom) this.mittigHalten(ziel);
  }

  // ---------------------------------------------------------------- Laden
  async start() {
    this.aufbauen();
    // D-246: übernommene alte Parameter stehen danach als ``filter=…`` in der Adresse (39.2)
    if (this.adresseUmschreiben && this.sprungId === null) this.urlSchreiben();
    await this.laden();
    if (this.sprungId !== null) await this.springen(this.sprungId);
  }

  /** Markiert eine Buchung und rollt zu ihr; lädt dafür bei Bedarf weitere Seiten nach (D-118). */
  async springen(id) {
    this.sprungId = null;
    while (!this.eintraege.some((b) => b.id === id) && this.eintraege.length < this.gesamt) {
      this.seiten += 1;
      await this.laden();
    }
    this.urlSchreiben();   // Sprungziel aus der Adresse entfernen
    if (!this.eintraege.some((b) => b.id === id)) {
      melde("hinweis", "Die Buchung ist mit den aktuellen Filtern nicht sichtbar.");
      return;
    }
    const kette = this.periodeKette(id);
    let geoeffnet = false;
    for (const k of kette) if (this.zugeklappt.delete(k)) geoeffnet = true;
    if (geoeffnet) this.listeZeichnen();
    this.sprungMarkieren(id);
  }

  async laden(o) {
    const nr = (this.ladeNr = (this.ladeNr || 0) + 1);   // nur die jüngste Antwort zählt
    this.seite.dataset.geladen = "nein";
    const proSeite = this.gruppierung ? GRUPPE_SEITE : PRO_SEITE;
    // D-312: Kreditkonten zeigen Beträge umgedreht; das aktuelle Konto aus dem Stamm (Typ kann sich ändern)
    const vz = vorzeichen(kontoNach(this.konto.id) || this.konto);
    const sortierung = vz < 0 && /^-?betrag$/.test(this.sortierung)
      ? (this.sortierung.startsWith("-") ? "betrag" : "-betrag") : this.sortierung;
    const basis = { konto_id: this.konto.id, ...this.filter, sortierung, pro_seite: proSeite, verdacht: "ja" };
    delete basis.gruppierung;
    if (!this.gruppierung) basis.ketten = "ja";   // D-377: Buchungen einer Kette direkt untereinander
    // D-130: Buchungen, die einer aus Mails erkannten Erwartung zugeordnet sind (Mail-Abgleich, D-128)
    // D-359: dazu von Hand geplante Eingänge, die sich auf Ausgaben beziehen (Erstattungen)
    const erwartungen = api("GET", "/api/erwartungen" + abfrage({ grund: [...MAIL_GRUENDE, "manuell"], zustand: ERWARTUNG_ZUSTAENDE }))
      .then((e) => e.eintraege, () => []);
    const eintraege = [];
    let gesamt = 0;
    let summe = 0;
    // Gruppiert lädt die Liste die ganze Filtermenge, damit Eingang, Ausgang und Summe einer Periode vollständig sind.
    // Die weiteren Seiten laufen parallel; ohne Gruppierung bleibt es beim seitenweisen Nachladen.
    const bis = this.gruppierung ? 100000 : this.seiten;
    const erste = await api("GET", "/api/buchungen" + abfrage({ ...basis, seite: 1 })).catch((e) => {
      // D-367: Betrag als Filter oder Sortierung ist im Datenschutzmodus gesperrt; die Ansicht kehrt zur letzten gültigen zurück
      if (istDatenschutz(e) && this.gueltig && nr === this.ladeNr) {
        this.filter = this.gueltig;
        this.urlSchreiben();
        this.listeZeichnen();
      }
      throw e;
    });
    if (nr === this.ladeNr) this.gueltig = this.filter;
    // D-322: laufende Summe je Eintrag (vom Server, unabhängig von den Filtern)
    const mitSaldo = (s) => s.eintraege.map((b, i) => Object.assign(b, { saldo: s.salden ? s.salden[i] : null }));
    eintraege.push(...mitSaldo(erste));
    gesamt = erste.gesamt;
    summe = erste.summe;
    const letzte = Math.min(bis, Math.ceil(gesamt / proSeite) || 1);
    if (letzte > 1) {
      const rest = await Promise.all(Array.from({ length: letzte - 1 }, (_, i) =>
        api("GET", "/api/buchungen" + abfrage({ ...basis, seite: i + 2 }))));
      for (const s of rest) eintraege.push(...mitSaldo(s));
    }
    let verdachte = [];
    try { verdachte = await api("GET", "/api/dubletten?status=offen&vorschlaege=ja"); } catch (e) { verdachte = []; }
    await this.regelnLaden(eintraege);
    const mail = new Map();
    const erstattungen = new Map();
    for (const e of await erwartungen) {
      if (e.grund !== "manuell") for (const id of e.buchung_ids) if (!mail.has(id)) mail.set(id, erwartungText(e));
      if (e.erstattung && e.zustand !== "storniert") {
        for (const id of e.erstattung.auslage_ids) erstattungen.set(id, [...(erstattungen.get(id) || []), erstattungKurz(e)]);
      }
    }
    for (const b of eintraege) if (erstattungen.has(b.id)) b.erstattungen = erstattungen.get(b.id);
    if (nr !== this.ladeNr) return;
    if (vz < 0) for (const b of eintraege) { b.betrag = istVerdeckt(b.betrag) ? NaN : -(b.betrag || 0); if (b.saldo !== null) b.saldo = -b.saldo; }
    summe *= vz;
    this.vz = vz;
    // D-299: gleiche Abfrage (nur Daten geändert) – fällt die Markierung heraus, rückt die Buchung darunter nach
    const schluessel = JSON.stringify([this.konto.id, this.filter, this.sortierung, this.gruppierung || null]);
    const gleicheAbfrage = schluessel === this.abfrageSchluessel;
    this.abfrageSchluessel = schluessel;
    const vorher = gleicheAbfrage ? this.sichtbareIds() : [];
    this.mailBestaetigt = mail;
    this.kandidatenCache = new Map();
    this.verdachte = verdachte;
    this.eintraege = eintraege;
    this._gruppen = null;
    this.gesamt = gesamt;
    this.summe = summe;
    const ids = new Set(eintraege.map((b) => b.id));
    if (gleicheAbfrage) this.nachruecken(vorher, ids);
    for (const id of [...this.auswahl]) if (!ids.has(id)) this.auswahl.delete(id);
    if (!ids.has(this.anker)) this.anker = null;
    if (!ids.has(this.fokusId)) this.fokusId = null;
    // D-290: Zeigt das Blatt schon genau diesen Stand (die Wirkung war vorweggenommen), bleiben die Zeilen stehen:
    // kein Flackern, und wer gerade tippt, wischt oder zieht, verliert seine Zeile nicht
    this.vorwegAnwenden();
    if (!(o && o.nurBeiAenderung && this.bild && this.bild === this.bildVon())) this.listeZeichnen();
    this.zusammenfassungZeichnen();
    this.seite.dataset.geladen = "ja";
  }

  /** D-299: Fällt die Markierung beim Neuladen aus der Liste (z. B. eine Kategorie passt nicht mehr zum Filter),
   *  rückt die Buchung direkt unter der untersten herausgefallenen nach, am Ende die darüber. Bleibt ein Teil
   *  der Auswahl, bleibt es bei ihm; nur der Fokus geht dann zur nächsten verbliebenen Buchung. */
  nachruecken(vorher, ids) {
    const weg = (id) => id !== null && id !== undefined && !ids.has(id);
    const auswahlWeg = this.auswahl.size > 0 && [...this.auswahl].every(weg);
    if (!auswahlWeg && !weg(this.fokusId)) return;
    const pos = (id) => vorher.indexOf(id);
    const gefallen = [...this.auswahl, this.fokusId].filter(weg).filter((id) => pos(id) >= 0);
    if (!gefallen.length) return;
    const unten = Math.max(...gefallen.map(pos));
    let ziel = vorher.slice(unten + 1).find((id) => ids.has(id));
    if (ziel === undefined) ziel = vorher.slice(0, unten).reverse().find((id) => ids.has(id));
    if (ziel === undefined) return;
    if (auswahlWeg) {
      this.auswahl = oberflaeche.istMobil() ? new Set() : new Set([ziel]);   // mobil nur markiert (D-281)
      this.anker = ziel;
      this.fokusId = ziel;
    } else if (weg(this.fokusId)) {
      const rest = vorher.slice(pos(this.fokusId) + 1).find((id) => this.auswahl.has(id) && ids.has(id));
      this.fokusId = rest !== undefined ? rest : ziel;
    }
  }

  async aktualisieren() {
    await this.laden({ nurBeiAenderung: true });
    this.baumNeu();       // Kategorien können sich geändert haben (Umbenennen, Verschieben, Anlegen, Löschen)
  }

  // ---------------------------------------------------------------- Aufbau
  aufbauen() {
    const s = this.seite;
    const mobil = oberflaeche.istMobil();
    // D-196: einziger Umschalter des Filters ist „Baukasten“ am Ausdrucksfeld (mit Zahl aktiver Filter)
    this.filterZahl = h("span", { class: "zahl-marke sichtbar", tid: "filter-anzahl", "data-anzahl": "0" }, "0");
    this.bkPfeil = h("span", { class: "bk-pfeil", "aria-hidden": "true" }, this.filterSichtbar ? "▾" : "▸");
    this.bkKnopf = h("button", { type: "button", class: "knopf klein bk-umschalter", tid: "filter-baukasten-umschalten",
      "aria-controls": "filter-leiste", "aria-expanded": String(this.filterSichtbar),
      title: "Filter im Baukasten bearbeiten (f f)", onclick: () => this.filterUmschalten() },
    "Baukasten ", this.filterZahl, " ", this.bkPfeil);
    this.anzahlEl = h("span", { tid: "buchungsliste-anzahl", "data-anzahl": "0" });
    this.summeEl = h("span", { tid: "buchungsliste-summe", "data-betrag": "0", class: "betrag" });
    this.auswahlEl = h("span", { tid: "auswahl-anzahl", "data-anzahl": "0", class: "auswahl-anzahl" });
    // D-231: Summen der markierten Buchungen (Ausgaben, Einnahmen, zusammen)
    this.auswahlSummenEl = h("span", { tid: "auswahl-summen", class: "auswahl-summen", hidden: true });
    const erfassen = knopf("Buchung erfassen", { tid: "buchung-erfassen",
      onclick: (e) => erfassenDialog(this.konto.id, e.currentTarget) });
    // D-313: Schalter „mit Unterkonten“ (Kategorie: „mit Unterkategorien“) im Kopf, nur wenn es Unterkonten gibt
    this.unterKnopf = knopf(this.unterkontenText(), { tid: "unterkonten-schalter", class: "knopf knopf-umschalter",
      "aria-pressed": String(this.mitUnterkonten), hidden: !this.hatUnterkonten() && !this.mitUnterkonten,
      title: "Buchungen aller Unterkonten mit einblenden (f u)", onclick: () => this.unterkontenUmschalten() });
    // D-381: erscheint, sobald geladene Buchungen aus einem Auszug des Verrechnungskontos stammen
    this.umsatzKnopf = knopf("Auszüge einlesen…", { tid: "kontoumsaetze-oeffnen", hidden: true, onclick: zuKontoumsaetzen });
    s.append(h("div", { class: "seiten-kopf", tid: "konto-kopf" }, h("h1", null, this.konto.name),
      h("div", { class: "werkzeuge" }, this.unterKnopf, erfassen,
        (this.konto.extern_id || "").startsWith(PAYPAL_KONTO) ? knopf("Auszüge einlesen…", { tid: "paypal-oeffnen", onclick: zuPaypal }) : null, this.umsatzKnopf,
        knopf("Einstellungen…", { tid: "konto-einstellungen-oeffnen", onclick: (e) => kontoEinstellungen(this.konto, e.currentTarget) }))),
    h("div", { class: "listen-info" }, this.anzahlEl, " · Summe ", this.summeEl, h("span", { class: "auswahl-trenner" }, " · "),
      this.auswahlEl, this.auswahlSummenEl));
    s.append(this.ausdruckFilterAufbauen());
    this.filterLeiste = this.filterAufbauen();
    s.append(this.filterLeiste);
    this.liste = h("div", { role: "grid", tid: "buchungsliste", "aria-multiselectable": "true", "aria-label": "Buchungen",
      "aria-rowcount": "-1", class: "buchungsliste" + (this.istKategorie ? " mit-konto" : ""),
      "data-kompakt": mobil ? "ja" : "nein" });
    this.leerEl = h("p", { tid: "buchungsliste-leer", class: "leer", hidden: true }, "Keine Buchungen.");
    this.mehrEl = knopf("Weitere laden", { tid: "buchungsliste-mehr", hidden: true, onclick: async () => {
      this.seiten += 1;
      await this.laden();
    } });
    this.listenSpalte = h("div", { class: "listen-spalte" }, this.liste, this.leerEl, this.mehrEl);
    this.auswahlKopf = this.auswahlKopfAufbauen();
    s.append(this.auswahlKopf);
    this.arbeit = h("div", { class: "arbeitsbereich" });
    s.append(this.arbeit);
    this.mehrfach = this.mehrfachAufbauen();
    s.append(this.mehrfach);
    this.arbeitZeichnen();
    this.listeEreignisse();
  }

  layoutGeaendert() {
    const mobil = oberflaeche.istMobil();
    this.hoeheJeArt = null;   // D-353: Höhen neu messen
    this.liste.dataset.kompakt = mobil ? "ja" : "nein";
    this.arbeitZeichnen();
    this.listeZeichnen();
  }

  /** Tab über Navigation oder Link erneut angefordert: Filterleiste eingeklappt (23.1, E-172), Rest bleibt (D-119). */
  wiederAngefordert() {
    if (this.filterSichtbar) this.filterUmschalten();
  }

  filterUmschalten() {
    this.filterSichtbar = !this.filterSichtbar;
    this.filterLeiste.hidden = !this.filterSichtbar;
    this.bkKnopf.setAttribute("aria-expanded", String(this.filterSichtbar));
    this.bkPfeil.textContent = this.filterSichtbar ? "▾" : "▸";
  }

  // ------------------------------------------------- Filterausdruck (D-185, Konzept 5.4)
  ausdruckFilterAufbauen() {
    if (!this.alteEl) this.alteEl = h("div", { class: "filter-alte", hidden: true });
    let uhr;
    const anwenden = () => {
      clearTimeout(uhr);
      const t = this.ausdruckEingabe.wert.trim();
      const e = this.ausdruckEingabe.ergebnis;
      if (t && (!e || !e.gueltig)) return undefined;   // bei Fehlern bleibt die letzte gültige Liste stehen
      return this.filterSetzen("filter", t);
    };
    this.ausdruckEingabe = new AusdruckEingabe({ kontext: "filter", tid: "filter-ausdruck", wert: this.filter.filter || "",
      beschriftung: "Filter: Suchtext oder Ausdruck", platzhalter: "z. B.  rewe dt in letzter_monat and bet > 20",
      beiErgebnis: (e) => {
        this.zusammenfassungZeichnen();
        if (this.ausBaukasten) this.ausBaukasten = false; else this.baukastenAusAusdruck(e);
        clearTimeout(uhr);
        uhr = setTimeout(anwenden, 400);
      },
      // D-271: Eingabe schließt das Filtern ab – der Fokus geht in die Liste zur gewählten Buchung
      beiEnter: async () => {
        await anwenden();
        const id = this.fokusId !== null ? this.fokusId : (this.eintraege[0] || {}).id;
        if (id === undefined || id === null) return;
        // sonst wäre der Fokus unsichtbar (D-270); mobil zeigt ihn die Markierung, ohne Auswahl (D-281)
        if (!this.auswahl.size && !oberflaeche.istMobil()) { this.auswahl.add(id); this.anker = id; }
        this.fokussieren(id);
      } });
    const leeren = h("button", { type: "button", class: "knopf-flach", tid: "filter-ausdruck-leeren", "aria-label": "Filterausdruck leeren",
      onclick: () => { this.ausdruckEingabe.wert = ""; anwenden(); } }, "✕");   // D-271: der Fokus geht in die Liste
    const menue = h("button", { type: "button", class: "knopf-flach", tid: "filter-ausdruck-menue", "aria-haspopup": "menu",
      "aria-label": "Weitere Aktionen zum Filter" }, "⋯");
    this.filterMenueKnopf = menue;
    menue.addEventListener("click", (e) => {
      const gueltig = !!(this.ausdruckEingabe.ergebnis && this.ausdruckEingabe.ergebnis.gueltig);
      const r = e.currentTarget.getBoundingClientRect();
      kontextmenue(r.left, r.bottom, [
        { tid: "km-filter-festschreiben", text: "Jahr festschreiben", aktiv: gueltig, tun: () => this.festschreiben() },
        { tid: "km-filter-als-regel", text: "Als Regel speichern…", aktiv: gueltig, tun: () => this.alsRegel(menue) },
      ], menue);
    });
    this.zusammenfassungEl = h("p", { class: "filter-zusammenfassung", tid: "filter-zusammenfassung", "aria-live": "polite" });
    const chips = h("div", { class: "filter-schnell", tid: "filter-schnell", role: "group", "aria-label": "Zeitraum" },
      SCHNELL.map(([w, text]) => h("button", { type: "button", class: "chip", tid: `filter-schnell-${w}`,
        onclick: () => this.zeitraumSetzen(w) }, text)));
    // D-297: Schalter für die rot und gelb getönten Buchungen (Teil „unbestätigt“ des Filterausdrucks)
    this.unbestaetigtChip = h("button", { type: "button", class: "chip", tid: "filter-unbestaetigt", "aria-pressed": "false",
      title: "Nur rote und gelbe Buchungen zeigen: importiert oder vorläufig (f o)",
      onclick: () => this.unbestaetigtUmschalten() }, "Bestätigung fehlt");
    this.ohnePartnerChip = h("button", { type: "button", class: "chip", tid: "filter-ohne-partner", "aria-pressed": "false", hidden: true,
      title: "Nur Buchungen zeigen, die zu keiner Kette gehören (f k)", onclick: () => this.ohnePartnerUmschalten() }, "Ohne Partner");
    // D-236: am Handy sind Filterfeld, Zeitraum und Gruppierung eingeklappt, damit die Liste oben beginnt;
    // der Zustand gilt je Kontoblatt und wirkt nur im mobilen Layout (app.css).
    this.ansichtKnopf = h("button", { type: "button", class: "knopf klein ansicht-umschalter", tid: "ansicht-umschalten",
      "aria-expanded": "false", onclick: () => this.ansichtUmschalten() }, "Filter und Gruppierung ",
    h("span", { class: "ansicht-aktiv", "aria-hidden": "true" }, "●"), h("span", { class: "bk-pfeil", "aria-hidden": "true" }, "▸"));
    this.ausdruckFilterEl = h("div", { class: "ausdruck-filter", tid: "ausdruck-filter", role: "search", "aria-label": "Filterausdruck",
      "data-ansicht": "zu" },
    h("div", { class: "ausdruck-filter-zeile" }, this.ansichtKnopf, ausdruckFeld("Filter", this.ausdruckEingabe), leeren, menue,
      this.bkKnopf),
    this.zusammenfassungEl, this.alteEl,
    // Zeitraum und Gruppierung teilen sich eine Zeile: die Auswahl-Summen oben verschieben so nichts mehr (D-236)
    h("div", { class: "ansicht-zeile" }, chips, h("div", { class: "filter-schnell", role: "group", "aria-label": "Status" },
      this.unbestaetigtChip, this.ohnePartnerChip), this.gruppierungLeiste()));
    // D-250: Esc im Filterfeld (auch bei offener Vervollständigung) führt zurück in die Liste (D-167)
    this.ausdruckFilterEl.addEventListener("keydown", (e) => {
      if (e.key === "Escape" && e.target.closest('[data-testid="filter-ausdruck"]')) setTimeout(() => this.listeFokussieren());
    }, true);
    return this.ausdruckFilterEl;
  }

  ansichtUmschalten() {
    const auf = this.ausdruckFilterEl.dataset.ansicht !== "auf";
    this.ausdruckFilterEl.dataset.ansicht = auf ? "auf" : "zu";
    this.ansichtKnopf.setAttribute("aria-expanded", String(auf));
    this.ansichtKnopf.querySelector(".bk-pfeil").textContent = auf ? "▾" : "▸";
  }

  /** Setzt bzw. ersetzt einen einfachen Datumsteil auf oberster Ebene (Schnellauswahl). */
  mitZeitraum(w) {
    return this.mitTeil(SCHNELL_TEIL, w === null ? null : w === "heute" || w === "gestern" ? `datum == ${w}` : `datum in ${w}`);
  }

  /** Ersetzt Teile auf oberster Ebene, die `muster` erfüllen, durch `neu` (null: nur entfernen). */
  mitTeil(muster, neu) {
    const t = this.ausdruckEingabe.wert.trim();
    if (!t) return neu || "";
    if (/\bor\b|\|\||[()]/.test(t)) return neu ? `(${t}) and ${neu}` : t;
    const teile = t.split(/\s+(?:and|&&)\s+/).filter((x) => !muster.test(x.trim()));
    return [...teile, neu].filter(Boolean).join(" and ");
  }

  /** Setzt den Filterausdruck und wendet ihn sofort an. */
  ausdruckSetzen(text) {
    this.ausdruckEingabe.wert = text;
    return this.filterSetzen("filter", text.trim());
  }

  zeitraumSetzen(w) { return this.ausdruckSetzen(this.mitZeitraum(w)); }

  /** D-297: Steht „unbestätigt“ als eigener Teil im angewandten Filter? Liefert den Ausdruck ohne diesen Teil
   *  (leer möglich) oder null. Bei „oder“ und Klammern nur in der Form „(…) and unbestätigt“, wie der Schalter sie
   *  selbst anlegt. */
  ohneUnbestaetigt(text) { return this.ohneTeil(text, UNBESTAETIGT_TEIL); }

  ohneTeil(text, muster) {
    const t = (text || "").trim();
    const m = /^\((.*)\)\s+(?:and|&&)\s+([^()]+)$/i.exec(t);
    if (m && muster.test(m[2])) {
      let tiefe = 0;
      for (const z of m[1]) { if (z === "(") tiefe += 1; else if (z === ")") tiefe -= 1; if (tiefe < 0) return null; }
      return tiefe === 0 ? m[1] : null;
    }
    if (/\bor\b|\|\||[()]/.test(t)) return null;
    const teile = t.split(/\s+(?:and|&&)\s+/);
    const rest = teile.filter((x) => !muster.test(x.trim()));
    return rest.length < teile.length ? rest.join(" and ") : null;
  }

  /** Schalter „Bestätigung fehlt“ (f o): nur rote und gelbe Buchungen ein/aus; andere Teile des Filters bleiben. */
  unbestaetigtUmschalten() {
    const ohne = this.ohneUnbestaetigt(this.ausdruckEingabe.wert);
    return this.ausdruckSetzen(ohne !== null ? ohne : this.mitTeil(UNBESTAETIGT_TEIL, "unbestätigt"));
  }

  /** Schalter „Ohne Partner“ (f k, D-377): nur Buchungen, die zu keiner Kette gehören. */
  ohnePartnerUmschalten() {
    const ohne = this.ohneTeil(this.ausdruckEingabe.wert, OHNE_PARTNER_TEIL);
    return this.ausdruckSetzen(ohne !== null ? ohne : this.mitTeil(OHNE_PARTNER_TEIL, "not verkettet"));
  }

  zusammenfassungZeichnen() {
    if (!this.zusammenfassungEl) return;
    const e = this.ausdruckEingabe && this.ausdruckEingabe.ergebnis;
    const t = this.filter.filter;
    const alte = Object.entries(ALTE_FILTER).filter(([k]) => this.filter[k] !== undefined)
      .map(([k, text]) => `${text}: ${k.startsWith("betrag") ? betragText(Number(this.filter[k])) : this.filter[k]}`);
    if (this.ausdruckFilterEl) this.ausdruckFilterEl.dataset.gefiltert = t || alte.length ? "ja" : "nein";
    if (this.unbestaetigtChip) this.unbestaetigtChip.setAttribute("aria-pressed", String(this.ohneUnbestaetigt(t) !== null));
    if (this.ohnePartnerChip) {
      const an = this.ohneTeil(t, OHNE_PARTNER_TEIL) !== null;
      this.ohnePartnerChip.setAttribute("aria-pressed", String(an));
      this.ohnePartnerChip.hidden = !an && !ketteFilterSinnvoll(this);
    }
    if (!t && !alte.length) { this.zusammenfassungEl.textContent = ""; return; }
    const teile = [...(t && e && e.gueltig ? e.zusammenfassung : []), ...alte];
    this.zusammenfassungEl.textContent = [...teile, `${this.gesamt} Buchung${this.gesamt === 1 ? "" : "en"}`].join(" · ");
  }

  /** Für die Kürzel `f p` und `f r` (D-370): Ohne gültigen Filter ein Hinweis. Die letzte Prüfung kann noch laufen (Taste direkt
   *  nach dem Filtern) oder einem älteren Text gelten, deshalb hier neu prüfen. */
  async filterGueltig() {
    const e = this.ausdruckEingabe;
    if (e.wert.trim()) await e.pruefen();
    const gueltig = !!(e.wert.trim() && e.ergebnis && e.ergebnis.gueltig);
    if (!gueltig) melde("hinweis", "Erst einen Filter eingeben.");
    return gueltig;
  }

  async festschreiben() {
    try {
      const r = await api("POST", "/api/ausdruck/pruefen", { ausdruck: this.ausdruckEingabe.wert, kontext: "filter", festschreiben: true });
      if (r.gueltig) { this.ausdruckEingabe.wert = r.kanonisch; this.filterSetzen("filter", r.kanonisch); }
    } catch (e) { melde("fehler", e.message); }
  }

  async alsRegel(ausloeser) {
    try {
      const r = await api("POST", "/api/ausdruck/als-regel", { ausdruck: this.ausdruckEingabe.wert });
      if (!r.ausdruck) { melde("hinweis", "Der Filter enthält nur Teile, die es in Regeln nicht gibt (z. B. Datum)."); return; }
      if (r.entfernt.length && !(await bestaetigen(`Nicht übernommen: ${r.entfernt.join(", ")}. Datumsangaben gibt es nur im Filter. `
        + `Die Regel lautet: ${r.ausdruck}`, { ja: "Weiter", ausloeser }))) return;
      regelEditor({ name: "", ausdruck: r.ausdruck, aktiv: true }, ausloeser);
    } catch (e) { melde("fehler", e.message); }
  }

  /** Filter-Baukasten (D-194): dieselben Zeilen wie im Regeleditor, dazu Datum und Freitext; erzeugt den
   *  Filterausdruck oben. Dazu „mit Unterkonten/-kategorien“, Chips für alte Einzelfilter und Zurücksetzen. */
  filterAufbauen() {
    const f = this.filter;
    const leiste = h("div", { class: "filter-leiste", id: "filter-leiste", tid: "filter-leiste", role: "group",
      "aria-label": "Filter-Baukasten", hidden: !this.filterSichtbar });
    // Esc im Filter: zurück zur Liste, damit es ohne Maus weitergeht (D-167)
    leiste.addEventListener("keydown", (e) => {
      if (e.key !== "Escape") return;
      e.preventDefault();
      this.listeFokussieren();
    });
    const platz = h("div", { class: "filter-baukasten-platz" });
    this.bkHinweis = h("p", { class: "klein hinweis", tid: "filter-baukasten-hinweis", hidden: true });
    sprache("filter").then((sp) => {
      this.filterSp = sp;
      this.filterBaukasten = new Baukasten(sp, () => {
        this.ausBaukasten = true;
        this.ausdruckEingabe.wert = this.filterBaukasten.text();
      }, { filter: true, tid: "filter-baukasten" });
      platz.replaceChildren(this.filterBaukasten.el);
      this.baukastenAusAusdruck(this.ausdruckEingabe.ergebnis, true);
    });
    const option = (name, text, testid) => {
      const c = h("input", { type: "checkbox", tid: testid, checked: f[name] === "true" });
      c.addEventListener("change", () => this.filterSetzen(name, c.checked ? "true" : ""));
      return h("label", { class: "wahl" }, c, " " + text);
    };
    const alte = Object.entries(ALTE_FILTER).filter(([k]) => f[k] !== undefined).map(([k, text]) => {
      const wert = k.startsWith("betrag") ? betragText(Number(f[k])) : f[k];
      return h("span", { class: "chip", tid: `filter-alt-${k}` }, `${text}: ${wert} `,
        h("button", { type: "button", class: "knopf-flach", "aria-label": `${text} entfernen`,
          onclick: () => this.filterSetzen(k, "").then(() => this.filterLeisteNeu()) }, "×"));
    });
    if (f.kategorie_id && !this.istKategorie) {   // nur mit Unterkategorien bleibt die Kategorie ein Einzelfilter
      alte.push(h("span", { class: "chip", tid: "filter-alt-kategorie_id" }, `${this.istKategorie ? "Konto" : "Kategorie"}: ${pfadVon(Number(f.kategorie_id))} `,
        h("button", { type: "button", class: "knopf-flach", "aria-label": "Kategorie entfernen",
          onclick: () => this.filterSetzen("kategorie_id", "").then(() => this.filterLeisteNeu()) }, "×")));
    }
    const zurueck = knopf("Filter zurücksetzen", { tid: "filter-zuruecksetzen", onclick: async () => {
      const sort = this.filter.sortierung;
      this.filter = sort ? { sortierung: sort } : {};
      this.ausBaukasten = false;
      if (this.ausdruckEingabe) this.ausdruckEingabe.wert = "";
      this.seiten = 1;
      this.urlSchreiben();
      this.filterLeisteNeu();
      await this.ladenMitAuswahl();   // D-271
    } });
    leiste.append(platz, this.bkHinweis,
      h("div", { class: "filter-optionen" },
        this.istKategorie ? null : option("unterkategorien", "mit Unterkategorien", "filter-unterkategorien"),
        this.istKategorie ? this.kontoWahl(f) : null,
        option("unterkonten", this.unterkontenText(), "filter-unterkonten"),
        zurueck));
    // D-246: Filter ohne Entsprechung im Ausdruck stehen sichtbar unter dem Ausdruck, auch bei eingeklapptem Baukasten
    if (!this.alteEl) this.alteEl = h("div", { class: "filter-alte" });
    this.alteEl.replaceChildren(...(alte.length ? [h("span", { class: "klein" }, "Weitere Filter: "), ...alte] : []));
    this.alteEl.hidden = !alte.length;
    return leiste;
  }

  /** D-250: In der Kontoansicht einer Kategorie: Auswahl eines Bestandskontos (``filter-konto`` → ``kategorie_id``). */
  kontoWahl(f) {
    const konten = baumFolge(stamm.konten.filter((k) => BESTAND.has(k.art))).map((x) => x.konto);
    const sel = h("select", { tid: "filter-konto", "aria-label": "Konto" },
      h("option", { value: "" }, "Alle Konten"),
      konten.map((k) => h("option", { value: String(k.id), selected: f.kategorie_id === String(k.id) }, kontoPfad(k))));
    sel.addEventListener("change", () => this.filterSetzen("kategorie_id", sel.value));
    return h("label", { class: "wahl" }, "Konto ", sel);
  }

  /** Baukasten aus dem geprüften Ausdruck nachziehen (wenn der Ausdruck oben getippt wurde). */
  baukastenAusAusdruck(e, start) {
    if (!this.filterBaukasten || !this.bkHinweis) return;
    if (!e || !this.ausdruckEingabe.wert.trim()) {
      if (start || !this.filterBaukasten.text()) this.filterBaukasten.setzen(null);
      else this.filterBaukasten.setzen(null);
      this.bkHinweis.hidden = true;
      this.filterBaukasten.el.hidden = false;
      return;
    }
    if (!e.gueltig) return;
    const m = e.baukasten_faehig ? baukastenAusBaum(e.baum, this.filterSp) : null;
    this.bkHinweis.hidden = !!m;
    this.filterBaukasten.el.hidden = !m;
    if (m) this.filterBaukasten.setzen(m);
    else this.bkHinweis.textContent = "Dieser Ausdruck passt nicht in den Baukasten. Bearbeiten Sie ihn oben als Text.";
  }

  // ---------------------------------------------------------------- Panels (15)
  arbeitZeichnen() {
    const mobil = oberflaeche.istMobil();
    this.panelEls = {};
    if (mobil) {
      this.arbeit.replaceChildren(this.listenSpalte);
      this.baumEl = null;
      return;
    }
    const bereich = (name) => {
      const el = h("div", { class: `bereich bereich-${name}`, tid: `bereich-${name}` });
      // D-265: das Panel Kategorien wird im Kontoblatt nicht mehr gezeigt (mehr Platz für die Liste)
      const panels = Object.entries(this.layout.panels).filter(([n, p]) => n !== "kategorien" && p.bereich === name)
        .sort((a, b) => a[1].position - b[1].position);
      // von außen (Fensterrand) nach innen (Liste): links aufsteigend, rechts absteigend in der DOM-Reihenfolge
      if (name === "rechts") panels.reverse();
      for (const [p] of panels) el.append(this.panel(p));
      el.append(h("div", { class: "ablage", tid: `ablage-${name}`, hidden: true, "aria-hidden": "true" }));
      return el;
    };
    this.baumEl = null;
    this.bereichLinks = bereich("links");
    this.bereichRechts = bereich("rechts");
    if (this.layout.panels.details.bereich === "unten") {
      // D-266: Einzelheiten unter der Liste, über deren ganze Breite
      this.arbeit.replaceChildren(this.bereichLinks,
        h("div", { class: "mitte-spalte" }, this.listenSpalte, bereich("unten")), this.bereichRechts);
    } else this.arbeit.replaceChildren(this.bereichLinks, this.listenSpalte, this.bereichRechts);
    this.detailsZeichnen();
  }

  panel(p) {
    const l = this.layout.panels[p];
    const kopfId = neueId("panel-titel");
    const einklappen = h("button", { type: "button", class: "knopf-flach", tid: `panel-einklappen-${p}`,
      "aria-expanded": String(!l.eingeklappt), "aria-label": `Panel ${PANEL_TITEL[p]} ${l.eingeklappt ? "aufklappen" : "einklappen"}`,
      onclick: () => { l.eingeklappt = !l.eingeklappt; this.layoutAnwenden(); } }, l.eingeklappt ? "▸" : "▾");
    // D-266: die Einzelheiten wechseln zwischen rechts und unten (links gibt es seit D-265 kein Panel mehr)
    const unten = l.bereich === "unten";
    const ziel = p === "details" ? (l.bereich === "rechts" ? "unten" : "rechts") : (l.bereich === "links" ? "rechts" : "links");
    const zielText = { links: "links andocken", rechts: "rechts andocken", unten: "unten andocken" }[ziel];
    const verschieben = h("button", { type: "button", class: "knopf-flach", tid: `panel-verschieben-${p}`,
      "data-ziel": ziel, title: `${PANEL_TITEL[p]} ${zielText}`, "aria-label": `Panel ${PANEL_TITEL[p]} ${zielText}`,
      onclick: () => this.panelVerschieben(p, ziel) }, ziel === "unten" ? sym("unten") : ziel === "rechts" ? sym("rechts") : sym("links"));
    const kopf = h("div", { class: "panel-kopf", tid: `panel-kopf-${p}` }, h("h2", { id: kopfId }, PANEL_TITEL[p]),
      verschieben, einklappen);
    const inhalt = h("div", { class: "panel-inhalt" });
    const griff = unten ? h("div", { class: "panel-griff", tid: `panel-groesse-${p}`, role: "separator",
      "aria-orientation": "horizontal", "aria-valuenow": String(l.hoehe), "aria-valuemin": String(HOEHE_MIN),
      "aria-valuemax": String(HOEHE_MAX), tabindex: "0", "aria-label": `Höhe des Panels ${PANEL_TITEL[p]}` })
      : h("div", { class: "panel-griff", tid: `panel-groesse-${p}`, role: "separator",
        "aria-orientation": "vertical", "aria-valuenow": String(l.breite), "aria-valuemin": String(BREITE_MIN),
        "aria-valuemax": String(BREITE_MAX), tabindex: "0", "aria-label": `Breite des Panels ${PANEL_TITEL[p]}` });
    const el = h("section", { class: "panel", tid: `panel-${p}`, "aria-labelledby": kopfId, "data-bereich": l.bereich,
      "data-eingeklappt": l.eingeklappt ? "ja" : "nein" }, kopf, inhalt, griff);
    if (unten) { if (!l.eingeklappt) el.style.height = l.hoehe + "px"; }
    else el.style.width = (l.eingeklappt ? 40 : l.breite) + "px";
    this.panelEls[p] = { el, inhalt, griff };
    this.griffBedienung(p, griff);
    this.panelZiehen(p, kopf);
    if (p === "kategorien") {
      this.baumEl = kategorienBaum({ neuZeichnen: () => this.baumNeu() });
      inhalt.append(this.baumEl);
    }
    return el;
  }

  baumNeu() {
    const pe = this.panelEls.kategorien;
    if (!pe) return;
    this.baumEl = kategorienBaum({ neuZeichnen: () => this.baumNeu() });
    pe.inhalt.replaceChildren(this.baumEl);
  }

  layoutAnwenden() {
    layoutSpeichern(this.layout);
    this.arbeitZeichnen();
  }

  panelVerschieben(p, ziel) {
    const andere = Object.values(this.layout.panels).filter((x) => x.bereich === ziel);
    const l = this.layout.panels[p];
    l.bereich = ziel;
    l.position = andere.length ? Math.max(...andere.map((x) => x.position)) + 1 : 0;   // innerste Stelle (15.2)
    this.layoutAnwenden();
  }

  breiteSetzen(p, breite) {
    const l = this.layout.panels[p];
    l.breite = Math.max(BREITE_MIN, Math.min(BREITE_MAX, Math.round(breite)));
    const pe = this.panelEls[p];
    if (pe) {
      pe.griff.setAttribute("aria-valuenow", String(l.breite));
      if (!l.eingeklappt) pe.el.style.width = l.breite + "px";
    }
    layoutSpeichern(this.layout);
  }

  hoeheSetzen(p, hoehe) {
    const l = this.layout.panels[p];
    l.hoehe = Math.max(HOEHE_MIN, Math.min(HOEHE_MAX, Math.round(hoehe)));
    const pe = this.panelEls[p];
    if (pe) {
      pe.griff.setAttribute("aria-valuenow", String(l.hoehe));
      if (!l.eingeklappt) pe.el.style.height = l.hoehe + "px";
    }
    layoutSpeichern(this.layout);
  }

  griffBedienung(p, griff) {
    const l = this.layout.panels[p];
    if (l.bereich === "unten") {   // D-266: der Griff liegt oben und ändert die Höhe
      griff.addEventListener("keydown", (e) => {
        const schritt = { ArrowUp: 16, ArrowDown: -16 }[e.key];
        if (schritt) { e.preventDefault(); this.hoeheSetzen(p, l.hoehe + schritt); }
        else if (e.key === "Home") { e.preventDefault(); this.hoeheSetzen(p, HOEHE_MIN); }
        else if (e.key === "End") { e.preventDefault(); this.hoeheSetzen(p, HOEHE_MAX); }
      });
      griff.addEventListener("pointerdown", (e) => {
        if (e.button !== 0) return;
        e.preventDefault();
        e.stopPropagation();
        const y0 = e.clientY;
        const h0 = l.hoehe;
        griff.setPointerCapture(e.pointerId);
        const bewegen = (ev) => this.hoeheSetzen(p, h0 - (ev.clientY - y0));
        const ende = () => {
          griff.removeEventListener("pointermove", bewegen);
          griff.removeEventListener("pointerup", ende);
          griff.removeEventListener("pointercancel", ende);
        };
        griff.addEventListener("pointermove", bewegen);
        griff.addEventListener("pointerup", ende);
        griff.addEventListener("pointercancel", ende);
      });
      return;
    }
    griff.addEventListener("keydown", (e) => {
      const links = l.bereich === "links";
      const schritt = { ArrowRight: links ? 16 : -16, ArrowLeft: links ? -16 : 16 }[e.key];
      if (schritt) { e.preventDefault(); this.breiteSetzen(p, l.breite + schritt); }
      else if (e.key === "Home") { e.preventDefault(); this.breiteSetzen(p, BREITE_MIN); }
      else if (e.key === "End") { e.preventDefault(); this.breiteSetzen(p, BREITE_MAX); }
    });
    griff.addEventListener("pointerdown", (e) => {
      if (e.button !== 0) return;
      e.preventDefault();
      e.stopPropagation();
      const x0 = e.clientX;
      const b0 = l.breite;
      griff.setPointerCapture(e.pointerId);
      const bewegen = (ev) => {
        const dx = ev.clientX - x0;
        this.breiteSetzen(p, l.bereich === "links" ? b0 + dx : b0 - dx);
      };
      const ende = () => {
        griff.removeEventListener("pointermove", bewegen);
        griff.removeEventListener("pointerup", ende);
        griff.removeEventListener("pointercancel", ende);
      };
      griff.addEventListener("pointermove", bewegen);
      griff.addEventListener("pointerup", ende);
      griff.addEventListener("pointercancel", ende);
    });
  }

  panelZiehen(p, kopf) {
    let zielBereich = null;
    ziehbar(kopf, {
      quelle: () => ({ p }),
      text: () => PANEL_TITEL[p],
      start: () => {
        this.arbeit.classList.add("panel-ziehen");
        for (const n of ["links", "rechts"]) tid(`ablage-${n}`, this.arbeit).hidden = false;
      },
      ziel: (x, y) => {
        zielBereich = null;
        for (const n of ["links", "rechts"]) {
          const a = tid(`ablage-${n}`, this.arbeit);
          const r = a && a.getBoundingClientRect();
          if (r && x >= r.left && x <= r.right && y >= r.top && y <= r.bottom) {
            zielBereich = n;
            return { el: a, annehmen: true, bereich: n };
          }
        }
        return null;
      },
      ende: () => {
        this.arbeit.classList.remove("panel-ziehen");
        for (const n of ["links", "rechts"]) { const a = tid(`ablage-${n}`, this.arbeit); if (a) a.hidden = true; }
      },
      ablegen: (q, z) => {
        if (z.bereich !== this.layout.panels[p].bereich) this.panelVerschieben(p, z.bereich);
      },
    });
    return zielBereich;
  }

  // ---------------------------------------------------------------- Einzelheiten (7.3)
  // ---------------------------------------------------------------- Vorschläge (D-112)
  vorschlagText(v) {
    const pct = v.sicherheit === null || v.sicherheit === undefined ? null : `${Math.floor((v.sicherheit + 5) / 10)} %`;
    if (v.quelle === "lernmodell") {
      return { marke: pct || "LM", lang: `Vorschlag des Lernmodells${pct ? `, Sicherheit ${pct}` : ""}` };
    }
    if (v.quelle === "regel") {
      const name = v.regel_id && this.regelNamen ? this.regelNamen.get(v.regel_id) : null;
      return { marke: "Regel", lang: name ? `Vorschlag der Regel „${name}“` : "Vorschlag einer Regel" };
    }
    return { marke: "Empf.", lang: "Vorschlag: Standardkategorie des Empfängers" };
  }

  async regelnLaden(eintraege) {
    if (!eintraege.some((b) => b.vorschlag && b.vorschlag.quelle === "regel")) return;
    try {
      const regeln = await api("GET", "/api/regeln");
      this.regelNamen = new Map(regeln.map((r) => [r.id, r.name]));
    } catch (e) { /* ohne Regelnamen */ }
  }

  vorschlagDetails(b) {
    const v = b.vorschlag;
    const vs = this.vorschlagText(v);
    const kandidaten = h("ol", { class: "vorschlag-kandidaten", tid: "details-vorschlag-kandidaten" });
    const el = h("div", { class: "details-vorschlag", tid: "details-vorschlag", "data-quelle": v.quelle },
      h("p", null, h("strong", null, "Vorschlag: "), pfadVon(v.kategorie_id)),
      h("p", { class: "klein" }, vs.lang, v.vorher_konto_id ? ` · vorher: ${pfadVon(v.vorher_konto_id)}` : ""),
      kandidaten,
      v.quelle === "lernmodell" ? warumAbschnitt(b, "Warum dieser Vorschlag?") : null,
      knopfLeiste(knopf("Annehmen", { tid: "details-vorschlag-annehmen", onclick: () => this.vorschlag(null, [b.id], "annehmen") }),
        knopf("Ablehnen", { tid: "details-vorschlag-ablehnen", onclick: () => this.vorschlag(null, [b.id], "ablehnen") })));
    // Alternativen des Lernmodells (lernmodell.md 5.3, ohne Wirkung)
    this.kandidatenCache = this.kandidatenCache || new Map();
    const fuellen = (alle) => {
      const liste = (alle || []).filter((k) => k.sicherheit >= 5 || k.kategorie_id === v.kategorie_id);   // ab 1 %
      if (!liste.length) return;
      kandidaten.replaceChildren(h("li", { class: "klein kopf" }, "Einschätzung des Lernmodells:"),
        ...liste.map((k) => h("li", { "data-kategorie-id": String(k.kategorie_id),
          class: k.kategorie_id === v.kategorie_id ? "gewaehlt" : "" },
        `${pfadVon(k.kategorie_id)} – ${Math.floor((k.sicherheit + 5) / 10)} %`,
        k.kategorie_id !== v.kategorie_id ? knopf("Übernehmen", { class: "knopf knopf-klein",
          tid: `details-kandidat-${k.kategorie_id}`, onclick: () => this.kategorieSetzen([b.id], k.kategorie_id) }) : null)));
    };
    if (this.kandidatenCache.has(b.id)) fuellen(this.kandidatenCache.get(b.id));
    else {
      api("POST", "/api/lernmodell/vorhersage", { eintraege: [{ buchung_id: b.id }] }).then((r) => {
        const liste = (r.ergebnisse[0] || {}).kandidaten || [];
        this.kandidatenCache.set(b.id, liste);
        fuellen(liste);
      }).catch(() => { /* ohne Alternativen */ });
    }
    return el;
  }

  /** Kategorisierbar, aber noch ohne Kategorie: genau ein Gegensplit, und der liegt auf einem Eigenkapitalkonto. */
  unkategorisiert(b) {
    if (b.vorschlag || b.kategorie_id != null || b.abgestimmt || b.status === "abgeglichen") return false;
    const gegen = b.splits.filter((s) => !BESTAND.has((kontoNach(s.konto_id) || {}).art));
    return gegen.length === 1 && (kontoNach(gegen[0].konto_id) || {}).art === "eigenkapital";
  }

  /** Einschätzung des Lernmodells für eine Buchung ohne Vorschlag, mit Grund (D-182). Ohne Wirkung. */
  einschaetzungDetails(b) {
    const grund = h("p", { class: "klein", tid: "details-einschaetzung-grund" }, "Das Lernmodell wird gefragt …");
    const kandidaten = h("ol", { class: "vorschlag-kandidaten", tid: "details-einschaetzung-kandidaten" });
    const el = h("div", { class: "details-vorschlag details-einschaetzung", tid: "details-einschaetzung" },
      h("p", null, h("strong", null, "Kein Vorschlag")), grund, kandidaten, warumAbschnitt(b, "Warum?"));
    Promise.all([api("POST", "/api/lernmodell/vorhersage", { eintraege: [{ buchung_id: b.id }] }),
      this.schwelle ? Promise.resolve({ schwelle_promille: this.schwelle }) : api("GET", "/api/lernmodell")])
      .then(([r, z]) => {
        this.schwelle = z.schwelle_promille;
        const e = r.ergebnisse[0] || {};
        const liste = (e.kandidaten || []).filter((k) => k.sicherheit >= 5);
        const prozent = (p) => `${Math.floor((p + 5) / 10)} %`;
        if (e.kategorie_id != null) {
          grund.textContent = `Das Lernmodell würde ${pfadVon(e.kategorie_id)} vorschlagen (${prozent(e.sicherheit)}). `
            + "„Vorschläge für unkategorisierte Buchungen“ auf der Seite Regeln setzt den Vorschlag.";
        } else if (!liste.length) {
          grund.textContent = "Weder der Empfänger noch ein Wort des Verwendungszwecks kommt in kategorisierten "
            + "Buchungen vor. Das Lernmodell kann hier nichts einschätzen.";
        } else {
          grund.textContent = `Am wahrscheinlichsten ist ${pfadVon(liste[0].kategorie_id)} mit ${prozent(liste[0].sicherheit)}. `
            + `Vorgeschlagen wird erst ab ${prozent(this.schwelle)}.`;
        }
        kandidaten.replaceChildren(...liste.map((k) => h("li", { "data-kategorie-id": String(k.kategorie_id) },
          `${pfadVon(k.kategorie_id)} – ${prozent(k.sicherheit)}`,
          knopf("Übernehmen", { class: "knopf knopf-klein", tid: `details-kandidat-${k.kategorie_id}`,
            onclick: () => this.kategorieSetzen([b.id], k.kategorie_id) }))));
      }).catch(() => { grund.textContent = "Die Einschätzung des Lernmodells ist gerade nicht verfügbar."; });
    return el;
  }

  /** Stift an einem Bestandteil der Einzelheiten (D-161). */
  stift(feld, label, tun, gesperrt) {
    return h("button", { type: "button", class: "stift", tid: `stift-${feld}`,
      "aria-label": label, title: gesperrt ? "Abgestimmt bzw. abgeglichen" : label,
      disabled: gesperrt || null,
      onclick: (e) => { e.stopPropagation(); tun(e.currentTarget); } }, sym("stift"));
  }

  /** Bestandteil der Einzelheiten mit Stift; wert ist Text oder Knoten. Optional eigene Klasse und verborgener Name. */
  detailZeile(b, feld, name, wert, gesperrt, art) {
    const wertEl = h("span", { class: "details-wert" }, wert);
    return h("div", { class: `details-feld${art && art.klasse ? " " + art.klasse : ""}`, "data-feld": feld },
      h("span", { class: `details-name${art && art.ohneName ? " nur-vorlesen" : ""}` }, name), wertEl,
      this.stift(feld, `${name} bearbeiten`, () => this.detailBearbeiten(b, feld, wertEl), gesperrt));
  }

  /** D-335: Betrag in den Einzelheiten bearbeiten; Eingabe als Zahl oder Rechnung, Enter übernimmt, Esc bricht ab. */
  detailBetrag(b, stiftEl) {
    const feldEl = stiftEl.closest(".dk-betrag-feld");
    const anzeige = feldEl && tid("details-betrag", feldEl);
    if (!anzeige) return;
    const eigen = b.splits.find((s) => this.sichtKonten().has(s.konto_id));
    const alt = betragEingabeText(eigen.betrag * this.vz);
    const editor = h("input", { type: "text", inputmode: "decimal", value: alt, "aria-label": "Betrag",
      class: "inline-editor dk-betrag-editor", tid: "inline-editor", "data-feld": "betrag",
      title: "Betrag oder Rechnung, z. B. 12,50*3" });
    let fertig = false;
    const zurueck = () => { if (editor.isConnected) editor.replaceWith(anzeige); };
    const uebernehmen = async () => {
      if (fertig) return;
      const cent = betragLesen(editor.value);
      if (editor.value !== alt && (cent === null || cent === "")) { editor.setAttribute("aria-invalid", "true"); return; }
      fertig = true;
      zurueck();
      if (editor.value !== alt) await this.betragAendern(b, cent, stiftEl);
    };
    editor.addEventListener("keydown", (e) => {
      e.stopPropagation();
      if (e.key === "Enter") { e.preventDefault(); uebernehmen(); }
      else if (e.key === "Escape") { e.preventDefault(); fertig = true; zurueck(); stiftEl.focus(); }
    });
    editor.addEventListener("blur", () => { if (!fertig) { fertig = true; zurueck(); } });
    anzeige.replaceWith(editor);
    editor.focus();
    editor.select();
  }

  /** Editor sitzt in der Einzelheiten-Zeile, nicht in der Liste. */
  detailBearbeiten(b, feld, wertEl) {
    if (feld !== "status" && (b.abgestimmt || b.status === "abgeglichen")) {
      melde("hinweis", "Diese Buchung ist abgestimmt bzw. abgeglichen und kann nicht bearbeitet werden.");
      return;
    }
    const id = b.id;
    let editor;
    let alt;
    if (feld === "datum") {
      alt = b.datum;
      editor = h("input", { type: "date", value: b.datum, "aria-label": "Datum" });
    } else if (feld === "verwendungszweck") {
      alt = b.verwendungszweck;
      editor = h("input", { type: "text", value: b.verwendungszweck, "aria-label": "Verwendungszweck" });
    } else if (feld === "status") {
      alt = b.status;
      editor = statusSelect("Status");
      editor.value = alt;
    } else if (feld === "empfaenger") {
      alt = b.empfaenger ? String(b.empfaenger.id) : "";
      editor = empfaengerSelect("Empfänger");
      editor.value = alt;
    } else return;
    editor.dataset.testid = "inline-editor";
    editor.dataset.feld = feld;
    editor.classList.add("inline-editor");
    const altKnoten = [...wertEl.childNodes];
    let fertig = false;
    const zurueck = () => { if (wertEl.isConnected) wertEl.replaceChildren(...altKnoten); };
    const uebernehmen = async () => {
      if (fertig) return;
      const wert = editor.value;
      fertig = true;
      zurueck();
      if (wert === alt || (feld === "datum" && !wert)) return;
      if (feld === "status") { await this.statusSetzen([id], wert); return; }
      try {
        await aktion(() => (feld === "empfaenger"
          ? api("PATCH", `/api/buchungen/${id}`, { empfaenger_id: wert === "" ? null : Number(wert) })
          : api("PATCH", `/api/buchungen/${id}`, { [feld]: wert })), { erfolg: "Buchung geändert." });
      } catch { /* gemeldet */ }
    };
    editor.addEventListener("keydown", (e) => {
      e.stopPropagation();
      if (e.key === "Enter") { e.preventDefault(); uebernehmen(); }
      else if (e.key === "Escape") { e.preventDefault(); fertig = true; zurueck(); }
    });
    editor.addEventListener("blur", () => uebernehmen());
    if (editor.tagName === "SELECT") editor.addEventListener("change", () => uebernehmen());
    for (const t of ["click", "dblclick", "pointerdown", "contextmenu"]) editor.addEventListener(t, (e) => e.stopPropagation());
    wertEl.replaceChildren(editor);
    editor.focus();
    if (feld === "verwendungszweck") editor.select();
  }

  detailsInhalt(b) {
    if (!b) return [h("p", { class: "leer" }, "Keine Buchung gewählt.")];
    const gesperrt = !!(b.abgestimmt || b.status === "abgeglichen");
    return [
      this.detailsKopf(b, gesperrt),
      b.verdacht ? h("p", { class: "verdacht-erklaerung", tid: "verdacht-erklaerung" }, b.verdacht.text) : null,
      b.vorschlag ? this.vorschlagDetails(b) : this.unkategorisiert(b) ? this.einschaetzungDetails(b) : null,
      h("section", { class: "dk-abschnitt" },
        this.detailZeile(b, "verwendungszweck", "Verwendungszweck", zweckAnsicht(b.verwendungszweck), gesperrt,
          { klasse: "dk-block" })),
      h("section", { class: "dk-abschnitt" },
        h("div", { class: "details-feld dk-block" },
          h("span", { class: "details-name" }, "Buchungssätze"),
          this.stift("splits", "Buchungssätze bearbeiten", (el) => splitDialog(b, el), gesperrt)),
        this.splitListe(b)),
      h("section", { class: "dk-abschnitt" },
        h("div", { class: "details-feld dk-block", "data-feld": "tags" },
          h("span", { class: "details-name" }, "Tags"),
          h("span", { class: "details-wert dk-tags" }, b.tags.length
            ? b.tags.map((t) => h("span", { class: "dk-chip dk-tag" }, t.name))
            : h("span", { class: "leer" }, "keine")),
          this.stift("tags", "Tags bearbeiten", (el) => this.tagsDialog([b.id], el), false)),
        this.bestaetigungZeile(b)),
      this.erstattungAbschnitt(b),
      ketteAbschnitt(this, b),
      this.kommentarAbschnitt(b),
      detailsAbschnitt(b),
      b.extern_ids.length ? h("p", { class: "dk-herkunft klein", title: b.extern_ids.join("\n") },
        "Herkunft: ", h("span", { class: "dk-mono" }, b.extern_ids.join(", "))) : null,
    ];
  }

  /** Kopf der Einzelheiten: Empfänger und Betrag groß, darunter Datum und Status. */
  detailsKopf(b, gesperrt) {
    const eigen = b.splits.filter((s) => s.konto_id === this.konto.id);
    const betrag = eigen.length ? eigen.reduce((n, s) => n + s.betrag, 0) * this.vz : null;   // D-312: wie die Zeile
    const status = h("span", { class: `dk-status dk-status-${b.status}` },
      (STATUS_TEXT[b.status] || b.status) + (b.abgestimmt ? " · abgestimmt" : ""));
    return h("header", { class: `dk-kopf${betrag === null ? "" : betrag < 0 ? " dk-aus" : " dk-ein"}` },
      h("div", { class: "dk-kopf-oben" },
        this.detailZeile(b, "empfaenger", "Empfänger", b.empfaenger ? nameAnzeige(b.empfaenger.name) : h("span", { class: "leer" }, "ohne Empfänger"),
          gesperrt, { klasse: "dk-empfaenger", ohneName: true }),
        betrag === null ? null : h("span", { class: "dk-betrag-feld", "data-feld": "betrag" },
          betragEl("span", betrag, { class: "dk-betrag", tid: "details-betrag" }),
          // D-335: Betrag änderbar (auch als Rechnung), bei mehreren Teilen über den Split-Dialog
          this.stift("betrag", "Betrag bearbeiten", (el) => this.detailBetrag(b, el), gesperrt || !this.betragBearbeitbar(b)))),
      h("div", { class: "dk-kopf-unten" },
        this.detailZeile(b, "datum", "Datum", h("span", null, h("span", { class: "dk-wochentag" }, wochentag(b.datum)), datumText(b.datum)),
          gesperrt, { klasse: "dk-datum", ohneName: true }),
        this.detailZeile(b, "status", "Status", status, false, { klasse: "dk-status-feld", ohneName: true }),
        gesperrt ? h("span", { class: "dk-schloss", role: "img", "aria-label": "gesperrt", title: "Abgestimmt bzw. abgeglichen – nur Status und Tags änderbar" }, sym("schloss")) : null));
  }

  splitListe(b) {
    const unk = stamm.konten.find((k) => k.extern_id === UNKATEGORISIERT);
    return h("ul", { class: "details-splits" }, b.splits.map((s) => {
      const art = s.konto_id === this.konto.id ? " dk-split-eigen" : unk && s.konto_id === unk.id ? " dk-split-offen" : "";
      return h("li", { tid: `details-split-${s.id}`, class: `details-split${art}` },
        h("span", { class: "dk-split-konto" }, pfadVon(s.konto_id), s.memo ? h("small", null, " " + s.memo) : null),
        betragEl("span", s.betrag));
    }));
  }

  detailsZeichnen() {
    const pe = this.panelEls && this.panelEls.details;
    if (!pe) return;
    const b = this.eintraege.find((x) => x.id === this.fokusId);
    pe.inhalt.replaceChildren(...this.detailsInhalt(b).filter(Boolean));
  }

  detailsOeffnen() {
    if (oberflaeche.istMobil()) {
      const b = this.eintraege.find((x) => x.id === this.fokusId);
      if (!b) return;
      dialog("panel-details", "Einzelheiten", (inhalt) => {
        inhalt.append(...this.detailsInhalt(b).filter(Boolean));
      }, { schliessenKnopf: "details-schliessen", klasse: "dialog-details", fokus: (box) => tid("details-schliessen", box) });
      return;
    }
    const l = this.layout.panels.details;
    if (l.eingeklappt) { l.eingeklappt = false; this.layoutAnwenden(); }
    this.detailsZeichnen();
  }

  // ---------------------------------------------------------------- Gruppierung (D-150)
  gruppierungLeiste() {
    const stufe = (art, tiefe, text, titel) => h("button", { type: "button", class: "gruppierung-knopf",
      tid: art ? tiefeTid(tiefe) : "gruppierung-keine", title: titel,
      "aria-pressed": String(this.gruppierung === art && (!art || this.tiefe === tiefe)),
      onclick: () => this.gruppierungSetzen(art, tiefe) }, text);
    return h("div", { class: "gruppierung-zeile" },
      h("div", { class: "gruppierung", role: "group", "aria-label": "Buchungen gruppieren" },
        stufe("", null, "Keine", "Nicht gruppieren"),
        EBENEN.map((t, i) => stufe("datum", t, EBENE_TEXT[t],
          `Gruppieren bis ${EBENE_TEXT[t]}: ${EBENEN.slice(0, i + 1).map((e) => EBENE_TEXT[e]).join(" → ")}`))),
      knopf("Alle zu", { class: "knopf knopf-klein", tid: "gruppierung-zu", disabled: true, title: "Alles zusammenklappen", "aria-label": "Alles zusammenklappen",
        onclick: () => this.alleKlappen(true) }),
      knopf("Alle auf", { class: "knopf knopf-klein", tid: "gruppierung-auf", disabled: true, title: "Alles aufklappen", "aria-label": "Alles aufklappen",
        onclick: () => this.alleKlappen(false) }));
  }

  async gruppierungSetzen(art, tiefe) {
    const t = art && EBENEN.includes(tiefe) ? tiefe : this.tiefe;
    if ((art !== "" && art !== "datum") || (art === this.gruppierung && t === this.tiefe)) return;
    this.gruppierung = art;
    this.tiefe = t;
    this._gruppen = null;
    this.urlSchreiben();
    if (art && this.eintraege.length < this.gesamt) await this.laden();
    else this.listeZeichnen();
  }

  /** Kürzel `v g`: keine → Jahr → Monat → Abschnitt → Tag → keine. */
  gruppierungWeiter() {
    const i = this.gruppierung ? EBENEN.indexOf(this.tiefe) : -1;
    return i + 1 < EBENEN.length ? this.gruppierungSetzen("datum", EBENEN[i + 1]) : this.gruppierungSetzen("");
  }

  alleKlappen(zu) {
    if (!this.gruppierung) return;
    if (zu) this.zugeklappt = new Set(this.alleSchluessel());
    else this.zugeklappt.clear();
    this.listeZeichnen();
  }

  gruppierungKnopfZustand() {
    const keine = tid("gruppierung-keine", this.seite);
    if (keine) keine.setAttribute("aria-pressed", String(!this.gruppierung));
    for (const t of EBENEN) {
      const el = tid(tiefeTid(t), this.seite);
      if (el) el.setAttribute("aria-pressed", String(Boolean(this.gruppierung) && this.tiefe === t));
    }
    const schluessel = this.gruppierung ? this.alleSchluessel() : [];
    const zu = tid("gruppierung-zu", this.seite);
    const auf = tid("gruppierung-auf", this.seite);
    const alleZu = schluessel.length > 0 && schluessel.every((k) => this.zugeklappt.has(k));
    const alleAuf = schluessel.length > 0 && schluessel.every((k) => !this.zugeklappt.has(k));
    if (zu) zu.disabled = !schluessel.length || alleZu;
    if (auf) auf.disabled = !schluessel.length || alleAuf;
  }

  periodeKette(id) {
    if (!this.gruppierung) return [];
    const b = this.eintraege.find((x) => x.id === id);
    if (!b) return [];
    const tag = String(b.datum || "").slice(0, 10);
    return [tag.slice(0, 4), tag.slice(0, 7), abschnittSchluessel(tag), tag].slice(0, EBENEN.indexOf(this.tiefe) + 1);
  }

  gruppen() {
    if (!this._gruppen) this._gruppen = this.gruppierung ? datumBaum(this.eintraege, this.sortierung, this.tiefe) : [];
    return this._gruppen;
  }

  alleSchluessel() {
    const aus = [];
    const sammeln = (knoten) => { for (const k of knoten) { aus.push(k.schluessel); sammeln(k.kinder); } };
    sammeln(this.gruppen());
    return aus;
  }

  /** Sichtbare Balken und Buchungen: ein zugeklappter Knoten verbirgt seine Kinder. */
  jedenZeitraum(rueckruf) {
    if (!this.gruppierung) {
      for (const b of this.eintraege) rueckruf({ typ: "zeile", buchung: b });
      return;
    }
    const gehen = (knoten) => {
      for (const k of knoten) {
        rueckruf({ typ: "balken", gruppe: k });
        if (this.zugeklappt.has(k.schluessel)) continue;
        if (k.kinder.length) gehen(k.kinder);
        else for (const b of k.buchungen) rueckruf({ typ: "zeile", buchung: b });
      }
    };
    gehen(this.gruppen());
  }

  sichtbareIds() {
    if (!this.gruppierung) return this.ids();
    const aus = [];
    this.jedenZeitraum((e) => { if (e.typ === "zeile") aus.push(e.buchung.id); });
    return aus;
  }

  gruppeUmschalten(schluessel) {
    if (this.zugeklappt.has(schluessel)) this.zugeklappt.delete(schluessel);
    else this.zugeklappt.add(schluessel);
    this.listeZeichnen();
    if (this.virtual) this.slotZeigen(`p:${schluessel}`);
    const knopf = tid(`periode-${schluessel}`, this.liste);
    if (knopf) knopf.focus();
  }

  periodenBalken(gruppe) {
    const auf = !this.zugeklappt.has(gruppe.schluessel);
    const bilanz = periodenBilanz(gruppe.buchungen);
    const id = gruppe.schluessel;
    return h("div", { class: "perioden-balken" + (auf ? "" : " zugeklappt"), role: "row", "data-periode": id,
      "data-ebene": gruppe.ebene,
      onclick: (e) => {
        if (e.target.closest("button")) return;
        this.gruppeUmschalten(id);
      } },
    h("button", { type: "button", class: "perioden-knopf", tid: `periode-${id}`, "aria-expanded": String(auf),
      onclick: () => this.gruppeUmschalten(id),
      onkeydown: (e) => {   // D-167: ← klappt zu, → klappt auf
        if ((e.key === "ArrowLeft" && auf) || (e.key === "ArrowRight" && !auf)) { e.preventDefault(); this.gruppeUmschalten(id); }
      } },
    auf ? "▾ " : "▸ ", periodeText(id)),
    h("span", { class: "perioden-zahl", "data-art": "eingang" }, h("span", { class: "perioden-wort" }, "Eingang "), betragEl("span", bilanz.eingang, { tid: `periode-eingang-${id}` })),
    h("span", { class: "perioden-zahl", "data-art": "ausgang" }, h("span", { class: "perioden-wort" }, "Ausgang "), betragEl("span", bilanz.ausgang, { tid: `periode-ausgang-${id}` })),
    h("span", { class: "perioden-zahl", "data-art": "summe" }, h("span", { class: "perioden-wort" }, "Summe "), betragEl("span", bilanz.summe, { tid: `periode-summe-${id}` })),
    h("span", { class: "perioden-anzahl", tid: `periode-anzahl-${id}`, "data-anzahl": String(bilanz.anzahl) },
      bilanz.anzahl === 1 ? "1 Buchung" : `${bilanz.anzahl} Buchungen`));
  }

  // ---------------------------------------------------------------- Sichtbares Fenster (D-151)
  // Ab FENSTER_GRENZE Zeilen liegt die Liste in einem hohen Platzhalter; gezeichnet werden nur die Zeilen im Blick.
  // D-353: Jeder Eintrag belegt im Ausschnitt genau seine Höhe samt Außenabständen (die Innenhülle ist eine Spalte
  // ohne zusammenfallende Abstände). Gemessene Höhen gelten je Eintrag (`hoeheGemessen`), für noch nie gezeichnete
  // Einträge die zuletzt gemessene ihrer Art (`hoeheJeArt`: Zeile bzw. Balken je Ebene). Weichen sie ab, wird
  // nachgezogen und die Ansicht so verschoben, dass nichts auf dem Bildschirm springt.
  slotsBauen() {
    const kompakt = oberflaeche.istMobil();
    if (this.hoeheKompakt !== kompakt || !this.hoeheJeArt) {
      this.hoeheKompakt = kompakt;
      this.hoeheJeArt = new Map();
      this.hoeheGemessen = new Map();
    }
    this.slotsMitHoehe();
  }

  slotArt(s) { return s.typ === "balken" ? `balken:${s.gruppe.ebene}` : "zeile"; }

  slotHoehe(art, slotId) {
    const h = this.hoeheGemessen.get(slotId) ?? this.hoeheJeArt.get(art);
    if (h !== undefined) return h;
    const kompakt = this.hoeheKompakt;
    return art === "zeile" ? (kompakt ? 56 : 32) : (kompakt ? 96 : 44);
  }

  /** Belegte Höhe eines gezeichneten Eintrags: Rahmenhöhe plus Außenabstände, ungerundet. */
  static belegt(el) {
    const cs = getComputedStyle(el);
    return el.getBoundingClientRect().height + (parseFloat(cs.marginTop) || 0) + (parseFloat(cs.marginBottom) || 0);
  }

  /** Misst die gezeichneten Einträge `von`…`bis`; true, wenn eine Höhe vom Plan abwich (Plan ist dann neu). */
  fensterMessen() {
    if (!this.fensterInnen) return false;
    let anders = false;
    const kinder = this.fensterInnen.children;
    for (let k = 0; k < kinder.length; k++) {
      const s = this.slots[this.fensterVon + k];
      if (!s) break;
      const el = kinder[k];
      if (!el.isConnected || el.classList.contains("wischt")) continue;
      const h = Kontoansicht.belegt(el);
      if (!(h > 4)) continue;          // nicht gezeichnet (verborgener Tab)
      this.hoeheGemessen.set(s.slotId, h);
      this.hoeheJeArt.set(this.slotArt(s), h);
      if (Math.abs(h - s.hoehe) > 0.01) anders = true;
    }
    if (anders) {
      this.slotsMitHoehe();
      if (this.fenster) this.fenster.style.height = `${this.listeHoehe}px`;
    }
    return anders;
  }

  virtualAktiv() { return this.slots.length > FENSTER_GRENZE; }

  scrollBehaelter() {
    const s = this.listenSpalte;
    if (s && getComputedStyle(s).overflowY !== "visible") return s;
    return this.seite.closest(".hauptbereich") || s || this.liste;
  }

  scrollLauschen() {
    const el = this.scrollBehaelter();
    if (this.scrollZiel === el) return;
    if (this.scrollZiel && this.beiScroll) this.scrollZiel.removeEventListener("scroll", this.beiScroll);
    this.scrollZiel = el;
    if (!this.beiScroll) {
      this.beiScroll = () => {
        if (this.editorOffen || this.scrollRahmen) return;
        this.scrollRahmen = requestAnimationFrame(() => {
          this.scrollRahmen = 0;
          this.fensterBereichZeichnen(false);
        });
      };
    }
    el.addEventListener("scroll", this.beiScroll, { passive: true });
  }

  slotSuchen(y) {
    let lo = 0;
    let hi = this.slots.length;
    while (lo < hi) {
      const m = (lo + hi) >> 1;
      if (this.slots[m].top + this.slots[m].hoehe <= y) lo = m + 1;
      else hi = m;
    }
    return lo;
  }

  sichtBereich() {
    const scroller = this.scrollBehaelter();
    const fallback = scroller.clientHeight || 800;
    if (!this.fenster) return { start: 0, ende: fallback };
    const fenster = this.fenster.getBoundingClientRect();
    const sicht = scroller.getBoundingClientRect();
    const start = Math.max(0, sicht.top - fenster.top);
    const ende = Math.min(this.listeHoehe, sicht.bottom - fenster.top);
    if (ende <= start) return { start: 0, ende: Math.min(this.listeHoehe, fallback) };
    return { start, ende };
  }

  fensterBereichZeichnen(erzwingen) {
    if (!this.virtual || !this.fensterInnen || this.editorOffen) return;
    const { start, ende } = this.sichtBereich();
    let von = Math.max(0, this.slotSuchen(start) - FENSTER_PUFFER);
    let bis = Math.min(this.slots.length, this.slotSuchen(ende) + 1 + FENSTER_PUFFER);
    if (bis < von) bis = von;
    if (!erzwingen && von === this.fensterVon && bis === this.fensterBis) return;
    // D-353: ein sichtbarer Eintrag, der vorher und nachher gezeichnet ist, bleibt an seiner Stelle des Bildschirms
    const anker = this.fensterAnker();
    this.fensterVon = von;
    this.fensterBis = bis;
    this.zeilen = new Map();
    const kompakt = oberflaeche.istMobil();
    const kinder = [];
    for (let i = von; i < bis; i++) {
      const s = this.slots[i];
      const el = s.typ === "balken" ? this.periodenBalken(s.gruppe) : this.zeile(s.buchung, kompakt);
      el.setAttribute("aria-rowindex", String(i + 2));   // Kopf = 1 (M28 7, D-170)
      kinder.push(el);
    }
    this.liste.setAttribute("aria-rowcount", String(this.slots.length + 1));
    this.fensterInnen.replaceChildren(...kinder);
    if (this.fensterMessen()) {
      // geschätzte Höhen neu gezeichneter Einträge waren falsch: Ausschnitt für die neuen Höhen bestimmen
      const neu = this.sichtBereich();
      this.fensterVon = von = Math.min(von, Math.max(0, this.slotSuchen(neu.start) - FENSTER_PUFFER));
      this.fensterBis = bis = Math.max(bis, Math.min(this.slots.length, this.slotSuchen(neu.ende) + 1 + FENSTER_PUFFER));
      if (this.fensterInnen.children.length !== bis - von) {
        this.fensterInnen.replaceChildren();
        this.fensterVon = -1;
        this.fensterBereichZeichnen(true);
        this.ankerHalten(anker);
        return;
      }
    }
    this.fensterInnen.style.transform = `translateY(${von < this.slots.length ? this.slots[von].top : 0}px)`;
    this.ankerHalten(anker);
    this.auswahlZeigen();
  }

  /** Erster sichtbarer gezeichneter Eintrag mit seiner Lage auf dem Bildschirm (null ohne Ausschnitt). */
  fensterAnker() {
    if (!this.fensterInnen || !this.fensterInnen.firstElementChild) return null;
    const oben = this.scrollBehaelter().getBoundingClientRect().top;
    for (const el of this.fensterInnen.children) {
      const r = el.getBoundingClientRect();
      if (r.bottom > oben) return { schluessel: el.dataset.id || `p:${el.dataset.periode}`, top: r.top };
    }
    return null;
  }

  ankerHalten(anker) {
    if (!anker) return;
    const el = [...this.fensterInnen.children].find((e) => (e.dataset.id || `p:${e.dataset.periode}`) === anker.schluessel);
    if (!el) return;
    const d = el.getBoundingClientRect().top - anker.top;
    if (Math.abs(d) > 0.5) this.scrollBehaelter().scrollTop += d;
  }

  hoehenPruefen() {
    if (!this.virtual || this.hoeheGeprueft) return;
    this.hoeheGeprueft = true;
    const anker = this.fensterAnker();
    if (this.fensterMessen()) {
      this.fensterVon = -1;
      this.fensterBereichZeichnen(true);
      this.ankerHalten(anker);
    }
  }

  /** Baut die Slots mit den zuletzt gemessenen Zeilenhöhen neu, ohne die Schätzwerte zu überschreiben. */
  slotsMitHoehe() {
    const slots = [];
    let top = 0;
    const schieben = (typ, art, extra) => {
      const hoehe = this.slotHoehe(art, extra.slotId);
      slots.push({ typ, top, hoehe, ...extra });
      top += hoehe;
    };
    this.jedenZeitraum((eintrag) => {
      if (eintrag.typ === "balken") {
        schieben("balken", `balken:${eintrag.gruppe.ebene}`, { slotId: `p:${eintrag.gruppe.schluessel}`, gruppe: eintrag.gruppe });
      } else schieben("zeile", "zeile", { slotId: eintrag.buchung.id, buchung: eintrag.buchung });
    });
    this.slots = slots;
    this.listeHoehe = top;
    this.slotIndex = new Map(slots.map((s, i) => [s.slotId, i]));
  }

  /** Höhe des klebenden Spaltenkopfs: so viel verdeckt er am oberen Rand der rollenden Liste (D-288). */
  /** Zeile in die Mitte des rollenden Behälters bringen, selbst gerechnet statt `scrollIntoView({ block: "center" })`:
   *  Chrome 158 setzt die Zeile dabei rund 45 px tiefer als Chrome 153 (klebender Kopf, `scroll-padding`), D-328. Rollt
   *  der Behälter nicht (Liste kürzer als die Ansicht), bleibt es beim Browser. */
  mittigRollen(z) {
    const s = this.scrollBehaelter();
    if (!s || s.scrollHeight <= s.clientHeight) { z.scrollIntoView({ block: "center" }); return; }
    const rz = z.getBoundingClientRect();
    const rs = s.getBoundingClientRect();
    s.scrollTop += rz.top + rz.height / 2 - (rs.top + s.clientTop + s.clientHeight / 2);
  }

  /** Nach einem Sprung: Ändert sich die Höhe der Liste kurz danach noch (Mehrfachleiste, Umbruch je nach Schrift),
   *  wird das Ziel neu in die Mitte gesetzt – höchstens eine Sekunde lang, solange niemand selbst gerollt hat und der
   *  Fokus auf dem Ziel liegt (D-328; vorher lag es auf schmaleren Schriften bis zu 45 px daneben). */
  mittigHalten(id) {
    if (this.mittigBeobachter) this.mittigBeobachter.disconnect();
    const s = this.scrollBehaelter();
    if (!s || typeof ResizeObserver === "undefined") return;
    let stand = s.scrollTop;
    const ende = performance.now() + 1000;
    const nachziehen = () => {
      if (performance.now() > ende || this.fokusId !== id || Math.abs(s.scrollTop - stand) > 1) {
        this.mittigBeobachter.disconnect();
        return;
      }
      if (this.virtual) this.slotZeigen(id, "center");
      else { const z = this.zeilen.get(id); if (z && z.isConnected) this.mittigRollen(z); }
      stand = s.scrollTop;
    };
    this.mittigBeobachter = new ResizeObserver(() => requestAnimationFrame(nachziehen));
    this.mittigBeobachter.observe(s);
    setTimeout(() => { if (this.mittigBeobachter) this.mittigBeobachter.disconnect(); }, 1100);
  }

  kopfUeberstand() {
    const kopf = this.liste.querySelector(".liste-kopf");
    return kopf && getComputedStyle(kopf).position === "sticky" ? kopf.offsetHeight : 0;
  }

  slotZeigen(slotId, block = "nearest") {
    if (!this.virtual || !this.fenster) return false;
    const i = this.slotIndex.get(slotId);
    if (i === undefined) return false;
    const s = this.slots[i];
    const scroller = this.scrollBehaelter();
    const fenster = this.fenster.getBoundingClientRect();
    const sicht = scroller.getBoundingClientRect();
    const fensterTop = fenster.top - sicht.top + scroller.scrollTop;
    const pos = fensterTop + s.top;
    const oben = this.kopfUeberstand();   // D-288: der klebende Spaltenkopf verdeckt den oberen Rand
    let ziel = scroller.scrollTop;
    if (block === "center") ziel = pos - (scroller.clientHeight - s.hoehe) / 2;
    else if (pos < scroller.scrollTop + oben + 8) ziel = pos - oben - 8;
    else if (pos + s.hoehe > scroller.scrollTop + scroller.clientHeight - 8) {
      ziel = pos - scroller.clientHeight + s.hoehe + 8;
    }
    ziel = Math.max(0, ziel);
    if (ziel !== scroller.scrollTop) scroller.scrollTop = ziel;
    this.fensterBereichZeichnen(false);
    return true;
  }

  // ---------------------------------------------------------------- Liste (7.2)
  listeZeichnen() {
    this.vorwegAnwenden();   // D-289
    const kompakt = oberflaeche.istMobil();
    const sort = this.sortierung;
    this.zweiBetraege = this.vz < 0 && !kompakt;   // D-318
    this.liste.dataset.zweiBetraege = this.zweiBetraege ? "ja" : "nein";
    const kopfText = (feld, text) => (feld === "betrag" && this.zweiBetraege
      ? BETRAG_TEILE.map(([teil, t, titel]) => h("span", { class: `betrag-teil betrag-${teil}`, "data-teil": teil, title: titel }, t))
      : [text]);
    const kopf = h("div", { role: "row", class: "liste-kopf" }, this.spalten.map(([feld, text, sortierbar]) => {
      const aktiv = sort.replace(/^-/, "") === feld;
      const zelle = h("div", { role: "columnheader", class: `zelle zelle-${feld}`, "data-feld": feld,
        "aria-sort": sortierbar ? (aktiv ? (sort.startsWith("-") ? "descending" : "ascending") : "none") : null });
      if (sortierbar) {
        zelle.append(h("button", { type: "button", class: "spalten-knopf", tid: `spalte-${feld}`,
          onclick: () => this.filterSetzen("sortierung", aktiv ? (sort.startsWith("-") ? feld : "-" + feld) : feld) },
        ...kopfText(feld, text), aktiv ? (sort.startsWith("-") ? " ↓" : " ↑") : ""));
      } else zelle.append(...kopfText(feld, text));
      if (!kompakt) zelle.append(this.spaltenTrenner(feld, text));
      return zelle;
    }));
    this.kettenLage = kettenLagen(this);   // D-377
    this.zeilen = new Map();
    const fokusImGrid = this.liste.contains(document.activeElement) && document.activeElement.getAttribute("role") === "row";
    const editor = this.editorOffen;
    const editorFokus = editor ? editor.loesen() : false;
    this.slotsBauen();
    this.virtual = this.virtualAktiv();
    this.hoeheGeprueft = false;
    if (this.virtual) {
      this.fenster = h("div", { class: "listen-fenster" });
      this.fenster.style.height = `${this.listeHoehe}px`;
      this.fensterInnen = h("div", { class: "listen-fenster-innen" });
      this.fenster.append(this.fensterInnen);
      this.fensterVon = -1;
      this.liste.replaceChildren(kopf, this.fenster);
      this.scrollLauschen();
      this.fensterBereichZeichnen(true);
      requestAnimationFrame(() => this.hoehenPruefen());
    } else {
      const zeilen = [];
      this.jedenZeitraum((eintrag) => {
        zeilen.push(eintrag.typ === "balken" ? this.periodenBalken(eintrag.gruppe) : this.zeile(eintrag.buchung, kompakt));
      });
      this.liste.replaceChildren(kopf, ...zeilen);
    }
    this.gruppierungKnopfZustand();
    this.unterkontenZustand();
    this.breitenAnwenden();
    if (editor && this.editorOffen === editor) editor.umziehen(editorFokus);
    this.anzahlEl.dataset.anzahl = String(this.gesamt);
    if (this.konto.iban && this.eintraege.some((b) => !b.ist_umbuchung && b.extern_ids.some((x) => x.startsWith(UMSATZ_KENNUNG)))) this.umsatzKnopf.hidden = false;
    this.anzahlEl.textContent = this.gesamt === 1 ? "1 Buchung" : `${this.gesamt} Buchungen`;
    this.summeEl.dataset.betrag = String(this.summe);
    if (istVerdeckt(this.summe)) this.summeEl.replaceChildren(betragEl("span", this.summe));
    else this.summeEl.textContent = betragText(this.summe);
    this.leerEl.hidden = this.gesamt !== 0;
    this.mehrEl.hidden = this.eintraege.length >= this.gesamt;
    this.filterZahl.dataset.anzahl = String(this.filterAnzahl());
    this.filterZahl.textContent = String(this.filterAnzahl());
    this.auswahlZeigen();
    if (fokusImGrid && this.fokusId) this.zeilen.get(this.fokusId)?.focus({ preventScroll: true });
    this.detailsZeichnen();
    this.bild = this.bildVon();
  }

  // ------------------------------------------------- Unterkonten einblenden (D-313)
  get mitUnterkonten() { return this.filter.unterkonten === "true"; }

  hatUnterkonten() { return stamm.konten.some((k) => k.eltern_id === this.konto.id); }

  unterkontenText() { return this.istKategorie ? "mit Unterkategorien" : "mit Unterkonten"; }

  async unterkontenUmschalten() {
    if (!this.hatUnterkonten() && !this.mitUnterkonten) {
      melde("hinweis", this.istKategorie ? "Diese Kategorie hat keine Unterkategorien." : "Dieses Konto hat keine Unterkonten.");
      return;
    }
    await this.filterSetzen("unterkonten", this.mitUnterkonten ? "" : "true");
    this.filterLeisteNeu();
  }

  unterkontenZustand() {
    if (!this.unterKnopf) return;
    this.unterKnopf.setAttribute("aria-pressed", String(this.mitUnterkonten));
    this.unterKnopf.hidden = !this.hatUnterkonten() && !this.mitUnterkonten;
    this.seite.dataset.unterkonten = this.mitUnterkonten ? "ja" : "nein";
  }

  /** Pfad eines Unterkontos ab dem Konto der Ansicht („Bäcker“ statt „Lebensmittel › Bäcker“); null, wenn es kein
   *  (auch indirektes) Unterkonto ist. */
  unterPfad(id) {
    const teile = [];
    const gesehen = new Set();
    let x = kontoNach(id);
    while (x && !gesehen.has(x.id)) {
      if (x.id === this.konto.id) return teile.length ? teile.join(" › ") : null;
      gesehen.add(x.id);
      teile.unshift(x.name);
      x = x.eltern_id ? kontoNach(x.eltern_id) : null;
    }
    return null;
  }

  /** D-313: Mit eingeblendeten Unterkonten trägt jede Buchung eines Unterkontos eine Marke mit dessen Pfad ab dem
   *  Konto der Ansicht; Buchungen nur auf dem Konto selbst tragen keine. Mehrere Unterkonten: alle, durch „, “. */
  herkunftMarke(b) {
    if (!this.mitUnterkonten) return null;
    const ids = [...new Set(b.splits.map((s) => s.konto_id))].filter((id) => id !== this.konto.id);
    const pfade = ids.map((id) => [id, this.unterPfad(id)]).filter(([, p]) => p);
    if (!pfade.length) return null;
    const text = pfade.map(([, p]) => p).join(", ");
    return h("span", { class: "herkunft", tid: "herkunft", "data-konto-ids": pfade.map(([id]) => String(id)).join(" "),
      title: `aus ${pfade.map(([id]) => pfadVon(id)).join(", ")}` }, text);
  }

  /** D-242: „Umbuchung → Tagesgeld“ (Geld geht dorthin) bzw. „Umbuchung ← Giro“ im Blatt eines Bestandskontos. */
  umbuchungText(b) {
    if (this.istKategorie || b.splits.length !== 2) return "Umbuchung";
    const hier = b.splits.find((s) => s.konto_id === this.konto.id);
    const dort = b.splits.find((s) => s.konto_id !== this.konto.id);
    if (!hier || !dort || !kontoNach(dort.konto_id)) return "Umbuchung";
    return `Umbuchung ${hier.betrag < 0 ? "→" : "←"} ${pfadVon(dort.konto_id)}`;
  }

  zeile(b, kompakt) {
    const gegen = gegensplits(b);
    // oberflaeche.md 7.2: Pfad; ohne kategorie_id „Gesplittet“, „Umbuchung“ oder der Pfad des einen Gegensplits
    const katText = b.kategorie_id ? pfadVon(b.kategorie_id)
      : (gegen.length > 1 ? "Gesplittet" : gegen.length === 0 ? this.umbuchungText(b) : pfadVon(gegen[0].konto_id));
    const vs = b.vorschlag ? this.vorschlagText(b.vorschlag) : null;
    const kat = h("div", { role: "gridcell", class: "zelle zelle-kategorie", "data-feld": "kategorie",
      "data-kategorie-id": b.kategorie_id ? String(b.kategorie_id) : "" },
    h("span", { class: "kat-text" + (vs ? " vorschlag-kategorie" : ""), title: vs ? `${katText} – ${vs.lang}` : katText }, katText));
    if (b.vorschlag) {
      // Sammelpaket (D-112): vorgeschlagene Kategorie, Quelle und Sicherheit je Zeile
      kat.append(h("span", { class: "vorschlag-marke", tid: "vorschlag-marke", title: vs.lang, "aria-label": vs.lang,
        "data-quelle": b.vorschlag.quelle, "data-sicherheit": b.vorschlag.sicherheit === null || b.vorschlag.sicherheit === undefined
          ? "" : String(b.vorschlag.sicherheit) }, vs.marke));
      // D-305: keine Knöpfe ✓/✗ in der Zeile; annehmen/ablehnen über a/A, Kontextmenü, Wischen, Einzelheiten
    }
    const empfName = b.empfaenger ? nameAnzeige(b.empfaenger.name) : "";
    const empf = h("div", { role: "gridcell", class: "zelle zelle-empfaenger", "data-feld": "empfaenger",
      "data-empfaenger-id": b.empfaenger ? String(b.empfaenger.id) : "" },
    this.herkunftMarke(b),
    empfName ? markiert(empfName, b.markierungen, "empfänger")
      : (kompakt ? h("span", { class: "ersatz" }, markiert(b.verwendungszweck, b.markierungen, "verwendungszweck")) : ""));
    const zweckZelle = h("div", { role: "gridcell", class: "zelle zelle-verwendungszweck", "data-feld": "verwendungszweck" },
      markiert(b.verwendungszweck, b.markierungen, "verwendungszweck"));
    const belegMarke = b.belege && b.belege.length ? h("button", { type: "button", class: "beleg-marke", tid: `beleg-marke-${b.id}`,
        "data-nicht-ziehen": "", "data-anzahl": String(b.belege.length), tabindex: "-1",
        title: b.belege.map((d) => d.dateiname).join("\n"), "aria-label": `${b.belege.length} Dokument(e) ansehen`,
        onclick: (e) => { e.stopPropagation(); betrachter(b.belege, 0, e.currentTarget); } },
      sym("klammer"), b.belege.length > 1 ? String(b.belege.length) : "") : null;
    // D-354: Kommentare links vor dem Verwendungszweck
    // D-356: genau ein Kommentar – Desktop als zweite Zeile unter dem Verwendungszweck, Handy mit Text vor dem Empfänger
    const kommentarMarke = this.kommentarMarke(b, kompakt);
    const zweiteZeile = !kompakt && kommentarMarke && (b.kommentare || []).length === 1;
    // mobil ist die Spalte Verwendungszweck ausgeblendet: Marken dann beim Empfänger
    const erstattungMarke = this.erstattungMarke(b);
    const { klammer, marke: ketteMarke } = ketteZeigen(this, b);   // D-377
    if (belegMarke || kommentarMarke || erstattungMarke || ketteMarke) {
      const zelle = kompakt ? empf : zweckZelle;
      // Text kürzen, Marken bleiben am Zellenrand sichtbar und anklickbar
      zelle.replaceChildren(...[zweiteZeile ? null : kommentarMarke, h("span", { class: "zelle-text" }, ...zelle.childNodes),
        ketteMarke, erstattungMarke, belegMarke, zweiteZeile ? kommentarMarke : null].filter(Boolean));
      zelle.classList.add("mit-marke");
      if (zweiteZeile) zelle.classList.add("mit-kommentarzeile");
    }
    const zeile = h("div", { role: "row", tid: `buchung-${b.id}`, class: "zeile", "aria-selected": "false",
      tabindex: "-1", "data-id": String(b.id), "data-status": b.status, "data-vorschlag": b.vorschlag ? "ja" : "nein" },
    klammer,
    datumEl("div", b.datum, { role: "gridcell", class: "zelle zelle-datum", "data-feld": "datum" }),
    empf,
    zweckZelle,
    kat,
    this.istKategorie ? kontoZelle(b) : null,
    h("div", { role: "gridcell", class: "zelle zelle-tags", "data-feld": "tags" },
      // D-262: Bestätigungs-Tags stehen hinter allen anderen, damit sie diese bei wenig Platz nicht verdrängen
      [...b.tags.filter((t) => !personVonTag(t.name)), ...b.tags.filter((t) => personVonTag(t.name))].map((t) => {
        const person = personVonTag(t.name);
        return h("span", { class: person ? "tag tag-person" : "tag", tid: "tag", "data-tag-id": String(t.id),
          "data-person": person, "data-farbe": personFarbe(person), title: person ? `Bestätigt von ${person}` : t.name }, t.name);
      }),
      b.verdacht ? h("span", { class: "tag tag-verdacht", tid: "verdacht", "data-grund": b.verdacht.grund,
        title: b.verdacht.text, "aria-label": b.verdacht.text }, "Verdächtig") : null),
    h("div", { role: "gridcell", class: "zelle zelle-status", "data-feld": "status" }, STATUS_TEXT[b.status] || b.status),
    this.zweiBetraege   // D-318: Kreditkonto mit Zahlung und Belastung, data-betrag wie angezeigt
      ? h("div", { role: "gridcell", class: "zelle zelle-betrag betrag zwei-betraege", "data-feld": "betrag",
        "data-betrag": String(b.betrag) }, betragTeile(b.betrag))
      : betragEl("div", b.betrag, { role: "gridcell", class: "zelle zelle-betrag", "data-feld": "betrag" }),
    // D-322: Stand nach dieser Buchung; fehlt er (noch nicht vom Server bestätigt), bleibt die Zelle leer
    typeof b.saldo === "number" || istVerdeckt(b.saldo) ? betragEl("div", b.saldo, { role: "gridcell", class: "zelle zelle-saldo", "data-feld": "saldo" })
      : h("div", { role: "gridcell", class: "zelle zelle-saldo", "data-feld": "saldo" }));
    const bestaetigtVon = b.tags.map((t) => personVonTag(t.name)).filter(Boolean);
    if (bestaetigtVon.length) zeile.dataset.bestaetigt = bestaetigtVon.join(" ");
    if (b.verdacht) zeile.dataset.verdacht = b.verdacht.grund;
    if (b.abgestimmt || b.status === "abgeglichen") zeile.dataset.gesperrt = "ja";
    const mark = markierung(b);
    if (mark) zeile.dataset.markierung = mark;
    const hinweise = [];
    if (this.mailBestaetigt.has(b.id)) {
      zeile.dataset.mail = "ja";
      hinweise.push(`durch Mail bestätigt: ${this.mailBestaetigt.get(b.id)}`);
    }
    if (hinweise.length) empf.title = [empfName, ...hinweise].filter(Boolean).join(" – ");
    this.zeilen.set(b.id, zeile);
    return zeile;
  }

  // ---------------------------------------------------------------- Spaltenbreiten (D-130)
  spaltenTrenner(feld, text) {
    const t = h("span", { class: "spalten-trenner", tid: `spalte-trenner-${feld}`, role: "separator",
      "aria-orientation": "vertical", "aria-label": `Breite der Spalte ${text}`, "data-nicht-ziehen": "", "data-spalte": feld, tabindex: "-1",
      "aria-valuemin": String(SPALTE_MIN), "aria-valuemax": String(SPALTE_MAX), "aria-valuenow": String(this.breiten[feld] || SPALTE_ERSATZ),
      title: "Ziehen ändert die Breite, Doppelklick passt sie an den Inhalt an" });
    t.addEventListener("click", (e) => e.stopPropagation());
    t.addEventListener("keydown", (e) => {   // D-370, Einstieg über `v b`
      if (e.ctrlKey || e.metaKey || e.altKey) return;
      const schritt = { ArrowLeft: -16, ArrowRight: 16 }[e.key];
      const weiter = { ArrowUp: -1, ArrowDown: 1 }[e.key];
      if (!schritt && !weiter && e.key !== "Enter") return;
      e.preventDefault();
      e.stopPropagation();
      if (weiter) { this.trennerFokus(weiter, t); return; }
      if (schritt) {
        this.breitenFestlegen();
        this.breiten[feld] = spalteBegrenzen(this.breiten[feld] + schritt);
        this.breitenAnwenden();
        spaltenSpeichern(this.spaltenVariante, this.breiten);
      } else this.spalteAnpassen([feld]);
      t.setAttribute("aria-valuenow", String(this.breiten[feld]));
    });
    t.addEventListener("dblclick", (e) => {
      e.preventDefault();
      e.stopPropagation();
      this.spalteAnpassen([feld]);
    });
    t.addEventListener("pointerdown", (e) => {
      if (e.button !== 0) return;
      e.preventDefault();
      e.stopPropagation();
      this.breitenFestlegen();
      const start = this.breiten[feld];
      const x0 = e.clientX;
      t.setPointerCapture(e.pointerId);
      t.classList.add("aktiv");
      const bewegen = (ev) => {
        this.breiten[feld] = spalteBegrenzen(start + ev.clientX - x0);
        this.breitenAnwenden();
      };
      const ende = () => {
        t.removeEventListener("pointermove", bewegen);
        t.removeEventListener("pointerup", ende);
        t.removeEventListener("pointercancel", ende);
        t.classList.remove("aktiv");
        spaltenSpeichern(this.spaltenVariante, this.breiten);
      };
      t.addEventListener("pointermove", bewegen);
      t.addEventListener("pointerup", ende);
      t.addEventListener("pointercancel", ende);
    });
    return t;
  }

  /** Fokus auf den Trenner der ersten Spalte bzw. *schritt* weiter als *von* (D-370). */
  trennerFokus(schritt, von) {
    const alle = [...this.liste.querySelectorAll(".liste-kopf .spalten-trenner")].filter((t) => t.getClientRects().length);
    if (!alle.length) { melde("hinweis", "In dieser Darstellung gibt es keine Spalten."); return; }
    const t = alle[von ? Math.max(0, Math.min(alle.length - 1, alle.indexOf(von) + schritt)) : 0];
    t.setAttribute("aria-valuenow", String(this.breiten[t.dataset.spalte] || Math.round(t.parentElement.getBoundingClientRect().width)));
    t.focus();
    t.scrollIntoView({ block: "nearest", inline: "nearest" });
  }

  /** Alle Spalten auf ihre aktuell gezeichnete Breite festlegen (vor dem ersten Ziehen oder Anpassen). */
  breitenFestlegen() {
    const kopf = this.liste.querySelector(".liste-kopf");
    for (const [feld] of this.spalten) {
      if (this.breiten[feld] || this.spaltenAus.has(feld)) continue;
      const z = kopf && kopf.querySelector(`.zelle-${feld}`);
      this.breiten[feld] = spalteBegrenzen(z ? z.getBoundingClientRect().width : SPALTE_ERSATZ);
    }
  }

  breitenAnwenden() {
    const breit = this.liste.dataset.kompakt !== "ja";
    const aus = breit ? this.spalten.filter(([f]) => this.spaltenAus.has(f)).map(([f]) => f) : [];
    const festgelegt = this.spalten.some(([f]) => this.breiten[f]);
    const eigen = breit && (festgelegt || aus.length > 0);
    this.liste.classList.toggle("spalten-eigen", breit && festgelegt);
    this.liste.classList.toggle("spalten-raster", eigen && !festgelegt);   // nur ausgeblendet: Raster füllt die Breite
    if (aus.length) this.liste.dataset.spaltenAus = aus.join(" "); else delete this.liste.dataset.spaltenAus;
    if (eigen) {
      // mit festgelegten Breiten alles in Pixeln (wie bisher); sonst das Raster aus app.css ohne die ausgeblendeten
      this.liste.style.setProperty("--spalten", this.spalten.filter(([f]) => !aus.includes(f))
        .map(([f]) => (this.breiten[f] ? `${this.breiten[f]}px` : (festgelegt ? `${SPALTE_ERSATZ}px` : SPALTEN_RASTER[f]))).join(" "));
    } else this.liste.style.removeProperty("--spalten");
    // D-322: Betrag klebt links neben der Spalte Summe am rechten Rand
    if (this.breiten.saldo && !aus.includes("saldo")) this.liste.style.setProperty("--saldo-breite", `${this.breiten.saldo}px`);
    else this.liste.style.removeProperty("--saldo-breite");
  }

  /** Spalte ein- oder ausblenden (D-224); mindestens eine bleibt sichtbar. */
  spalteUmschalten(feld) {
    if (this.spaltenAus.has(feld)) this.spaltenAus.delete(feld);
    else if (this.spaltenAus.size < this.spalten.length - 1) this.spaltenAus.add(feld);
    else return;
    spaltenAusSpeichern(this.spaltenVariante, this.spaltenAus);
    this.breitenAnwenden();
  }

  spaltenEintraege() {
    const letzte = this.spaltenAus.size >= this.spalten.length - 1;
    return this.spalten.map(([feld, text]) => {
      const an = !this.spaltenAus.has(feld);
      return { tid: `km-spalte-${feld}`, text: `${an ? "✓" : " "} ${text}`, aktiv: !(an && letzte), an,
        tun: () => this.spalteUmschalten(feld) };
    });
  }

  /** Doppelklick auf den Trenner (wie in Excel): Spalte so breit wie ihr breitester Inhalt (Kopf und geladene Zeilen). */
  spalteAnpassen(felder) {
    this.breitenFestlegen();
    const messer = h("div", { class: "spalten-messer", "aria-hidden": "true" });
    const klone = new Map();
    for (const feld of felder) {
      klone.set(feld, [...this.liste.querySelectorAll(`[role="row"] > .zelle-${feld}`)].map((z) => {
        const k = z.cloneNode(true);
        k.removeAttribute("data-testid");
        for (const x of k.querySelectorAll("[data-testid]")) x.removeAttribute("data-testid");
        messer.append(k);
        return k;
      }));
    }
    this.liste.append(messer);
    for (const [feld, liste] of klone) {
      const w = Math.max(0, ...liste.map((k) => k.getBoundingClientRect().width));
      if (w > 0) this.breiten[feld] = spalteBegrenzen(Math.ceil(w) + 2);
    }
    messer.remove();
    this.breitenAnwenden();
    spaltenSpeichern(this.spaltenVariante, this.breiten);
  }

  spaltenZuruecksetzen() {
    this.breiten = {};
    this.breitenAnwenden();
    spaltenSpeichern(this.spaltenVariante, this.breiten);
  }

  /** `v a` (D-370): dieselbe Auswahl wie im Kontextmenü des Spaltenkopfs. */
  spaltenMenue() {
    const kopf = this.liste.querySelector(".liste-kopf");
    if (!kopf || !kopf.getClientRects().length) { melde("hinweis", "In dieser Darstellung gibt es keine Spalten."); return; }
    const r = kopf.getBoundingClientRect();
    kontextmenue(Math.max(r.left, this.listenSpalte.getBoundingClientRect().left), r.bottom, this.spaltenEintraege(), this.zeilen.get(this.fokusId) || null);
  }

  kopfMenue(e) {
    e.preventDefault();
    kontextmenue(e.clientX, e.clientY, [
      { tid: "km-spalten-wahl", text: "Spalten ein- und ausblenden", kinder: this.spaltenEintraege() },
      { tid: "km-spalten-anpassen", text: "Alle Spalten an den Inhalt anpassen",
        tun: () => this.spalteAnpassen(this.spalten.map(([f]) => f).filter((f) => !this.spaltenAus.has(f))) },
      { tid: "km-spalten-zuruecksetzen", text: "Spaltenbreiten zurücksetzen", aktiv: this.spalten.some(([f]) => this.breiten[f]),
        tun: () => this.spaltenZuruecksetzen() },
    ], null);
  }

  auswahlZeigen() {
    const partner = kettePartner(this);   // D-377: Partner der Auswahl leuchten mit auf
    for (const [id, z] of this.zeilen) {
      z.toggleAttribute("data-kette-partner", partner.has(id));
      z.setAttribute("aria-selected", this.auswahl.has(id) ? "true" : "false");
      z.tabIndex = id === this.fokusId ? 0 : -1;
      z.toggleAttribute("data-markiert", id === this.fokusId);   // mobil sichtbar: die getippte Zeile (D-278)
    }
    if (!this.fokusId && this.zeilen.size) [...this.zeilen.values()][0].tabIndex = 0;
    const n = this.auswahl.size;
    this.auswahlEl.dataset.anzahl = String(n);
    this.auswahlEl.textContent = n ? `${n} ausgewählt` : "keine Auswahl";
    this.auswahlSummenZeigen();
    this.mehrfach.hidden = n === 0;
    this.auswahlModusZeigen(n);
    const mitVorschlag = this.eintraege.some((b) => this.auswahl.has(b.id) && b.vorschlag);
    for (const t of ["mehrfach-vorschlag-annehmen", "mehrfach-vorschlag-ablehnen"]) tid(t, this.mehrfach).disabled = !mitVorschlag;
  }

  /** Summen der markierten Buchungen: Ausgaben, Einnahmen und beides zusammen (D-231), aus Sicht dieses Blatts. */
  auswahlSummenZeigen() {
    let aus = 0;
    let ein = 0;
    let n = 0;
    for (const b of this.eintraege) {
      if (!this.auswahl.has(b.id)) continue;
      n += 1;
      const c = istVerdeckt(b.betrag) ? NaN : b.betrag || 0;
      if (c < 0) aus += c; else ein += c;
    }
    this.auswahlSummenEl.hidden = n === 0;
    const teile = n === 0 ? [] : [
      " · Ausgaben ", betragEl("span", aus, { tid: "auswahl-ausgaben" }),
      " · Einnahmen ", betragEl("span", ein, { tid: "auswahl-einnahmen" }),
      " · Summe ", betragEl("strong", aus + ein, { tid: "auswahl-summe" })];
    this.auswahlSummenEl.replaceChildren(...teile);
    if (this.auswahlKopfSummen) {
      this.auswahlKopfSummen.replaceChildren(...(n === 0 ? [] : [
        betragEl("span", aus, { tid: "auswahl-kopf-ausgaben" }), " / ", betragEl("span", ein, { tid: "auswahl-kopf-einnahmen" }),
        " = ", betragEl("strong", aus + ein, { tid: "auswahl-kopf-summe" })]));
    }
  }

  ids() { return this.eintraege.map((b) => b.id); }

  bereich(a, b) {
    // Reihenfolge wie angezeigt: gruppiert stehen die Buchungen nach Zeitraum, nicht in der Reihenfolge der Liste
    // (bei Sortierung nach Betrag oder Empfänger griff die Bereichsauswahl sonst quer durch die Zeiträume, D-233)
    const ids = this.sichtbareIds();
    let i = ids.indexOf(a);
    let j = ids.indexOf(b);
    if (i < 0) i = j;
    if (i > j) [i, j] = [j, i];
    return ids.slice(i, j + 1);
  }

  fokussieren(id, mitDom = true) {
    this.fokusId = id;
    if (mitDom && this.virtual) this.slotZeigen(id);
    this.auswahlZeigen();
    const z = this.zeilen.get(id);
    if (z && mitDom) {
      // nur senkrecht nachführen: eine Zeile ist breiter als die Liste, waagerecht bleibt die Lage (23.2)
      const links = this.listenSpalte ? this.listenSpalte.scrollLeft : 0;
      z.focus({ preventScroll: true });
      if (!this.virtual) {
        // D-288: unter dem klebenden Spaltenkopf anhalten, sonst liegt die oberste Buchung dahinter
        this.scrollBehaelter().style.scrollPaddingTop = this.kopfUeberstand() + "px";
        z.scrollIntoView({ block: "nearest" });
      }
      if (this.listenSpalte) this.listenSpalte.scrollLeft = links;
    }
    this.detailsZeichnen();
  }

  klick(id, e) {
    const strg = e.ctrlKey || e.metaKey;
    if (oberflaeche.istMobil() && !strg && !e.shiftKey) {
      // D-278: Tippen markiert nur diese Zeile (keine Auswahl, kein Fenster); der zweite Tipp kurz danach öffnet
      // die Einzelheiten. Im Auswahlmodus schaltet Tippen wie bisher die Auswahl der Zeile um.
      // D-281: nur ein Tipp auf ruhender Liste zählt; der zweite muss an derselben Stelle liegen. Sonst öffnete
      // schnelles Rollen mit wiederholtem Ansetzen die Einzelheiten.
      const jetzt = performance.now();
      const ruhig = jetzt - letztesRollen > TIPP_RUHE_MS;
      const t = this.letzterTipp;
      const doppelt = ruhig && !!t && t.id === id && jetzt - t.t < DOPPELTIPP_MS
        && Math.hypot(e.clientX - t.x, e.clientY - t.y) <= TIPP_ABSTAND;
      this.letzterTipp = doppelt || !ruhig ? null : { id, t: jetzt, x: e.clientX, y: e.clientY };
      if (this.auswahl.size > 0) {
        if (this.auswahl.has(id)) this.auswahl.delete(id); else this.auswahl.add(id);
        this.anker = id;
        this.fokussieren(id);
        return;
      }
      rollenEigenBis = jetzt + 150;
      this.fokussieren(id);
      if (doppelt) this.detailsOeffnen();
      return;
    }
    if (strg && e.shiftKey) {
      if (this.anker !== null) for (const x of this.bereich(this.anker, id)) this.auswahl.add(x);
      else { this.auswahl.add(id); this.anker = id; }
    } else if (strg) {
      if (this.auswahl.has(id)) this.auswahl.delete(id); else this.auswahl.add(id);
      this.anker = id;
    } else if (e.shiftKey && this.anker !== null) {
      this.auswahl = new Set(this.bereich(this.anker, id));
    } else {
      this.auswahl = new Set([id]);
      this.anker = id;
    }
    this.fokussieren(id);
  }

  taste(e) {
    const z = e.target.closest('[role="row"][data-id]');
    if (!z || e.target !== z) return;
    const id = Number(z.dataset.id);
    const ids = this.sichtbareIds();
    const i = ids.indexOf(id);
    const strg = e.ctrlKey || e.metaKey;
    const seite = Math.max(1, Math.floor((this.listenSpalte.clientHeight || 400) / (z.offsetHeight || 32)) - 1);
    const ziel = { ArrowDown: ids[i + 1], ArrowUp: ids[i - 1], Home: ids[0], End: ids[ids.length - 1],
      PageDown: ids[Math.min(ids.length - 1, i + seite)], PageUp: ids[Math.max(0, i - seite)] }[e.key];
    if (["ArrowDown", "ArrowUp", "Home", "End", "PageDown", "PageUp"].includes(e.key)) {
      e.preventDefault();
      if (ziel === undefined) return;
      if (strg && !e.shiftKey) { this.fokussieren(ziel); return; }
      if (e.shiftKey) {
        if (this.anker === null) this.anker = id;
        this.auswahl = new Set(this.bereich(this.anker, ziel));
      } else {
        this.auswahl = new Set([ziel]);
        this.anker = ziel;
      }
      this.fokussieren(ziel);
    } else if (e.key === " ") {
      e.preventDefault();
      if (this.auswahl.has(id)) this.auswahl.delete(id); else this.auswahl.add(id);
      this.anker = id;
      this.fokussieren(id);
    } else if (strg && (e.key === "a" || e.key === "A")) {
      e.preventDefault();
      this.auswahl = new Set(ids);
      this.auswahlZeigen();
    } else if (e.key === "F2") {
      e.preventDefault();
      this.bearbeiten(id, "verwendungszweck");
    } else if (e.key === "Delete") {
      e.preventDefault();
      if (!this.auswahl.size) { this.auswahl.add(id); this.auswahlZeigen(); }
      this.loeschen(z);
    } else if (e.key === "Enter") {
      e.preventDefault();
      this.fokussieren(id);
      this.detailsOeffnen();
    } else if ((e.key === "F10" && e.shiftKey) || e.key === "ContextMenu") {
      e.preventDefault();
      if (!this.auswahl.has(id)) { this.auswahl = new Set([id]); this.anker = id; }
      this.fokussieren(id);
      const [x, y] = menuePosition(null, z);
      this.menue(x, y, z, e.altKey);
    }
  }

  escape() {
    if (this.vortaste) { this.vortasteBeenden(); return true; }
    if (document.activeElement && document.activeElement.matches(".spalten-trenner")) { this.listeFokussieren(); return true; }
    // D-287: Esc in den Einzelheiten führt zurück ins Buchungsblatt
    const pe = this.panelEls && this.panelEls.details;
    if (pe && pe.el.contains(document.activeElement)) { this.listeFokussieren(); return true; }
    if (!this.auswahl.size) return false;
    this.auswahl.clear();
    this.auswahlZeigen();
    return true;
  }

  // ---------------------------------------------------------------- Ereignisse der Liste
  listeEreignisse() {
    const zeileVon = (t) => t && t.closest && t.closest('[role="row"][data-id]');
    this.liste.addEventListener("click", (e) => {
      if (e.target.closest("button, input, select, [data-testid=inline-editor]")) return;
      const z = zeileVon(e.target);
      if (z) this.klick(Number(z.dataset.id), e);
    });
    this.liste.addEventListener("keydown", (e) => this.taste(e));
    this.liste.addEventListener("contextmenu", (e) => {
      if (e.target.closest(".liste-kopf") && !oberflaeche.istMobil()) { this.kopfMenue(e); return; }
      const z = zeileVon(e.target);
      if (!z || e.target.closest("input, textarea")) return;
      e.preventDefault();
      // mobil (D-141): das vom Browser zur langen Berührung gemeldete Kontextmenü entfällt; sie startet die Auswahl
      if (oberflaeche.istMobil() && performance.now() - this.letzteBeruehrung < 2500) return;
      const id = Number(z.dataset.id);
      if (!this.auswahl.has(id)) { this.auswahl = new Set([id]); this.anker = id; }
      this.fokussieren(id);
      this.menue(e.clientX, e.clientY, z, e.altKey);
    });
    // Dateien aus dem Betriebssystem auf eine Zeile ziehen (D-123): gewählte Zeile → alle gewählten Buchungen
    ablageEinrichten(this.liste, (z) => {
      const id = Number(z.dataset.id);
      return this.auswahl.has(id) && this.auswahl.size > 1 ? this.auswahlIds() : [id];
    });
    // Drag and Drop auf eine Kategorie im Panel (10)
    ziehbar(this.liste, {
      quelle: (ev) => {
        const z = zeileVon(ev.target);
        return z && !ev.target.closest("[data-testid=inline-editor]") ? { id: Number(z.dataset.id), z } : null;
      },
      start: (q) => {
        if (!this.auswahl.has(q.id)) { this.auswahl = new Set([q.id]); this.anker = q.id; this.fokussieren(q.id); }
        q.ids = this.ids().filter((x) => this.auswahl.has(x));
      },
      text: (q) => (this.auswahl.size > 1 ? `${this.auswahl.size} Buchungen` : "1 Buchung"),
      ziel: (x, y) => (this.baumEl ? this.baumEl.buchungsZiel(x, y) : null),
      ablegen: (q, z) => this.kategorieSetzen(q.ids, z.kategorie_id),
    });
    // Gesten (16.4)
    langeBeruehrung(this.liste, (t) => zeileVon(t), (z, x, y) => {
      const id = Number(z.dataset.id);
      if (oberflaeche.istMobil()) {
        // D-282: nicht, wenn die Liste kurz vor oder während der Berührung gerollt ist (rollende Liste mit dem
        // Finger angehalten oder langsam geschoben) – sonst öffnete Rollen das Menü
        if (performance.now() - letztesRollen < LANG_MS + TIPP_RUHE_MS) return;
        // D-278: Kontextmenü als Blatt. Ohne Auswahlmodus gilt es nur dieser Zeile (es entsteht keine Auswahl);
        // im Auswahlmodus der Auswahl, zu der die Zeile dann gehört.
        try { if (navigator.vibrate) navigator.vibrate(12); } catch (e) { /* ohne Vibration */ }
        this.letzterTipp = null;
        if (this.auswahl.size > 0) { this.auswahl.add(id); this.anker = id; }
        this.fokussieren(id, false);
        this.menue(x, y, z, false, this.auswahl.size > 0 ? null : [id]);
        return;
      }
      if (!this.auswahl.has(id)) { this.auswahl = new Set([id]); this.anker = id; }
      this.fokussieren(id, false);
      this.menue(x, y, z);
    });
    let w = null;
    this.letzteBeruehrung = -Infinity;
    this.liste.addEventListener("touchstart", (e) => {
      this.letzteBeruehrung = performance.now();
      if (e.touches.length !== 1) { w = null; return; }
      const z = zeileVon(e.target);
      w = z ? { z, x: e.touches[0].clientX, y: e.touches[0].clientY, t: performance.now() } : null;
    }, { passive: true });
    this.liste.addEventListener("touchmove", (e) => {
      if (!w) return;
      w.ex = e.touches[0].clientX;
      w.ey = e.touches[0].clientY;
      // waagerechtes Wischen ist eine Geste, kein Scrollen (sonst verschluckt ein Nachlauf das nächste Tippen)
      const dx = Math.abs(w.ex - w.x);
      const dy = Math.abs(w.ey - w.y);
      if (w.richtung === undefined && (dx > 10 || dy > 10)) w.richtung = dx > dy ? "waagerecht" : "senkrecht";
      if (dx > 10 && dx > dy && e.cancelable) e.preventDefault();
      // mobil (D-141): die Zeile folgt dem Finger und zeigt, was beim Loslassen geschieht
      if (w.richtung === "waagerecht" && oberflaeche.istMobil()) this.wischZeigen(w.z, w.ex - w.x, dy);
    }, { passive: false });
    this.liste.addEventListener("touchcancel", () => { if (w) this.wischEnde(w.z); w = null; });
    this.liste.addEventListener("touchend", (e) => {
      if (!w || w.ex === undefined) { w = null; return; }
      const dx = w.ex - w.x;
      const dy = Math.abs(w.ey - w.y);
      const dt = performance.now() - w.t;
      const z = w.z;
      w = null;
      this.wischEnde(z);
      // mobil zeigt die Zeile den Zustand an: dort zählt nur der Weg, nicht die Dauer (D-141)
      if (Math.abs(dx) < WISCH_WEG || dy > WISCH_QUER || (dt > 1000 && !oberflaeche.istMobil())) return;
      const id = Number(z.dataset.id);
      if (dx > 0 && oberflaeche.istMobil()) {
        this.wischBestaetigen(id);                 // D-278: nach rechts bestätigt
      } else if (dx > 0) {
        if (this.auswahl.has(id)) this.auswahl.delete(id); else this.auswahl.add(id);
        this.anker = id;
        this.fokussieren(id, false);
      } else {
        const ids = this.auswahl.has(id) ? this.ids().filter((x) => this.auswahl.has(x)) : [id];
        this.kategorieWaehlen(ids, z);
      }
    });
  }

  /** Tags der gewählten Buchungen bearbeiten; die geladenen Zeilen liefern die vorhandenen Tags (D-216). */
  tagsDialog(ids, ausloeser) {
    // D-290: Hinzufügen und Entfernen aus dem Fenster wirken sofort im Blatt
    tagAuswahl(ids, ausloeser, (id) => { const b = this.eintraege.find((x) => x.id === id); return b ? b.tags : null; },
      (patch, ausfuehren, optionen) => this.sofort(ids, patch, ausfuehren, optionen));
  }

  // ---------------------------------------------------------------- Rückmeldung beim Wischen (D-141)
  /** Lage einer Zeile innerhalb der Listenspalte (für Hinweise über der Zeile). Über die sichtbare Lage gerechnet:
   *  `offsetTop` bezieht sich in langen Listen auf das Fenster des gezeichneten Ausschnitts (D-283). */
  zeilenLage(z) {
    const r = z.getBoundingClientRect();
    const s = this.listenSpalte.getBoundingClientRect();
    return { oben: r.top - s.top + this.listenSpalte.scrollTop - this.listenSpalte.clientTop, hoehe: r.height };
  }

  /** Die Zeile `id` steht nach `tun()` (mit Neuladen der Liste) an derselben Stelle des Bildschirms wie davor. */
  async ansichtHalten(id, tun) {
    const roller = this.scrollBehaelter();
    const z0 = this.zeilen.get(id);
    const oben = z0 && z0.isConnected ? z0.getBoundingClientRect().top : null;
    const stand = roller.scrollTop;
    const ergebnis = await tun();
    const bild = () => new Promise((r) => requestAnimationFrame(() => r()));
    for (let i = 0; i < 3; i++) {       // auch nach dem Nachmessen der Zeilenhöhen (hoehenPruefen) im nächsten Bild
      const z = this.zeilen.get(id);
      if (z && z.isConnected && oben !== null) roller.scrollTop += z.getBoundingClientRect().top - oben;
      else roller.scrollTop = stand;
      await bild();
    }
    return ergebnis;
  }

  wischZeigen(z, dx, dy) {
    if (dy > WISCH_QUER) { this.wischEnde(z); return; }
    if (!this.wischHinweis) {
      this.wischHinweis = h("div", { class: "wisch-hinweis", "aria-hidden": "true" },
        h("span", { class: "wisch-links" }), h("span", { class: "wisch-rechts" }, "Kategorie …"));
    }
    const hw = this.wischHinweis;
    if (hw.parentNode !== this.listenSpalte) this.listenSpalte.append(hw);
    const id = Number(z.dataset.id);
    const offen = this.wischZiele(id).length > 0;
    hw.firstChild.textContent = offen || !personLesen() ? "✓ Bestätigen" : "Schon bestätigt";
    hw.dataset.wirkung = offen ? "bestaetigen" : "keine";
    const lage = this.zeilenLage(z);
    hw.style.top = lage.oben + "px";
    hw.style.height = lage.hoehe + "px";
    hw.dataset.richtung = dx > 0 ? "rechts" : "links";
    hw.dataset.bereit = Math.abs(dx) >= WISCH_WEG && (dx < 0 || offen) ? "ja" : "nein";
    hw.hidden = false;
    z.classList.add("wischt");
    const weg = Math.sign(dx) * Math.min(Math.abs(dx), 160);
    z.style.transform = `translateX(${weg}px)`;
  }

  wischEnde(z) {
    if (this.wischHinweis) this.wischHinweis.hidden = true;
    if (!z || !z.classList.contains("wischt")) return;
    z.classList.remove("wischt");
    z.style.transform = "";
  }

  // ---------------------------------------------------------------- Bestätigen durch Wischen (mobil, D-278)
  /** Buchungen, die ein Wisch nach rechts auf dieser Zeile bestätigt: die Zeile bzw. die Auswahl, wenn sie darin
   *  liegt – jeweils ohne die, die für diese Person schon fertig bestätigt sind. */
  wischZiele(id) {
    const name = personLesen();
    if (!name) return [];
    const ids = this.auswahl.has(id) ? this.auswahlIds() : [id];
    return ids.filter((x) => {
      const b = this.eintraege.find((e) => e.id === x);
      return b && !(this.bestaetigt(b, name) && b.status !== "importiert" && b.status !== "vorlaeufig");
    });
  }

  async wischBestaetigen(id) {
    this.wischRueckEnde();
    if (!personLesen()) { melde("hinweis", ohnePersonText()); return; }
    const ids = this.wischZiele(id);
    if (!ids.length) return;                       // schon bestätigt: die Zeile federt nur zurück
    const vorher = stapelStand();
    if (!(await this.ansichtHalten(id, () => this.personMarkieren(ids, true)))) return;
    const nachher = stapelStand();
    if (nachher.hoehe > vorher.hoehe) this.wischRueckZeigen(id, nachher, nachher.hoehe - vorher.hoehe);
  }

  /** Über der Zeile für kurze Zeit „Bestätigt – Rückgängig“; ein Tipp nimmt genau diese Bestätigung zurück. */
  wischRueckZeigen(id, stand, schritte) {
    const z = this.zeilen.get(id);
    if (!z || !z.isConnected) return;
    const el = h("button", { type: "button", class: "wisch-rueck", tid: "wisch-rueckgaengig" },
      h("span", null, "✓ Bestätigt"), h("span", { class: "wisch-rueck-knopf" }, "Rückgängig"));
    const lage = this.zeilenLage(z);
    el.style.top = lage.oben + "px";
    el.style.height = lage.hoehe + "px";
    el.addEventListener("click", async () => {
      this.wischRueckEnde();
      // nur, wenn seither nichts anderes geändert wurde; sonst bleibt der Rückgängig-Knopf der Werkzeugleiste
      if (stapelStand().oben !== stand.oben) return;
      await this.ansichtHalten(id, async () => { for (let i = 0; i < schritte; i++) await rueckgaengig(); });
    });
    this.listenSpalte.append(el);
    this.wischRueck = { el, timer: setTimeout(() => this.wischRueckEnde(), WISCH_RUECK_MS) };
  }

  wischRueckEnde() {
    if (!this.wischRueck) return;
    clearTimeout(this.wischRueck.timer);
    this.wischRueck.el.remove();
    this.wischRueck = null;
  }

  // ---------------------------------------------------------------- Bestätigung durch eine Person (D-155, D-324)
  bestaetigt(b, name) { return !!(b && b.tags.some((t) => t.name === personTag(name))); }

  bestaetigenEintrag(ids) {
    const name = personLesen();
    if (!name || !ids.length) return null;
    const alle = ids.every((id) => this.bestaetigt(this.eintraege.find((x) => x.id === id), name));
    return { tid: "km-bestaetigen", kuerzel: "b", text: alle ? `Bestätigung von ${name} zurücknehmen` : `Als ${name} bestätigen`,
      tun: () => this.personMarkieren(ids, !alle) };
  }

  bestaetigungZeile(b) {
    if (!PERSONEN.length) return null;   // D-324: ohne Personen keine Bestätigung mit Namen
    const name = personLesen();
    const namen = b.tags.map((t) => personVonTag(t.name)).filter(Boolean);
    const hat = name && this.bestaetigt(b, name);
    return h("p", { class: "bestaetigung", tid: "buchung-bestaetigung" },
      namen.length ? ["Bestätigt von ", namen.join(" und "), ". "] : "Noch von niemandem bestätigt. ",
      name ? knopf(hat ? `Bestätigung von ${name} zurücknehmen` : `Als ${name} bestätigen`, {
        tid: "buchung-bestaetigen", class: "knopf knopf-klein",
        onclick: () => this.personMarkieren([b.id], !hat) }) : "Oben rechts wählen, wer du bist.");
  }

  /** D-260: Importierte Buchungen ohne Zuordnung (ein Split auf „Unkategorisiert“) lassen sich nicht bestätigen,
   *  ohne dass eine Kategorie oder ein Konto gewählt wird. Ergebnis: darf bestätigt werden? */
  ohneZuordnung(ids) {
    const unk = stamm.konten.find((k) => k.extern_id === UNKATEGORISIERT);
    if (!unk) return [];
    return ids.filter((id) => {
      const x = this.eintraege.find((e) => e.id === id);
      return x && x.status === "importiert" && x.splits.some((sp) => sp.konto_id === unk.id);
    });
  }

  async zuordnungFordern(ids) {
    const offen = this.ohneZuordnung(ids);
    if (!offen.length) return true;
    const kat = await kategorieAuswahl(offen.length === 1 ? "Zum Bestätigen: Kategorie oder Konto wählen"
      : `Zum Bestätigen: Kategorie oder Konto für ${offen.length} Buchungen wählen`,
    null, { konten: true, ohneKonto: this.istKategorie ? null : this.konto.id });
    if (!kat) { melde("hinweis", "Nicht bestätigt: Es fehlt eine Kategorie oder ein Konto."); return false; }
    await this.kategorieSetzen(offen, kat);
    if (this.ohneZuordnung(ids).length) return false;   // Zuordnung abgebrochen oder abgelehnt (gemeldet)
    return true;
  }

  /** D-300: Tag „Sonderposten“ (Name ohne Groß- und Kleinschreibung) – zählt in den Berichten nur auf Wunsch mit. */
  sonderpostenTag() { return stamm.tags.find((t) => t.name.toLowerCase() === SONDERPOSTEN.toLowerCase()) || null; }

  sonderpostenEintrag(ids) {
    const name = (this.sonderpostenTag() || { name: SONDERPOSTEN }).name;
    const alle = ids.length > 0 && ids.every((id) => {
      const b = this.eintraege.find((x) => x.id === id);
      return !!b && b.tags.some((t) => t.name.toLowerCase() === name.toLowerCase());
    });
    return { tid: "km-sonderposten", kuerzel: "p", text: alle ? "Sonderposten zurücknehmen" : "Als Sonderposten markieren",
      tun: () => this.sonderpostenMarkieren(ids, !alle) };
  }

  sonderpostenMarkieren(ids, hinzu) {
    if (!ids.length) return false;
    const vorhanden = this.sonderpostenTag();
    const name = vorhanden ? vorhanden.name : SONDERPOSTEN;
    const gleich = (t) => t.name.toLowerCase() === name.toLowerCase();
    return this.sofort(ids, (b) => {
      if (!hinzu) { b.tags = b.tags.filter((t) => !gleich(t)); return; }
      if (!b.tags.some(gleich)) b.tags = [...b.tags, { id: vorhanden ? vorhanden.id : 0, name }];
    }, async () => {
      const t = hinzu ? await tagHolen(name, (n) => stamm.tags.find((x) => x.name.toLowerCase() === n.toLowerCase())) : vorhanden;
      if (!t) return null;
      return api("POST", "/api/buchungen/mehrfach/tags", { buchung_ids: ids, hinzufuegen: hinzu ? [t.id] : [], entfernen: hinzu ? [] : [t.id] });
    }, { erfolg: hinzu ? (ids.length === 1 ? "Als Sonderposten markiert: zählt in den Berichten nicht mit." : `${ids.length} Buchungen als Sonderposten markiert.`)
      : "Sonderposten zurückgenommen." });
  }

  async personMarkieren(ids, hinzu) {
    const name = personLesen();
    if (!name) { melde("hinweis", ohnePersonText()); return false; }
    if (hinzu && !(await this.zuordnungFordern(ids))) return false;
    // vor dem Vorwegnehmen bestimmt: Importiert und Vorläufig werden durch die Bestätigung zu Bestätigt (D-159, D-257)
    const offen = !hinzu ? [] : this.unbestaetigte(ids).sort((a, c) => a - c);
    const tagName = personTag(name);
    // D-290: Tag und Status sofort zeigen (löst das Vorab-Zeigen nur des Status aus D-258 ab)
    return this.sofort(ids, (b) => {
      if (!hinzu) { b.tags = b.tags.filter((t) => t.name !== tagName); return; }
      this.personTagVorweg(b);
      if (offen.includes(b.id)) { b.status = "bestaetigt"; b.vorschlag = null; }
    }, async () => {
      const t = hinzu ? await tagHolen(tagName) : stamm.tags.find((x) => x.name === tagName);
      if (!t) return null;
      await api("POST", "/api/buchungen/mehrfach/tags", {
        buchung_ids: ids, hinzufuegen: hinzu ? [t.id] : [], entfernen: hinzu ? [] : [t.id] });
      if (offen.length) await api("POST", "/api/buchungen/mehrfach/aendern", { buchung_ids: offen, status: "bestaetigt" });
      return true;
    }, { erfolg: hinzu ? `Als ${name} bestätigt.` : `Bestätigung von ${name} zurückgenommen.` });
  }

  // ---------------------------------------------------------------- Tastaturkürzel (D-167)
  /** Taste außerhalb von Textfeldern und Dialogen; true, wenn sie hier eine Wirkung hatte. */
  kuerzel(e) {
    if (e.ctrlKey || e.metaKey || e.altKey) return false;
    if (document.activeElement && document.activeElement.closest(".baum, .kontextmenue")) return false;
    const vor = this.vortaste || "";
    if (vor) this.vortasteBeenden();
    if (!vor && VORTASTEN[e.key]) { this.vortasteStarten(e.key); return true; }
    const k = KUERZEL.find(([v, taste]) => v === vor && taste === e.key);
    if (!k) {
      if (vor && !["Shift", "CapsLock"].includes(e.key)) melde("hinweis", `„${vor} ${e.key}“ ist nicht belegt.`);
      if (vor && ["Shift", "CapsLock"].includes(e.key)) this.vortasteStarten(vor);   // Umschalt allein bricht nicht ab
      return !!vor;
    }
    Promise.resolve().then(() => k[3](this)).catch(() => { /* gemeldet */ });
    return true;
  }

  /** Kürzel Nummer i aus der Befehlspalette ausführen. */
  kuerzelAusfuehren(i) {
    const k = KUERZEL[i];
    if (k) Promise.resolve().then(() => k[3](this)).catch(() => { /* gemeldet */ });
  }

  // ---------------------------------------------------------------- Bereiche (D-287)
  /** Ziele der Vortaste w und von F6, in der Reihenfolge von F6: Taste, Text, Wirkung, Element des Bereichs. */
  bereiche() {
    return [
      { taste: "f", text: "Filter", tun: () => this.filterBereichFokus(), el: () => this.ausdruckFilterEl },
      // D-292: Kopf des Blatts (Buchung erfassen, Einstellungen)
      { taste: "a", text: "Aktionen", tun: () => kopfFokus(this.seite), el: () => this.seite.querySelector(".seiten-kopf") },
      { taste: "b", text: "Buchungsblatt", tun: () => this.listeFokussieren(), el: () => this.listenSpalte },
      { taste: "e", text: "Einzelheiten", tun: () => this.detailsFokussieren(), el: () => (this.panelEls && this.panelEls.details || {}).el },
    ];
  }

  /** Bedingungen der Kürzel für die Tastaturhilfe (D-292). */
  kuerzelHilfe() { return kontoKuerzel(this); }

  filterBereichFokus() {
    if (this.ausdruckEingabe) this.ausdruckEingabe.eingabe.focus();
    else this.filterFokus("bk-0-feld");
  }

  /** Fokus in die Einzelheiten: erstes Bedienelement, sonst der Inhalt selbst; klappt das Panel auf. */
  detailsFokussieren() {
    if (oberflaeche.istMobil()) { this.detailsOeffnen(); return; }
    const l = this.layout.panels.details;
    if (l.eingeklappt) { l.eingeklappt = false; this.layoutAnwenden(); }
    const pe = this.panelEls.details;
    if (!pe) return;
    const ziel = [...pe.inhalt.querySelectorAll(FOKUSSIERBAR)].find((el) => el.getClientRects().length);
    if (ziel) ziel.focus();
    else { pe.inhalt.tabIndex = -1; pe.inhalt.focus(); }
  }

  vortasteStarten(vor) {
    this.vortaste = vor;
    if (!this.vortasteEl) {
      this.vortasteEl = h("div", { class: "kuerzel-hinweis", tid: "kuerzel-hinweis", role: "status", "aria-live": "polite" });
    }
    const el = this.vortasteEl;
    el.dataset.vortaste = vor;
    el.replaceChildren(h("strong", null, `${VORTASTEN[vor]} (${vor}) – weiter mit:`),
      h("ul", null, KUERZEL.filter(([v]) => v === vor).map(([, taste, text]) => h("li", null, h("kbd", null, taste), " ", text))),
      h("span", { class: "klein" }, "Esc bricht ab"));
    document.body.append(el);
  }

  vortasteBeenden() {
    this.vortaste = "";
    if (this.vortasteEl) this.vortasteEl.remove();
  }

  /** Markierte Buchungen, sonst die mit dem Fokus (wird dann markiert). */
  mitZielen(wirkung) {
    if (!this.auswahl.size && this.fokusId !== null && this.eintraege.some((b) => b.id === this.fokusId)) {
      this.auswahl.add(this.fokusId);
      this.anker = this.fokusId;
      this.auswahlZeigen();
    }
    const ids = this.auswahlIds();
    if (!ids.length) { melde("hinweis", "Keine Buchung markiert."); return undefined; }
    const el = this.zeilen.get(this.fokusId) || this.zeilen.get(ids[0]) || this.liste;
    return wirkung(ids, el);
  }

  /** D-333: Konten der Ansicht (dieses Konto, mit Unterkonten samt Nachfahren). Ihr Split bleibt beim gemeinsamen
   *  Splitten fest – gleich ob Bestandskonto oder Kategorie. */
  sichtKonten() {
    const ids = new Set([this.konto.id]);
    if (this.mitUnterkonten) {
      let neu = true;
      while (neu) {
        neu = false;
        for (const k of stamm.konten) if (k.eltern_id && ids.has(k.eltern_id) && !ids.has(k.id)) { ids.add(k.id); neu = true; }
      }
    }
    return ids;
  }

  /** D-329, D-333: Grund, warum die markierten Buchungen nicht gemeinsam gesplittet werden können, sonst null. */
  splitHindernis(ids) {
    const bs = ids.map((id) => this.eintraege.find((b) => b.id === id)).filter(Boolean);
    if (bs.length < 2) return "Dafür mindestens zwei Buchungen markieren.";
    const sicht = this.sichtKonten();
    const eigen = bs.map((b) => b.splits.filter((x) => sicht.has(x.konto_id)));
    if (eigen.some((e) => e.length !== 1)) return "Mehrere Buchungen lassen sich nur gemeinsam splitten, wenn jede genau einen Split in diesem Konto hat.";
    if (eigen.some((e) => e[0].betrag !== eigen[0][0].betrag)) return "Mehrere Buchungen lassen sich nur gemeinsam splitten, wenn sie den gleichen Betrag haben.";
    if (bs.some((b) => b.status === "abgeglichen" || b.abgestimmt)) return "Abgeglichene oder abgestimmte Buchungen lassen sich nicht splitten.";
    return null;
  }

  splitten(ids, el) {
    if (ids.length === 1) return this.einzeln(ids, (b) => splitDialog(b, el));
    const grund = this.splitHindernis(ids);
    if (grund) { melde("hinweis", grund); return undefined; }
    const alle = ids.map((id) => this.eintraege.find((b) => b.id === id));
    const vorne = alle.find((b) => b.id === this.fokusId) || alle[0];
    return splitDialog(vorne, el, alle, { konto_id: this.konto.id, unterkonten: this.mitUnterkonten, ids: this.sichtKonten() });
  }

  /** D-330: Vorzeichen aller Splits der markierten Buchungen umkehren (eine Änderung). */
  vorzeichenUmkehren(ids) {
    return this.sofort(ids, (b) => {
      b.betrag = -b.betrag;
      b.splits = b.splits.map((x) => ({ ...x, betrag: -x.betrag }));
    }, () => api("POST", "/api/buchungen/mehrfach/vorzeichen", { buchung_ids: ids }),
    { erfolg: ids.length === 1 ? "Vorzeichen umgekehrt." : `Vorzeichen von ${ids.length} Buchungen umgekehrt.` });
  }

  einzeln(ids, wirkung) {
    if (ids.length !== 1) { melde("hinweis", "Dafür genau eine Buchung markieren."); return undefined; }
    return wirkung(this.eintraege.find((b) => b.id === ids[0]));
  }

  vorschlagTaste(ids, was) {
    const mit = ids.filter((id) => (this.eintraege.find((b) => b.id === id) || {}).vorschlag);
    if (!mit.length) { melde("hinweis", "Die markierten Buchungen haben keinen Vorschlag."); return undefined; }
    return this.vorschlag(null, ids, was);
  }

  /** Offener Verdacht, sonst bei genau zwei Buchungen ein neues Paar (D-165). */
  dubletteFuer(ids) {
    const verdacht = this.dublettenVerdacht(ids);
    const paar = ids.length === 2 && !verdacht ? {
      id: null, buchung_id: ids[0], kandidat_ids: [ids[1]], grund: "manuell", status: "offen", vorschlag: true,
    } : null;
    return verdacht || paar;
  }

  filterLeisteNeu() {
    const neu = this.filterAufbauen();
    neu.hidden = !this.filterSichtbar;
    this.filterLeiste.replaceWith(neu);
    this.filterLeiste = neu;
  }

  filterLeisteTaste() {
    this.filterUmschalten();
    if (this.filterSichtbar) this.filterFokus("bk-0-feld");
    else this.listeFokussieren();
  }

  filterFokus(testid) {
    if (!this.filterSichtbar) this.filterUmschalten();
    const el = tid(testid, this.filterLeiste);
    if (el) el.focus();
  }

  listeFokussieren() {
    const id = this.fokusId ?? this.sichtbareIds()[0];
    if (id !== undefined && id !== null) this.fokussieren(id);
    else this.liste.focus();
  }

  filterWieBuchung(testid) {
    const ids = this.auswahl.size ? this.auswahlIds() : (this.fokusId !== null ? [this.fokusId] : []);
    if (ids.length !== 1) { melde("hinweis", "Dafür genau eine Buchung markieren."); return undefined; }
    const b = this.eintraege.find((x) => x.id === ids[0]);
    const e = this.filterEintrag(b).kinder.find((k) => k.tid === testid);
    if (!e || e.aktiv === false) { melde("hinweis", "Die Buchung hat keinen Empfänger."); return undefined; }
    return e.tun();
  }

  sortierungWechseln(umkehren) {
    const sort = this.sortierung;
    const ab = sort.startsWith("-");
    const feld = sort.replace(/^-/, "");
    if (umkehren) return this.filterSetzen("sortierung", ab ? feld : "-" + feld);
    const felder = this.spalten.filter(([, , sortierbar]) => sortierbar).map(([f]) => f);
    const neu = felder[(felder.indexOf(feld) + 1) % felder.length];
    melde("hinweis", `Sortiert nach ${this.spalten.find(([f]) => f === neu)[1]}.`);
    return this.filterSetzen("sortierung", (ab ? "-" : "") + neu);
  }

  panelUmschalten(p) {
    if (oberflaeche.istMobil()) return;
    const l = this.layout.panels[p];
    l.eingeklappt = !l.eingeklappt;
    this.layoutAnwenden();
    if (p === "details" && !l.eingeklappt) this.detailsZeichnen();
  }

  // ---------------------------------------------------------------- Kontextmenü (8.2)
  auswahlIds() { return this.ids().filter((x) => this.auswahl.has(x)); }

  /** Filter aus der gewählten Buchung. Gleich ist derselbe Empfänger bzw. derselbe Text,
   * ähnlich ein gemeinsamer Namensanfang oder ein gemeinsames Wort (D-158). */
  filterEintrag(b) {
    const zweck = b ? b.verwendungszweck : "";
    const aehnlich = zweck
      ? { zweck_aehnlich: zweck, zweck_gleich: "", zweck_leer: "", verwendungszweck: "" }
      : { zweck_leer: "true", zweck_gleich: "", zweck_aehnlich: "", verwendungszweck: "" };
    // D-292: gleicher Betrag. `betrag` der Ausdruckssprache ist ohne Vorzeichen; das Vorzeichen steckt in `richtung`
    // (im Kontoblatt aus Sicht des angezeigten Kontos, ausdruecke.md 2.2).
    const cent = b ? Math.abs(b.betrag || 0) : 0;
    const euro = `${Math.floor(cent / 100)}.${String(cent % 100).padStart(2, "0")}`;
    // D-312: Richtung nach dem gespeicherten Betrag (Kreditkonto: Anzeige umgedreht)
    const richtung = !b ? "" : this.istUmbuchung(b) ? "umbuchung" : (b.betrag || 0) * this.vz < 0 ? "ausgabe" : "einnahme";
    const BETRAG_TEIL = /^(?:bet|betrag)\s*(?:==|!=|>=|<=|>|<)|^(?:dir|richtung)\s*(?:==|!=)/;
    return { tid: "km-filter", text: "Filter", aktiv: !!b, kinder: [
      { tid: "km-filter-empfaenger", kuerzel: "f e", text: "gleicher Empfänger", aktiv: !!(b && b.empfaenger),
        tun: () => this.ausdruckSetzen(this.mitTeil(/^(?:empf|empfänger|empfaenger)\s*==/, `empf == ${qText(b.empfaenger.name)}`)) },
      { tid: "km-filter-zweck", kuerzel: "f z", text: "Gleicher Verwendungszweck",
        tun: () => this.ausdruckSetzen(this.mitTeil(/^(?:vwz|verwendungszweck)\s*==/, `vwz == ${qText(zweck)}`)) },
      { tid: "km-filter-zweck-aehnlich", kuerzel: "f ⇧Z", text: "ähnlicher Verwendungszweck", tun: () => this.filterAnwenden(aehnlich) },
      { tid: "km-filter-empfaenger-aehnlich", kuerzel: "f ⇧E", text: "ähnlicher Empfänger", aktiv: !!(b && b.empfaenger),
        tun: () => this.filterAnwenden({ empfaenger_aehnlich: b.empfaenger.name, empfaenger_id: "", ohne_empfaenger: "" }) },
      { tid: "km-filter-betrag", kuerzel: "f b", text: "gleicher Betrag",
        tun: () => this.ausdruckSetzen(this.mitTeil(BETRAG_TEIL, `bet == ${euro} and dir == "${richtung}"`)) },
      { tid: "km-filter-betrag-absolut", kuerzel: "f ⇧B", text: "gleicher Betrag (ohne Vorzeichen)",
        tun: () => this.ausdruckSetzen(this.mitTeil(BETRAG_TEIL, `bet == ${euro}`)) },
    ] };
  }

  /** Alle Splits auf Bestandskonten: Richtung „umbuchung“ (ausdruecke.md 2.2). */
  istUmbuchung(b) {
    return (b.splits || []).length > 0 && b.splits.every((s) => BESTAND.has((kontoNach(s.konto_id) || {}).art));
  }

  async filterAnwenden(teil) {
    const neu = { ...this.filter };
    for (const [k, v] of Object.entries(teil)) {
      if (v === null || v === undefined || v === "") delete neu[k];
      else neu[k] = v;
    }
    this.filter = neu;
    this.seiten = 1;
    this.urlSchreiben();
    const leiste = this.filterAufbauen();   // bleibt eingeklappt; die Zusammenfassung nennt den Filter (D-195)
    leiste.hidden = !this.filterSichtbar;
    this.filterLeiste.replaceWith(leiste);
    this.filterLeiste = leiste;
    await this.ladenMitAuswahl();   // D-271: auch hier bleibt die Auswahl
  }

  /** Offener Dublettenverdacht: eine Buchung wie bisher, oder genau das gewählte Paar. */
  dublettenVerdacht(ids) {
    if (ids.length === 1) {
      const id = ids[0];
      return this.verdachte.find((v) => v.buchung_id === id || v.kandidat_ids.includes(id)) || null;
    }
    if (ids.length === 2) {
      return this.verdachte.find((v) => {
        const alle = [v.buchung_id, ...v.kandidat_ids];
        return alle.length === 2 && alle.includes(ids[0]) && alle.includes(ids[1]);
      }) || null;
    }
    return null;
  }

  /** Kontextmenü der Auswahl. Mit `nurIds` (mobil ohne Auswahlmodus, D-278) gilt es genau diesen Buchungen, ohne
   *  dass eine Auswahl entsteht; dann stehen „Einzelheiten“ und „Mehrfachauswahl“ vor den übrigen Einträgen. */
  menue(x, y, ausloeser, alt = false, nurIds = null) {
    const ids = nurIds || this.auswahlIds();
    const eine = ids.length === 1;
    const mitVorschlag = this.eintraege.some((b) => ids.includes(b.id) && b.vorschlag);
    const mobil = oberflaeche.istMobil();
    const dublette = this.dubletteFuer(ids);
    const b = eine ? this.eintraege.find((x2) => x2.id === ids[0]) : null;
    kontextmenue(x, y, [
      mobil && eine ? { tid: "km-details", text: "Einzelheiten", tun: () => { this.fokussieren(ids[0], false); this.detailsOeffnen(); } } : null,
      mobil && nurIds ? { tid: "km-auswahl", text: "Mehrfachauswahl", tun: () => this.auswahlStarten(ids[0]) } : null,
      { tid: "km-kategorie", kuerzel: "k", text: "Kategorie setzen…", tun: () => this.kategorieWaehlen(ids, ausloeser) },
      { tid: "km-tags", kuerzel: "t", text: "Tags…", tun: () => this.tagsDialog(ids, ausloeser) },
      { tid: "km-kommentar", kuerzel: "c", text: eine ? "Kommentare…" : "Kommentar…", tun: () => this.kommentarDialog(ids, ausloeser) },
      { tid: "km-verketten", kuerzel: "y", text: "Verketten", aktiv: verkettbar(this, ids), tun: () => verketten(this, ids) },   // D-377
      { tid: "km-kette-loesen", kuerzel: "⇧Y", text: "Aus der Kette lösen", aktiv: loesbar(this, ids), tun: () => ketteLoesen(this, ids) },
      { tid: "km-splitten", kuerzel: "x", text: "Splitten…", aktiv: eine || !this.splitHindernis(ids),
        tun: () => this.splitten(ids, ausloeser) },
      { tid: "km-dublette", kuerzel: "⇧X", text: "Als Dublette markieren…", aktiv: !!dublette,
        tun: () => { if (dublette) dubletteDialog(dublette, ausloeser); } },
      { tid: "km-vorschlag-annehmen", kuerzel: "a", text: "Vorschlag annehmen", aktiv: mitVorschlag, tun: () => this.vorschlag(null, ids, "annehmen") },
      { tid: "km-vorschlag-ablehnen", kuerzel: "⇧A", text: "Vorschlag ablehnen", aktiv: mitVorschlag, tun: () => this.vorschlag(null, ids, "ablehnen") },
      { tid: "km-bearbeiten", kuerzel: "F2", text: "Verwendungszweck bearbeiten", aktiv: eine, tun: () => this.bearbeiten(ids[0], "verwendungszweck") },
      { tid: "km-status", kuerzel: "s", text: "Status setzen…", tun: () => this.statusWaehlen(ids, ausloeser) },
      this.bestaetigenEintrag(ids),
      this.sonderpostenEintrag(ids),
      this.erstattungEintrag(ids, ausloeser),
      this.filterEintrag(b),
      { tid: "km-mehrfach", kuerzel: "e", text: "Bearbeiten…", tun: () => this.mehrfachDialog(ids, ausloeser) },
      this.nachweisMoeglich ? { tid: "km-nachweis", kuerzel: "v p", text: "Nachweis als PDF",
        tun: () => this.nachweisErstellen(ids) } : null,
      this.gegenbuchungEintrag(b, x, y, ausloeser),
      // Dokumente (D-123): an alle gewählten Buchungen
      { tid: "km-dokument-anhaengen", kuerzel: "m", text: "Dokument anhängen…", tun: () => dateiWaehlen(ids) },
      oberflaeche.istMobil() ? { tid: "km-dokument-foto", text: "Foto aufnehmen…", tun: () => dateiWaehlen(ids, { kamera: true }) } : null,
      mitMail() ? { tid: "km-dokument-mail", kuerzel: "⇧M", text: "E-Mail anhängen…", tun: () => mailDialog(ids, ausloeser) } : null,
      { tid: "km-dokument-paperless", kuerzel: "l", text: "Aus Paperless wählen…", tun: () => this.ausPaperless(ids, ausloeser) },
      { tid: "km-paperless-abgleich", kuerzel: "⇧L", text: "Mit Paperless abgleichen…", tun: () => abgleichDialog(ids, ausloeser) },   // D-380
      { tid: "km-dokumente-ansehen", kuerzel: "i", text: "Dokumente ansehen", aktiv: !!(b && b.belege && b.belege.length),
        tun: () => betrachter(b.belege, 0, ausloeser) },
      // Verschieben nur mit gehaltener Alt-Taste, auf dem Handy im Menü (D-160)
      ...(!this.istKategorie && (alt || oberflaeche.istMobil()) ? [{ tid: "km-verschieben", kuerzel: "⇧K",
        text: "Auf anderes Konto verschieben…", tun: () => this.verschiebenDialog(ids, ausloeser) }] : []),
      // D-330: Vorzeichen umkehren, wie Verschieben nur im erweiterten Menü (Alt) und auf dem Handy
      ...(alt || oberflaeche.istMobil() ? [{ tid: "km-vorzeichen", kuerzel: "⇧V", text: "Vorzeichen umkehren",
        tun: () => this.vorzeichenUmkehren(ids) }] : []),
      { tid: "km-teilen", kuerzel: "z", text: "Teilen…", aktiv: eine, tun: () => this.teilen(b, ausloeser) },
      { tid: "km-loeschen", kuerzel: "Entf", text: "Löschen…", tun: () => this.loeschen(ausloeser, ids) },
    ].filter(Boolean), ausloeser);
  }

  ausPaperless(ids, ausloeser) {
    const b = ids.length === 1 ? this.eintraege.find((x) => x.id === ids[0]) : null;
    return paperlessDialog(ids, ausloeser, b && b.empfaenger ? b.empfaenger.name : "");
  }

  // ---------------------------------------------------------------- Teilen (D-304, Gestaltung D-306)
  /** Kurztext einer Buchung zum Teilen (teilen.js), zuletzt der Link auf dieses Kontoblatt mit der Buchung als Sprungziel. */
  teilenText(b) {
    const gegen = gegensplits(b);
    const umbuchung = !b.kategorie_id && gegen.length === 0;
    const kat = b.kategorie_id ? pfadVon(b.kategorie_id)
      : (gegen.length > 1 ? `Gesplittet (${gegen.length})` : umbuchung ? this.umbuchungText(b) : pfadVon(gegen[0].konto_id));
    // Kategorieansicht: Betrag und Name aus Sicht des Bestandskontos (wie die Bank ihn zeigt)
    const bestand = b.splits.filter((s) => { const k = kontoNach(s.konto_id); return k && BESTAND.has(k.art); });
    const ausBestand = this.istKategorie && bestand.length > 0;
    const betrag = ausBestand ? bestand.reduce((n, s) => n + s.betrag, 0) : b.betrag;
    const roh = ausBestand ? betrag : b.betrag * this.vz;   // D-312: Art nach dem gespeicherten Vorzeichen
    const konto = ausBestand ? [...new Set(bestand.map((s) => pfadVon(s.konto_id)))].join(", ") : this.konto.name;
    return teilenText({
      empfaenger: b.empfaenger && b.empfaenger.name, betrag, datum: b.datum, konto, kategorie: kat,
      art: umbuchung ? "umbuchung" : roh < 0 ? "ausgabe" : "einnahme",
      tags: (b.tags || []).map((t) => t.name), zweck: b.verwendungszweck,
      link: `${location.origin}/konten/${this.konto.id}?buchung=${b.id}`,
    });
  }

  /** Über die Teilen-Funktion des Geräts (z. B. WhatsApp); ohne sie in die Zwischenablage, sonst zum Kopieren. */
  async teilen(b, ausloeser) {
    if (!b) return;
    const text = this.teilenText(b);
    if (navigator.share) {
      try { await navigator.share({ text }); return; }
      catch (e) { if (e && e.name === "AbortError") return; }   // abgebrochen: nichts weiter
    }
    try {
      await navigator.clipboard.writeText(text);
      melde("erfolg", "Kurztext und Link in die Zwischenablage kopiert.");
      return;
    } catch (e) { /* ohne Zwischenablage: zum Kopieren zeigen */ }
    dialog("teilen-dialog", "Buchung teilen", (inhalt, d) => {
      const feldEl = h("textarea", { tid: "teilen-text", rows: "11", readonly: true }, text);
      inhalt.append(feldEl, knopfLeiste(knopf("Schließen", { tid: "teilen-schliessen", onclick: () => d.schliessen(null) })));
      setTimeout(() => feldEl.select(), 0);
    }, { ausloeser });
  }

  // ---------------------------------------------------------------- Gehe zur Gegenbuchung (D-119)
  /** Konten der übrigen Splits einer Buchung (ohne dieses Konto), in Split-Reihenfolge, ohne Doppelte. */
  gegenkonten(b) {
    const ids = [];
    for (const sp of (b && b.splits) || []) {
      if (sp.konto_id !== this.konto.id && !ids.includes(sp.konto_id)) ids.push(sp.konto_id);
    }
    return ids;
  }

  gegenbuchungEintrag(b, x, y, ausloeser) {
    const ziele = this.gegenkonten(b);
    const mehrere = ziele.length > 1;
    return { tid: "km-gegenbuchung", kuerzel: "g", text: mehrere ? "Gehe zur Gegenbuchung…" : "Gehe zur Gegenbuchung",
      aktiv: ziele.length > 0, tun: () => {
        if (!mehrere) return oberflaeche.zurBuchung(ziele[0], b.id);
        // mehrere Gegenseiten: Auswahl als Untermenü an derselben Stelle
        return kontextmenue(x, y, ziele.map((k) => ({ tid: `km-gegenbuchung-${k}`, text: pfadVon(k) || `Konto ${k}`,
          tun: () => oberflaeche.zurBuchung(k, b.id) })), ausloeser);
      } };
  }

  /** Buchung in dieser Ansicht zeigen: weitere Seiten laden, nötigenfalls Filter zurücksetzen, dann markieren. */
  async buchungZeigen(id) {
    const da = () => this.eintraege.some((b) => b.id === id);
    const nachladen = async () => {
      while (!da() && this.eintraege.length < this.gesamt) { this.seiten += 1; await this.laden(); }
    };
    await nachladen();
    if (!da() && this.filterAnzahl() > 0) {
      this.filter = this.filter.sortierung ? { sortierung: this.filter.sortierung } : {};
      // auch das Ausdrucksfeld leeren: sonst setzt dessen nächste Prüfung den alten Filter wieder (D-274)
      this.ausBaukasten = false;
      if (this.ausdruckEingabe) this.ausdruckEingabe.wert = "";
      this.seiten = 1;
      this.urlSchreiben();
      const leiste = this.filterAufbauen();
      this.filterLeiste.replaceWith(leiste);
      this.filterLeiste = leiste;
      await this.laden();
      await nachladen();
      if (da()) melde("hinweis", "Filter zurückgesetzt, damit die Buchung sichtbar ist.");
    }
    if (!da()) { melde("fehler", "Die Buchung ist in dieser Ansicht nicht enthalten."); return; }
    this.sprungMarkieren(id);
  }

  /**
   * Sprungziel (D-118, Gegenbuchung, Berichte): wählen, fokussieren, in die Mitte rollen und kurz hervorheben. Mitte
   * statt „nearest“, weil am Rand sonst die Mehrfachleiste (mobil unten fest) die Zeile verdecken kann (D-129).
   */
  sprungMarkieren(id) {
    // D-281: mobil beginnt der Auswahlmodus nur über „Mehrfachauswahl“ im Kontextmenü; das Ziel wird dort markiert
    if (!oberflaeche.istMobil()) this.auswahl = new Set([id]);
    this.anker = id;
    if (this.virtual) this.slotZeigen(id, "center");
    this.fokussieren(id);
    const z = this.zeilen.get(id);
    if (!z) return;
    const links = this.listenSpalte ? this.listenSpalte.scrollLeft : 0;
    if (!this.virtual) this.mittigRollen(z);
    if (this.listenSpalte) this.listenSpalte.scrollLeft = links;
    this.mittigHalten(id);
    z.classList.add("sprung-ziel");
    setTimeout(() => z.classList.remove("sprung-ziel"), 2000);
  }

  // ---------------------------------------------------------------- Erstattungen (D-359)
  /** ↩ an einer Ausgabe, deren Geld zurückkommen soll; Klick öffnet die Erstattung. Bei mehreren zählt die dringendste. */
  erstattungMarke(b) {
    const es = b.erstattungen || [];
    if (!es.length) return null;
    const e = ["ueberfaellig", "offen", "erstattet"].map((s) => es.find((x) => x.stand === s)).find(Boolean);
    const text = es.map((x) => x.text).join("\n");
    return h("button", { type: "button", class: "erstattung-marke", tid: `erstattung-marke-${b.id}`, "data-stand": e.stand,
      "data-nicht-ziehen": "", tabindex: "-1", title: text, "aria-label": text,
      onclick: (ev) => { ev.stopPropagation(); oberflaeche.gehe(`/erwartet?id=${e.id}`); } }, sym("zurueck"), e.stand === "erstattet" ? "✓" : "");
  }

  erstattungAbschnitt(b) {
    if (!b.erstattungen) return null;
    return h("section", { class: "dk-abschnitt", tid: "dk-erstattungen" },
      h("div", { class: "details-feld dk-block" }, h("span", { class: "details-name" }, "Erstattung"),
        b.erstattungen.map((e) => h("a", { class: "details-wert", href: `/erwartet?id=${e.id}`, "data-stand": e.stand }, e.text))));
  }

  /** Betrag einer Ausgabe aus Sicht des Bankkontos (negativ); null, wenn sie keine Ausgabe genau eines Bankkontos ist. */
  auslageBetrag(b) {
    const bank = (b.splits || []).filter((s) => { const k = kontoNach(s.konto_id); return !!k && BESTAND.has(k.art); });
    return bank.length === 1 && bank[0].betrag < 0 ? bank[0].betrag : null;
  }

  erstattungEintrag(ids, ausloeser) {
    const buchungen = ids.map((id) => this.eintraege.find((b) => b.id === id));
    const betraege = buchungen.map((b) => (b ? this.auslageBetrag(b) : null));
    const geht = ids.length > 0 && betraege.every((x) => x !== null);
    return { tid: "km-erstattung", kuerzel: "r", text: "Erstattung erwarten…", aktiv: geht, tun: () => {
      const gegen = new Set(buchungen.map((b) => {
        const andere = b.splits.filter((s) => { const k = kontoNach(s.konto_id); return !!k && (k.art === "aufwand" || k.art === "ertrag"); });
        return andere.length === 1 ? andere[0].konto_id : null;
      }));
      const [kategorie] = gegen;
      zahlungDialog(null, ausloeser, { auslagen: { ids, summe: -betraege.reduce((x, y) => x + y, 0),
        kategorie: gegen.size === 1 ? kategorie : null } });
    } };
  }

  // ---------------------------------------------------------------- Kommentare (D-354)
  /** 💬 vor dem Verwendungszweck: Zeigen nennt alle Kommentare, ein Klick öffnet sie. Bei genau einem Kommentar
   *  steht dessen Text (erste Zeile, gekürzt) in der Marke, ab zwei die Anzahl (D-356). Auf dem Desktop steht die
   *  Marke mit Text dann als zweite Zeile unter dem Verwendungszweck (`kommentar-zeile`). */
  kommentarMarke(b, kompakt = false) {
    const ks = b.kommentare || [];
    if (!ks.length) return null;
    const vorschau = ks.length === 1
      ? h("span", { class: "kommentar-vorschau", tid: `kommentar-vorschau-${b.id}` }, ks[0].text.split("\n")[0].trim())
      : null;
    return h("button", { type: "button", class: vorschau && !kompakt ? "kommentar-marke kommentar-zeile" : "kommentar-marke",
      tid: `kommentar-marke-${b.id}`, "data-nicht-ziehen": "",
      "data-anzahl": String(ks.length), tabindex: "-1", title: ks.map(kommentarKurz).join("\n\n"),
      "aria-label": ks.length === 1 ? "1 Kommentar ansehen" : `${ks.length} Kommentare ansehen`,
      onclick: (e) => { e.stopPropagation(); this.kommentarDialog([b.id], e.currentTarget); } },
    sym("kommentar"), ks.length > 1 ? h("span", { class: "kommentar-anzahl" }, String(ks.length)) : vorschau);
  }

  /** Abschnitt „Kommentare“ der Einzelheiten. */
  kommentarAbschnitt(b) {
    const ks = b.kommentare || [];
    return h("section", { class: "dk-abschnitt", tid: "dk-kommentare" },
      h("div", { class: "details-feld dk-block", "data-feld": "kommentare" },
        h("span", { class: "details-name" }, "Kommentare"),
        ks.length ? null : h("span", { class: "details-wert leer" }, "keine"),
        this.stift("kommentare", "Kommentar schreiben", (el) => this.kommentarDialog([b.id], el), false)),
      ks.length ? h("ul", { class: "kommentar-liste" }, ks.map((k) => kommentarAnzeige(k))) : null);
  }

  /** Kommentare lesen, schreiben, ändern und entfernen. Bei mehreren Buchungen bekommt jede denselben neuen
   *  Kommentar; vorhandene stehen dann nicht im Fenster. */
  kommentarDialog(ids, ausloeser) {
    if (!ids.length) return;
    const sortiert = ids.slice().sort((a, b) => a - b);
    const b = sortiert.length === 1 ? this.eintraege.find((x) => x.id === sortiert[0]) : null;
    const person = PERSONEN.length ? personLesen() : "";
    const vorhanden = (b && b.kommentare) || [];
    dialog("kommentar-dialog", b ? "Kommentare" : `Kommentar an ${sortiert.length} Buchungen`, (inhalt, d) => {
      const text = h("textarea", { tid: "kommentar-text", class: "kommentar-eingabe", rows: "3", maxlength: "10000",
        "aria-label": "Neuer Kommentar", placeholder: "Kommentar schreiben …" });
      const speichern = knopf(vorhanden.length ? "Hinzufügen" : "Speichern",
        { tid: "kommentar-speichern", class: "knopf knopf-haupt", disabled: true });
      const pruefen = () => { speichern.disabled = !text.value.trim() || (PERSONEN.length > 0 && !person); };
      text.addEventListener("input", pruefen);
      text.addEventListener("keydown", (e) => {
        if (e.key === "Enter" && (e.ctrlKey || e.metaKey)) { e.preventDefault(); speichern.click(); }
      });
      speichern.addEventListener("click", () => {
        pruefen();
        if (speichern.disabled) return;
        d.schliessen(true);
        this.kommentarAnlegen(sortiert, text.value.trim(), person);
      });
      const liste = vorhanden.length ? h("ul", { class: "kommentar-liste", tid: "kommentar-liste" },
        vorhanden.map((k) => this.kommentarEintrag(b, k, d))) : null;
      inhalt.append(...[liste,
        PERSONEN.length && !person ? h("p", { class: "hinweis", tid: "kommentar-ohne-person" }, ohnePersonText()) : null,
        text, knopfLeiste(speichern, knopf("Schließen", { tid: "kommentar-abbrechen", onclick: () => d.schliessen(null) }))]
        .filter(Boolean));
    }, { ausloeser, fokus: (box) => tid("kommentar-text", box) });
  }

  /** Ein Kommentar im Fenster, mit Bearbeiten und Löschen. */
  kommentarEintrag(b, k, d) {
    const li = kommentarAnzeige(k);
    const aendern = knopf("Bearbeiten", { tid: `kommentar-bearbeiten-${k.id}`, class: "knopf-flach klein" });
    const loeschen = knopf("Löschen", { tid: `kommentar-loeschen-${k.id}`, class: "knopf-flach klein" });
    aendern.addEventListener("click", () => {
      const feld = h("textarea", { tid: `kommentar-aendern-text-${k.id}`, class: "kommentar-eingabe", rows: "3",
        maxlength: "10000", "aria-label": "Kommentar ändern" });
      feld.value = k.text;
      const ok = knopf("Speichern", { tid: `kommentar-aendern-speichern-${k.id}`, class: "knopf knopf-haupt" });
      const fertig = () => {
        const neu = feld.value.trim();
        if (!neu) { feld.focus(); return; }
        d.schliessen(true);
        if (neu === k.text) return;
        this.sofort([b.id], (x) => {
          x.kommentare = (x.kommentare || []).map((y) => (y.id === k.id ? { ...y, text: neu, geaendert_am: y.erstellt_am } : y));
        }, () => api("PATCH", `/api/kommentare/${k.id}`, { text: neu }), { erfolg: "Kommentar geändert." });
      };
      ok.addEventListener("click", fertig);
      feld.addEventListener("keydown", (e) => {
        if (e.key === "Enter" && (e.ctrlKey || e.metaKey)) { e.preventDefault(); fertig(); }
      });
      li.querySelector(".kommentar-inhalt").replaceWith(feld, knopfLeiste(ok));
      werkzeug.remove();
      feld.focus();
    });
    loeschen.addEventListener("click", () => {
      d.schliessen(true);
      this.sofort([b.id], (x) => {
        const rest = (x.kommentare || []).filter((y) => y.id !== k.id);
        if (rest.length) x.kommentare = rest; else delete x.kommentare;
      }, () => api("DELETE", `/api/kommentare/${k.id}`), { erfolg: "Kommentar gelöscht." });
    });
    const werkzeug = h("span", { class: "kommentar-werkzeug" }, aendern, loeschen);
    li.querySelector(".kommentar-kopf").append(werkzeug);
    return li;
  }

  kommentarAnlegen(ids, text, person) {
    const k = person ? { text, person } : { text };
    const jetzt = new Date().toISOString();
    this.sofort(ids, (b) => {
      b.kommentare = [...(b.kommentare || []), { id: 0, buchung_id: b.id, person, text, erstellt_am: jetzt, geaendert_am: null }];
    }, () => (ids.length === 1 ? api("POST", `/api/buchungen/${ids[0]}/kommentare`, k)
      : api("POST", "/api/buchungen/mehrfach/kommentar", { buchung_ids: ids, ...k })),
    { erfolg: ids.length === 1 ? "Kommentar gespeichert." : `Kommentar an ${ids.length} Buchungen gespeichert.` });
  }

  // ---------------------------------------------------------------- Mehrfachbearbeitung (7.5)
  mehrfachAufbauen() {
    const k = (testid, text, tun) => knopf(text, { tid: testid, onclick: (e) => tun(e.currentTarget) });
    return h("div", { class: "mehrfach-leiste", tid: "mehrfach-leiste", role: "toolbar", "aria-label": "Auswahl bearbeiten",
      hidden: true },
    k("mehrfach-kategorie", "Kategorie…", (el) => this.kategorieWaehlen(this.auswahlIds(), el)),
    k("mehrfach-tags", "Tags…", (el) => this.tagsDialog(this.auswahlIds(), el)),
    k("mehrfach-kommentar", "Kommentar…", (el) => this.kommentarDialog(this.auswahlIds(), el)),   // D-354
    k("mehrfach-status", "Status…", (el) => this.statusWaehlen(this.auswahlIds(), el)),
    k("mehrfach-bearbeiten", "Bearbeiten…", (el) => this.mehrfachDialog(this.auswahlIds(), el)),
    k("mehrfach-splitten", "Splitten…", (el) => this.splitten(this.auswahlIds(), el)),   // D-329
    k("mehrfach-verketten", "Verketten", () => verketten(this, this.auswahlIds())),   // D-377
    k("mehrfach-vorschlag-annehmen", "Vorschläge annehmen", () => this.vorschlag(null, this.auswahlIds(), "annehmen")),
    k("mehrfach-vorschlag-ablehnen", "Vorschläge ablehnen", () => this.vorschlag(null, this.auswahlIds(), "ablehnen")),
    this.istKategorie ? null : knopf("Verschieben…", { tid: "mehrfach-verschieben", class: "knopf nur-mobil",
      onclick: (e) => this.verschiebenDialog(this.auswahlIds(), e.currentTarget) }),
    k("mehrfach-loeschen", "Löschen…", (el) => this.loeschen(el)),
    k("auswahl-aufheben", "Auswahl aufheben", () => { this.auswahl.clear(); this.auswahlZeigen(); }),
    // mobil (D-141): alle übrigen Aktionen über das Kontextmenü der Auswahl
    knopf("Mehr", { tid: "mehrfach-mehr", class: "knopf nur-mobil", "aria-haspopup": "menu",
      onclick: (e) => { const el = e.currentTarget; const [x, y] = menuePosition(null, el); this.menue(x, y, el); } }));
  }

  // ---------------------------------------------------------------- Auswahlmodus mobil (D-141)
  auswahlKopfAufbauen() {
    this.auswahlKopfText = h("span", { class: "auswahl-kopf-text", tid: "auswahl-kopf-anzahl", "aria-live": "polite" });
    this.auswahlKopfSummen = h("span", { class: "auswahl-kopf-summen klein", tid: "auswahl-kopf-summen" });
    return h("div", { class: "auswahl-kopf", tid: "auswahl-kopf", role: "toolbar", "aria-label": "Auswahlmodus", hidden: true },
      h("button", { type: "button", class: "knopf-flach auswahl-beenden", tid: "auswahl-beenden", "aria-label": "Auswahl beenden",
        onclick: () => { this.auswahl.clear(); this.auswahlZeigen(); } }, "✕"),
      this.auswahlKopfText, this.auswahlKopfSummen,
      knopf("Alle", { tid: "auswahl-alle", class: "knopf knopf-flach", "aria-label": "Alle geladenen Buchungen auswählen",
        onclick: () => { this.auswahl = new Set(this.ids()); this.auswahlZeigen(); } }));
  }

  /** Auswahlmodus (mobil) mit dieser Zeile beginnen; Einstieg ist „Mehrfachauswahl“ im Kontextmenü (D-278). */
  auswahlStarten(id) {
    this.auswahl.add(id);
    this.anker = id;
    this.fokussieren(id, false);
  }

  /** Mobil sichtbarer Auswahlmodus: Häkchen an den Zeilen, Kopfleiste mit Anzahl; Zurück-Taste beendet ihn. */
  auswahlModusZeigen(n) {
    const an = oberflaeche.istMobil() && n > 0;
    if (this.liste.dataset.auswahlmodus !== undefined || an) this.liste.dataset.auswahlmodus = an ? "ja" : "nein";
    if (this.auswahlKopf) {
      if (an) {
        // direkt unter der Kopfzeile der App (Rückgängig bleibt erreichbar), über dem Seitenkopf
        this.auswahlKopf.style.top = Math.max(0, tid("app-kopf").getBoundingClientRect().bottom) + "px";
      }
      this.auswahlKopf.hidden = !an;
      this.auswahlKopfText.textContent = n === 1 ? "1 ausgewählt" : `${n} ausgewählt`;
    }
    if (an && !this.zurueckEintrag) {
      try { history.pushState({ kontorAuswahl: true }, "", location.href); this.zurueckEintrag = true; } catch (e) { /* ohne */ }
    } else if (!an && this.zurueckEintrag) {
      this.zurueckEintrag = false;
      if (history.state && history.state.kontorAuswahl) { this.zurueckIgnorieren = true; history.back(); }
    }
  }

  /** Zurück-Taste (popstate): true, wenn sie hier verbraucht wurde (Auswahl beendet). */
  zurueck() {
    if (this.zurueckIgnorieren) { this.zurueckIgnorieren = false; return true; }
    if (!this.zurueckEintrag) return false;
    this.zurueckEintrag = false;
    this.auswahl.clear();
    this.auswahlZeigen();
    return true;
  }

  async kategorieWaehlen(ids, ausloeser) {
    if (!ids.length) return;
    const kat = await kategorieAuswahl(ids.length === 1 ? "Kategorie setzen" : `Kategorie für ${ids.length} Buchungen`,
      ausloeser, { konten: true, ohneKonto: this.istKategorie ? null : this.konto.id });
    if (kat) await this.kategorieSetzen(ids, kat);
  }

  /** Die Buchungen aus `ids`, die noch nicht bestätigt sind (importiert oder vorläufig) – sie werden durch eine
   *  Zuordnung von Hand bestätigt (D-261) und bekommen dann das Tag der Person (D-272). */
  unbestaetigte(ids) {
    return ids.filter((id) => {
      const x = this.eintraege.find((e) => e.id === id);
      return x && (x.status === "importiert" || x.status === "vorlaeufig");
    });
  }

  /** Kategorie oder – D-242 – Bestandskonto als Gegenseite setzen; beim Konto wird die Buchung zur Umbuchung. */
  async kategorieSetzen(ids, kategorieId) {
    const sortiert = ids.slice().sort((a, b) => a - b);
    const umbuchung = BESTAND.has((kontoNach(kategorieId) || {}).art);
    const sicht = this.istKategorie ? {} : { konto_id: this.konto.id };   // das Konto des Blatts bleibt
    const einzeln = { kategorie_id: kategorieId, ...sicht };
    if (umbuchung && sortiert.length === 1) {
      const wahl = await this.gegenbuchungWaehlen(sortiert[0], kategorieId);
      if (wahl === undefined) return;
      if (wahl !== "auto") einzeln.gegenbuchung_id = wahl;
    }
    const offen = (kontoNach(kategorieId) || {}).extern_id === UNKATEGORISIERT ? [] : this.unbestaetigte(sortiert);
    // D-290: sofort zeigen, wenn die Wirkung feststeht: Kategorie als Ziel, jede Buchung mit genau einer Gegenseite.
    // Umbuchungen (Zusammenführen auf dem Zielkonto) und gesplittete Buchungen zeigt erst die Antwort des Servers.
    const betroffen = this.eintraege.filter((b) => sortiert.includes(b.id));
    const einfach = !umbuchung && betroffen.length === sortiert.length && betroffen.every((b) => gegensplits(b).length === 1);
    const patch = !einfach ? () => {} : (b) => {
      const gegen = gegensplits(b);
      if (gegen.length !== 1) return;
      gegen[0].konto_id = kategorieId;
      b.kategorie_id = kategorieId;
      b.vorschlag = null;
      if (offen.includes(b.id)) { b.status = "bestaetigt"; this.personTagVorweg(b); }
    };
    await this.sofort(sortiert, patch, async () => {
      const r = await (sortiert.length === 1
        ? api("PUT", `/api/buchungen/${sortiert[0]}/kategorie`, einzeln)
        : api("POST", "/api/buchungen/mehrfach/kategorie", { buchung_ids: sortiert, kategorie_id: kategorieId, ...sicht }));
      await personBestaetigt(offen);   // D-272: die Zuordnung von Hand bestätigt, also auch das Tag der Person
      return r;
    }, { erfolg: umbuchung ? `Umbuchung auf „${pfadVon(kategorieId)}“.` : `Kategorie „${pfadVon(kategorieId)}“ gesetzt.` });
  }

  /** Passen auf dem Zielkonto mehrere Bankumsätze als Gegenseite, fragt ein Fenster, welcher gemeint ist.
   *  Ergebnis: "auto" (der Server entscheidet), eine Buchungs-ID, null (keinen zusammenführen), undefined (Abbruch). */
  async gegenbuchungWaehlen(id, zielId) {
    let kand = [];
    try {
      const sicht = this.istKategorie ? "" : `&sicht_konto_id=${this.konto.id}`;
      kand = (await api("GET", `/api/buchungen/${id}/gegenbuchungen?konto_id=${zielId}${sicht}`)).kandidaten;
    } catch (e) { return "auto"; }   // der Fehler erscheint beim Setzen
    if (kand.length < 2) return "auto";
    const d = dialog("gegenbuchung-dialog", "Welche Buchung ist die Gegenseite?", (inhalt, dd) => {
      inhalt.append(h("p", null, `Auf „${pfadVon(zielId)}“ passen ${kand.length} Buchungen. Die gewählte wird mit dieser `
        + "Buchung zu einer Umbuchung zusammengeführt."),
      h("div", { class: "auswahl-liste", role: "list" }, kand.map((k) => h("button", { type: "button", role: "listitem",
        class: "option", tid: `gegenbuchung-${k.id}`, onclick: () => dd.schliessen(k.id) },
      `${datumText(k.datum)} · ${k.empfaenger ? k.empfaenger.name : "ohne Empfänger"} · ${k.verwendungszweck || ""}`))),
      knopfLeiste(knopf("Keine – nur umbuchen", { tid: "gegenbuchung-keine", onclick: () => dd.schliessen(null) }),
        knopf("Abbrechen", { tid: "gegenbuchung-abbrechen", onclick: () => dd.schliessen(undefined) })));
    });
    const w = await d.ergebnis;
    return typeof w === "number" || w === null ? w : undefined;
  }

  /** D-289: Annehmen und Ablehnen wirken sofort im Blatt; die Anfrage folgt im Hintergrund (`sofort`). */
  vorschlag(e, ids, was) {
    if (e) { e.stopPropagation(); }
    const mit = this.eintraege.filter((b) => ids.includes(b.id) && b.vorschlag).map((b) => b.id).sort((a, b) => a - b);
    if (!mit.length) return Promise.resolve(false);
    const offen = was === "annehmen" ? this.unbestaetigte(mit) : [];
    const einzeln = mit.length === 1 && !!e;
    return this.sofort(mit, (b) => { if (b.vorschlag) this.vorschlagVorweg(b, was, offen.includes(b.id)); }, async () => {
      const r = await (einzeln
        ? api("POST", `/api/buchungen/${mit[0]}/vorschlag`, { aktion: was })
        : api("POST", "/api/buchungen/mehrfach/vorschlag", { buchung_ids: mit, aktion: was }));
      await personBestaetigt(offen);   // D-272
      return r;
    }, { erfolg: was === "annehmen" ? "Vorschlag angenommen." : "Vorschlag abgelehnt." });
  }

  // ---------------------------------------------------------------- Sofortige Wirkung (D-289, D-290)
  /** Eine Änderung an Buchungen wirkt sofort im Blatt; der Server folgt im Hintergrund.
   *  `patch(b)` ändert eine geladene Buchung so, wie es der Server tun wird; `ausfuehren()` schickt die Anfragen
   *  (läuft in `aktion`, ein Rückgängig-Schritt). Mehrere Änderungen laufen nacheinander; neu geladen wird erst
   *  nach der letzten eingereihten. Ergebnis: Promise, das nach der Antwort des Servers `true` oder `false` liefert. */
  sofort(ids, patch, ausfuehren, optionen) {
    const eintrag = { ids: new Set(ids), patch, erledigt: new WeakSet() };
    this.vorweg.push(eintrag);
    this.listeZeichnen();   // wendet die offenen Einträge an (vorwegAnwenden)
    const fertig = () => {  // ab hier gilt für diese Änderung wieder der Stand des Servers
      const i = this.vorweg.indexOf(eintrag);
      if (i >= 0) this.vorweg.splice(i, 1);
      return i >= 0;
    };
    const o = { ...(optionen || {}) };
    // erst am Ende der Anfrage gelesen: kam inzwischen eine weitere Änderung dazu, lädt erst diese neu
    Object.defineProperty(o, "ohneNeuLaden", { get: () => this.wartend > 0 });
    this.wartend += 1;
    this.ausstehendZeigen(1);
    const lauf = this.kette.then(async () => {
      this.wartend -= 1;
      try {
        await aktion(async () => {
          try {
            const r = await ausfuehren();
            this.tagIdsNachtragen();
            return r;
          } finally { fertig(); }
        }, o);
        return true;
      } catch (f) {
        // gemeldet. Kam die Anfrage gar nicht zustande oder stehen weitere an, hat noch niemand neu geladen:
        // die vorweggenommene Wirkung zurücknehmen und den Stand des Servers zeigen
        if (fertig() || this.wartend > 0) await oberflaeche.neuLaden().catch(() => { /* bleibt bis zum nächsten Laden */ });
        return false;
      } finally { this.ausstehendZeigen(-1); }
    });
    this.kette = lauf;
    return lauf;
  }

  /** `data-ausstehend` an der Seite: Zahl der Änderungen, deren Anfrage samt Neuladen noch nicht abgeschlossen ist. */
  ausstehendZeigen(schritt) {
    this.ausstehend = (this.ausstehend || 0) + schritt;
    this.seite.dataset.ausstehend = String(this.ausstehend);
  }

  /** Die noch nicht vom Server bestätigten Änderungen auf die geladenen Buchungen anwenden, jede Buchung einmal. */
  vorwegAnwenden() {
    for (const v of this.vorweg) {
      for (const b of this.eintraege) {
        if (!v.ids.has(b.id) || v.erledigt.has(b)) continue;
        v.erledigt.add(b);
        v.patch(b);
      }
    }
  }

  /** Vorweg gezeigte Tags ohne ID bekommen sie, sobald der Tag angelegt ist – in den Daten und in den gezeichneten
   *  Zeilen, damit das Neuladen danach nichts mehr zu ändern findet. */
  tagIdsNachtragen() {
    for (const b of this.eintraege) {
      for (const t of b.tags) {
        if (t.id) continue;
        const echt = stamm.tags.find((x) => x.name === t.name);
        if (!echt) continue;
        t.id = echt.id;
        const z = this.zeilen.get(b.id);
        for (const el of z ? z.querySelectorAll('[data-testid="tag"][data-tag-id="0"]') : []) {
          if (el.textContent === t.name) el.dataset.tagId = String(echt.id);
        }
      }
    }
    this.bild = this.bildVon();
  }

  /** Alles, wovon das Bild der Liste abhängt, als Text: Ein Neuladen ohne Unterschied zeichnet nicht neu (D-290). */
  bildVon() {
    return JSON.stringify([this.eintraege, this.gesamt, this.summe, this.verdachte, [...this.mailBestaetigt],
      [...(this.regelNamen || [])], stamm.konten]);
  }

  /** Das Bestätigungs-Tag der gewählten Person an der geladenen Buchung (D-272); die ID folgt mit dem Neuladen. */
  personTagVorweg(b) {
    const name = personLesen();
    if (!name || b.tags.some((t) => t.name === personTag(name))) return;
    const t = stamm.tags.find((x) => x.name === personTag(name));
    b.tags = [...b.tags, { id: t ? t.id : 0, name: personTag(name) }];
  }

  /** Was der Server mit der Buchung tun wird (regeln._entscheiden, D-261, D-272). */
  vorschlagVorweg(b, was, tag) {
    const v = b.vorschlag;
    b.vorschlag = null;
    const unk = stamm.konten.find((k) => k.extern_id === UNKATEGORISIERT);
    if (was === "annehmen") {
      const unkategorisiert = unk && b.splits.some((s) => s.konto_id === unk.id);
      if (!unkategorisiert && (b.status === "importiert" || b.status === "vorlaeufig")) b.status = "bestaetigt";
      if (tag) this.personTagVorweg(b);
      return;
    }
    const ziel = kontoNach(v.vorher_konto_id) ? v.vorher_konto_id : (unk ? unk.id : null);
    const gegen = gegensplits(b);
    if (ziel !== null && gegen.length === 1) {
      gegen[0].konto_id = ziel;
      if (b.kategorie_id) b.kategorie_id = ziel;
    }
    if (b.status === "vorlaeufig") b.status = "importiert";
  }

  // ---------------------------------------------------------------- Status und Bearbeiten-Dialog (23.3 bis 23.5)
  abgeglichenUnter(ids, status) {
    return this.eintraege.filter((b) => ids.includes(b.id) && b.status === "abgeglichen" && status !== "abgeglichen");
  }

  async statusWaehlen(ids, ausloeser) {
    if (!ids.length) return;
    const status = await statusAuswahl(ids.length, ausloeser);
    if (status) await this.statusSetzen(ids, status, ausloeser);
  }

  /** Status über mehrfach/aendern; vor dem Verlassen von „abgeglichen“ eine Rückfrage (E-169). */
  async statusSetzen(ids, status, ausloeser) {
    const sortiert = ids.slice().sort((a, b) => a - b);
    const abgeglichen = this.abgeglichenUnter(sortiert, status);
    const koerper = { buchung_ids: sortiert, status };
    if (abgeglichen.length) {
      const n = abgeglichen.length;
      const ok = await bestaetigen(n === 1 && sortiert.length === 1
        ? "Die Buchung ist abgeglichen. Nach der Statusänderung kann sie bearbeitet werden. Fortfahren?"
        : `${n === 1 ? "1 Buchung ist" : `${n} Buchungen sind`} abgeglichen. Nach der Statusänderung können sie `
          + "bearbeitet werden. Fortfahren?", { ja: "Status ändern", ausloeser });
      if (!ok) return;
      koerper.entsperren = true;
    }
    // D-290: sofort zeigen; Bestätigt und Abgeglichen erledigen einen offenen Vorschlag (kategorisierung.md 5)
    await this.sofort(sortiert, (b) => {
      if (b.status === status) return;
      b.status = status;
      if (status === "bestaetigt" || status === "abgeglichen") b.vorschlag = null;
    }, () => api("POST", "/api/buchungen/mehrfach/aendern", koerper), { erfolg: `Status „${STATUS_TEXT[status]}“ gesetzt.` });
  }

  mehrfachDialog(ids, ausloeser) {
    if (!ids.length) return;
    const sortiert = ids.slice().sort((a, b) => a - b);
    dialog("mehrfach-dialog", sortiert.length === 1 ? "Buchung bearbeiten" : `${sortiert.length} Buchungen bearbeiten`,
      (inhalt, d) => {
        const werte = {
          status: statusSelect("Status", "mehrfach-wert-status"),
          datum: h("input", { type: "date", tid: "mehrfach-wert-datum" }),
          empfaenger: empfaengerSelect("Empfänger", "mehrfach-wert-empfaenger"),
          verwendungszweck: h("input", { type: "text", tid: "mehrfach-wert-verwendungszweck", maxlength: "10000" }),
        };
        const titel = { status: "Status", datum: "Datum", empfaenger: "Empfänger", verwendungszweck: "Verwendungszweck" };
        const entsperren = h("input", { type: "checkbox", tid: "mehrfach-entsperren" });
        const entsperrenZeile = h("label", { class: "feld", hidden: true }, entsperren,
          " Abgeglichene Buchungen entsperren (Status ändern)");
        const uebernehmen = knopf("Übernehmen", { tid: "mehrfach-uebernehmen", class: "knopf knopf-haupt", disabled: true });
        const pruefen = () => {
          const zeigen = an.status.checked && this.abgeglichenUnter(sortiert, werte.status.value).length > 0;
          entsperrenZeile.hidden = !zeigen;
          const irgendeins = Object.values(an).some((x) => x.checked);
          uebernehmen.disabled = !irgendeins || (an.datum.checked && !werte.datum.value)
            || (zeigen && !entsperren.checked);
        };
        entsperren.addEventListener("change", pruefen);
        const an = {};
        const zeilen = Object.keys(werte).map((f) => {
          an[f] = h("input", { type: "checkbox", tid: `mehrfach-an-${f}`, "aria-label": `${titel[f]} ändern` });
          werte[f].id = neueId("mehrfach");
          for (const t of ["input", "change"]) werte[f].addEventListener(t, () => { an[f].checked = true; pruefen(); });
          an[f].addEventListener("change", pruefen);
          return h("div", { class: "feld mehrfach-feld" }, h("label", { for: werte[f].id }, an[f], " ", titel[f]),
            werte[f]);
        });
        uebernehmen.addEventListener("click", () => imDialog(d, uebernehmen, async () => {
          pruefen();
          if (uebernehmen.disabled) return;
          const k = { buchung_ids: sortiert };
          if (an.status.checked) k.status = werte.status.value;
          if (an.datum.checked) k.datum = werte.datum.value;
          if (an.empfaenger.checked) k.empfaenger_id = werte.empfaenger.value === "" ? null : Number(werte.empfaenger.value);
          if (an.verwendungszweck.checked) k.verwendungszweck = werte.verwendungszweck.value;
          if (!entsperrenZeile.hidden && entsperren.checked) k.entsperren = true;
          await aktion(() => api("POST", "/api/buchungen/mehrfach/aendern", k), { stillBeiFehler: true,
            danach: () => d.schliessen(true),
            erfolg: sortiert.length === 1 ? "Buchung geändert." : `${sortiert.length} Buchungen geändert.` });
        }));
        inhalt.append(h("p", null, h("span", { tid: "mehrfach-dialog-anzahl", "data-anzahl": String(sortiert.length) },
          sortiert.length === 1 ? "1 Buchung" : `${sortiert.length} Buchungen`), " ausgewählt. Angehakte Felder werden "
          + "bei allen gesetzt."), ...zeilen, entsperrenZeile,
        knopfLeiste(uebernehmen, knopf("Abbrechen", { tid: "mehrfach-abbrechen", onclick: () => d.schliessen(null) })));
      }, { ausloeser });
  }

  // ---------------------------------------------------------------- Verschieben (D-110)
  /** Nachweis der markierten Buchungen als PDF im Stil eines Kontoauszugs (D-303); der Kontoinhaber kommt aus den
   *  Eigenschaften des Kontos, ohne Rückfrage (D-316). Die Datei wird heruntergeladen. */
  async nachweisErstellen(ids) {
    if (!this.nachweisMoeglich) { melde("hinweis", "Ein Nachweis ist nur im Kontoblatt eines Bankkontos oder einer Kategorie möglich."); return; }
    const sortiert = ids.slice().sort((a, b) => a - b);
    if (!sortiert.length) { melde("hinweis", "Bitte zuerst Buchungen markieren."); return; }
    try {
      const r = await api("GET", "/api/export/nachweis.pdf" + abfrage({ konto_id: this.konto.id, buchung_id: sortiert }),
        undefined, { roh: true });
      const name = /filename="([^"]+)"/.exec(r.headers.get("Content-Disposition") || "");
      const url = URL.createObjectURL(await r.blob());
      const a = h("a", { href: url, download: name ? name[1] : "kontor-nachweis.pdf", hidden: true });
      document.body.append(a);
      a.click();
      a.remove();
      setTimeout(() => URL.revokeObjectURL(url), 60000);
      melde("erfolg", sortiert.length === 1 ? "Nachweis für 1 Buchung erstellt." : `Nachweis für ${sortiert.length} Buchungen erstellt.`);
    } catch (e) { fehlerMelden(e); }
  }

  async verschiebenDialog(ids, ausloeser) {
    const ziele = baumFolge(stamm.konten.filter((k) => BESTAND.has(k.art) && k.id !== this.konto.id)).map((x) => x.konto);
    if (!ziele.length) { melde("hinweis", "Es gibt kein weiteres Bestandskonto."); return; }
    let herkunft = [];
    try { herkunft = await api("GET", `/api/konten/${this.konto.id}/herkunft`); } catch (e) { /* ohne Herkunft */ }
    const sortiert = ids.slice().sort((a, b) => a - b);
    dialog("verschieben-dialog", "Buchungen verschieben", (inhalt, d) => {
      const ziel = h("select", { tid: "verschieben-ziel" }, h("option", { value: "" }, "– Zielkonto wählen –"),
        ziele.map((k) => h("option", { value: String(k.id) }, kontoPfad(k))));
      const name = "verschieben-umfang";
      const radio = (wert, text, attrs) => h("label", { class: "auswahl-zeile" },
        h("input", { type: "radio", name, value: wert, tid: `verschieben-${wert}`, ...(attrs || {}) }), " ", text);
      const herkunftWahl = h("select", { tid: "verschieben-herkunft-wahl", disabled: true },
        herkunft.map((x) => h("option", { value: x.gruppe }, `${x.beschreibung}${x.zeitpunkt ? ` (${datumText(x.zeitpunkt.slice(0, 10))})` : ""}`
          + ` – ${x.anzahl === 1 ? "1 Buchung" : `${x.anzahl} Buchungen`}`)));
      const rAuswahl = radio("auswahl", sortiert.length === 1 ? "Die ausgewählte Buchung" : `Die ${sortiert.length} ausgewählten Buchungen`,
        { disabled: !sortiert.length, checked: !!sortiert.length });
      const rHerkunft = radio("herkunft", "Alle Buchungen dieses Kontos aus einem Import oder einer Synchronisation:",
        { disabled: !herkunft.length, checked: !sortiert.length && !!herkunft.length });
      const umfang = () => (inhalt.querySelector(`input[name='${name}']:checked`) || {}).value;
      const ok = knopf("Verschieben", { tid: "verschieben-ok", class: "knopf knopf-haupt" });
      const aktualisieren = () => {
        herkunftWahl.disabled = umfang() !== "herkunft";
        ok.disabled = !ziel.value || !umfang();
      };
      inhalt.addEventListener("change", aktualisieren);
      ok.addEventListener("click", () => imDialog(d, ok, async () => {
        const k = { von_konto_id: this.konto.id, nach_konto_id: Number(ziel.value) };
        if (umfang() === "auswahl") k.buchung_ids = sortiert; else k.gruppe = herkunftWahl.value;
        const zielName = pfadVon(k.nach_konto_id);
        await aktion(() => api("POST", "/api/buchungen/mehrfach/verschieben", k), { stillBeiFehler: true,
          danach: () => d.schliessen(true),
          erfolg: (r) => `${r && r.anzahl === 1 ? "1 Buchung" : `${r ? r.anzahl : ""} Buchungen`} nach „${zielName}“ verschoben.` });
      }));
      inhalt.append(...[feld("Zielkonto", ziel), h("fieldset", { class: "umfang" }, h("legend", null, "Welche Buchungen?"),
        rAuswahl, rHerkunft, herkunftWahl),
      !sortiert.length && !herkunft.length ? h("p", { class: "hinweis" }, "Bitte zuerst Buchungen auswählen.") : null,
      this.konto.iban ? h("p", { class: "hinweis" }, "Hinweis: Künftige Umsätze des Bankkontos landen weiter in diesem Konto, "
        + "solange das Synchronisationskonto in den Kontoeinstellungen nicht geändert wird.") : null,
      knopfLeiste(ok, knopf("Abbrechen", { onclick: () => d.schliessen(null) }))].filter(Boolean));
      aktualisieren();
    }, { ausloeser });
  }

  async loeschen(ausloeser, nurIds = null) {
    const ids = (nurIds || this.auswahlIds()).slice().sort((a, b) => a - b);
    if (!ids.length) return;
    const ok = await bestaetigen(ids.length === 1 ? "1 Buchung löschen?" : `${ids.length} Buchungen löschen?`,
      { ja: "Löschen", ausloeser });
    if (!ok) return;
    try {
      // D-109: mehrere Buchungen in einer Änderung (ein Eintrag im Änderungsprotokoll)
      await aktion(() => (ids.length === 1 ? api("DELETE", `/api/buchungen/${ids[0]}`)
        : api("POST", "/api/buchungen/mehrfach/loeschen", { buchung_ids: ids })), { erfolg: ids.length === 1 ? "Buchung gelöscht." : `${ids.length} Buchungen gelöscht.` });
    } catch (e) { /* gemeldet */ }
  }

  // ---------------------------------------------------------------- Inline-Bearbeitung (7.6)
  bearbeiten(id, feld) {
    let b = this.eintraege.find((x) => x.id === id);
    let z = this.zeilen.get(id);
    if (!b || !z) return;
    // 23.2: der Status ist auch bei gesperrten Buchungen bearbeitbar
    if (feld !== "status" && (b.abgestimmt || b.status === "abgeglichen")) {
      melde("hinweis", "Diese Buchung ist abgestimmt bzw. abgeglichen und kann nicht bearbeitet werden.");
      return;
    }
    if (feld === "betrag" && !this.betragBearbeitbar(b)) {
      melde("hinweis", "Die Buchung hat keinen oder mehrere Teile in diesem Konto. Den Betrag über „Splitten…“ bearbeiten.");
      return;
    }
    const gegen = gegensplits(b);
    const umbuchung = gegen.length === 0 && b.splits.length === 2;   // D-242: Gegenkonto lässt sich umhängen
    if (feld === "kategorie" && gegen.length !== 1 && !umbuchung) {
      melde("hinweis", "Gesplittete Buchungen über „Splitten…“ bearbeiten.");
      return;
    }
    let zelle = z.querySelector(`[data-feld="${feld}"]`);
    let editor;
    let alt;
    if (feld === "datum") {
      alt = b.datum;
      editor = h("input", { type: "date", value: b.datum, "aria-label": "Datum" });
    } else if (feld === "verwendungszweck") {
      alt = b.verwendungszweck;
      editor = h("input", { type: "text", value: b.verwendungszweck, "aria-label": "Verwendungszweck" });
    } else if (feld === "status") {
      alt = b.status;
      editor = statusSelect("Status");
      editor.value = alt;
    } else if (feld === "empfaenger") {
      alt = b.empfaenger ? String(b.empfaenger.id) : "";
      editor = empfaengerSelect("Empfänger");
      editor.value = alt;
    } else if (feld === "betrag") {
      alt = betragEingabeText(b.betrag);
      editor = h("input", { type: "text", inputmode: "decimal", value: alt, "aria-label": "Betrag" });
    } else {
      const dort = umbuchung && !this.istKategorie ? b.splits.find((s) => s.konto_id !== this.konto.id) : null;
      alt = b.kategorie_id ? String(b.kategorie_id) : dort ? String(dort.konto_id) : "";
      const konten = baumFolge(stamm.konten.filter((k) => BESTAND.has(k.art) && (!k.geschlossen || String(k.id) === alt)
        && (this.istKategorie || k.id !== this.konto.id)));
      editor = h("select", { "aria-label": "Kategorie" }, h("option", { value: "" }, "– Kategorie wählen –"),
        kategorien().map(({ konto }) => h("option", { value: String(konto.id) }, kontoPfad(konto))),
        konten.length ? h("optgroup", { label: "Umbuchung auf ein Konto" },
          konten.map(({ konto }) => h("option", { value: String(konto.id), "data-umbuchung": "ja" }, `→ ${kontoPfad(konto)}`))) : null);
      editor.value = alt;
    }
    editor.dataset.testid = "inline-editor";
    editor.dataset.feld = feld;
    editor.classList.add("inline-editor");
    let inhalt = [...zelle.childNodes];
    let fertig = false;
    let umzug = false;
    const zurueck = () => { if (zelle.isConnected) zelle.replaceChildren(...inhalt); };
    // Neuzeichnen der Liste während der Bearbeitung (z. B. Neuladen nach einer vorigen Aktion): der Editor zieht mit
    // Eingabe und Fokus in die neue Zeile um, statt geschlossen zu werden (D-121).
    const offen = {
      loesen: () => {
        if (fertig || !editor.isConnected) return false;
        const fokus = document.activeElement === editor;
        umzug = true;
        editor.remove();
        umzug = false;
        return fokus;
      },
      umziehen: (fokus) => {
        const neu = this.zeilen.get(id);
        const nb = this.eintraege.find((x) => x.id === id);
        const nz = neu && neu.querySelector(`[data-feld="${feld}"]`);
        if (!nz || !nb) { fertig = true; this.editorOffen = null; return; }
        b = nb; z = neu; zelle = nz;
        inhalt = [...zelle.childNodes];
        zelle.replaceChildren(editor);
        if (fokus) editor.focus({ preventScroll: true });
      },
    };
    this.editorOffen = offen;
    const uebernehmen = async (fokusZurueck, beimVerlassen) => {
      if (fertig || umzug) return;
      let cent = null;
      if (feld === "betrag" && editor.value !== alt) {
        cent = betragLesen(editor.value);
        if (cent === null || cent === "") {
          editor.setAttribute("aria-invalid", "true");   // ungültig: keine Anfrage (23.2)
          if (!beimVerlassen) return;
          cent = null;
        }
      }
      fertig = true;
      if (this.editorOffen === offen) this.editorOffen = null;
      const wert = editor.value;
      zurueck();
      if (fokusZurueck) z.focus({ preventScroll: true });
      if (wert === alt || (feld === "datum" && !wert) || (feld === "kategorie" && !wert)) return;
      if (feld === "status") { await this.statusSetzen([id], wert, z); return; }
      if (feld === "betrag" && cent === null) return;
      if (feld === "betrag") { await this.betragAendern(b, cent, z); return; }
      if (feld === "kategorie") { await this.kategorieSetzen([id], Number(wert)); return; }
      try {
        await aktion(() => {
          if (feld === "empfaenger") return api("PATCH", `/api/buchungen/${id}`, { empfaenger_id: wert === "" ? null : Number(wert) });
          return api("PATCH", `/api/buchungen/${id}`, { [feld]: wert });
        }, { erfolg: "Buchung geändert." });
      } catch (e) { /* gemeldet; die Zelle zeigt wieder den Stand des Servers */ }
    };
    editor.addEventListener("keydown", (e) => {
      e.stopPropagation();
      if (e.key === "Enter") { e.preventDefault(); uebernehmen(true); }
      else if (e.key === "Tab") { uebernehmen(false); }
      else if (e.key === "Escape") {
        e.preventDefault(); fertig = true; if (this.editorOffen === offen) this.editorOffen = null;
        zurueck(); z.focus({ preventScroll: true });
      }
    });
    editor.addEventListener("blur", () => uebernehmen(false, true));
    if (editor.tagName === "SELECT") editor.addEventListener("change", () => uebernehmen(true));
    for (const t of ["click", "dblclick", "pointerdown", "contextmenu"]) editor.addEventListener(t, (e) => e.stopPropagation());
    zelle.replaceChildren(editor);
    editor.focus();
    if (feld === "verwendungszweck" || feld === "betrag") editor.select();
  }

  /** 23.2: nicht gesperrt, genau zwei Splits, genau einer davon auf dem Konto der Ansicht. */
  /** D-335: nicht gesperrt und genau ein Split im Konto der Ansicht (mit Unterkonten samt Nachfahren); die Zahl der
   *  übrigen Splits ist gleich. */
  betragBearbeitbar(b) {
    const sicht = this.sichtKonten();
    return !b.abgestimmt && b.status !== "abgeglichen" && b.splits.filter((s) => sicht.has(s.konto_id)).length === 1;
  }

  /** Split im Konto der Ansicht v (angezeigter Betrag, D-312: beim Kreditkonto umgedreht gespeichert), der andere
   *  −v; Reihenfolge, Konten und Memos bleiben. Nur für Buchungen mit zwei Splits. */
  betragSplits(b, v) {
    const w = v * this.vz;
    const sicht = this.sichtKonten();
    return b.splits.map((s) => ({ konto_id: s.konto_id, betrag: sicht.has(s.konto_id) ? w : -w, memo: s.memo }));
  }

  /** D-335: Betrag einer Buchung ändern (v = angezeigter Betrag in Cent). Mit zwei Splits folgt die Gegenseite;
   *  sind es mehr, öffnet der Split-Dialog mit dem neuen Betrag, die übrigen Teile passt man dort an. */
  async betragAendern(b, v, ausloeser) {
    const sicht = this.sichtKonten();
    const eigen = b.splits.find((s) => sicht.has(s.konto_id));
    if (!eigen || eigen.betrag === v * this.vz) return;
    if (b.splits.length !== 2) {
      splitDialog(b, ausloeser, null, null, { vorgabe: { split_id: eigen.id, betrag: v * this.vz } });
      return;
    }
    try {
      await aktion(() => api("PUT", `/api/buchungen/${b.id}/splits`, { splits: this.betragSplits(b, v) }),
        { erfolg: "Betrag geändert." });
    } catch (e) { /* gemeldet; die Zelle zeigt wieder den Stand des Servers */ }
  }
}

/** Auswahl der vier Status in fester Reihenfolge (23.2, 23.5). */
function statusSelect(beschriftung, testid) {
  return h("select", { "aria-label": beschriftung, tid: testid || null },
    STATUS.map((st) => h("option", { value: st }, STATUS_TEXT[st])));
}

/** „ohne Empfänger“, dann die Empfänger in der Reihenfolge von GET /api/empfaenger (23.2). */
function empfaengerSelect(beschriftung, testid) {
  return h("select", { "aria-label": beschriftung, tid: testid || null }, h("option", { value: "" }, "– ohne Empfänger –"),
    stamm.empfaengerFolge.map((e) => h("option", { value: String(e.id) }, e.name)));
}

/** Status-Auswahl (23.4): ein Knopf je Status; Esc schließt ohne Wirkung. */
function statusAuswahl(anzahl, ausloeser) {
  const d = dialog("status-auswahl", anzahl === 1 ? "Status setzen" : `Status für ${anzahl} Buchungen`, (inhalt, dd) => {
    inhalt.append(knopfLeiste(...STATUS.map((st) => knopf(STATUS_TEXT[st], { tid: `status-waehlen-${st}`,
      onclick: () => dd.schliessen(st) }))));
  }, { ausloeser });
  return d.ergebnis;
}

/** Gegensplits (datenmodell.md 3.2): Splits auf Konten, die keine Bestandskonten sind. */
function gegensplits(b) {
  return b.splits.filter((s) => { const k = kontoNach(s.konto_id); return k && !BESTAND.has(k.art); });
}

function betragEingabeText(cent) {
  if (!Number.isFinite(cent)) return "";
  const neg = cent < 0;
  const abs = Math.abs(cent);
  return (neg ? "-" : "") + Math.trunc(abs / 100) + "," + String(abs % 100).padStart(2, "0");
}

export const _intern = { datumText };

// 22.2: Bestandskonto der Buchung – genau eines → Pfad und ID, mehrere → „Mehrere“, keines → leer.
function kontoZelle(b) {
  const ids = [...new Set(b.splits.map((s) => s.konto_id).filter((id) => {
    const k = kontoNach(id);
    return k && BESTAND.has(k.art);
  }))];
  const eins = ids.length === 1 ? ids[0] : null;
  return h("div", { role: "gridcell", class: "zelle zelle-konto", "data-feld": "konto",
    "data-konto-id": eins !== null ? String(eins) : "" },
  eins !== null ? pfadVon(eins) : ids.length > 1 ? "Mehrere" : "");
}

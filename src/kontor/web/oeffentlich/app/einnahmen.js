/* Berichte „Einnahmen und Ausgaben“ und „Kontostand“ (Feature einnahmen-ausgaben, D-338). Beide lesen nur
   GET /api/berichte/einnahmen-ausgaben bzw. /kontostand und benutzen das Gerüst berichtRahmen wie die übrigen
   Berichte: Zustand in der Adresse, Laden bei jeder Änderung, Kacheln und Karten. */
import { BESTAND, abfrage, api, betragEl, betragText, datumText, h, kontoNach, mobilKarten, stamm } from "./kern.js";
import { aufklappbar, centAchse, diagrammZeichnen, plotlyLayout, zoomFolgen } from "./seiten.js";
import {
  MONATE_KURZ, balken, berichtRahmen, diagrammEl, kachel, karte, klickbareZeilen, kontenAus, kontenFehler, kontenWahl, leer, mehrzahl,
  mitBetrag, prozent, stufen, zeichnen,
} from "./berichtsteile.js";

const UNKATEGORISIERT = "kontor:unkategorisiert";
const RAND = { l: 96, r: 12, t: 30, b: 40 };

// ------------------------------------------------------------------ Zeitraum (gemeinsam)
export const ZEITRAEUME = [
  ["monat", "Dieser Monat"], ["vormonat", "Letzter Monat"], ["30tage", "Letzte 30 Tage"], ["12monate", "Letzte 12 Monate"],
  ["jahr", "Dieses Jahr"], ["vorjahr", "Letztes Jahr"], ["gesamt", "Gesamter Zeitraum"]];
const VORGABE = "12monate";
const DATUM = /^\d{4}-\d{2}-\d{2}$/;

const tag = (iso) => new Date(`${iso}T00:00:00Z`);
const iso = (d) => d.toISOString().slice(0, 10);
const plusTage = (s, n) => { const d = tag(s); d.setUTCDate(d.getUTCDate() + n); return iso(d); };
const monatsende = (j, m) => iso(new Date(Date.UTC(j, m + 1, 0)));   // m: 0-basiert
const ganzeMonate = (von, bis) => von.endsWith("-01") && plusTage(bis, 1).endsWith("-01");

/** Zeitraum gleicher Länge davor (`richtung` −1) oder danach (+1): ganze Monate nach Monaten, sonst nach Tagen. */
function verschoben(von, bis, richtung) {
  if (ganzeMonate(von, bis)) {
    const a = tag(von);
    const b = tag(bis);
    const n = (b.getUTCFullYear() - a.getUTCFullYear()) * 12 + b.getUTCMonth() - a.getUTCMonth() + 1;
    const start = new Date(Date.UTC(a.getUTCFullYear(), a.getUTCMonth() + richtung * n, 1));
    return { von: iso(start), bis: monatsende(start.getUTCFullYear(), start.getUTCMonth() + n - 1) };
  }
  const tage = Math.round((tag(bis) - tag(von)) / 86400000) + 1;
  return { von: plusTage(von, richtung * tage), bis: plusTage(bis, richtung * tage) };
}

export function zeitraumLesen(p) {
  const von = p.get("von");
  const bis = p.get("bis");
  if (DATUM.test(von || "") && DATUM.test(bis || "") && von <= bis) return { zeitraum: null, von, bis };
  const z = p.get("zeitraum");
  return { zeitraum: ZEITRAEUME.some(([w]) => w === z) ? z : null, von: null, bis: null };
}
export const zeitraumAnfrage = (z) => (z.von ? { von: z.von, bis: z.bis } : { zeitraum: z.zeitraum || VORGABE });
export const zeitraumAdresse = (z) => (z.von ? { von: z.von, bis: z.bis } : { zeitraum: z.zeitraum && z.zeitraum !== VORGABE ? z.zeitraum : null });

/** Lesbarer Zeitraum: ganze Monate als „Dezember 2025 – November 2026“, sonst mit Tagen. */
export function zeitraumText(von, bis) {
  if (ganzeMonate(von, bis)) {
    const m = (s) => `${MONATE_KURZ[Number(s.slice(5, 7)) - 1]} ${s.slice(0, 4)}`;
    return von.slice(0, 7) === bis.slice(0, 7) ? m(von) : `${m(von)} – ${m(bis)}`;
  }
  return von === bis ? datumText(von) : `${datumText(von)} – ${datumText(bis)}`;
}

/** Auswahl des Zeitraums: Vorgaben, eigener Zeitraum mit zwei Datumsfeldern, Blättern um die eigene Länge. */
export function zeitraumWahl(b, k) {
  const z = k.zustand;
  const eigen = !!z.von;
  const wahl = h("select", { tid: "bericht-zeitraum", "aria-label": "Zeitraum" },
    ZEITRAEUME.map(([w, t]) => h("option", { value: w, selected: !eigen && (z.zeitraum || VORGABE) === w }, t)),
    h("option", { value: "eigen", selected: eigen }, "Eigener Zeitraum …"));
  wahl.addEventListener("change", () => {
    if (wahl.value === "eigen") k.setzen({ zeitraum: null, von: b.von, bis: b.bis > b.heute ? b.heute : b.bis });
    else k.setzen({ zeitraum: wahl.value, von: null, bis: null });
  });
  const blaettern = (richtung) => {
    const n = verschoben(b.von, b.bis, richtung);
    k.setzen({ zeitraum: null, ...n, intervall: k.zustand.intervall });
  };
  const gesamt = !eigen && z.zeitraum === "gesamt";
  const teile = [
    h("button", { type: "button", class: "knopf", tid: "bericht-zurueck", "aria-label": "Zeitraum davor", title: "Gleich langer Zeitraum davor",
      disabled: gesamt, onclick: () => blaettern(-1) }, "‹"),
    wahl,
    h("button", { type: "button", class: "knopf", tid: "bericht-vor", "aria-label": "Zeitraum danach", title: "Gleich langer Zeitraum danach",
      disabled: gesamt || b.bis >= b.heute, onclick: () => blaettern(1) }, "›")];
  const box = h("div", { class: "mb-monatswahl ea-zeitraum", role: "group", "aria-label": "Zeitraum wählen" }, teile);
  if (!eigen) return [box];
  const von = h("input", { type: "date", tid: "bericht-von", value: b.von, "aria-label": "Von", max: b.bis });
  const bis = h("input", { type: "date", tid: "bericht-bis", value: b.bis, "aria-label": "Bis", min: b.von });
  const uebernehmen = () => {
    if (DATUM.test(von.value) && DATUM.test(bis.value) && von.value <= bis.value && (von.value !== b.von || bis.value !== b.bis)) {
      k.setzen({ von: von.value, bis: bis.value });
    }
  };
  von.addEventListener("change", uebernehmen);
  bis.addEventListener("change", uebernehmen);
  return [box, h("div", { class: "ea-datum", role: "group", "aria-label": "Eigener Zeitraum" }, von, h("span", { "aria-hidden": "true" }, "–"), bis)];
}

const INTERVALLE = [["auto", "Automatisch"], ["woche", "Wochen"], ["monat", "Monate"], ["jahr", "Jahre"]];
const intervallLesen = (p) => (["tag", "woche", "monat", "jahr"].includes(p.get("intervall")) ? p.get("intervall") : null);
const intervallWahl = (b, k) => stufen("bericht-intervall", "Einteilung", INTERVALLE, k.zustand.intervall || "auto",
  (w) => k.setzen({ intervall: w === "auto" ? null : w }));
const EINHEIT = { tag: ["Tag", "Tage"], woche: ["Woche", "Wochen"], monat: ["Monat", "Monate"], jahr: ["Jahr", "Jahre"] };

/** Beschriftung einer Periode für die Achse und die Tabelle. */
function periodeKurz(p, intervall) {
  if (intervall === "jahr") return p.von.slice(0, 4);
  if (intervall === "monat") return `${MONATE_KURZ[Number(p.von.slice(5, 7)) - 1]} ${p.von.slice(2, 4)}`;
  return p.von === p.bis ? `${p.von.slice(8)}.${p.von.slice(5, 7)}.` : `${p.von.slice(8)}.${p.von.slice(5, 7)}.–${p.bis.slice(8)}.${p.bis.slice(5, 7)}.`;
}

const kontenObjekte = (ids) => ids.map((id) => kontoNach(id)).filter(Boolean);
const bestandIds = () => stamm.konten.filter((x) => BESTAND.has(x.art)).map((x) => x.id);
/** Vorgabe des Kontostands: alle Bestandskonten ohne Kredite (Darlehen würden die Summe beherrschen); gibt es nur
    Kredite, alle. */
function ohneKredite() {
  const ids = stamm.konten.filter((x) => BESTAND.has(x.art) && x.art !== "kreditkonto").map((x) => x.id);
  return ids.length ? ids : bestandIds();
}

// ------------------------------------------------------------------ Veränderung gegenüber dem Vorzeitraum
/** ▲/▼ mit Prozent (bei positiver Basis) oder Betrag; `gutWennWeniger` färbt einen Rückgang grün. */
function veraenderung(wert, basis, gutWennWeniger, tid) {
  if (basis === null || basis === undefined) return null;
  const diff = wert - basis;
  const titel = `Vorzeitraum: ${betragText(basis)}`;
  if (diff === 0) return h("span", { class: "mb-delta mb-gleich", tid, title: titel }, "● wie im Vorzeitraum");
  const schlecht = gutWennWeniger ? diff > 0 : diff < 0;
  const text = basis > 0 && wert >= 0
    ? `${Math.abs(Math.round((diff * 100) / basis))} % ${diff > 0 ? "mehr" : "weniger"}`
    : `${betragText(Math.abs(diff))} ${diff > 0 ? "mehr" : "weniger"}`;
  return h("span", { class: `mb-delta mb-${schlecht ? "mehr" : "weniger"}`, tid, title: titel }, `${diff > 0 ? "▲" : "▼"} ${text} als im Vorzeitraum`);
}

function deltaBetrag(wert, basis, gutWennWeniger) {
  const diff = wert - (basis || 0);
  if (!diff) return h("span", { class: "mb-gleich" }, "–");
  const schlecht = gutWennWeniger ? diff > 0 : diff < 0;
  return h("span", { class: `mb-delta mb-${schlecht ? "mehr" : "weniger"}`, title: `Vorzeitraum: ${betragText(basis || 0)}` },
    `${diff > 0 ? "▲" : "▼"} ${betragText(Math.abs(diff))}`);
}

// ------------------------------------------------------------------ Kategorien als Baum
/**
 * Kategorien einer Art als Baum: Beträge positiv (Ausgaben Σ, Einnahmen −Σ), Oberkategorien einschließlich ihrer
 * Unterkategorien gleicher Art; dazu der Vorzeitraum. Ergebnis: Liste der Wurzeln mit `kinder`, je Ebene nach Betrag.
 */
function kategorieBaum(b, art) {
  const vz = art === "ertrag" ? -1 : 1;
  const eigen = new Map();
  const vorher = new Map();
  for (const z of b.kategorien) if (z.art === art) eigen.set(z.kategorie_id, vz * z.summe);
  for (const z of (b.vergleich ? b.vergleich.kategorien : [])) {
    const konto = kontoNach(z.kategorie_id);
    if (konto && konto.art === art) vorher.set(z.kategorie_id, vz * z.summe);
  }
  const knoten = new Map();
  const holen = (id) => {
    if (!knoten.has(id)) {
      const konto = kontoNach(id);
      knoten.set(id, { id, name: konto ? konto.name : `Kategorie ${id}`, betrag: 0, vorher: 0, eigen: 0, kinder: [], eltern: null });
      const e = konto && konto.eltern_id ? kontoNach(konto.eltern_id) : null;
      if (e && e.art === art) {
        const p = holen(e.id);
        knoten.get(id).eltern = p;
        p.kinder.push(knoten.get(id));
      }
    }
    return knoten.get(id);
  };
  for (const [id, w] of eigen) { const n = holen(id); n.eigen = w; for (let x = n; x; x = x.eltern) x.betrag += w; }
  for (const [id, w] of vorher) { const n = holen(id); for (let x = n; x; x = x.eltern) x.vorher += w; }
  const sortieren = (liste) => { liste.sort((x, y) => y.betrag - x.betrag || x.name.localeCompare(y.name, "de")); liste.forEach((n) => sortieren(n.kinder)); return liste; };
  return sortieren([...knoten.values()].filter((n) => !n.eltern && (n.betrag || n.vorher || eigen.has(n.id))));
}

/** Alle Konten im Teilbaum einer Kategorie (für den Filter der Buchungen). */
function teilbaum(id) {
  const ids = new Set([id]);
  for (let neu = true; neu;) {
    neu = false;
    for (const x of stamm.konten) if (x.eltern_id && ids.has(x.eltern_id) && !ids.has(x.id)) { ids.add(x.id); neu = true; }
  }
  return ids;
}

/** Buchungen einer Kategorie im Zeitraum des Berichts, mit den Filtern des Berichts (Konten, Sonderposten). */
async function kategorieBuchungen(n, b, k, einnahme, ausloeser) {
  const ids = teilbaum(n.id);
  const r = await api("GET", "/api/buchungen" + abfrage({ kategorie_id: n.id, unterkategorien: true, von: b.von, bis: b.bis, pro_seite: 500, sortierung: "datum" }));
  const konten = new Set(k.zustand.konten);
  const spTag = b.sonderposten && b.sonderposten.modus === "ohne" ? b.sonderposten.tag_id : null;
  const liste = r.eintraege.filter((e) => (!konten.size || e.splits.some((s) => konten.has(s.konto_id)))
    && (spTag === null || !(e.tag_ids || []).includes(spTag))).map((e) => {
    const summe = e.splits.filter((s) => ids.has(s.konto_id)).reduce((x, s) => x + s.betrag, 0) * (einnahme ? -1 : 1);
    const bank = e.splits.find((s) => (konten.size ? konten.has(s.konto_id) : BESTAND.has((kontoNach(s.konto_id) || {}).art)));
    return { id: e.id, datum: e.datum, empfaenger: e.empfaenger, verwendungszweck: e.verwendungszweck, fix: false,
      konto_id: bank ? bank.konto_id : n.id, art: summe >= 0 ? (einnahme ? "erstattung" : "ausgabe") : (einnahme ? "ausgabe" : "erstattung"),
      betrag: Math.abs(summe) };
  });
  const mehr = r.gesamt > r.eintraege.length ? ` (die ersten ${r.eintraege.length} von ${r.gesamt})` : "";
  k.zeigen(`${n.name}, ${zeitraumText(b.von, b.bis)}${mehr}`, liste, ausloeser, { einnahmen: einnahme });
}

function kategorieTabelle(tid, wurzeln, b, k, einnahme) {
  if (!wurzeln.length) return leer(einnahme ? "Keine Einnahmen im Zeitraum." : "Keine Ausgaben im Zeitraum.");
  const gesamt = Math.max(1, wurzeln.reduce((x, n) => x + Math.max(n.betrag, 0), 0));
  const mitVergleich = !!b.vergleich;
  const tbody = h("tbody");
  const zeile = (n, ebene) => {
    const offen = { wert: false };
    const kinder = n.kinder.filter((c) => c.betrag || c.vorher);
    const umschalter = kinder.length ? h("button", { type: "button", class: "aufklapp-knopf ea-umschalter", tid: `${tid}-auf-${n.id}`, "aria-expanded": "false",
      "aria-label": `Unterkategorien von ${n.name} zeigen` }) : h("span", { class: "ea-umschalter-platz", "aria-hidden": "true" });
    const tr = h("tr", { class: `klickbar mb-ebene-${Math.min(ebene, 3)}`, tid: `${tid}-${n.id}`, tabindex: "0", role: "button", "data-id": String(n.id),
      "data-betrag": String(n.betrag), "aria-label": `${n.name}: ${betragText(n.betrag)}. Buchungen zeigen` },
    h("td", null, h("span", { class: "mb-name ea-kat-name", stil: { "--stufe": String(ebene) } }, umschalter, n.name)),
    h("td", null, balken(prozent(Math.max(n.betrag, 0), gesamt), einnahme ? "mb-fuell-gut" : "mb-fuell-variabel")),
    h("td", { class: "zahl" }, betragText(n.betrag)),
    h("td", { class: "zahl ea-anteil" }, `${prozent(Math.max(n.betrag, 0), gesamt)} %`),
    mitVergleich ? h("td", { class: "zahl" }, deltaBetrag(n.betrag, n.vorher, !einnahme)) : null);
    tr.knoten = n;
    const unter = kinder.map((c) => zeile(c, ebene + 1)).flat();
    unter.forEach((u) => { u.hidden = true; });
    if (kinder.length) {
      umschalter.addEventListener("click", (ev) => {
        ev.stopPropagation();
        offen.wert = !offen.wert;
        umschalter.setAttribute("aria-expanded", String(offen.wert));
        umschalter.setAttribute("aria-label", `Unterkategorien von ${n.name} ${offen.wert ? "ausblenden" : "zeigen"}`);
        const direkt = new Set(kinder);
        // Eingeklappt verschwindet der ganze Teilbaum; aufgeklappt erscheinen nur die direkten Kinder
        unter.forEach((u) => { if (!offen.wert) u.hidden = true; else if (direkt.has(u.knoten)) u.hidden = false; });
        unter.forEach((u) => { const knopf = u.querySelector(".ea-umschalter"); if (!offen.wert && knopf) knopf.setAttribute("aria-expanded", "false"); });
      });
    }
    return [tr, ...unter];
  };
  tbody.append(...wurzeln.map((n) => zeile(n, 0)).flat());
  // Bei höchstens zwei Hauptkategorien sagen erst die Unterkategorien etwas: gleich aufklappen
  if (wurzeln.length <= 2) tbody.querySelectorAll("tr.mb-ebene-0 .ea-umschalter").forEach((knopf) => knopf.click());
  const tabelle = h("table", { class: "tabelle mb-tabelle mb-baum ea-kategorien", tid },
    h("thead", null, h("tr", null, h("th", { scope: "col" }, "Kategorie"), h("th", { scope: "col" }, h("span", { class: "nur-vorleser" }, "Anteil als Balken")),
      h("th", { scope: "col", class: "zahl" }, "Betrag"), h("th", { scope: "col", class: "zahl ea-anteil" }, "Anteil"),
      mitVergleich ? h("th", { scope: "col", class: "zahl", title: `Vorzeitraum ${zeitraumText(b.vergleich.von, b.vergleich.bis)}` }, "Veränderung") : null)),
    tbody);
  klickbareZeilen(tabelle, (tr, ziel) => kategorieBuchungen(tr.knoten, b, k, einnahme, ziel));
  return h("div", { class: "mb-rollen" }, tabelle);
}

// ------------------------------------------------------------------ Export
function exportMenue(b, k) {
  const konten = k.zustand.konten;
  const p = abfrage({ konto_id: konten.length === 1 ? konten[0] : null, von: b.von, bis: b.bis });
  const menue = h("details", { class: "mb-konten ea-export", tid: "bericht-export" },
    h("summary", { class: "knopf" }, "Exportieren"),
    h("div", { class: "mb-konten-liste ea-export-liste" },
      h("p", { class: "klein" }, `Buchungen ${zeitraumText(b.von, b.bis)}${konten.length === 1 ? `, Konto ${(kontoNach(konten[0]) || {}).name || ""}` : ""}`),
      h("a", { class: "knopf knopf-flach", tid: "export-csv", href: "/api/export/buchungen.csv" + p, download: "" }, "Als CSV-Datei"),
      h("a", { class: "knopf knopf-flach", tid: "export-pdf", href: "/api/export/buchungen.pdf" + p, download: "" }, "Als PDF-Datei")));
  menue.addEventListener("keydown", (ev) => {
    if (ev.key === "Escape" && menue.open) { ev.stopPropagation(); menue.open = false; menue.querySelector("summary").focus(); }
  });
  return menue;
}

// ------------------------------------------------------------------ Einnahmen und Ausgaben
async function eaZeichnen(b, k) {
  if (!k.verlauf) return;
  const f = k.farben;
  const gruen = f.erfolg || "#2f7d4f";
  const x = b.perioden.map((p) => periodeKurz(p, b.intervall));
  const text = (p) => zeitraumText(p.von, p.bis);
  const spuren = [
    { type: "bar", name: "Einnahmen", x, y: b.perioden.map((p) => p.einnahmen), marker: { color: gruen },
      customdata: b.perioden.map((p) => betragText(p.einnahmen)), hovertemplate: mitBetrag("Einnahmen") },
    { type: "bar", name: "Ausgaben", x, y: b.perioden.map((p) => -p.ausgaben), marker: { color: f.variabel },
      customdata: b.perioden.map((p) => betragText(p.ausgaben)), hovertemplate: mitBetrag("Ausgaben") },
    { type: "scatter", mode: b.perioden.length > 40 ? "lines" : "lines+markers", name: "Übrig", x, y: b.perioden.map((p) => p.saldo),
      line: { color: f.fix, width: 2.5 }, marker: { size: 6 }, customdata: b.perioden.map((p) => betragText(p.saldo)), hovertemplate: mitBetrag("Übrig") },
  ];
  const n = x.length;
  const schritt = Math.max(1, Math.ceil(n / (k.verlauf.clientWidth < 520 ? 5 : 14)));
  const plot = await zeichnen(k.verlauf, spuren, plotlyLayout(f, centAchse(spuren.flatMap((s) => s.y)), {
    barmode: "relative", bargap: 0.3, height: 320, margin: RAND, hovermode: "x unified",
    xaxis: { type: "category", linecolor: f.rand, fixedrange: true, tickangle: 0, tickfont: { size: 11 }, tickmode: "array",
      tickvals: x.filter((_, i) => (n - 1 - i) % schritt === 0) },
  }));
  if (!plot) return;
  plot.dataset.perioden = String(n);
  if (n > 1) {
    plot.classList.add("mb-klickbar");
    plot.on("plotly_click", (ev) => {
      const i = ev.points && ev.points.length ? x.indexOf(ev.points[0].x) : -1;
      if (i >= 0) k.setzen({ zeitraum: null, von: b.perioden[i].von, bis: b.perioden[i].bis, intervall: null });
    });
  }
  plot.setAttribute("aria-label", `Einnahmen und Ausgaben ${text(b)} je ${EINHEIT[b.intervall][0]}`);
}

function periodenTabelle(b, k) {
  const t = h("table", { class: "tabelle mb-tabelle", tid: "bericht-ea-tabelle" },
    h("thead", null, h("tr", null, ["Zeitraum", "Einnahmen", "Ausgaben", "Übrig", "Nicht kategorisiert"].map((s, i) => h("th", { scope: "col", class: i ? "zahl" : null }, s)))),
    h("tbody", null, b.perioden.map((p, i) => h("tr", { class: b.perioden.length > 1 ? "klickbar" : null, tabindex: b.perioden.length > 1 ? "0" : null,
      role: b.perioden.length > 1 ? "button" : null, tid: `bericht-ea-zeile-${i}`, "data-von": p.von, "data-bis": p.bis,
      "aria-label": b.perioden.length > 1 ? `${zeitraumText(p.von, p.bis)}: Übrig ${betragText(p.saldo)}. Diesen Zeitraum zeigen` : null },
    h("td", null, zeitraumText(p.von, p.bis)), betragEl("td", p.einnahmen, { class: "zahl" }), betragEl("td", -p.ausgaben, { class: "zahl" }),
    betragEl("td", p.saldo, { class: "zahl" }), h("td", { class: "zahl" }, p.nicht_kategorisiert ? betragText(p.nicht_kategorisiert) : "–")))),
    h("tfoot", null, h("tr", null, h("th", { scope: "row" }, "Zusammen"), betragEl("td", b.gesamt.einnahmen, { class: "zahl" }),
      betragEl("td", -b.gesamt.ausgaben, { class: "zahl" }), betragEl("td", b.gesamt.saldo, { class: "zahl" }),
      h("td", { class: "zahl" }, b.gesamt.nicht_kategorisiert ? betragText(b.gesamt.nicht_kategorisiert) : "–"))));
  mobilKarten(t, ["titel", "info:Einnahmen", "info:Ausgaben", "betrag", "info:nicht kategorisiert"]);
  if (b.perioden.length > 1) klickbareZeilen(t, (tr) => k.setzen({ zeitraum: null, von: tr.dataset.von, bis: tr.dataset.bis, intervall: null }));
  return h("div", { class: "mb-rollen" }, t);
}

function eaKacheln(b) {
  const g = b.gesamt;
  const v = b.vergleich ? b.vergleich.gesamt : null;
  const unk = stamm.konten.find((x) => x.extern_id === UNKATEGORISIERT);
  const tage = Math.round((tag(b.bis > b.heute && b.von <= b.heute ? b.heute : b.bis) - tag(b.von)) / 86400000) + 1;
  const jeMonat = Math.round((g.ausgaben * 365) / (12 * Math.max(tage, 1)));
  return h("div", { class: "mb-kacheln", tid: "mb-kacheln" },
    kachel("ea-kachel-einnahmen", "Einnahmen", betragEl("span", g.einnahmen), v ? veraenderung(g.einnahmen, v.einnahmen, false, "ea-delta-einnahmen") : null),
    kachel("ea-kachel-ausgaben", "Ausgaben", betragEl("span", g.ausgaben), v ? veraenderung(g.ausgaben, v.ausgaben, true, "ea-delta-ausgaben") : null,
      tage >= 45 ? h("span", null, `etwa ${betragText(jeMonat)} je Monat`) : null),
    kachel("ea-kachel-saldo", "Übrig", betragEl("span", g.saldo),
      h("span", null, g.einnahmen > 0 ? `${prozent(Math.max(g.saldo, 0), g.einnahmen)} % der Einnahmen gespart` : "keine Einnahmen"),
      v ? h("span", { tid: "ea-saldo-vorher" }, `Vorzeitraum: ${betragText(v.saldo)}`) : null),
    g.nicht_kategorisiert || (v && v.nicht_kategorisiert)
      ? kachel("ea-kachel-offen", "Nicht kategorisiert", betragEl("span", g.nicht_kategorisiert),
        h("span", null, "zählt weder als Einnahme noch als Ausgabe"),
        unk && g.nicht_kategorisiert ? h("a", { href: `/konten/${unk.id}`, tid: "ea-offen-link", class: "knopf-link" }, "Jetzt zuordnen →") : null)
      : null);
}

export function einnahmenSeite(seite, _param, suche) {
  return berichtRahmen(seite, suche, {
    sonderposten: true, art: "uebersicht", titel: "Einnahmen und Ausgaben", pfad: "/api/berichte/einnahmen-ausgaben",
    lesen: (p) => ({ ...zeitraumLesen(p), intervall: intervallLesen(p), konten: kontenAus(p) }),
    anfrage: (z) => ({ ...zeitraumAnfrage(z), intervall: z.intervall || "auto", konto_id: z.konten, vergleich: "ja" }),
    adresse: (z) => ({ ...zeitraumAdresse(z), intervall: z.intervall, konto: z.konten }),
    beiFehler: kontenFehler,
    steuerung: (b, k) => [zeitraumWahl(b, k),
      kontenWahl(k.zustand.konten.length ? kontenObjekte(k.zustand.konten) : kontenObjekte(bestandIds()), k.zustand.konten,
        (konten) => k.setzen({ konten }), k.merker, "Vorgabe: alle Konten"),
      exportMenue(b, k)],
    stand: (b, k) => [`${zeitraumText(b.von, b.bis)}`, b.bis > b.heute && b.von <= b.heute ? ` (Stand ${datumText(b.heute)})` : "", ".",
      b.vergleich ? ` Verglichen mit ${zeitraumText(b.vergleich.von, b.vergleich.bis)}.` : "",
      k.zustand.konten.length ? ` Konten: ${kontenObjekte(k.zustand.konten).map((x) => x.name).join(", ")}.` : " Alle Konten.",
      " Umbuchungen zwischen eigenen Konten zählen nicht."],
    inhalt: (b, k) => {
      const ausgaben = kategorieBaum(b, "aufwand");
      const einnahmen = kategorieBaum(b, "ertrag");
      k.verlauf = b.perioden.length > 1 ? diagrammEl("bericht-ea-diagramm", "Einnahmen und Ausgaben je Zeitabschnitt") : null;
      const einheit = EINHEIT[b.intervall];
      return [
        eaKacheln(b),
        h("div", { class: "mb-raster" },
          h("div", { class: "mb-breit" }, karte("ea-verlauf", "Verlauf",
            k.verlauf ? "Einnahmen nach oben, Ausgaben nach unten, die Linie zeigt, was übrig blieb. Ein Klick auf einen Balken zeigt diesen Zeitraum genauer." : null,
            h("div", { class: "ea-karten-werkzeuge" }, intervallWahl(b, k)),
            k.verlauf || h("p", { class: "leer", tid: "ea-verlauf-leer" }, `Der Zeitraum ist nur ein${b.intervall === "woche" ? "e" : ""} ${einheit[0]}. Für einen Verlauf eine kleinere Einteilung wählen.`))),
          karte("ea-ausgaben", "Ausgaben nach Kategorie", "Ein Klick auf eine Zeile zeigt die Buchungen; ▸ klappt Unterkategorien auf.",
            kategorieTabelle("ea-ausgaben-tabelle", ausgaben, b, k, false)),
          karte("ea-einnahmen", "Einnahmen nach Kategorie", null, kategorieTabelle("ea-einnahmen-tabelle", einnahmen, b, k, true)),
          h("div", { class: "mb-breit" }, h("details", { class: "karte mb-karte ea-zahlen", tid: "ea-zahlen" },
            h("summary", null, h("h2", null, `Zahlen je ${einheit[0]}`), h("span", { class: "klein" }, mehrzahl(b.perioden.length, einheit[0], einheit[1]))),
            periodenTabelle(b, k))))];
    },
    danach: eaZeichnen,
  });
}

// ------------------------------------------------------------------ Kontostand
export function kontostandSeite(seite, _param, suche) {
  return berichtRahmen(seite, suche, {
    art: "kontostand", titel: "Kontostand", pfad: "/api/berichte/kontostand",
    lesen: (p) => ({ ...zeitraumLesen(p), intervall: intervallLesen(p), konten: kontenAus(p) }),
    anfrage: (z) => ({ ...zeitraumAnfrage(z), intervall: z.intervall || "auto", konto_id: z.konten.length ? z.konten : ohneKredite() }),
    adresse: (z) => ({ ...zeitraumAdresse(z), intervall: z.intervall, konto: z.konten }),
    beiFehler: kontenFehler,
    steuerung: (b, k) => [zeitraumWahl(b, k),
      kontenWahl(b.reihen.map((r) => ({ id: r.konto_id, name: r.name })), k.zustand.konten, (konten) => k.setzen({ konten }), k.merker,
        "Vorgabe: alle Konten ohne Kredite")],
    stand: (b) => [`${zeitraumText(b.von, b.bis)}, Stand jeweils zum Ende ${b.intervall === "woche" ? "der Woche" : b.intervall === "jahr" ? "des Jahres" : b.intervall === "tag" ? "des Tages" : "des Monats"}.`,
      ` Konten: ${b.reihen.map((r) => r.name).join(", ") || "keine"}.`],
    inhalt: (b, k) => {
      const n = b.stichtage.length;
      const summe = b.stichtage.map((_, i) => b.reihen.reduce((x, r) => x + r.werte[i], 0));
      let hoch = 0;
      let tief = 0;
      summe.forEach((w, i) => { if (w > summe[hoch]) hoch = i; if (w < summe[tief]) tief = i; });
      k.diagramm = h("div", { class: "ks-diagramm" });
      k.hinweis = h("p", { class: "klein", tid: "bericht-zoom-hinweis", hidden: true });
      k.tabelle = h("table", { class: "tabelle mb-tabelle", tid: "bericht-tabelle" },
        h("thead", null, h("tr", null, h("th", { scope: "col" }, "Stichtag"), b.reihen.map((r) => h("th", { scope: "col", class: "zahl" }, r.name)),
          b.reihen.length > 1 ? h("th", { scope: "col", class: "zahl" }, "Summe") : null)),
        h("tbody", null, b.stichtage.map((t, i) => h("tr", { tid: `bericht-zeile-${t}` }, h("th", { scope: "row" }, datumText(t)),
          b.reihen.map((r) => betragEl("td", r.werte[i], { class: "zahl", "data-konto-id": String(r.konto_id) })),
          b.reihen.length > 1 ? betragEl("td", summe[i], { class: "zahl ea-summe" }) : null))));
      mobilKarten(k.tabelle, ["titel", ...b.reihen.map(() => (b.reihen.length === 1 ? "betrag" : "info")), ...(b.reihen.length > 1 ? ["betrag"] : [])]);
      return [
        h("div", { class: "mb-kacheln", tid: "mb-kacheln" },
          kachel("ks-kachel-ende", `Stand am ${datumText(b.stichtage[n - 1])}`, betragEl("span", summe[n - 1]), b.reihen.length > 1 ? h("span", null, `${b.reihen.length} Konten zusammen`) : null),
          kachel("ks-kachel-veraenderung", "Veränderung im Zeitraum", betragEl("span", summe[n - 1] - summe[0]), h("span", null, `seit ${datumText(b.stichtage[0])}: ${betragText(summe[0])}`)),
          kachel("ks-kachel-hoch", "Höchster Stand", betragEl("span", summe[hoch]), h("span", null, `am ${datumText(b.stichtage[hoch])}`)),
          kachel("ks-kachel-tief", "Tiefster Stand", betragEl("span", summe[tief]), h("span", null, `am ${datumText(b.stichtage[tief])}`))),
        karte("ks-verlauf", "Verlauf", "Ziehen im Diagramm vergrößert einen Ausschnitt; die Tabelle folgt. Doppelklick zeigt wieder alles.",
          h("div", { class: "ea-karten-werkzeuge" }, intervallWahl(b, k)), k.diagramm),
        karte("ks-tabelle", "Stände je Stichtag", "Der Pfeil vor einer Zeile zeigt die Buchungen seit dem Stichtag davor.", k.hinweis,
          h("div", { class: "mb-rollen" }, k.tabelle))];
    },
    danach: async (b, k) => {
      const plot = await diagrammZeichnen(k.diagramm, b);
      const zeilen = k.tabelle.querySelectorAll("tbody tr");
      const ids = b.reihen.map((r) => r.konto_id);
      aufklappbar(zeilen, (i) => ({ von: i ? plusTage(b.stichtage[i - 1], 1) : b.stichtage[0], bis: b.stichtage[i] }), ids,
        { spalten: 1 + b.reihen.length + (b.reihen.length > 1 ? 1 : 0), praefix: "bericht" });
      zoomFolgen(plot, zeilen, (tr, i) => b.stichtage[i], k.hinweis);
    },
  });
}

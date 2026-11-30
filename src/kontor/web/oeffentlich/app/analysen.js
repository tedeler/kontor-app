/* Berichte mit statistischen Verfahren (Feature statistik, D-340): Trends und Brüche, Prognose, Muster im Verhalten,
   Preise und Laufzeiten. Alle lesen nur GET /api/berichte/…; Beträge kommen als ganze Cent, Anteile als Promille. */
import { betragEl, betragText, datumText, h } from "./kern.js";
import { betragLesen } from "./betrag.js";
import { centAchse, plotlyLayout } from "./seiten.js";
import {
  MONATE_KURZ, RHYTHMUS, WOCHENTAGE, WOCHENTAGE_KURZ, berichtRahmen, diagrammEl, empfName, euroKurz, freieAchse, funke, kachel,
  karte, kontenAus, kontenFehler, kontenText, kontenWahl, leer, mehrzahl, monatText, sortierTabelle, stufen, zeichnen,
} from "./berichtsteile.js";

const RAND = { l: 96, r: 16, t: 30, b: 44 };
const ZEITRAEUME = [[12, "1 Jahr"], [24, "2 Jahre"], [36, "3 Jahre"], [60, "5 Jahre"], [0, "Alles"]];
const monatsMarken = (monate) => monate.map((m) => `${MONATE_KURZ[Number(m.slice(5)) - 1]}<br>${m.slice(0, 4)}`);
const monatKurz = (m) => `${MONATE_KURZ[Number(m.slice(5)) - 1]} ${m.slice(0, 4)}`;
const duenn = (el, x) => { const n = el.clientWidth < 520 ? Math.ceil(x.length / 5) : Math.ceil(x.length / 14); return x.filter((_, i) => (x.length - 1 - i) % n === 0); };
const achseX = (el, x, f) => ({ type: "category", linecolor: f.rand, gridcolor: f.rand, fixedrange: true, tickangle: 0, tickfont: { size: 11 }, tickmode: "array", tickvals: duenn(el, x) });
const zahl = (n) => String(n).replace(/\B(?=(\d{3})+(?!\d))/g, ".");

/** Promille als Prozent mit höchstens einer Nachkommastelle (Ganzzahlarithmetik). */
export function prozentText(p, mitVorzeichen) {
  if (p === null || p === undefined) return "–";
  const neg = p < 0;
  const a = Math.abs(p);
  const text = `${zahl(Math.trunc(a / 10))}${a % 10 ? `,${a % 10}` : ""} %`;
  return `${neg ? "−" : mitVorzeichen && p > 0 ? "+" : ""}${text}`;
}

const pText = (p) => (p === null || p === undefined ? "" : p < 1 ? "p < 0,1 %" : `p = ${prozentText(p)}`);
const anteilProzent = (promille) => `${Math.round(promille / 10)} %`;

function gesichert(signifikant) {
  if (signifikant === true) return h("span", { class: "mb-marke mb-marke-fix", title: "Statistisch gesichert (Signifikanzniveau 5 %)" }, "gesichert");
  if (signifikant === false) return h("span", { class: "mb-marke", title: "Der Unterschied kann Zufall sein" }, "nicht gesichert");
  return h("span", { class: "mb-marke", title: "Für eine Aussage fehlen Monate" }, "zu wenig Daten");
}

/** ▲/▼ mit Betrag; `gutWennWeniger`: weniger ist grün. */
function trendText(betrag, gutWennWeniger, nachsatz) {
  if (!betrag) return h("span", { class: "mb-gleich" }, `● gleichbleibend${nachsatz || ""}`);
  const schlecht = gutWennWeniger ? betrag > 0 : betrag < 0;
  return h("span", { class: `mb-delta mb-${schlecht ? "mehr" : "weniger"}` }, `${betrag > 0 ? "▲" : "▼"} ${betragText(Math.abs(betrag))}${nachsatz || ""}`);
}

const zeitraumWahl = (k) => stufen("mb-zeitraum", "Zeitraum", ZEITRAEUME, k.zustand.monate, (monate) => k.setzen({ monate }));
const zeitraumLesen = (p, vorgabe) => {
  const n = Number(p.get("monate"));
  return ZEITRAEUME.some(([w]) => w === n) && p.get("monate") !== null ? n : vorgabe;
};
const fensterText = (b) => (b.monate.length ? `${mehrzahl(b.monate.length, "ganzer Monat", "ganze Monate")} (${monatKurz(b.monate[0])} – ${monatKurz(b.monate[b.monate.length - 1])}); der laufende Monat zählt nicht.` : "Keine ganzen Monate mit Buchungen.");

// ------------------------------------------------------------------ Trends und Brüche
function trendSatz(t, schnitt) {
  if (!t) return "Zu wenige Monate für einen Trend.";
  if (!t.steigung) return "Kein Trend: Die Ausgaben bleiben im Mittel gleich.";
  const rel = t.je_jahr_promille !== null ? ` (${prozentText(t.je_jahr_promille, true)} des Schnitts von ${betragText(schnitt)})` : "";
  const sicher = t.signifikant === true ? `Der Trend ist statistisch gesichert (Mann-Kendall-Test, ${pText(t.p_promille)}).`
    : t.signifikant === false ? `Der Trend ist nicht gesichert (${pText(t.p_promille)}); er kann Zufall sein.` : "Für eine Aussage zur Sicherheit fehlen Monate.";
  return `Im Trend ${t.je_jahr > 0 ? "steigen" : "sinken"} die Ausgaben um ${betragText(Math.abs(t.je_jahr))} je Jahr${rel}. ${sicher}`;
}

function trendDetail(b, k) {
  const d = b.detail;
  if (!d.werte || !d.werte.length) return leer("Keine Ausgaben im Zeitraum.");
  const schnitt = Math.trunc(d.werte.reduce((a, x) => a + x, 0) / d.werte.length);
  const brueche = d.brueche.length ? h("ul", { class: "mb-liste", tid: "mb-trend-brueche" }, d.brueche.map((x) => h("li", null,
    h("span", { class: "mb-name" }, `Ab ${monatText(x.monat)}`), h("span", null, `${betragText(x.vorher)} → ${betragText(x.nachher)} im Monat `), trendText(x.differenz, true))))
    : h("p", { class: "klein" }, "Kein Strukturbruch: Das Niveau hat sich nicht sprunghaft verschoben.");
  const auffaellig = d.kontrolle.filter((x) => x.status === "auffaellig");
  return [
    h("p", { class: "mb-satz", tid: "mb-trend-satz" }, trendSatz(d.trend, schnitt)),
    k.verlauf,
    h("div", { class: "mb-zwei" },
      h("div", null, h("h3", null, "Strukturbrüche"), brueche),
      h("div", null, h("h3", null, "Auffällige Monate"), auffaellig.length ? h("ul", { class: "mb-liste" }, auffaellig.map((x) => h("li", null,
        h("span", { class: "mb-name" }, monatText(x.monat)), h("span", null, `${betragText(x.wert)} statt etwa ${betragText(x.erwartet)}`))))
        : h("p", { class: "klein" }, "Kein Monat liegt weit außerhalb des Erwartbaren."))),
    d.saison ? h("div", null, h("h3", null, "Saison"), h("p", { class: "klein" }, "Typische Abweichung je Kalendermonat vom gleitenden Jahresschnitt."), k.saison) : null];
}

async function trendZeichnen(b, k) {
  const d = b.detail;
  if (!d.werte || !d.werte.length) return;
  const f = k.farben;
  const x = monatsMarken(b.monate);
  const k2 = d.kontrolle;
  const farbe = k2.map((z) => (z.status === "auffaellig" ? f.gefahr : z.status === "hinweis" ? "#c9781e" : f.fix));
  const band = (name, feld, extra) => ({ type: "scatter", mode: "lines", name, x, y: k2.map((z) => z[feld]), line: { width: 0, color: f.rand }, hoverinfo: "skip", showlegend: false, connectgaps: false, ...extra });
  const spuren = [
    { type: "bar", name: "Ausgaben", x, y: d.werte, marker: { color: farbe }, customdata: d.werte.map((w, i) => `${betragText(w)}${k2[i].erwartet !== null ? ` (erwartet ${betragText(k2[i].erwartet)})` : ""}`),
      hovertemplate: "Ausgaben: %{customdata}<extra></extra>", opacity: 0.85 },
    band("unten", "unten", { line: { width: 1, color: f.text2, dash: "dot" } }),
    band("Erwartbarer Bereich", "oben", { fill: "tonexty", fillcolor: "rgba(120,130,145,0.20)", showlegend: true, line: { width: 1, color: f.text2, dash: "dot" } }),
    { type: "scatter", mode: "lines", name: "Trend (Sen)", x, y: d.linie, line: { color: f.text, width: 2, dash: "dash" }, hoverinfo: "skip" },
  ];
  if (d.segmente.length > 1) {
    const stufe = [];
    d.segmente.forEach((s) => { b.monate.forEach((m, i) => { if (m >= s.von && m <= s.bis) stufe[i] = s.mittel; }); });
    spuren.push({ type: "scatter", mode: "lines", name: "Niveau je Abschnitt", x, y: stufe, line: { color: f.erfolg, width: 3, shape: "hvh" },
      customdata: stufe.map((w) => betragText(w)), hovertemplate: "Niveau: %{customdata}<extra></extra>" });
  }
  const alle = d.werte.concat(d.linie, k2.map((z) => z.oben).filter((w) => w !== null));
  await zeichnen(k.verlauf, spuren, plotlyLayout(f, centAchse(alle), { height: 340, margin: RAND, bargap: 0.2, xaxis: achseX(k.verlauf, x, f) }));
  if (d.saison && k.saison.isConnected) {
    await zeichnen(k.saison, [{ type: "bar", name: "Saison", x: MONATE_KURZ, y: d.saison, marker: { color: d.saison.map((w) => (w > 0 ? f.gefahr : f.erfolg)) },
      customdata: d.saison.map((w) => `${w > 0 ? "+" : ""}${betragText(w)}`), hovertemplate: "%{x}: %{customdata}<extra></extra>" }],
    plotlyLayout(f, centAchse(d.saison), { height: 220, margin: RAND, showlegend: false, xaxis: { type: "category", linecolor: f.rand, fixedrange: true } }));
  }
}

function trendTabelle(b, k) {
  const zeilen = b.kategorien;
  if (!zeilen.length) return leer("Keine Ausgaben im Zeitraum.");
  return sortierTabelle("mb-trends-tabelle", [
    { titel: "Kategorie", wert: (z) => z.name, zelle: (z) => h("span", { class: "mb-name", style: `padding-left:${z.ebene * 1.1}rem` }, z.name) },
    { titel: "Schnitt im Monat", zahl: true, wert: (z) => z.schnitt, zelle: (z) => betragText(z.schnitt) },
    { titel: "Verlauf", kopf: "Verlauf", zelle: (z) => funke(z.verlauf, `Verlauf ${z.name}`) },
    { titel: "Trend je Jahr", zahl: true, wert: (z) => (z.trend ? z.trend.je_jahr : 0), tip: "Sen-Steigung, ohne Saison", zelle: (z) => (z.trend ? [trendText(z.trend.je_jahr, true), " ", gesichert(z.trend.signifikant)] : "–") },
    { titel: "Letzter Bruch", wert: (z) => (z.bruch ? z.bruch.monat : ""), zelle: (z) => (z.bruch ? h("span", { title: `${betragText(z.bruch.vorher)} → ${betragText(z.bruch.nachher)}` },
      `${monatKurz(z.bruch.monat)}: `, trendText(z.bruch.nachher - z.bruch.vorher, true)) : h("span", { class: "mb-gleich" }, "–")) },
    { titel: "Auffällig", wert: (z) => z.auffaellig.length, zahl: true, tip: "Monate der letzten zwölf außerhalb des Erwartbaren", zelle: (z) => (z.auffaellig.length
      ? h("span", { class: "mb-marke mb-marke-warn", title: z.auffaellig.map(monatText).join(", ") }, z.auffaellig.map(monatKurz).join(", ")) : "") },
  ], zeilen, { zeilenTid: (z) => `mb-trend-${z.id}`, zeilenKlasse: (z) => (k.zustand.kategorie === z.id ? "mb-gewaehlt" : ""),
    zeilenText: (z) => `${z.name}. Verlauf zeigen`, beiKlick: (z) => k.setzen({ kategorie: k.zustand.kategorie === z.id ? null : z.id }) });
}

export function trendsSeite(seite, _param, suche) {
  return berichtRahmen(seite, suche, {
    sonderposten: true, art: "trends", titel: "Trends und Brüche", pfad: "/api/berichte/trends",
    lesen: (p) => ({ monate: zeitraumLesen(p, 36), konten: kontenAus(p), kategorie: Number(p.get("kategorie")) || null }),
    anfrage: (z) => ({ monate: z.monate, konto_id: z.konten, kategorie_id: z.kategorie }),
    adresse: (z) => ({ monate: z.monate === 36 ? null : z.monate, konto: z.konten, kategorie: z.kategorie }),
    beiFehler: (e, k) => {
      if (e.code === "kategorie_ungueltig") { k.zustand.kategorie = null; return true; }
      return kontenFehler(e, k);
    },
    steuerung: (b, k) => [zeitraumWahl(k), kontenWahl(b.konten, k.zustand.konten, (konten) => k.setzen({ konten }), k.merker)],
    stand: (b) => [fensterText(b), kontenText(b), ` Signifikanz ab ${b.mindest_monate} Monaten, Saison ab ${b.saison_monate}.`],
    inhalt: (b, k) => {
      const g = b.kategorien;
      const hoch = g.filter((z) => z.ebene === 0 && z.trend && z.trend.signifikant && z.trend.je_jahr > 0).sort((a, c) => c.trend.je_jahr - a.trend.je_jahr);
      const tief = g.filter((z) => z.ebene === 0 && z.trend && z.trend.signifikant && z.trend.je_jahr < 0).sort((a, c) => a.trend.je_jahr - c.trend.je_jahr);
      const bruch = g.filter((z) => z.bruch).sort((a, c) => (a.bruch.monat < c.bruch.monat ? 1 : -1))[0];
      const auff = new Set(g.filter((z) => z.ebene === 0).flatMap((z) => z.auffaellig));
      const gesamt = b.gesamt.trend;
      k.verlauf = diagrammEl("mb-trend-verlauf", "Monatliche Ausgaben mit Trend, Niveau und erwartbarem Bereich");
      k.saison = diagrammEl("mb-trend-saison", "Saisonfigur je Kalendermonat");
      return [
        h("div", { class: "mb-kacheln", tid: "mb-kacheln" },
          kachel("mb-kachel-trend", "Trend aller Ausgaben", gesamt ? trendText(gesamt.je_jahr, true) : "–", gesamt ? h("span", null, "je Jahr, ohne Saison ", gesichert(gesamt.signifikant)) : null),
          kachel("mb-kachel-steigend", "Gesichert steigend", String(hoch.length), hoch[0] ? h("span", null, `am stärksten: ${hoch[0].name}`) : null),
          kachel("mb-kachel-fallend", "Gesichert fallend", String(tief.length), tief[0] ? h("span", null, `am stärksten: ${tief[0].name}`) : null),
          kachel("mb-kachel-bruch", "Jüngster Strukturbruch", bruch ? bruch.name : "–", bruch ? h("span", null, `ab ${monatText(bruch.bruch.monat)}: `, trendText(bruch.bruch.nachher - bruch.bruch.vorher, true, " im Monat")) : null),
          kachel("mb-kachel-auffaellig", "Auffällige Monate", String(auff.size), h("span", null, "in den letzten zwölf Monaten (Hauptkategorien)"))),
        karte("mb-trend-detail", b.detail.name, "Balken: Ausgaben je Monat (rot: weit außerhalb, orange: knapp außerhalb). Grau: erwartbarer Bereich aus den zwölf Vormonaten. Gestrichelt: Trend nach Sen.",
          k.zustand.kategorie ? h("button", { type: "button", class: "knopf-link", tid: "mb-trend-alle", onclick: () => k.setzen({ kategorie: null }) }, "← Alle Ausgaben") : null,
          trendDetail(b, k)),
        karte("mb-trends", "Kategorien", "Trend ohne Saison, gesichert heißt Signifikanzniveau 5 %. Ein Klick zeigt den Verlauf der Kategorie.", h("div", { class: "mb-rollen" }, trendTabelle(b, k)))];
    },
    danach: (b, k) => trendZeichnen(b, k),
  });
}

// ------------------------------------------------------------------ Prognose
function schwelleFeld(b, k) {
  const feld = h("input", { type: "text", inputmode: "decimal", class: "mb-schwelle", tid: "mb-schwelle", "aria-label": "Schwelle in Euro", value: betragText(b.risiko.schwelle).replace(/\s?€$/, "") });
  const setzen = () => {
    const c = betragLesen(feld.value);
    if (c === null || c === "") { feld.setAttribute("aria-invalid", "true"); return; }
    feld.removeAttribute("aria-invalid");
    if (c !== b.risiko.schwelle) k.setzen({ schwelle: c });
  };
  feld.addEventListener("change", setzen);
  feld.addEventListener("keydown", (ev) => { if (ev.key === "Enter") { ev.preventDefault(); setzen(); } });
  return h("label", { class: "mb-feld" }, "Schwelle ", feld, " €");
}

function jahrTabelle(j) {
  const zeilen = j.kategorien;
  if (!zeilen.length) return leer("Keine Ausgaben.");
  return sortierTabelle("mb-jahr-prognose", [
    { titel: "Kategorie", wert: (z) => z.name, zelle: (z) => h("span", { class: "mb-name" }, z.name) },
    { titel: "Bisher", zahl: true, wert: (z) => z.bisher, zelle: (z) => betragText(z.bisher) },
    { titel: "Erwartet im Jahr", zahl: true, wert: (z) => z.erwartet, zelle: (z) => betragText(z.erwartet) },
    { titel: "80-%-Intervall", zahl: true, wert: (z) => z.oben - z.unten, zelle: (z) => h("span", { class: "klein" }, `${euroKurz(z.unten)} – ${euroKurz(z.oben)}`) },
    { titel: "Vorjahr", zahl: true, wert: (z) => z.vorjahr, zelle: (z) => (z.vorjahr ? betragText(z.vorjahr) : "–") },
    { titel: "Gegenüber Vorjahr", zahl: true, wert: (z) => z.erwartet - z.vorjahr, zelle: (z) => (z.vorjahr ? trendText(z.erwartet - z.vorjahr, true) : "–") },
  ], zeilen, { nach: 2 });
}

async function prognoseZeichnen(b, k) {
  const f = k.farben;
  const v = b.verlauf;
  const x = v.tage;
  const flaeche = (name, feld, farbe, extra) => ({ type: "scatter", mode: "lines", name, x, y: v[feld], line: { width: 0, color: farbe }, hoverinfo: "skip", ...extra });
  const spuren = [
    flaeche("p10", "p10", f.fix, { showlegend: false }),
    flaeche("80 % der Fälle", "p90", f.fix, { fill: "tonexty", fillcolor: "rgba(31,95,139,0.14)" }),
    flaeche("p25", "p25", f.fix, { showlegend: false }),
    flaeche("50 % der Fälle", "p75", f.fix, { fill: "tonexty", fillcolor: "rgba(31,95,139,0.26)" }),
    { type: "scatter", mode: "lines", name: "Median", x, y: v.p50, line: { color: f.fix, width: 2.5 },
      customdata: x.map((_, i) => `${betragText(v.p50[i])} (80 %: ${betragText(v.p10[i])} – ${betragText(v.p90[i])})`), hovertemplate: "Median: %{customdata}<extra></extra>" },
    { type: "scatter", mode: "lines", name: "Nur feste Zahlungen", x, y: v.fest, line: { color: f.text2, width: 1.5, dash: "dot", shape: "hv" },
      customdata: v.fest.map((w) => betragText(w)), hovertemplate: "Nur feste Zahlungen: %{customdata}<extra></extra>" },
  ];
  const s = b.risiko.schwelle;
  const achse = freieAchse(v.p10.concat(v.p90, v.fest, [s]));
  await zeichnen(k.faecher, spuren, plotlyLayout(f, achse, { height: 360, margin: { ...RAND, r: 24 },
    shapes: [{ type: "line", xref: "paper", x0: 0, x1: 1, y0: s, y1: s, line: { color: f.gefahr, width: 1.5, dash: "dash" } }],
    annotations: [{ xref: "paper", x: 1, y: s, yanchor: "bottom", xanchor: "right", showarrow: false, text: `Schwelle ${betragText(s)}`, font: { color: f.gefahr, size: 11 } }] }));
  const j = b.jahr;
  const xm = MONATE_KURZ;
  const ist = { type: "bar", name: "Ausgaben", x: xm, y: j.ist, marker: { color: f.fix }, customdata: j.ist.map((w) => (w === null ? "" : betragText(w))), hovertemplate: "Ausgaben: %{customdata}<extra></extra>" };
  const p50 = j.p50.map((w) => w);
  const prog = { type: "bar", name: "Prognose (Median, 80 %)", x: xm, y: p50, marker: { color: "rgba(201,120,30,0.55)", line: { color: f.variabel, width: 1 } },
    error_y: { type: "data", symmetric: false, array: j.p90.map((w, i) => (w === null ? null : w - p50[i])), arrayminus: j.p10.map((w, i) => (w === null ? null : p50[i] - w)), color: f.text2, thickness: 1.2, width: 4 },
    customdata: p50.map((w, i) => (w === null ? "" : `${betragText(w)} (${betragText(j.p10[i])} – ${betragText(j.p90[i])})`)), hovertemplate: "Prognose: %{customdata}<extra></extra>" };
  const alle = j.ist.concat(j.p90).filter((w) => w !== null);
  await zeichnen(k.jahr, [ist, prog], plotlyLayout(f, centAchse(alle.length ? alle : [0]), { height: 300, margin: RAND, barmode: "overlay",
    xaxis: { type: "category", categoryarray: xm, linecolor: f.rand, fixedrange: true } }));
}

export function prognoseSeite(seite, _param, suche) {
  return berichtRahmen(seite, suche, {
    art: "prognose", titel: "Prognose", pfad: "/api/berichte/prognose",
    lesen: (p) => ({ tage: [30, 60, 90].includes(Number(p.get("tage"))) ? Number(p.get("tage")) : 60, konten: kontenAus(p),
      schwelle: /^-?\d+$/.test(p.get("schwelle") || "") ? Number(p.get("schwelle")) : 0 }),
    anfrage: (z) => ({ tage: z.tage, konto_id: z.konten, schwelle: z.schwelle || null }),
    adresse: (z) => ({ tage: z.tage === 60 ? null : z.tage, konto: z.konten, schwelle: z.schwelle || null }), beiFehler: kontenFehler,
    steuerung: (b, k) => [stufen("mb-tage", "Zeitraum", [[30, "30 Tage"], [60, "60 Tage"], [90, "90 Tage"]], b.tage, (tage) => k.setzen({ tage })), schwelleFeld(b, k),
      kontenWahl(b.konten, k.zustand.konten, (konten) => k.setzen({ konten }), k.merker, "Vorgabe: Girokonten")],
    stand: (b) => [`Stand ${datumText(b.heute)}.`, kontenText(b), ` ${zahl(b.simulationen)} Simulationen: feste Zahlungen wie erkannt, variable Ausgaben aus zufällig gezogenen Tagen des letzten Jahres mit gleichem Wochentag.`],
    inhalt: (b, k) => {
      const r = b.risiko;
      const v = b.verlauf;
      const n = v.tage.length - 1;
      const j = b.jahr;
      k.faecher = diagrammEl("mb-prognose-faecher", "Erwarteter Kontostand als Fächer");
      k.jahr = diagrammEl("mb-prognose-jahr", "Ausgaben je Monat mit Prognose bis Jahresende");
      const ve = r.vor_eingang;
      return [
        h("div", { class: "mb-kacheln", tid: "mb-kacheln" },
          kachel("mb-kachel-risiko", `Risiko unter ${betragText(r.schwelle)}`, `${anteilProzent(r.unter_promille)}`, h("span", null, `der Fälle in den nächsten ${b.tage} Tagen`)),
          ve ? kachel("mb-kachel-vor-eingang", `Bis ${datumText(ve.datum)}`, `${anteilProzent(ve.unter_promille)}`, h("span", null, `Risiko vor dem Eingang von ${empfName(ve.empfaenger)}`)) : null,
          kachel("mb-kachel-tief", "Tiefster Stand (Median)", betragEl("span", r.tiefststand.p50), h("span", null, `in 9 von 10 Fällen über ${betragText(r.tiefststand.p10)}`)),
          kachel("mb-kachel-ende", `Stand am ${datumText(v.tage[n])}`, betragEl("span", r.ende.p50), h("span", null, `80 %: ${betragText(r.ende.p10)} – ${betragText(r.ende.p90)}`))),
        karte("mb-faecher", "Kontostand als Fächer", "Dunkel: die mittlere Hälfte der Fälle, hell: 80 %. Die Linie ist der Median, gepunktet der Stand nur mit festen Zahlungen.", k.faecher),
        karte("mb-jahr-hochrechnung", `Hochrechnung ${j.jahr}`, `${j.methode === "holt_winters" ? "Holt-Winters mit Saison" : "Exponentielle Glättung"} aus ${mehrzahl(j.basis_monate, "Monat", "Monaten")}; Intervalle aus zufällig gezogenen Prognosefehlern.`,
          h("div", { class: "mb-kacheln" },
            kachel("mb-kachel-jahr-bisher", "Ausgaben bisher", betragEl("span", j.bisher), h("span", null, `davon ${monatText(j.laufend.monat)}: ${betragText(j.laufend.bisher)}`)),
            kachel("mb-kachel-jahr-erwartet", "Erwartet im Jahr", betragEl("span", j.erwartet), h("span", null, `80 %: ${betragText(j.unten)} – ${betragText(j.oben)}`)),
            kachel("mb-kachel-jahr-vorjahr", `Vorjahr ${j.jahr - 1}`, betragEl("span", j.vorjahr), j.vorjahr ? trendText(j.erwartet - j.vorjahr, true, " erwartet") : null),
            kachel("mb-kachel-jahr-uebrig", "Übrig erwartet", betragEl("span", j.einnahmen.erwartet - j.erwartet), h("span", null, `bei Einnahmen von etwa ${betragText(j.einnahmen.erwartet)}`))),
          k.jahr, h("div", { class: "mb-rollen" }, jahrTabelle(j)))];
    },
    danach: (b, k) => prognoseZeichnen(b, k),
  });
}

// ------------------------------------------------------------------ Muster im Verhalten
function konsumSatz(c) {
  const jv = c.jahresvergleich;
  const teile = [];
  if (jv && jv.mehr_einnahmen > 0) {
    teile.push(`In den letzten zwölf Monaten kamen ${betragText(jv.mehr_einnahmen)} mehr herein als in den zwölf davor; die Ausgaben ${jv.mehr_ausgaben >= 0 ? "stiegen" : "sanken"} um ${betragText(Math.abs(jv.mehr_ausgaben))}.`);
    teile.push(jv.quote_promille >= 1000 ? "Die Ausgaben sind stärker gewachsen als die Einnahmen." : `Von jedem zusätzlichen Euro wurden ${Math.max(0, Math.round(jv.quote_promille / 10))} Cent ausgegeben.`);
  } else if (jv) teile.push(`Die Einnahmen sind nicht gestiegen (${betragText(jv.mehr_einnahmen)}); die Ausgaben ${jv.mehr_ausgaben >= 0 ? "stiegen" : "sanken"} um ${betragText(Math.abs(jv.mehr_ausgaben))}.`);
  if (c.steigung_promille !== null) {
    const aussage = c.unten_promille > 0 ? "Monate mit mehr Einnahmen haben erkennbar höhere Ausgaben."
      : c.oben_promille < 0 ? "Monate mit mehr Einnahmen haben sogar geringere Ausgaben." : "Zwischen Einnahmen und Ausgaben eines Monats zeigt sich kein gesicherter Zusammenhang.";
    teile.push(`Regression je Monat: ${prozentText(c.steigung_promille)} (90-%-Intervall ${prozentText(c.unten_promille)} bis ${prozentText(c.oben_promille)}, R² ${prozentText(c.r2_promille)}). ${aussage}`);
  }
  return teile.join(" ");
}

function rasterKarte(r) {
  const alle = r.werte.flat();
  const max = Math.max(1, ...alle);
  const min = Math.min(...alle);
  const stufe = (w) => (w <= 0 ? 0 : Math.min(4, 1 + Math.floor(((w - min) / Math.max(max - min, 1)) * 3.999)));
  return h("div", { class: "mb-muster-raster", tid: "mb-muster-raster", role: "table", "aria-label": "Variable Ausgaben je Tag nach Wochentag und Monatsabschnitt" },
    h("div", { role: "row", class: "mb-muster-zeile" }, h("span", { role: "columnheader" }), r.spalten.map((s) => h("span", { role: "columnheader", class: "mb-muster-kopf" }, s)),
      h("span", { role: "columnheader", class: "mb-muster-kopf" }, "Schnitt")),
    r.werte.map((zeile, w) => h("div", { role: "row", class: "mb-muster-zeile" },
      h("span", { role: "rowheader", class: "mb-muster-tag", title: WOCHENTAGE[w] }, h("span", { class: "mb-lang" }, WOCHENTAGE[w]), h("span", { class: "mb-kurz" }, WOCHENTAGE_KURZ[w])),
      zeile.map((wert, s) => h("span", { role: "cell", class: `mb-muster-zelle mb-hitze-${stufe(wert)}`, title: `${WOCHENTAGE[w]}, ${r.spalten[s]}: ${betragText(wert)} je Tag` }, euroKurz(wert))),
      h("span", { role: "cell", class: "mb-muster-zelle mb-muster-schnitt" }, euroKurz(r.wochentage[w])))));
}

function konzentrationListe(ko) {
  return h("ul", { class: "mb-liste", tid: "mb-konzentration-liste" }, ko.empfaenger_top.slice(0, 6).map((e) => h("li", null,
    h("span", { class: "mb-name" }, empfName(e.empfaenger)), h("span", null, `${anteilProzent(e.anteil_promille)} · zusammen ${anteilProzent(e.kumuliert_promille)}`))));
}

async function musterZeichnen(b, k) {
  const f = k.farben;
  const c = b.konsum;
  if (c.punkte.length) {
    const ein = c.punkte.map((p) => p.einnahmen);
    const aus = c.punkte.map((p) => p.ausgaben);
    const spuren = [{ type: "scatter", mode: "markers", name: "Monate", x: ein, y: aus, marker: { color: f.fix, size: 8, opacity: 0.75 },
      customdata: c.punkte.map((p) => `${monatText(p.monat)}: ${betragText(p.einnahmen)} ein, ${betragText(p.ausgaben)} aus`), hovertemplate: "%{customdata}<extra></extra>" }];
    if (c.steigung_promille !== null) {
      const lo = Math.min(...ein);
      const hi = Math.max(...ein);
      spuren.push({ type: "scatter", mode: "lines", name: "Regression", x: [lo, hi], y: [lo, hi].map((e) => c.achse_cent + (e * c.steigung_promille) / 1000), line: { color: f.variabel, width: 2 }, hoverinfo: "skip" });
    }
    const ax = freieAchse(ein);
    await zeichnen(k.konsum, spuren, plotlyLayout(f, freieAchse(aus), { height: 300, margin: RAND, hovermode: "closest",
      xaxis: { tickmode: "array", tickvals: ax.tickvals, ticktext: ax.tickvals.map(euroKurz), range: ax.range, tickangle: 0, gridcolor: f.rand, linecolor: f.rand, fixedrange: true, title: { text: "Einnahmen im Monat", font: { size: 11 } } } }));
  }
  const s = b.sparquote;
  const x = monatsMarken(b.monate);
  if (x.length) {
    const prozent = (p) => (p === null ? null : p / 10);
    const ma = s.monatlich.map(prozent);
    const ro = s.rollierend.map(prozent);
    const werte = ma.concat(ro).filter((w) => w !== null);
    const lo = Math.min(0, ...werte);
    const hi = Math.max(10, ...werte);
    await zeichnen(k.sparquote, [
      { type: "bar", name: "Je Monat", x, y: ma, marker: { color: ma.map((w) => (w !== null && w < 0 ? f.gefahr : "rgba(47,125,79,0.45)")) }, hovertemplate: "Je Monat: %{y:.1f} %<extra></extra>" },
      { type: "scatter", mode: "lines", name: "Über zwölf Monate", x, y: ro, line: { color: f.erfolg, width: 3 }, hovertemplate: "Zwölf Monate: %{y:.1f} %<extra></extra>", connectgaps: false }],
    { ...plotlyLayout(f, { tickvals: [], ticktext: [], range: [lo, hi] }, { height: 280, margin: { ...RAND, l: 56 }, xaxis: achseX(k.sparquote, x, f) }),
      yaxis: { ticksuffix: " %", range: [Math.floor(lo / 10) * 10, Math.ceil(hi / 10) * 10], gridcolor: f.rand, zeroline: true, zerolinecolor: f.text2, fixedrange: true } });
  }
  const z = b.zahltag;
  if (z) {
    const xt = z.tage.map((t) => t.tag);
    const m = z.tage.map((t) => t.schnitt);
    await zeichnen(k.zahltag, [{ type: "bar", name: "Variable Ausgaben je Tag", x: xt, y: m,
      marker: { color: xt.map((t) => (t < z.frueh_tage ? f.variabel : f.fix)) },
      error_y: { type: "data", symmetric: false, array: z.tage.map((t) => t.oben - t.schnitt), arrayminus: z.tage.map((t) => t.schnitt - Math.max(t.unten, 0)), color: f.text2, thickness: 1, width: 2 },
      customdata: z.tage.map((t) => `${betragText(t.schnitt)} (95 %: ${betragText(Math.max(t.unten, 0))} – ${betragText(t.oben)}, ${t.n} Zyklen)`),
      hovertemplate: "Tag %{x}: %{customdata}<extra></extra>" }],
    plotlyLayout(f, centAchse(z.tage.map((t) => t.oben)), { height: 280, margin: RAND, showlegend: false,
      xaxis: { type: "linear", linecolor: f.rand, fixedrange: true, dtick: 7, title: { text: "Tage seit dem Eingang", font: { size: 11 } } } }));
  }
  const lz = b.konzentration.lorenz;
  if (lz.length > 2) {
    await zeichnen(k.lorenz, [
      { type: "scatter", mode: "lines", name: "Gleichverteilung", x: [0, 100], y: [0, 100], line: { color: f.text2, width: 1, dash: "dot" }, hoverinfo: "skip" },
      { type: "scatter", mode: "lines", name: "Lorenzkurve", x: lz.map((p) => p[0] / 10), y: lz.map((p) => p[1] / 10), line: { color: f.fix, width: 2.5 }, fill: "tonexty", fillcolor: "rgba(31,95,139,0.12)",
        hovertemplate: "Die kleinsten %{x:.0f} % der Buchungen: %{y:.0f} % der Summe<extra></extra>" }],
    { ...plotlyLayout(f, { tickvals: [], ticktext: [], range: [0, 100] }, { height: 280, margin: { ...RAND, l: 56 }, hovermode: "closest",
      xaxis: { range: [0, 100], ticksuffix: " %", gridcolor: f.rand, linecolor: f.rand, fixedrange: true, title: { text: "Anteil der Buchungen (aufsteigend)", font: { size: 11 } } } }),
    yaxis: { range: [0, 100], ticksuffix: " %", gridcolor: f.rand, fixedrange: true } });
  }
}

export function musterSeite(seite, _param, suche) {
  return berichtRahmen(seite, suche, {
    sonderposten: true, art: "muster", titel: "Muster im Verhalten", pfad: "/api/berichte/muster",
    lesen: (p) => ({ monate: zeitraumLesen(p, 24), konten: kontenAus(p) }),
    anfrage: (z) => ({ monate: z.monate, konto_id: z.konten }), adresse: (z) => ({ monate: z.monate === 24 ? null : z.monate, konto: z.konten }), beiFehler: kontenFehler,
    steuerung: (b, k) => [zeitraumWahl(k), kontenWahl(b.konten, k.zustand.konten, (konten) => k.setzen({ konten }), k.merker)],
    stand: (b) => [fensterText(b), kontenText(b), " Umbuchungen zwischen eigenen Konten zählen nicht."],
    inhalt: (b, k) => {
      const c = b.konsum;
      const s = b.sparquote;
      const z = b.zahltag;
      const ko = b.konzentration;
      const jv = c.jahresvergleich;
      const letzte = s.rollierend.filter((w) => w !== null).pop();
      for (const [name, tid, text] of [["konsum", "mb-muster-konsum", "Einnahmen und Ausgaben je Monat"], ["sparquote", "mb-muster-sparquote", "Sparquote je Monat und über zwölf Monate"],
        ["zahltag", "mb-muster-zahltag", "Variable Ausgaben nach Tagen seit dem Geldeingang"], ["lorenz", "mb-muster-lorenz", "Lorenzkurve der Ausgaben"]]) k[name] = diagrammEl(tid, text);
      return [
        h("div", { class: "mb-kacheln", tid: "mb-kacheln" },
          kachel("mb-kachel-konsum", "Von mehr Einkommen ausgegeben", jv && jv.quote_promille !== null ? anteilProzent(Math.max(jv.quote_promille, 0)) : "–",
            jv ? h("span", null, `${betragText(jv.mehr_einnahmen)} mehr Einnahmen, ${betragText(jv.mehr_ausgaben)} mehr Ausgaben`) : h("span", null, "braucht 24 Monate")),
          kachel("mb-kachel-sparquote", "Sparquote über zwölf Monate", letzte !== undefined ? prozentText(letzte) : "–",
            s.median_promille !== null ? h("span", null, `je Monat meist ${prozentText(s.unteres_quartil)} bis ${prozentText(s.oberes_quartil)}`) : null,
            s.negativ ? h("span", { class: "mb-mehr" }, `${mehrzahl(s.negativ, "Monat", "Monate")} mit Minus`) : null),
          kachel("mb-kachel-zahltag", "Erste Woche nach dem Eingang", z && z.verhaeltnis_promille !== null ? prozentText(z.verhaeltnis_promille - 1000, true) : "–",
            z ? h("span", null, `${betragText(z.frueh_schnitt)} statt ${betragText(z.spaet_schnitt)} je Tag `, gesichert(z.signifikant)) : null),
          kachel("mb-kachel-konzentration", "Größte 20 % der Buchungen", ko.top20_promille !== null ? anteilProzent(ko.top20_promille) : "–",
            h("span", null, `der Ausgaben; Gini ${prozentText(ko.gini_promille)}`))),
        h("div", { class: "mb-raster" },
          karte("mb-konsum", "Mehr verdient, mehr ausgegeben?", "Jeder Punkt ist ein Monat; die Linie ist die Regression der Ausgaben auf die Einnahmen.",
            h("p", { class: "mb-satz", tid: "mb-konsum-satz" }, konsumSatz(c)), k.konsum),
          karte("mb-sparquote", "Sparquote", "Anteil der Einnahmen, der übrig blieb. Die Linie glättet über zwölf Monate.", k.sparquote),
          karte("mb-zahltag", "Nach dem Geldeingang", z ? `Variable Ausgaben je Tag nach dem Eingang von ${empfName(z.quelle)} (${mehrzahl(z.zyklen, "Zyklus", "Zyklen")}), mit 95-%-Intervall. Die erste Woche ist orange.` : null,
            z ? [h("p", { class: "mb-satz", tid: "mb-zahltag-satz" }, z.verhaeltnis_promille === null ? "" :
              `In der ersten Woche nach dem Eingang gehen je Tag ${prozentText(Math.abs(z.verhaeltnis_promille - 1000))} ${z.verhaeltnis_promille >= 1000 ? "mehr" : "weniger"} ab als danach. `
              + (z.signifikant === true ? `Das ist statistisch gesichert (Vorzeichen-Permutationstest, ${pText(z.p_promille)}).` : z.signifikant === false ? `Das kann Zufall sein (${pText(z.p_promille)}).` : "")), k.zahltag]
              : leer("Keine regelmäßige Einnahmequelle gefunden.")),
          karte("mb-wochenraster", "Wann Geld ausgegeben wird", "Variable Ausgaben je Kalendertag nach Wochentag und Abschnitt des Monats, ohne feste Zahlungen.", rasterKarte(b.raster)),
          karte("mb-konzentration", "Wenige große oder viele kleine Ausgaben?", `Letzte zwölf Monate: ${zahl(ko.anzahl)} Buchungen. ${ko.anteil_empfaenger_80 ? `${mehrzahl(ko.anteil_empfaenger_80, "Empfänger macht", "Empfänger machen")} 80 % der Ausgaben aus (von ${ko.empfaenger_anzahl}).` : ""}`,
            k.lorenz, konzentrationListe(ko)),
          karte("mb-quellen", "Woher das Einkommen kommt", ko.einnahmen.hhi_promille !== null ? `Herfindahl-Index ${prozentText(ko.einnahmen.hhi_promille)}: so verteilt wie auf ${(ko.einnahmen.effektiv_zehntel / 10).toLocaleString("de-DE")} gleich große Quellen.` : null,
            ko.einnahmen.quellen.length ? h("ul", { class: "mb-liste" }, ko.einnahmen.quellen.map((q) => h("li", null, h("span", { class: "mb-name" }, empfName(q.empfaenger)),
              h("span", null, `${betragText(q.summe)} · ${anteilProzent(q.anteil_promille)}`)))) : leer("Keine Einnahmen.")))];
    },
    danach: (b, k) => musterZeichnen(b, k),
  });
}

// ------------------------------------------------------------------ Preise und Laufzeiten
async function preiseZeichnen(b, k) {
  const f = k.farben;
  const t = b.teuerung;
  if (t.index.length > 1) {
    const x = monatsMarken(t.monate);
    const y = t.index.map((w) => w / 100);
    await zeichnen(k.index, [{ type: "scatter", mode: "lines", name: "Index", x, y, line: { color: f.gefahr, width: 2.5, shape: "hv" }, fill: "tozeroy", fillcolor: "rgba(168,35,29,0.06)",
      hovertemplate: "%{y:.2f}<extra></extra>" }],
    { ...plotlyLayout(f, { tickvals: [], ticktext: [], range: [0, 1] }, { height: 260, margin: { ...RAND, l: 56 }, showlegend: false, xaxis: achseX(k.index, x, f) }),
      yaxis: { range: [Math.min(...y) - 1, Math.max(...y) + 1], gridcolor: f.rand, fixedrange: true, tickformat: ".0f" } });
  }
  const kurve = b.laufzeiten.kurve;
  const ende = Math.max(b.laufzeiten.laengste, kurve[kurve.length - 1].monate);
  const x = kurve.map((p) => p.monate).concat([ende]);
  const y = kurve.map((p) => p.ueberleben_promille / 10).concat([kurve[kurve.length - 1].ueberleben_promille / 10]);
  await zeichnen(k.laufzeit, [{ type: "scatter", mode: "lines", name: "Noch laufend", x, y, line: { color: f.fix, width: 2.5, shape: "hv" },
    hovertemplate: "Nach %{x} Monaten laufen noch %{y:.0f} %<extra></extra>" }],
  { ...plotlyLayout(f, { tickvals: [], ticktext: [], range: [0, 100] }, { height: 260, margin: { ...RAND, l: 56 }, showlegend: false, hovermode: "closest",
    xaxis: { range: [0, Math.max(ende, 1)], gridcolor: f.rand, linecolor: f.rand, fixedrange: true, title: { text: "Monate seit der ersten Zahlung", font: { size: 11 } } } }),
  yaxis: { range: [0, 102], ticksuffix: " %", gridcolor: f.rand, fixedrange: true } });
}

function preisTabelle(t) {
  if (!t.vertraege.length) return leer("Keine Preisänderung in den letzten zwölf Monaten.");
  return sortierTabelle("mb-preise-tabelle", [
    { titel: "Vertrag", wert: (v) => empfName(v.empfaenger), zelle: (v) => [h("span", { class: "mb-name" }, empfName(v.empfaenger), v.status === "beendet" ? h("span", { class: "mb-marke" }, "beendet") : null),
      h("span", { class: "klein" }, RHYTHMUS[v.rhythmus] || v.rhythmus)] },
    { titel: "Seit", wert: (v) => v.datum, zelle: (v) => datumText(v.datum) },
    { titel: "Vorher", zahl: true, wert: (v) => v.vorher, zelle: (v) => betragText(v.vorher) },
    { titel: "Jetzt", zahl: true, wert: (v) => v.jetzt, zelle: (v) => betragText(v.jetzt) },
    { titel: "Änderung", zahl: true, wert: (v) => v.aenderung_promille, zelle: (v) => h("span", { class: `mb-delta mb-${v.jetzt > v.vorher ? "mehr" : "weniger"}` }, prozentText(v.aenderung_promille, true)) },
    { titel: "Im Jahr", zahl: true, wert: (v) => v.je_jahr, zelle: (v) => trendText(v.je_jahr, true) },
  ], t.vertraege, { nach: 5 });
}

function laufzeitTabelle(l) {
  const laufend = l.vertraege.filter((v) => v.status !== "beendet");
  if (!l.vertraege.length) return leer("Keine wiederkehrenden Zahlungen erkannt.");
  return sortierTabelle("mb-laufzeit-tabelle", [
    { titel: "Vertrag", wert: (v) => empfName(v.empfaenger), zelle: (v) => [h("span", { class: "mb-name" }, empfName(v.empfaenger), v.status === "beendet" ? h("span", { class: "mb-marke" }, "beendet") : null),
      h("span", { class: "klein" }, `${betragText(v.betrag)} ${RHYTHMUS[v.rhythmus] || v.rhythmus}`)] },
    { titel: "Seit", wert: (v) => v.erste, zelle: (v) => datumText(v.erste) },
    { titel: "Laufzeit", zahl: true, wert: (v) => v.monate, zelle: (v) => (v.ab_beginn ? h("span", { title: "Seit Beginn der Daten; der Vertrag kann älter sein" }, `≥ ${mehrzahl(v.monate, "Monat", "Monate")}`) : mehrzahl(v.monate, "Monat", "Monate")) },
    { titel: "Einordnung", wert: (v) => (v.ueberleben_promille === null ? 2000 : v.ueberleben_promille), tip: "Anteil der Verträge, die mindestens so lange laufen (Kaplan-Meier)",
      zelle: (v) => (v.status === "beendet" ? h("span", { class: "klein" }, `beendet nach ${mehrzahl(v.monate, "Monat", "Monaten")}`)
        : v.ab_beginn ? h("span", { class: "klein" }, "seit Beginn der Daten")
          : h("span", { class: v.ueberleben_promille <= 500 ? "mb-mehr" : null }, `${anteilProzent(v.ueberleben_promille)} der Verträge werden so alt`)) },
  ], laufend.concat(l.vertraege.filter((v) => v.status === "beendet")), { nach: 2 });
}

export function preiseSeite(seite, _param, suche) {
  return berichtRahmen(seite, suche, {
    art: "preise", titel: "Preise und Laufzeiten", pfad: "/api/berichte/preise",
    lesen: (p) => ({ konten: kontenAus(p) }), anfrage: (z) => ({ konto_id: z.konten }), adresse: (z) => ({ konto: z.konten }), beiFehler: kontenFehler,
    steuerung: (b, k) => [kontenWahl(b.konten, k.zustand.konten, (konten) => k.setzen({ konten }), k.merker)],
    stand: (b) => [`Stand ${datumText(b.heute)}.`, kontenText(b), " Grundlage sind die erkannten wiederkehrenden Zahlungen; Verträge vor Beginn der Daten erscheinen mit der ersten erfassten Zahlung."],
    inhalt: (b, k) => {
      const t = b.teuerung;
      const l = b.laufzeiten;
      k.index = diagrammEl("mb-preise-index", "Persönlicher Preisindex der Verträge");
      k.laufzeit = diagrammEl("mb-preise-laufzeit", "Anteil noch laufender Verträge nach Laufzeit");
      const median = l.median_monate !== null ? mehrzahl(l.median_monate, "Monat", "Monate") : l.beendet ? `über ${mehrzahl(l.laengste, "Monat", "Monate")}` : "–";
      return [
        h("div", { class: "mb-kacheln", tid: "mb-kacheln" },
          kachel("mb-kachel-teuerung", "Teuerung der Verträge", t.rate_12_promille !== null ? prozentText(t.rate_12_promille, true) : "–", h("span", null, "in zwölf Monaten, Festpreisverträge")),
          kachel("mb-kachel-mehrkosten", "Mehrkosten im Jahr", betragEl("span", t.mehr_je_jahr), h("span", null, `aus ${mehrzahl(t.vertraege.length, "Preisänderung", "Preisänderungen")} in zwölf Monaten`)),
          kachel("mb-kachel-median", "Typische Laufzeit", median, h("span", null, "Median nach Kaplan-Meier")),
          kachel("mb-kachel-vertraege", "Verträge", String(l.laufend), h("span", null, `laufend, ${l.beendet} beendet`))),
        h("div", { class: "mb-raster" },
          karte("mb-teuerung", "Persönlicher Preisindex", `Verketteter Index der ${mehrzahl(t.anzahl, "Festpreisvertrag", "Festpreisverträge")}, gewichtet mit der Menge im Jahr; 100 = ${t.monate.length ? monatText(t.monate[0]) : "Beginn"}.${t.ohne_festpreis ? ` ${mehrzahl(t.ohne_festpreis, "Serie mit wechselnden Beträgen bleibt", "Serien mit wechselnden Beträgen bleiben")} außen vor.` : ""}`,
            t.index.length > 1 ? k.index : leer("Zu wenige Monate.")),
          karte("mb-laufzeit", "Wie lange Verträge laufen", "Kaplan-Meier-Kurve: Anteil der Verträge, die nach so vielen Monaten noch laufen. Laufende Verträge zählen bis heute.", k.laufzeit),
          h("div", { class: "mb-breit" }, karte("mb-preisaenderungen", "Preisänderungen der letzten zwölf Monate", "Je Vertrag die letzte Änderung.", h("div", { class: "mb-rollen" }, preisTabelle(t)))),
          h("div", { class: "mb-breit" }, karte("mb-laufzeiten", "Laufzeiten", "Erreichen nur wenige Verträge das Alter eines laufenden Vertrags, lohnt ein Blick darauf. Verträge seit Beginn der Daten können älter sein.", h("div", { class: "mb-rollen" }, laufzeitTabelle(l)))))];
    },
    danach: (b, k) => preiseZeichnen(b, k),
  });
}


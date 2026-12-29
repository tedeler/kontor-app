/* Kontor – Kategorienbaum (oberflaeche.md 13.1), Kontextmenü für Konten (8.2), Ziehen (10) und Gesten (16.4). */
import { aktion, api, baumFolge, betragEl, betragText, datumText, h, istVerdeckt, kontoNach, kontoPfad, melde, oberflaeche, stamm } from "./kern.js";
import { kategorienZusammenfuehren, kontextmenue, kontoDialog, kontoEinstellungen, kontoLoeschen, menuePosition,
  zielAuswahl } from "./ui.js";

// ------------------------------------------------------------------ Kontextmenü für Konten und Kategorien (8.2)
export function kontoMenue(konto, x, y, ausloeser, optionen) {
  const o = optionen || {};
  const istKategorie = konto.art === "aufwand" || konto.art === "ertrag";
  // Mehrfachauswahl im Kategorienbaum: Zusammenführen wirkt auf alle markierten, wenn der Eintrag dazugehört (D-126)
  const markierte = o.markierte ? o.markierte() : [];
  const quellen = markierte.some((k) => k.id === konto.id) ? markierte : [konto];
  kontextmenue(x, y, [
    istKategorie ? { tid: "km-kategorie-zusammenfuehren",
      text: quellen.length > 1 ? `${quellen.length} Kategorien zusammenführen in…` : "Zusammenführen in…",
      tun: () => kategorienZusammenfuehren(quellen, ausloeser) } : null,
    { tid: "km-konto-oeffnen", text: "Öffnen", tun: () => oberflaeche.gehe(`/konten/${konto.id}`) },
    { tid: "km-konto-umbenennen", text: "Umbenennen…", tun: () => umbenennen(konto, o.namensZelle ? o.namensZelle() : null) },
    { tid: "km-konto-einstellungen", text: "Einstellungen…", tun: () => kontoEinstellungen(konto, ausloeser) },
    { tid: "km-konto-unterkonto", text: "Unterkonto anlegen…",
      tun: () => kontoDialog({ titel: `Unterkonto von „${konto.name}“`, art: konto.art, eltern_id: konto.id }, ausloeser) },
    { tid: "km-konto-verschieben", text: istKategorie && quellen.length > 1 ? `${quellen.length} Kategorien verschieben nach…`
      : "Verschieben nach…", tun: () => verschieben(istKategorie ? quellen : [konto], ausloeser) },
    { tid: "km-konto-loeschen", text: "Löschen…", tun: () => kontoLoeschen(konto, ausloeser) },
  ].filter(Boolean), ausloeser);
}

/** „Verschieben nach…“ (8.2): Auswahl der Oberkategorie mit Suche (D-326); Kategorien über den Sammelendpunkt. */
export async function verschieben(konten, ausloeser) {
  const w = await zielAuswahl(konten, ausloeser);
  if (!w) return;
  const konto = konten[0];
  if (konto.art === "aufwand" || konto.art === "ertrag") { await kategorienVerschieben(konten, w.eltern_id); return; }
  if ((w.eltern_id ?? null) === (konto.eltern_id ?? null)) return;
  try {
    await aktion(() => api("PATCH", `/api/konten/${konto.id}`, { eltern_id: w.eltern_id }),
      { erfolg: `„${konto.name}“ verschoben.` });
  } catch (e) { /* gemeldet */ }
}

// D-326: zuletzt verschobene Kategorien werden nach dem Neuzeichnen kurz hervorgehoben, gewählt und fokussiert
let frisch = { ids: new Set(), bis: 0, fokus: null };
let statusMelden = null;

/** Verschiebt Kategorien als eine Änderung (`POST /api/kategorien/verschieben`); die neue Oberkategorie und ihre
 *  Vorfahren werden aufgeklappt. Liegen alle schon dort, geschieht nichts. */
export async function kategorienVerschieben(konten, elternId) {
  const ziel = elternId ?? null;
  if (!konten.length || konten.every((k) => (k.eltern_id ?? null) === ziel)) return;
  const zielName = ziel === null ? "oberste Ebene" : kontoPfad(kontoNach(ziel));
  const text = konten.length > 1 ? `${konten.length} Kategorien nach „${zielName}“ verschoben.`
    : `„${konten[0].name}“ nach „${zielName}“ verschoben.`;
  for (let e = ziel, n = 0; e !== null && n < 100; n++) {
    zugeklappt.delete(e);
    const k = kontoNach(e);
    e = k ? k.eltern_id ?? null : null;
  }
  markiert.clear();
  for (const k of konten) markiert.add(k.id);
  frisch = { ids: new Set(konten.map((k) => k.id)), bis: Date.now() + 2500, fokus: konten[0].id };
  try {
    await aktion(() => api("POST", "/api/kategorien/verschieben", { konto_ids: konten.map((k) => k.id), eltern_id: ziel }),
      { erfolg: text });
    if (statusMelden) statusMelden(text);
  } catch (e) { frisch = { ids: new Set(), bis: 0, fokus: null }; /* gemeldet */ }
}

/** Eingabe `umbenennen-eingabe` an Ort und Stelle (Enter → PATCH, Esc bricht ab). */
export function umbenennen(konto, zelle) {
  const ort = zelle && zelle.isConnected ? zelle : null;
  const eingabe = h("input", { type: "text", tid: "umbenennen-eingabe", value: konto.name, maxlength: "200",
    "aria-label": `Neuer Name für ${konto.name}`, class: "umbenennen" });
  let fertig = false;
  const alt = ort ? [...ort.childNodes] : null;
  const zurueck = () => {
    if (ort) ort.replaceChildren(...alt);
    else eingabe.closest(".umbenennen-huelle")?.remove();
  };
  async function uebernehmen() {
    if (fertig) return;
    fertig = true;
    const neu = eingabe.value.trim();
    zurueck();
    if (!neu || neu === konto.name) return;
    try {
      await aktion(() => api("PATCH", `/api/konten/${konto.id}`, { name: neu }), { erfolg: `Umbenannt in „${neu}“.` });
    } catch (e) { /* gemeldet */ }
  }
  eingabe.addEventListener("keydown", (e) => {
    e.stopPropagation();
    if (e.key === "Enter") { e.preventDefault(); uebernehmen(); }
    else if (e.key === "Escape") { e.preventDefault(); fertig = true; zurueck(); }
  });
  eingabe.addEventListener("blur", () => { if (!fertig) { fertig = true; zurueck(); } });
  for (const t of ["click", "dblclick", "pointerdown", "contextmenu"]) eingabe.addEventListener(t, (e) => e.stopPropagation());
  if (ort) ort.replaceChildren(eingabe);
  else document.body.append(h("div", { class: "umbenennen-huelle" }, eingabe));
  eingabe.focus();
  eingabe.select();
}

// ------------------------------------------------------------------ Ziehen mit der Maus (10)
/**
 * Zeigerbasiertes Ziehen (echte Mausereignisse, Schwelle 4 px). `ziel(x, y)` liefert {el, annehmen} oder null;
 * `ablegen(ziel)` wirkt. Danach wird der folgende Klick unterdrückt.
 */
export function ziehbar(el, optionen) {
  el.addEventListener("pointerdown", (ev) => {
    if (ev.pointerType !== "mouse" || ev.button !== 0) return;
    if (ev.target.closest("button, input, select, a, textarea, [data-nicht-ziehen]")) return;
    const quelle = optionen.quelle(ev);
    if (!quelle) return;
    const x0 = ev.clientX;
    const y0 = ev.clientY;
    let laeuft = false;
    let geist = null;
    let aktuell = null;
    const markieren = (z) => {
      if (aktuell) { delete aktuell.el.dataset.ablage; delete aktuell.el.dataset.ablageOrt; }
      aktuell = z;
      if (z) {
        z.el.dataset.ablage = z.annehmen ? "ja" : "nein";
        if (z.ort) z.el.dataset.ablageOrt = z.ort;   // D-326: hinein, davor, danach
      }
    };
    const bewegen = (e) => {
      if (!laeuft) {
        if (Math.abs(e.clientX - x0) < 4 && Math.abs(e.clientY - y0) < 4) return;
        laeuft = true;
        try { el.setPointerCapture(ev.pointerId); } catch (f) { /* ohne Erfassung */ }
        if (optionen.start) optionen.start(quelle);
        geist = h("div", { class: "zieh-geist", "aria-hidden": "true" }, optionen.text(quelle));
        document.body.append(geist);
        document.documentElement.classList.add("zieht");
      }
      e.preventDefault();
      geist.style.left = e.clientX + 12 + "px";
      geist.style.top = e.clientY + 8 + "px";
      markieren(optionen.ziel(e.clientX, e.clientY, quelle));
    };
    // D-326: Esc bricht das Ziehen ab, ohne etwas zu ändern
    const taste = (e) => {
      if (e.key !== "Escape" || !laeuft) return;
      e.preventDefault();
      e.stopPropagation();
      ende({ type: "abbruch" });
    };
    const ende = (e) => {
      document.removeEventListener("pointermove", bewegen, true);
      document.removeEventListener("pointerup", ende, true);
      document.removeEventListener("pointercancel", ende, true);
      document.removeEventListener("keydown", taste, true);
      if (!laeuft) return;
      laeuft = false;
      const z = e.type === "pointerup" ? optionen.ziel(e.clientX, e.clientY, quelle) : null;
      markieren(null);
      geist.remove();
      document.documentElement.classList.remove("zieht");
      if (optionen.ende) optionen.ende(quelle);
      klickUnterdruecken();
      if (z && z.annehmen) optionen.ablegen(quelle, z);
    };
    document.addEventListener("pointermove", bewegen, true);
    document.addEventListener("pointerup", ende, true);
    document.addEventListener("pointercancel", ende, true);
    document.addEventListener("keydown", taste, true);
  });
}

function klickUnterdruecken() {
  const weg = (e) => { e.stopPropagation(); e.preventDefault(); };
  window.addEventListener("click", weg, true);
  setTimeout(() => window.removeEventListener("click", weg, true), 0);
}

// ------------------------------------------------------------------ Lange Berührung (16.4)
/** Erkennt lange Berührung (≥ 500 ms, ≤ 10 px) auf Elementen unter `wurzel`, die `finden(ziel)` liefert. */
export function langeBeruehrung(wurzel, finden, wirkung) {
  let t = null;
  wurzel.addEventListener("touchstart", (ev) => {
    if (ev.touches.length !== 1) return;
    const el = finden(ev.target);
    if (!el) return;
    const p = ev.touches[0];
    t = { el, x: p.clientX, y: p.clientY, timer: setTimeout(() => { t.ausgeloest = true; wirkung(t.el, t.x, t.y); }, 500) };
  }, { passive: true });
  wurzel.addEventListener("touchmove", (ev) => {
    if (!t) return;
    const p = ev.touches[0];
    if (Math.hypot(p.clientX - t.x, p.clientY - t.y) > 10) { clearTimeout(t.timer); t = null; }
  }, { passive: true });
  const ende = (ev) => {
    if (!t) return;
    clearTimeout(t.timer);
    if (t.ausgeloest && ev.cancelable) ev.preventDefault();      // kein Tippen nach der langen Berührung
    t = null;
  };
  wurzel.addEventListener("touchend", ende);
  wurzel.addEventListener("touchcancel", ende);
}

// ------------------------------------------------------------------ Kategorienbaum (13.1)
const zugeklappt = new Set();
const markiert = new Set(); // Mehrfachauswahl im Kategorienbaum (D-126), bleibt beim Neuzeichnen erhalten

/** Alle Kategorien mit Unterkategorien auf- (`zu` = false) oder zuklappen (D-311). */
export function alleKlappen(zu) {
  zugeklappt.clear();
  if (!zu) return;
  const eltern = new Set(stamm.konten.map((k) => k.eltern_id).filter(Boolean));
  for (const k of stamm.konten) if ((k.art === "aufwand" || k.art === "ertrag") && eltern.has(k.id)) zugeklappt.add(k.id);
}

// D-311: Farbton je Wurzelkategorie (Unterkategorien erben ihn); fest nach der ID, damit er beim Sortieren bleibt
const TOENE = 8;

/** Name mit hervorgehobenem Suchtreffer (nur Textknoten, nie HTML). */
function nameMitTreffer(name, suche) {
  const i = suche ? name.toLocaleLowerCase("de").indexOf(suche) : -1;
  if (i < 0) return name;
  return [name.slice(0, i), h("mark", null, name.slice(i, i + suche.length)), name.slice(i + suche.length)];
}

/** Name eines Abschnitts des Verlaufs nach seinem Enddatum (D-320). */
function abschnittText(art, bis) {
  const [j, m, t] = bis.split("-");
  if (art === "tag") return `${t}.${m}.`;
  if (art === "quartal") return `Q${Math.ceil(Number(m) / 3)}/${j.slice(2)}`;
  if (art === "jahr") return j;
  return `${m}/${j.slice(2)}`;
}

/** Kleiner Verlauf als SVG-Linie (D-320): kumuliert über den gewählten Zeitraum, beginnt bei 0 und endet mit der
 *  Summe der Zeile. Werte in Cent, nur zum Zeichnen; der Tooltip nennt den Stand, wo er sich ändert. */
function verlaufEl(verlauf, abschnitte) {
  const ns = "http://www.w3.org/2000/svg";
  const svg = document.createElementNS(ns, "svg");
  svg.setAttribute("class", "kat-verlauf");
  svg.setAttribute("viewBox", "0 0 66 20");
  svg.setAttribute("aria-hidden", "true");
  if (!verlauf || !verlauf.some((w) => w !== 0) || verlauf.some(istVerdeckt)) { svg.classList.add("leer"); return svg; }
  const werte = [0, ...verlauf];   // Beginn des Zeitraums
  const max = Math.max(...werte);
  const min = Math.min(...werte);
  const spanne = max - min || 1;
  const schritt = 60 / (werte.length - 1);
  const punkte = werte.map((w, i) => [3 + i * schritt, 17 - ((w - min) * 14) / spanne]);
  const flaeche = document.createElementNS(ns, "path");
  flaeche.setAttribute("d", `M${punkte[0][0]},17 ` + punkte.map(([x, y]) => `L${x.toFixed(1)},${y.toFixed(1)}`).join(" ")
    + ` L${punkte[punkte.length - 1][0].toFixed(1)},17 Z`);
  flaeche.setAttribute("class", "kat-verlauf-flaeche");
  const linie = document.createElementNS(ns, "polyline");
  linie.setAttribute("points", punkte.map(([x, y]) => `${x.toFixed(1)},${y.toFixed(1)}`).join(" "));
  linie.setAttribute("class", "kat-verlauf-linie");
  const [lx, ly] = punkte[punkte.length - 1];
  const punkt = document.createElementNS(ns, "circle");
  punkt.setAttribute("cx", lx.toFixed(1));
  punkt.setAttribute("cy", ly.toFixed(1));
  punkt.setAttribute("r", "1.8");
  punkt.setAttribute("class", "kat-verlauf-punkt");
  const titel = document.createElementNS(ns, "title");
  titel.textContent = abschnitte ? abschnitte.bis.map((bis, i) => (i === verlauf.length - 1 || verlauf[i] !== (i ? verlauf[i - 1] : 0)
    ? `${abschnittText(abschnitte.art, bis)}: ${betragText(verlauf[i])}` : null)).filter(Boolean).join("\n") : "";
  svg.append(titel, flaeche, linie, punkt);
  return svg;
}

/**
 * Baut den Kategorienbaum (`kategorienbaum`, Rolle `tree`) aus stamm.konten. Jeder Eintrag ist genau eine Zeile
 * hoch; die Unterkategorien stehen im DOM innerhalb des Eintrags (role=group), werden aber darunter angeordnet
 * (der Eintrag reserviert ihren Platz mit einem Außenabstand). So liegt die Mitte eines Eintrags auf seiner eigenen
 * Zeile, nicht auf einer Unterkategorie.
 * optionen.buchungsZiel: true → Einträge nehmen gezogene Buchungen an (Kontoansicht).
 * Kategorienseite (D-311): optionen.werte (Map id → {summe, anzahl, letzte, verlauf}), optionen.abschnitte ({art, bis} des Verlaufs, D-320),
 * optionen.summen ({aufwand, ertrag}), optionen.suche, optionen.nachBetrag; jede Zeile bekommt dann Knöpfe zum Öffnen
 * und für das Kontextmenü. Ohne diese Optionen bleibt der Baum wie im Seitenbereich der Kontoansicht.
 */
export function kategorienBaum(optionen) {
  const o = optionen || {};
  if (o.status) statusMelden = o.status;
  const istFrisch = (id) => frisch.bis > Date.now() && frisch.ids.has(id);
  const werte = o.werte || null;
  const suche = (o.suche || "").trim().toLocaleLowerCase("de");
  const baum = h("div", { role: "tree", tid: "kategorienbaum", class: "baum" + (werte ? " baum-uebersicht" : ""),
    "aria-label": "Kategorien", "aria-multiselectable": "true" });
  const eintraege = new Map();
  for (const [art, titel] of [["aufwand", "Ausgaben"], ["ertrag", "Einnahmen"]]) {
    const konten = stamm.konten.filter((k) => k.art === art);
    const gruppe = h("div", { role: "group", class: `baum-gruppe baum-gruppe-${art}`, "aria-label": titel });
    const gesamt = werte && o.summen ? o.summen[art] || 0 : 0;
    const kopf = h("div", { class: "baum-gruppenkopf", tid: `kategorien-gruppe-${art}`, "data-gruppe": art },
      werte ? [h("span", { class: "baum-gruppenname" }, titel),
        h("span", { class: "baum-gruppenzahl klein" }, konten.length === 1 ? "1 Kategorie" : `${konten.length} Kategorien`),
        betragEl("span", gesamt, { class: "baum-gruppensumme", tid: `kategorien-summe-${art}` })] : titel);
    gruppe.append(kopf);
    const folge = baumFolge(konten);
    const kinderVon = new Map();
    for (const f of folge) {
      const e = f.konto.eltern_id && konten.some((k) => k.id === f.konto.eltern_id) ? f.konto.eltern_id : 0;
      if (!kinderVon.has(e)) kinderVon.set(e, []);
      kinderVon.get(e).push(f);
    }
    const summe = (k) => (werte && werte.get(k.id) ? werte.get(k.id).summe : 0);
    // Balken: die größte Wurzelkategorie füllt ihn ganz; der Anteil an der Gruppe steht im Titel
    const groesste = werte ? Math.max(0, ...konten.map((k) => summe(k))) : 0;
    if (o.nachBetrag && werte) {
      for (const liste of kinderVon.values()) liste.sort((a, b) => summe(b.konto) - summe(a.konto));
    }
    // Suche (D-311): Treffer, ihre Vorfahren und ihre Unterkategorien bleiben sichtbar, alles aufgeklappt
    let zeigen = null;
    if (suche) {
      zeigen = new Set();
      const treffer = (k) => k.name.toLocaleLowerCase("de").includes(suche);
      const ab = (f, vorfahrTrifft) => {
        const selbst = vorfahrTrifft || treffer(f.konto);
        let irgendwas = selbst;
        for (const c of kinderVon.get(f.konto.id) || []) irgendwas = ab(c, selbst) || irgendwas;
        if (irgendwas) zeigen.add(f.konto.id);
        return irgendwas;
      };
      for (const f of kinderVon.get(0) || []) ab(f, false);
    }
    const bauen = (f, ton) => {
      const k = f.konto;
      const kinder = (kinderVon.get(k.id) || []).filter((c) => !zeigen || zeigen.has(c.konto.id));
      const offen = kinder.length > 0 && (!!zeigen || !zugeklappt.has(k.id));
      const zeile = h("span", { class: "baum-zeile", stil: { "--stufe": String(f.ebene - 1) } },
        kinder.length ? h("span", { class: "baum-schalter", "aria-hidden": "true", "data-nicht-ziehen": "" }, offen ? "▾" : "▸")
          : h("span", { class: "baum-schalter leer", "aria-hidden": "true" }),
        werte ? h("span", { class: "kat-punkt", "aria-hidden": "true" }) : null,
        h("span", { class: "baum-name" }, werte ? nameMitTreffer(k.name, suche) : k.name));
      if (werte) {
        const w = werte.get(k.id) || { summe: 0, anzahl: 0, letzte: null, verlauf: null };
        const anteil = gesamt > 0 && w.summe > 0 ? Math.min(1000, Math.round((w.summe * 1000) / gesamt)) : 0;
        const balken = groesste > 0 && w.summe > 0 ? Math.min(1000, Math.round((w.summe * 1000) / groesste)) : 0;
        zeile.title = [`${w.anzahl === 1 ? "1 Buchung" : `${w.anzahl} Buchungen`} im Zeitraum`,
          anteil ? `${(anteil / 10).toLocaleString("de-DE")} % der ${titel}` : null,
          w.letzte ? `zuletzt am ${datumText(w.letzte)}` : "noch keine Buchung"].filter(Boolean).join(" · ");
        const oeffnen = h("button", { type: "button", class: "kat-knopf", tabindex: "-1", tid: `kategorie-oeffnen-${k.id}`,
          "aria-label": `Kontoblatt ${k.name} öffnen`, title: "Kontoblatt öffnen", "data-nicht-ziehen": "" }, "→");
        const menue = h("button", { type: "button", class: "kat-knopf", tabindex: "-1", tid: `kategorie-menue-${k.id}`,
          "aria-label": `Aktionen für ${k.name}`, "aria-haspopup": "menu", title: "Aktionen", "data-nicht-ziehen": "" }, "⋯");
        const menueOeffnen = () => {
          const [x, y] = menuePosition(null, menue);
          kontoMenue(k, x, y, menue, { namensZelle: () => eintraege.get(k.id).querySelector(".baum-name"), markierte });
        };
        for (const [b, tun] of [[oeffnen, () => oberflaeche.gehe(`/konten/${k.id}`)], [menue, menueOeffnen]]) {
          b.addEventListener("click", (e) => { e.stopPropagation(); tun(); });
          b.addEventListener("dblclick", (e) => e.stopPropagation());
        }
        zeile.append(
          h("span", { class: "kat-anzahl klein", "aria-hidden": "true" }, w.anzahl ? `${w.anzahl}×` : ""),
          verlaufEl(w.verlauf, o.abschnitte),
          h("span", { class: "kat-anteil", "aria-hidden": "true" }, h("span", { stil: { width: `${balken / 10}%` } })),
          betragEl("span", w.summe, { class: "kat-betrag" + (w.anzahl || w.summe ? "" : " kat-null"), tid: `kategorie-summe-${k.id}` }),
          h("span", { class: "kat-aktionen" }, oeffnen, menue));
      }
      const el = h("div", { role: "treeitem", tid: `kategorie-${k.id}`, class: "baum-eintrag", "aria-level": String(f.ebene),
        "aria-label": k.name, "aria-expanded": kinder.length ? String(offen) : null, tabindex: "-1",
        "data-konto-id": String(k.id), "data-klasse": art, "aria-selected": markiert.has(k.id) ? "true" : "false",
        "data-ton": werte ? String(ton) : null, "data-frisch": istFrisch(k.id) ? "ja" : null }, zeile);
      let unter = 0;
      if (kinder.length) {
        const grp = h("div", { role: "group", class: "baum-kinder", hidden: !offen });
        for (const c of kinder) {
          const [kel, n] = bauen(c, ton);
          grp.append(kel);
          unter += n;
        }
        el.append(grp);
        zeile.querySelector(".baum-schalter").addEventListener("click", (e) => {
          e.stopPropagation();
          if (zugeklappt.has(k.id)) zugeklappt.delete(k.id); else zugeklappt.add(k.id);
          if (o.neuZeichnen) o.neuZeichnen();
        });
      }
      const sichtbar = offen ? unter : 0;
      el.style.setProperty("--nach", String(sichtbar));
      eintraege.set(k.id, el);
      return [el, sichtbar + 1];
    };
    const wurzeln = (kinderVon.get(0) || []).filter((f) => !zeigen || zeigen.has(f.konto.id));
    for (const f of wurzeln) gruppe.append(bauen(f, f.konto.id % TOENE)[0]);
    if (werte && !wurzeln.length) {
      gruppe.append(h("p", { class: "baum-leer leer" }, suche ? "Keine Treffer." : `Noch keine ${titel}-Kategorie.`));
    }
    baum.append(gruppe);
  }
  const erster = baum.querySelector('[role="treeitem"]');
  if (erster) erster.tabIndex = 0;
  // D-326: die zuletzt verschobene Kategorie bekommt den Fokus, sobald der Baum im Dokument steht
  if (frisch.fokus !== null && frisch.bis > Date.now() && eintraege.has(frisch.fokus)) {
    const ziel = eintraege.get(frisch.fokus);
    if (erster) erster.tabIndex = -1;
    ziel.tabIndex = 0;
    requestAnimationFrame(() => {
      if (!ziel.isConnected || frisch.fokus === null) return;
      frisch.fokus = null;
      ziel.focus({ preventScroll: true });
      ziel.scrollIntoView({ block: "nearest" });
    });
  }

  const eintragVon = (ziel) => ziel && ziel.closest && ziel.closest('[role="treeitem"]');
  const kontoVon = (el) => kontoNach(Number(el.dataset.kontoId));

  // Fokus und Tastatur (roving tabindex)
  const sichtbare = () => [...baum.querySelectorAll('[role="treeitem"]')].filter((e) => !e.closest("[hidden]"));
  function fokus(el) {
    for (const e of baum.querySelectorAll('[role="treeitem"][tabindex="0"]')) e.tabIndex = -1;
    el.tabIndex = 0;
    el.focus();
  }
  // Mehrfachauswahl wie im Dateimanager: Strg/⌘ schaltet um, Umschalt markiert einen Bereich (D-126)
  let anker = null;
  const auswahlZeigen = () => {
    for (const el of baum.querySelectorAll('[role="treeitem"]')) {
      el.setAttribute("aria-selected", markiert.has(Number(el.dataset.kontoId)) ? "true" : "false");
    }
  };
  const markieren = (el, e) => {
    const id = Number(el.dataset.kontoId);
    if (e.shiftKey && anker !== null) {
      const s = sichtbare();
      const a = s.findIndex((x) => Number(x.dataset.kontoId) === anker);
      const b = s.indexOf(el);
      if (a >= 0 && b >= 0) {
        if (!e.ctrlKey && !e.metaKey) markiert.clear();
        for (const x of s.slice(Math.min(a, b), Math.max(a, b) + 1)) markiert.add(Number(x.dataset.kontoId));
      }
    } else if (e.ctrlKey || e.metaKey || e.key === " ") {
      if (markiert.has(id)) markiert.delete(id); else markiert.add(id);
      anker = id;
    } else {
      markiert.clear();
      markiert.add(id);
      anker = id;
    }
    auswahlZeigen();
  };
  const markierte = () => [...markiert].map((id) => kontoNach(id)).filter(Boolean);
  baum.addEventListener("click", (e) => {
    const el = eintragVon(e.target);
    if (!el || e.target.closest(".baum-schalter")) return;
    fokus(el);
    markieren(el, e);
  });
  baum.addEventListener("dblclick", (e) => {
    const el = eintragVon(e.target);
    if (el && !e.target.closest(".baum-schalter")) oberflaeche.gehe(`/konten/${el.dataset.kontoId}`);
  });
  baum.addEventListener("keydown", (e) => {
    const el = eintragVon(e.target);
    if (!el || e.target !== el) return;
    const s = sichtbare();
    const i = s.indexOf(el);
    if (e.key === "ArrowDown" && i < s.length - 1) { e.preventDefault(); fokus(s[i + 1]); }
    else if (e.key === "ArrowUp" && i > 0) { e.preventDefault(); fokus(s[i - 1]); }
    else if (e.key === "Home") { e.preventDefault(); fokus(s[0]); }
    else if (e.key === "End") { e.preventDefault(); fokus(s[s.length - 1]); }
    else if (e.key === "ArrowRight" && el.getAttribute("aria-expanded") === "false") {
      e.preventDefault(); zugeklappt.delete(Number(el.dataset.kontoId)); if (o.neuZeichnen) o.neuZeichnen();
    } else if (e.key === "ArrowLeft" && el.getAttribute("aria-expanded") === "true") {
      e.preventDefault(); zugeklappt.add(Number(el.dataset.kontoId)); if (o.neuZeichnen) o.neuZeichnen();
    } else if (e.key === "Enter") { e.preventDefault(); oberflaeche.gehe(`/konten/${el.dataset.kontoId}`); }
    else if (e.key === " ") { e.preventDefault(); markieren(el, e); }
    else if (e.key === "Escape" && markiert.size) { e.preventDefault(); markiert.clear(); auswahlZeigen(); }
    else if (e.key === "F2") { e.preventDefault(); umbenennen(kontoVon(el), el.querySelector(".baum-name")); }
    else if (e.key === "v" && werte && !e.ctrlKey && !e.metaKey && !e.altKey) {
      // D-326: „Verschieben…“ für die markierten Kategorien bzw. die fokussierte (nur auf der Kategorienseite;
      // im Kontoblatt ist v eine Vortaste)
      e.preventDefault();
      const k = kontoVon(el);
      const m = markierte();
      verschieben(m.length > 1 && m.some((x) => x.id === k.id) ? m.filter((x) => x.art === k.art) : [k], el);
    }
    else if ((e.key === "F10" && e.shiftKey) || e.key === "ContextMenu") {
      e.preventDefault();
      const [x, y] = menuePosition(null, el.querySelector(".baum-zeile"));
      kontoMenue(kontoVon(el), x, y, el, { namensZelle: () => el.querySelector(".baum-name"), markierte });
    }
  });
  baum.addEventListener("contextmenu", (e) => {
    const el = eintragVon(e.target);
    if (!el) return;
    e.preventDefault();
    fokus(el);
    kontoMenue(kontoVon(el), e.clientX, e.clientY, el, { namensZelle: () => el.querySelector(".baum-name"), markierte });
  });
  langeBeruehrung(baum, eintragVon, (el, x, y) => {
    fokus(el);
    kontoMenue(kontoVon(el), x, y, el, { namensZelle: () => el.querySelector(".baum-name"), markierte });
  });

  // Umsortieren per Drag and Drop (10, E-144, D-326). Ziele: auf eine Kategorie (Unterkategorie), zwischen zwei Zeilen
  // (obere bzw. untere 6 px einer Zeile, D-328: Ebene der Nachbarn), auf die Gruppenüberschrift (oberste Ebene). Ein zugeklappter
  // Eintrag klappt nach 700 ms Verweilen auf. Der Baum kann beim Ziehen neu gezeichnet werden; deshalb wird das Ziel
  // im aktuellen Dokument gesucht, nicht nur in diesem Element.
  let verweilen = { id: null, timer: null };
  const verweilenEnde = () => { clearTimeout(verweilen.timer); verweilen = { id: null, timer: null }; };
  const zielAn = (x, y, quelle) => {
    const t = document.elementFromPoint(x, y);
    const b = t && t.closest('[role="tree"]');
    if (!b || b.dataset.testid !== "kategorienbaum") { verweilenEnde(); return null; }
    const kopf = t.closest("[data-gruppe]");
    if (kopf) { verweilenEnde(); return { el: kopf, eltern_id: null, ort: "hinein", annehmen: kopf.dataset.gruppe === quelle.art }; }
    const el = eintragVon(t);
    if (!el) { verweilenEnde(); return null; }
    const k = kontoVon(el);
    if (!k) return null;
    const r = (el.firstElementChild || el).getBoundingClientRect();
    // D-328: „zwischen zwei Zeilen“ sind die äußeren 6 px einer Zeile (höchstens ein Viertel), alles andere „auf“
    const rand = Math.min(6, r.height / 4);
    const ort = y - r.top < rand ? "davor" : r.bottom - y < rand ? "danach" : "hinein";
    const elternId = ort === "hinein" ? k.id : (k.eltern_id ?? null);
    const annehmen = el.dataset.klasse === quelle.art && !(elternId !== null && quelle.gesperrt.has(elternId))
      && !quelle.konten.every((q) => (q.eltern_id ?? null) === elternId);
    if (ort === "hinein" && el.getAttribute("aria-expanded") === "false" && o.neuZeichnen) {
      if (verweilen.id !== k.id) {
        verweilenEnde();
        verweilen = { id: k.id, timer: setTimeout(() => { zugeklappt.delete(k.id); o.neuZeichnen(); }, 700) };
      }
    } else verweilenEnde();
    return { el, eltern_id: elternId, ort, annehmen };
  };
  ziehbar(baum, {
    quelle: (ev) => {
      const el = eintragVon(ev.target);
      if (!el || ev.target.closest(".baum-schalter")) return null;
      const k = kontoVon(el);
      if (!k) return null;
      // D-326: eine markierte Kategorie zieht alle markierten derselben Gruppe mit
      const m = markierte();
      const konten = m.length > 1 && m.some((x) => x.id === k.id) ? m.filter((x) => x.art === k.art) : [k];
      const gesperrt = new Set(konten.map((x) => x.id));
      for (let neu = true; neu;) {
        neu = false;
        for (const x of stamm.konten) {
          if (x.eltern_id && gesperrt.has(x.eltern_id) && !gesperrt.has(x.id)) { gesperrt.add(x.id); neu = true; }
        }
      }
      return { el, konto: k, konten, gesperrt, art: el.dataset.klasse };
    },
    text: (q) => (q.konten.length > 1 ? `${q.konten.length} Kategorien` : q.konto.name),
    ziel: (x, y, q) => (o.buchungsZielAktiv && o.buchungsZielAktiv() ? null : zielAn(x, y, q)),
    ende: () => verweilenEnde(),
    ablegen: (q, z) => kategorienVerschieben(q.konten, z.eltern_id),
  });

  /** Ziel für gezogene Buchungen (Kontoansicht): nur Kategorieeinträge. */
  baum.buchungsZiel = (x, y) => {
    const t = document.elementFromPoint(x, y);
    const el = t && baum.contains(t) ? eintragVon(t) : null;
    return el ? { el, kategorie_id: Number(el.dataset.kontoId), annehmen: true } : null;
  };
  return baum;
}

export function meldeUnbekannt() { melde("fehler", "Das Konto gibt es nicht mehr."); }

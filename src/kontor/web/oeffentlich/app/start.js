/* Kontor – Karten der Startseite (Feature optik, D-362): Vermögen, laufender Monat, nächste Zahlungen, offene Zuordnung.
 * Nur lesend, aus bestehenden Abfragen. Die Karten füllen sich nach der Kontentabelle und halten ihren Platz frei; schlägt
 * eine Abfrage fehl, entfällt nur ihre Karte. */
import { api, betragEl, betragText, datumText, h, sym } from "./kern.js";
import { empfName, mehrzahl, monatPlus, monatText } from "./berichtsteile.js";

const NS = "http://www.w3.org/2000/svg";
const svg = (tag, attrs, ...kinder) => {
  const e = document.createElementNS(NS, tag);
  for (const [k, v] of Object.entries(attrs)) e.setAttribute(k, String(v));
  e.append(...kinder);
  return e;
};
const karte = (name, titel, verweis, text) => {
  const inhalt = h("div");
  const el = h("section", { class: `karte start-${name}`, tid: `start-${name}`, "data-geladen": "nein" },
    h("div", { class: "start-kopf" }, h("h2", null, titel), verweis ? h("a", { href: verweis }, text) : null), inhalt);
  return { el, titel: el.querySelector("h2"), fuellen: (...kinder) => { inhalt.replaceChildren(...kinder.filter(Boolean)); el.dataset.geladen = "ja"; } };
};
const laden = async (k, pfad, zeigen) => {
  try { if (await zeigen(await api("GET", pfad)) === false) k.el.remove(); } catch { k.el.remove(); }
};

/** Verlauf als Fläche; Zeigen oder Antippen nennt den Monat und seinen Stand. */
function verlauf(monate, werte) {
  const oben = Math.max(...werte);
  const spanne = oben - Math.min(...werte) || 1;
  const x = (i) => (i * 100) / (werte.length - 1);
  const y = (w) => 6 + ((oben - w) * 84) / spanne;
  const punkte = werte.map((w, i) => `${x(i).toFixed(2)},${y(w).toFixed(2)}`).join(" ");
  const bild = svg("svg", { viewBox: "0 0 100 100", preserveAspectRatio: "none", role: "img",
    "aria-label": `Vermögen abzüglich Schulden, ${monatText(monate[0])} bis ${monatText(monate[monate.length - 1])}` },
  svg("polygon", { points: `0,100 ${punkte} 100,100`, class: "start-flaeche" }), svg("polyline", { points: punkte, class: "start-linie" }));
  if (oben > 0 && oben - spanne < 0) bild.append(svg("line", { x1: 0, x2: 100, y1: y(0), y2: y(0), class: "start-null" }));
  const punkt = h("span", { class: "start-punkt", "aria-hidden": "true" });
  const links = h("span");
  const rechts = h("span");
  const rahmen = h("div", { stil: { position: "relative" } }, bild, punkt);
  const setzen = (i) => {
    punkt.style.left = `${x(i)}%`;
    punkt.style.top = `${y(werte[i])}%`;
    rechts.textContent = `${monatText(monate[i])}: ${betragText(werte[i])}`;
  };
  links.textContent = `${monatText(monate[0])}: ${betragText(werte[0])}`;
  setzen(werte.length - 1);
  rahmen.addEventListener("pointermove", (e) => {
    const r = rahmen.getBoundingClientRect();
    setzen(Math.max(0, Math.min(werte.length - 1, Math.round(((e.clientX - r.left) / r.width) * (werte.length - 1)))));
  });
  rahmen.addEventListener("pointerleave", () => setzen(werte.length - 1));
  return h("figure", { class: "start-verlauf" }, rahmen, h("figcaption", null, links, rechts));
}

/** Vermögen: der Betrag steht sofort (Summe der Kontentabelle), der Verlauf folgt. */
export function vermoegenKarte(summe) {
  const k = karte("vermoegen", "Vermögen abzüglich Schulden", "/berichte?art=vermoegen", "Vermögensbericht");
  const zahl = betragEl("span", summe, { class: "start-netto", tid: "start-netto" });
  k.fuellen(zahl);
  k.el.dataset.geladen = "nein";
  laden(k, "/api/berichte/vermoegen", (b) => {
    const z = b.kennzahlen;
    const mehr = z.veraenderung_12;
    k.fuellen(zahl, h("p", { class: "start-stand" },
      typeof mehr === "number" ? h("span", null, h("strong", null, `${mehr > 0 ? "+" : ""}${betragText(mehr)}`), ` seit ${monatText(z.seit_12)}`) : null,
      h("span", null, "Guthaben ", betragText(z.vermoegen)), z.schulden ? h("span", null, "Schulden ", betragText(z.schulden)) : null),
    b.netto.length > 1 ? verlauf(b.monate, b.netto) : null);
  });
  return k.el;
}

const zeile = (text, tid, wert, vorher, groesst, ton, vormonat) => [
  h("tr", null, h("th", { scope: "row" }, text), betragEl("td", wert, { tid })),
  h("tr", { class: "start-balken" }, h("td", { colspan: "2" },
    h("span", { class: "start-spur", stil: { "--ton": ton }, title: `${vormonat}: ${betragText(vorher)}` },
      h("span", { stil: { width: `${Math.max(0, (wert * 100) / groesst)}%` } }), h("i", { stil: { left: `calc(${Math.max(0, (vorher * 100) / groesst)}% - 1px)` } }))))];

export function monatKarte() {
  const k = karte("monat", "Dieser Monat", "/berichte", "Einnahmen und Ausgaben");
  laden(k, "/api/kategorien/uebersicht?zeitraum=monat", async (jetzt) => {
    const vor = await api("GET", "/api/kategorien/uebersicht?zeitraum=vormonat");
    const [a, b] = [jetzt.summen, vor.summen];
    const monat = jetzt.heute.slice(0, 7);
    const vormonat = monatText(monatPlus(monat, -1)).split(" ")[0];
    const groesst = Math.max(1, a.einnahmen, a.ausgaben, b.einnahmen, b.ausgaben);
    k.titel.textContent = monatText(monat);
    k.fuellen(h("table", null, h("tbody", null,
      zeile("Einnahmen", "start-einnahmen", a.einnahmen, b.einnahmen, groesst, "var(--erfolg)", vormonat),
      zeile("Ausgaben", "start-ausgaben", a.ausgaben, b.ausgaben, groesst, "var(--akzent)", vormonat)),
    h("tfoot", null, h("tr", null, h("th", { scope: "row" }, a.einnahmen >= a.ausgaben ? "Übrig" : "Mehr ausgegeben"),
      betragEl("td", Math.abs(a.einnahmen - a.ausgaben), { tid: "start-uebrig" })))),
    h("p", { class: "klein" }, `Der Strich zeigt den ganzen ${vormonat}.`));
  });
  return k.el;
}

export function naechsteKarte() {
  const k = karte("naechste", "Nächste Zahlungen", "/berichte?art=vorschau", "Vorschau");
  laden(k, "/api/berichte/vorschau", (v) => {
    if (!v.ereignisse.length) return false;
    k.fuellen(v.erster_tag_negativ && v.start > 0
      ? h("p", { class: "start-warnung" }, sym("warnung"), h("span", null, `Bei üblichen Ausgaben ${v.konten.length === 1 ? `ist das Konto „${v.konten[0].name}“` : "sind die Girokonten zusammen"} ab ${datumText(v.erster_tag_negativ)} im Minus.`)) : null,
    h("ul", null, v.ereignisse.slice(0, 5).map((e) => h("li", null, h("time", { datetime: e.datum }, `${e.datum.slice(8)}.${e.datum.slice(5, 7)}.`),
      h("span", { title: empfName(e.empfaenger) }, empfName(e.empfaenger)), betragEl("span", e.betrag)))));
    return true;
  });
  return k.el;
}

/** Offene Zuordnung: nur, wenn Buchungen ohne Kategorie da sind. */
export function offenKarte(konten) {
  const el = h("a", { class: "karte start-offen", tid: "start-offen", hidden: true });
  api("GET", "/api/kategorien/uebersicht?zeitraum=monat").then((u) => {
    const k = konten.find((x) => x.konto_id === u.unkategorisiert.konto_id);
    if (!k || !k.anzahl_buchungen) return;
    el.href = `/konten/${k.konto_id}`;
    el.append(sym("stift"), h("span", null, `${mehrzahl(k.anzahl_buchungen, "Buchung", "Buchungen")} ohne Kategorie`));
    el.hidden = false;
  }).catch(() => {});
  return el;
}

export const startLeer = () => h("section", { class: "karte start-leer", tid: "start-leer" }, h("h2", null, "Noch keine Konten"),
  h("p", null, "Lege unter ", h("a", { href: "/konten" }, "Konten"), " mit „Konto anlegen“ dein erstes Konto an oder übernimm deine Daten über den ",
    h("a", { href: "/import" }, "Import"), "."));

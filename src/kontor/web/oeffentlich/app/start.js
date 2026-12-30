/* Kontor – Karten der Startseite (Feature optik, D-362): Vermögen, laufender Monat, nächste Zahlungen, offene Zuordnung.
 * Nur lesend, aus bestehenden Abfragen. Die Karten füllen sich nach der Kontentabelle und halten ihren Platz frei; schlägt
 * eine Abfrage fehl, entfällt nur ihre Karte. */
import { langeBeruehrung } from "./baum.js";
import { api, betragEl, betragText, datumText, geschuetzteFlaeche, h, istDatenschutz, istVerdeckt, oberflaeche, stamm, sym } from "./kern.js";
import { berichtAdresse, empfName, mehrzahl, monatPlus, monatText } from "./berichtsteile.js";
import { kontextmenue, menuePosition } from "./ui.js";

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
    h("div", { class: "start-kopf" }, h("h2", null, titel), verweis ? h("a", { href: verweis }, h("span", null, text), sym("weiter")) : null), inhalt);
  return { el, titel: el.querySelector("h2"), fuellen: (...kinder) => { inhalt.replaceChildren(...kinder.filter(Boolean)); el.dataset.geladen = "ja"; } };
};
const laden = async (k, pfad, zeigen, bleibt) => {
  try { if (await zeigen(await api("GET", pfad)) === false) k.el.remove(); } catch (e) {
    if (istDatenschutz(e)) k.fuellen(bleibt, geschuetzteFlaeche()); else k.el.remove();   // D-367
  }
};

/** D-366: Menü eines Monats im Verlauf: der Monatsbericht und das Kontoblatt der in ihm bewegten Konten, gefiltert auf die Buchungen, die der
 *  Verlauf zählt (laufender Monat bis heute, ohne Sonderposten). Größte Veränderung zuerst. */
function monatsMenue(b, monat, x, y, ausloeser) {
  const i = b.monate.indexOf(monat);
  const bewegt = (k) => (i > 0 ? Math.abs(k.werte[i] - k.werte[i - 1]) : 1);
  const konten = b.konten.filter(bewegt).sort((a, c) => bewegt(c) - bewegt(a));
  const zeit = monat === b.heute.slice(0, 7) ? `${monat}-01 .. heute` : monat;
  const tag = b.sonderposten[i].anzahl ? stamm.tags.find((t) => t.name.toLowerCase() === "sonderposten") : null;
  const filter = `datum in ${zeit}${tag ? ` and "${tag.name}" not in tags` : ""}`;
  kontextmenue(x, y, [{ tid: "start-monat-bericht", text: `Monatsbericht ${monatText(monat)} öffnen`,
    tun: () => oberflaeche.gehe(berichtAdresse("monat", { monat })) },
  ...konten.map((k) => ({ tid: `start-monat-konto-${k.id}`, text: `${k.name}, ${monatText(monat)} öffnen`,
    tun: () => oberflaeche.gehe(`/konten/${k.id}?filter=${encodeURIComponent(filter)}`) }))], ausloeser);
}

/** D-364: Der Verlauf lässt Sonderposten aus. Er endet beim echten Stand; frühere Monate rechnen spätere Sonderposten heraus. */
function ohneSonderposten(werte, sonder) {
  let spaeter = 0;
  const aus = werte.slice();
  for (let i = werte.length - 1; i >= 0; i -= 1) {
    aus[i] += spaeter;
    spaeter += sonder[i].betrag;
  }
  return aus;
}
/** Hinweis unter dem Verlauf; *sonder* sind die Monate, deren Veränderung er zeigt. */
function sonderHinweis(sonder) {
  const anzahl = sonder.reduce((n, s) => n + s.anzahl, 0);
  return anzahl ? h("p", { class: "klein", tid: "start-ohne-sonderposten" },
    `Ohne ${mehrzahl(anzahl, "Sonderposten", "Sonderposten")} (${betragText(sonder.reduce((n, s) => n + s.betrag, 0))})`) : null;
}

/** Verlauf als Fläche; Zeigen oder Antippen nennt den Monat und seinen Stand. */
function verlauf(b, werte) {
  const { monate, sonderposten: sonder } = b;
  const oben = Math.max(...werte);
  const spanne = oben - Math.min(...werte) || 1;
  const x = (i) => (i * 100) / (werte.length - 1);
  const y = (w) => 6 + ((oben - w) * 84) / spanne;
  const punkte = werte.map((w, i) => `${x(i).toFixed(2)},${y(w).toFixed(2)}`).join(" ");
  const bild = svg("svg", { viewBox: "0 0 100 100", preserveAspectRatio: "none", role: "img",
    "aria-label": `Vermögen abzüglich Schulden, ${monatText(monate[0])} bis ${monatText(monate[monate.length - 1])}` },
  svg("polygon", { points: `0,100 ${punkte} 100,100`, class: "start-flaeche" }), svg("polyline", { points: punkte, class: "start-linie", "data-werte": werte.join(",") }));
  if (oben > 0 && oben - spanne < 0) bild.append(svg("line", { x1: 0, x2: 100, y1: y(0), y2: y(0), class: "start-null" }));
  const punkt = h("span", { class: "start-punkt", "aria-hidden": "true" });
  const links = h("span");
  const rechts = h("span");
  // D-370: mit der Tastatur ein Regler über die Monate; Eingabe öffnet das Menü des Monats
  const rahmen = h("div", { class: "start-regler", role: "slider", tabindex: "0", "aria-label": "Monat im Verlauf des Vermögens",
    "aria-valuemin": "0", "aria-valuemax": String(werte.length - 1), title: "← → wählt den Monat, Eingabe öffnet ihn" }, bild, punkt);
  let gewaehlt = 0;
  const stelle = (e) => {
    const r = rahmen.getBoundingClientRect();
    return Math.max(0, Math.min(werte.length - 1, Math.round(((e.clientX - r.left) / r.width) * (werte.length - 1))));
  };
  const setzen = (i) => {
    gewaehlt = i;
    rahmen.setAttribute("aria-valuenow", String(i));
    punkt.style.left = `${x(i)}%`;
    punkt.style.top = `${y(werte[i])}%`;
    rechts.textContent = `${monatText(monate[i])}: ${betragText(werte[i])}`;
    rahmen.setAttribute("aria-valuetext", rechts.textContent);
  };
  links.textContent = `${monatText(monate[0])}: ${betragText(werte[0])}`;
  setzen(werte.length - 1);
  rahmen.addEventListener("pointermove", (e) => setzen(stelle(e)));
  rahmen.addEventListener("contextmenu", (e) => {
    e.preventDefault();
    monatsMenue(b, monate[stelle(e)], e.clientX, e.clientY, null);
  });
  rahmen.addEventListener("keydown", (e) => {
    if (e.ctrlKey || e.metaKey || e.altKey) return;
    const ende = werte.length - 1;
    const i = { ArrowLeft: gewaehlt - 1, ArrowDown: gewaehlt - 1, ArrowRight: gewaehlt + 1, ArrowUp: gewaehlt + 1, Home: 0, End: ende }[e.key];
    if (i !== undefined) { e.preventDefault(); setzen(Math.max(0, Math.min(ende, i))); }
    else if (e.key === "Enter" || e.key === "ContextMenu" || (e.key === "F10" && e.shiftKey)) {
      e.preventDefault();
      const r = rahmen.getBoundingClientRect();
      monatsMenue(b, monate[gewaehlt], r.left + (x(gewaehlt) * r.width) / 100, r.top + r.height / 2, rahmen);
    }
  });
  rahmen.addEventListener("pointerleave", () => setzen(werte.length - 1));
  return h("figure", { class: "start-verlauf" }, rahmen, h("figcaption", null, links, rechts), sonderHinweis(sonder.slice(1)));
}

/** Am Handy statt der Linie (D-363): je Monat ein Balken mit der Veränderung, höchstens zwölf; Antippen nennt den Betrag. */
function monatsschritte(b, werte) {
  const { monate, heute, sonderposten: sonder } = b;
  const alle = werte.slice(1).map((w, i) => ({ monat: monate[i + 1], betrag: w - werte[i] })).slice(-12);
  const oben = Math.max(0, ...alle.map((s) => s.betrag));
  const unten = Math.max(0, ...alle.map((s) => -s.betrag));
  const anteil = (betrag) => (Math.abs(betrag) * 100) / (oben + unten || 1);
  const null_ = oben + unten ? (oben * 100) / (oben + unten) : 100;
  const name = h("span", { tid: "start-schritt-monat" });
  const wert = h("strong", { tid: "start-schritt-betrag" });
  const text = (s) => `${s.betrag > 0 ? "+" : ""}${betragText(s.betrag)}`;
  const monatName = (s) => monatText(s.monat) + (s.monat === heute.slice(0, 7) ? " bisher" : "");
  const knoepfe = alle.map((s) => h("button", { type: "button", "data-betrag": String(s.betrag), "aria-label": `${monatName(s)}: ${text(s)}`,
    class: s.betrag < 0 ? "start-verlust" : null, onclick: () => waehlen(s) },
  h("span", { class: "start-schritt-feld" }, h("span", { class: "start-schritt", stil: s.betrag < 0
    ? { top: `${null_}%`, height: `max(3px, ${anteil(s.betrag)}%)` } : { bottom: `${100 - null_}%`, height: `max(3px, ${anteil(s.betrag)}%)` } })),
  h("span", { class: "start-schritt-kurz" }, monatText(s.monat)[0])));
  const waehlen = (s) => {
    knoepfe.forEach((k, i) => k.setAttribute("aria-pressed", alle[i] === s ? "true" : "false"));
    name.textContent = monatName(s);
    wert.textContent = text(s);
    wert.dataset.betrag = String(s.betrag);
    wert.classList.toggle("negativ", s.betrag < 0);
  };
  waehlen(alle[alle.length - 1]);
  const menue = (knopf, x, y) => {
    const s = alle[knoepfe.indexOf(knopf)];
    waehlen(s);
    monatsMenue(b, s.monat, x, y, knopf);
  };
  const teil = h("div", { class: "start-schritte", tid: "start-schritte" }, h("p", { "aria-live": "polite" }, name, wert),
    h("div", { class: "start-schritte-bild", role: "group", "aria-label": "Veränderung je Monat" },
      h("span", { class: "start-schritte-null", "aria-hidden": "true", stil: { top: `calc((100% - 1.3rem) * ${null_ / 100})` } }), knoepfe), sonderHinweis(sonder.slice(1).slice(-12)));
  // Rechte Maustaste oder Menütaste, am Handy langes Drücken
  for (const k of knoepfe) k.addEventListener("contextmenu", (e) => { e.preventDefault(); menue(k, ...menuePosition(e, k)); });
  langeBeruehrung(teil, (ziel) => ziel.closest("button"), menue);
  return teil;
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
    const werte = ohneSonderposten(b.netto, b.sonderposten);
    k.fuellen(zahl, h("p", { class: "start-stand" },
      typeof mehr === "number" ? h("span", null, h("strong", null, `${mehr > 0 ? "+" : ""}${betragText(mehr)}`), ` seit ${monatText(z.seit_12)}`) : null,
      h("span", { class: "start-bestand" }, "Guthaben ", betragText(z.vermoegen)), z.schulden ? h("span", { class: "start-bestand" }, "Schulden ", betragText(z.schulden)) : null),
    werte.length > 1 ? verlauf(b, werte) : null, werte.length > 1 ? monatsschritte(b, werte) : null);
  }, zahl);
  return k.el;
}

const zeile = (text, tid, wert, vorher, groesst, ton, vormonat) => [
  h("tr", null, h("th", { scope: "row" }, text), betragEl("td", wert, { tid })),
  istVerdeckt(wert) || istVerdeckt(vorher) ? null : h("tr", { class: "start-balken" }, h("td", { colspan: "2" },
    h("span", { class: "start-spur", stil: { "--ton": ton }, title: `${vormonat}: ${betragText(vorher)}` },
      h("span", { stil: { width: `${Math.max(0, (wert * 100) / groesst)}%` } }), h("i", { stil: { left: `calc(${Math.max(0, (vorher * 100) / groesst)}% - 1px)` } }))))];

export function monatKarte() {
  const k = karte("monat", "Dieser Monat", "/berichte", "Einnahmen und Ausgaben");
  laden(k, "/api/kategorien/uebersicht?zeitraum=monat", async (jetzt) => {
    const vor = await api("GET", "/api/kategorien/uebersicht?zeitraum=vormonat");
    const [a, b] = [jetzt.summen, vor.summen];
    const monat = jetzt.heute.slice(0, 7);
    const vormonat = monatText(monatPlus(monat, -1)).split(" ")[0];
    const groesst = Math.max(1, ...[a.einnahmen, a.ausgaben, b.einnahmen, b.ausgaben].filter((w) => !istVerdeckt(w)));
    k.titel.textContent = monatText(monat);
    k.fuellen(h("table", null, h("tbody", null,
      zeile("Einnahmen", "start-einnahmen", a.einnahmen, b.einnahmen, groesst, "var(--erfolg)", vormonat),
      zeile("Ausgaben", "start-ausgaben", a.ausgaben, b.ausgaben, groesst, "var(--akzent)", vormonat)),
    h("tfoot", null, h("tr", null, h("th", { scope: "row" }, istVerdeckt(a.einnahmen) || a.einnahmen >= a.ausgaben ? "Übrig" : "Mehr ausgegeben"),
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

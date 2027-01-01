/* Kontor – Verrechnungskonto aus CSV in Paperless (Feature „kontoumsaetze-csv“, D-381, oberflaeche.md 81).
 *
 * Seite /kontoumsaetze. Der Aufbau der Seite steht in auszuege.js. Alle Texte über h()/textContent. */
import { betragEl, betragText, datumText, h, oberflaeche } from "./kern.js";
import { anleitungKarte, auszugSeite, mehrzahl, zahlenListe } from "./auszuege.js";

// Wie kontoumsaetze.ist_umsatz (D-384): Die Quelle vor dem Doppelpunkt ist frei, nur die Vorsätze anderer Herkunft zählen nicht
const UMSATZ_KENNUNG = /^(?!(?:alf|bank|gnc|kmy|kontor|paypal|saldo):)[a-z][a-z0-9+-]{0,39}:(?:[0-9]|anfang:)/;
export const istUmsatzKennung = (x) => UMSATZ_KENNUNG.test(x);

const GRUND = {
  mehrere: "Mehrere Buchungen kommen als Gegenseite in Frage",
  gesperrt: "Die Gegenbuchung ist abgeglichen",
  iban: "Betrag und Tag passen, aber keine der beiden Buchungen nennt die IBAN der anderen",
  kategorie: "Die Gegenbuchung hat schon eine Kategorie von dir",
};
const ANFANG = {
  gesetzt: () => "Der Stand vor dem ersten Umsatz ist als Anfangsbestand gebucht.",
  ersetzt: () => "Der Anfangsbestand ist durch den des älteren Auszugs ersetzt.",
  unnoetig: () => "Vor dem ersten Umsatz stand das Konto auf null.",
  ohne_saldo: () => "Der Auszug nennt keinen Saldo. Deshalb gibt es keinen Anfangsbestand, und der Kontostand lässt sich nicht vergleichen.",
  andere: (k) => `Auf dem Konto ${k.andere === 1 ? "gibt es schon eine andere Buchung" : `gibt es schon ${k.andere} andere Buchungen`}. Kontor bucht deshalb keinen Anfangsbestand.`,
  gesperrt: () => "Der Anfangsbestand müsste ersetzt werden, ist aber abgeglichen. Er bleibt, wie er ist.",
};

const anleitung = (offen) => anleitungKarte("kontoumsaetze", offen, [
  "Die Umsätze des Verrechnungskontos mit dem Browser-Plugin als CSV in Paperless ablegen. „Kontoumsätze“ muss im Titel stehen.",
  "Je Konto und Jahr genügt eine Datei. Einen neuen Export als neue Version desselben Dokuments ablegen; Kontor liest immer die neueste.",
  "Hier „Neu suchen“ wählen, die Auszüge ankreuzen und die Vorschau ansehen."],
"Jeder Umsatz kommt nur einmal ins Konto, auch wenn du dieselbe Datei noch einmal einliest. Was schon gebucht ist, ändert sich dabei nicht.",
"Käufe, Verkäufe und Erträge sind hier nur Geldbewegungen. Bestände und Kurse führt Kontor nicht.");

function pruefenTabelle(zeilen) {
  return h("div", { class: "tabelle-rahmen" }, h("table", { class: "tabelle", tid: "kontoumsaetze-pruefen" },
    h("thead", null, h("tr", null, h("th", { scope: "col" }, "Datum"), h("th", { scope: "col" }, "Konto"), h("th", { scope: "col" }, "Von/an"),
      h("th", { scope: "col", class: "zahl" }, "Betrag"), h("th", { scope: "col" }, "Warum offen"))),
    h("tbody", null, zeilen.map((p) => h("tr", { "data-grund": p.grund },
      h("td", null, datumText(p.datum)), h("td", null, p.konto), h("td", null, p.name || "–"), betragEl("td", p.betrag, { class: "zahl" }),
      h("td", null, GRUND[p.grund], p.buchung_id ? h("div", null, h("a", { href: `/buchungen/${p.buchung_id}` }, "Gegenbuchung ansehen")) : null))))));
}

function kontoTeil(k, mehrere) {
  const vor = mehrere ? `${k.name}: ` : "";
  const s = k.kontostand;
  const gleich = s && s.auszug === s.kontor;
  return [
    ANFANG[k.anfang] ? h("p", { tid: "kontoumsaetze-anfang", "data-anfang": k.anfang }, vor + ANFANG[k.anfang](k)) : null,
    k.luecken ? h("p", { tid: "kontoumsaetze-luecken" }, `${vor}An ${mehrzahl(k.luecken, "Stelle", "Stellen")} passt der Saldo nicht zur vorigen Zeile. Vielleicht fehlen Umsätze.`) : null,
    s ? h("p", { tid: "kontoumsaetze-kontostand", "data-gleich": gleich ? "ja" : "nein", class: gleich ? null : "fehler" }, gleich
      ? `${vor}Der Kontostand stimmt mit dem Auszug überein (${betragText(s.kontor)}).`
      : `${vor}Der Kontostand weicht um ${betragText(s.kontor - s.auszug)} ab. Auszug ${betragText(s.auszug)}, Kontor ${betragText(s.kontor)}.`) : null];
}

const ergebnis = (e) => [zahlenListe("kontoumsaetze", [["Neue Umsätze", e.umsaetze_neu, "neu"], ["Schon vorhandene Umsätze", e.umsaetze_vorhanden, "vorhanden"],
  ["Davon Umbuchungen mit einem anderen Konto", e.umbuchungen, "umbuchungen"], ["Mögliche Umbuchungen, nicht zugeordnet", e.pruefen.length, "pruefen"]]),
e.konten.map((k) => kontoTeil(k, e.konten.length > 1)),
e.pruefen.length ? [h("h3", null, "Mögliche Umbuchungen"), h("p", { class: "klein" }, "Diese Umsätze sind normal gebucht. Gehört eine andere Buchung dazu, gib ihr "
  + "das Verrechnungskonto als Kategorie; Kontor führt beide dann zusammen."), pruefenTabelle(e.pruefen)] : null];

const KONTOUMSAETZE = {
  name: "kontoumsaetze", pfad: "/api/kontoumsaetze", titel: "Kontoumsätze einlesen", spalte: "Umsätze", leer: "In Paperless liegt noch keine CSV mit „Kontoumsätze“ im Titel.",
  anleitung, ergebnis, schluesselFeld: "iban", schluessel: (a) => a.iban, anzahl: (a) => a.umsaetze, waehlbar: (a) => !a.bankabruf,
  angaben: (a, { konten }) => a.iban && [a.konto_id ? (konten.find((k) => k.konto_id === a.konto_id) || {}).name : "Noch kein Konto", a.iban].filter(Boolean).join(" · "),
  einzelheiten: (a) => (a.bankabruf ? "Dieses Konto füllt schon der Bankabruf." : a.neu && a.stand !== "neu" ? `${a.neu} neu` : ""),
  frage: (iban, zahl, { frei }) => ({ titel: "Neues Konto", neu: "Neues Konto", ziele: frei, vorgabe: "Verrechnungskonto",
    name: zahl > 1 ? `Verrechnungskonto ${iban.slice(-4)}` : "Verrechnungskonto" }),
  nichts: (e) => !e.umsaetze_neu && !e.konten.some((k) => k.anfang === "gesetzt" || k.anfang === "ersetzt"),
  erfolg: (r) => `${mehrzahl(r.umsaetze_neu, "Umsatz", "Umsätze")} eingelesen.`,
  erklaerung: "Neue Umsätze stehen auf „Unkategorisiert“; eine Kategorie bekommen sie nur von dir. Umbuchungen behalten Datum und Text der anderen Buchung. "
    + "Das Einlesen lässt sich als Ganzes rückgängig machen.",
};

export const kontoumsaetzeSeite = (seite) => auszugSeite(seite, KONTOUMSAETZE);
export const zuKontoumsaetzen = () => oberflaeche.gehe("/kontoumsaetze");

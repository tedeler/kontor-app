/* Kontor – PayPal-Auszüge einlesen (Feature „paypal-konto“, D-372, D-375, oberflaeche.md 78).
 *
 * Seite /paypal: Anleitung, die PayPal-CSV aus Paperless mit ihrem Stand, Vorschau und Einlesen. Gelesen wird nur auf
 * Knopfdruck. Der Aufbau der Seite steht in auszuege.js. Alle Texte über h()/textContent. */
import { betragEl, betragText, datumText, h, oberflaeche } from "./kern.js";
import { anleitungKarte, auszugSeite, mehrzahl, zahlenListe } from "./auszuege.js";

export const PAYPAL_KONTO = "paypal:konto:";

const GRUND = {
  keine: "Keine passende Buchung auf dem Bankkonto gefunden",
  mehrere: "Zwei PayPal-Konten kommen dafür in Frage, und es gibt nicht genug Buchungen für beide",
  haendler: "Eine Buchung mit diesem Betrag gibt es, aber ohne den Händler; sie kann zu einem anderen PayPal-Konto gehören",
  gesperrt: "Die Buchung auf dem Bankkonto ist abgeglichen",
  angaben: "Kategorien oder Tags der Bankbuchung lassen sich keiner Zahlung zuordnen",
};

const anleitung = (offen) => anleitungKarte("paypal", offen, [
  "Im Browser (nicht in der App) paypal.com öffnen, anmelden und unter „Aktivitäten“ auf Herunterladen gehen, dort „Benutzerdefiniert“ wählen.",
  "Alle Transaktionen, den Zeitraum (höchstens 12 Monate) und als Format CSV wählen. Die Berichtsfelder so lassen, wie PayPal sie vorgibt; "
    + "Artikel, Rechnungsnummer und Bankreferenz dürfen dazukommen.",
  "Den Bericht erstellen. PayPal schickt eine E-Mail, sobald er bereitliegt. Dann herunterladen; ein ZIP vorher entpacken.",
  "Die CSV unverändert in Paperless ablegen. „PayPal“ muss im Titel, beim Korrespondenten oder in einem Tag stehen.",
  "Hier „Neu suchen“ wählen, den Auszug ankreuzen und die Vorschau ansehen."],
"Zeiträume dürfen sich überschneiden: Jede Zahlung kommt nur einmal ins Konto. Derselbe Auszug lässt sich später noch einmal "
  + "einlesen, etwa wenn inzwischen Lastschriften auf dem Bankkonto angekommen sind.",
"Mehrere PayPal-Konten: Kontor erkennt das Konto an der eigenen E-Mail-Adresse im Auszug und fragt nur bei einer neuen "
  + "Adresse nach. Am besten die Auszüge aller Konten zusammen einlesen; dann findet jede Lastschrift das richtige.");

function offenTabelle(offen) {
  return h("div", { class: "tabelle-rahmen" }, h("table", { class: "tabelle", tid: "paypal-offen" },
    h("thead", null, h("tr", null, h("th", { scope: "col" }, "Datum"), h("th", { scope: "col" }, "PayPal-Konto"), h("th", { scope: "col" }, "Zahlung an/von"),
      h("th", { scope: "col", class: "zahl" }, "Betrag auf dem Bankkonto"), h("th", { scope: "col" }, "Warum offen"))),
    h("tbody", null, offen.map((o) => h("tr", { "data-grund": o.grund },
      h("td", null, datumText(o.datum)), h("td", null, o.konto), h("td", null, o.name || "–"), betragEl("td", -o.betrag, { class: "zahl" }), h("td", null, GRUND[o.grund]))))));
}

function uebrigTabelle(uebrig) {
  return h("div", { class: "tabelle-rahmen" }, h("table", { class: "tabelle", tid: "paypal-uebrig" },
    h("thead", null, h("tr", null, h("th", { scope: "col" }, "Datum"), h("th", { scope: "col", class: "zahl" }, "Betrag auf dem Bankkonto"))),
    h("tbody", null, uebrig.map((u) => h("tr", null, h("td", null, h("a", { href: `/buchungen/${u.buchung_id}` }, datumText(u.datum))),
      betragEl("td", u.betrag, { class: "zahl" }))))));
}

function standText(e, { name, kontostand: k }) {
  if (k.paypal === k.kontor) return `${name}: Der Kontostand stimmt mit PayPal überein (${betragText(k.kontor)}).`;
  const offen = e.offen.filter((o) => o.konto === name);
  const grund = offen.length && offen.reduce((s, o) => s + o.betrag, 0) === k.paypal - k.kontor
    ? `Der Unterschied sind genau die fehlenden Bankbuchungen (${offen.length}).` : "Vielleicht fehlt ein Auszug dazwischen.";
  return `${name}: Der Kontostand weicht ab. PayPal ${betragText(k.paypal)}, Kontor ${betragText(k.kontor)}. ${grund}`;
}

function ergebnis(e) {
  const werte = [["Neue Zahlungen", e.zahlungen_neu, "zahlungen"], ["Schon vorhandene Zahlungen", e.zahlungen_vorhanden, "vorhanden"],
    ["Bankbuchungen, die auf das PayPal-Konto gehen", e.umbuchungen, "umbuchungen"],
    ["Davon mit mehreren passenden Zahlungen", e.zu_pruefen, "zu-pruefen"], ["Neue Zahlungen ohne Kategorie", e.ohne_kategorie, "ohne-kategorie"],
    ["Übergangen (z. B. Einbehaltungen)", e.uebergangen, "uebergangen"],
    ["Fehlende Bankbuchungen", e.offen.length, "offen"]];
  const stand = (x) => x.kontostand && h("p", { tid: "paypal-kontostand", "data-gleich": x.kontostand.paypal === x.kontostand.kontor ? "ja" : "nein",
    class: x.kontostand.paypal === x.kontostand.kontor ? null : "fehler" }, standText(e, x));
  return [zahlenListe("paypal", werte),
    e.konten.map(stand),
    e.offen.length ? [h("h3", null, "Fehlende Bankbuchungen"), h("p", { class: "klein" }, "Zu diesen Einzügen und Abbuchungen hat Kontor keine Bankbuchung. "
      + "Um ihren Betrag weicht der Kontostand ab. Gibt es die Bankbuchung doch, zählt der Betrag in den Berichten doppelt, bis du ihr dieses PayPal-Konto "
      + "als Kategorie gibst. Kommt sie erst noch, den Auszug später noch einmal einlesen."), offenTabelle(e.offen)] : null,
    e.bank_uebrig.length ? [h("h3", null, "PayPal-Buchungen der Bank ohne Gegenstück"), h("p", { class: "klein" }, "Diese Bankbuchungen nennen PayPal, aber kein "
      + "gewählter Auszug enthält sie. Sie bleiben, wie sie sind. Vielleicht gehören sie zu einem weiteren PayPal-Konto."), uebrigTabelle(e.bank_uebrig)] : null];
}

const PAYPAL = {
  name: "paypal", pfad: "/api/paypal", titel: "PayPal-Auszüge", spalte: "Zahlungen", leer: "In Paperless liegt noch keine CSV von PayPal.",
  anleitung, ergebnis, schluesselFeld: "adresse", schluessel: (a) => a.adresse, anzahl: (a) => a.zahlungen, waehlbar: () => true,
  angaben: (a, { konten }) => a.adresse && `${a.konto_id ? (konten.find((k) => k.konto_id === a.konto_id) || {}).name || "" : "Neues PayPal-Konto"} · ${a.adresse}`,
  einzelheiten: (a) => [a.neu && a.stand !== "neu" ? `${a.neu} neu` : null, a.offen ? `${a.offen} ohne Bankbuchung` : null].filter(Boolean).join(", "),
  frage: (adresse, zahl, { konten }) => ({ titel: "Neue Adresse", neu: "Neues PayPal-Konto", ziele: konten, vorgabe: "PayPal",
    name: zahl + konten.length > 1 ? `PayPal ${adresse.split("@")[0]}` : "PayPal" }),
  nichts: (e) => !e.zahlungen_neu && !e.umbuchungen,
  erfolg: (r) => `${mehrzahl(r.zahlungen_neu, "Zahlung", "Zahlungen")} eingelesen.`,
  erklaerung: "Die Bankbuchungen gleichen die Zahlungen im PayPal-Konto aus; übrig bleibt der PayPal-Stand. Ihre Kategorien, Tags, Kommentare und "
    + "Dokumente gehen auf die Zahlungen über. Passen mehrere, geht nur die Kategorie mit, als „vorläufig“ zum Prüfen. Alle anderen Zahlungen bleiben "
    + "„Unkategorisiert“; eine Kategorie bekommen sie nur von dir. Das Einlesen lässt sich als Ganzes rückgängig machen.",
};

export const paypalSeite = (seite) => auszugSeite(seite, PAYPAL);
export const zuPaypal = () => oberflaeche.gehe("/paypal");

/* Kontor – PayPal-Auszüge einlesen (Feature „paypal-konto“, D-372, D-375, oberflaeche.md 78).
 *
 * Seite /paypal: Anleitung, die PayPal-CSV aus Paperless mit ihrem Stand, Vorschau und Einlesen. Gelesen wird nur auf
 * Knopfdruck. Alle Texte über h()/textContent. */
import { aktion, api, betragEl, betragText, datumText, h, istDatenschutz, geschuetzteFlaeche, oberflaeche } from "./kern.js";
import { feld, knopf, knopfLeiste } from "./ui.js";

export const PAYPAL_KONTO = "paypal:konto:";

const STAND = { neu: "Neu", teilweise: "Teilweise eingelesen", eingelesen: "Eingelesen", ungueltig: "Nicht lesbar" };
const GRUND = {
  keine: "Keine passende Buchung auf dem Bankkonto gefunden",
  mehrere: "Zwei PayPal-Konten kommen dafür in Frage, und es gibt nicht genug Buchungen für beide",
  haendler: "Eine Buchung mit diesem Betrag gibt es, aber ohne den Händler; sie kann zu einem anderen PayPal-Konto gehören",
  gesperrt: "Die Buchung auf dem Bankkonto ist abgeglichen",
  angaben: "Kategorien oder Tags der Bankbuchung lassen sich keiner Zahlung zuordnen",
};
const mehrzahl = (n, eins, viele) => `${n} ${n === 1 ? eins : viele}`;

function anleitung(offen) {
  return h("details", { class: "karte", tid: "paypal-anleitung", open: offen || null },
    h("summary", null, h("h2", { class: "paypal-titel" }, "So kommt ein Auszug nach Kontor")),
    h("ol", null,
      h("li", null, "Im Browser (nicht in der App) paypal.com öffnen, anmelden und unter „Aktivitäten“ auf Herunterladen gehen, dort „Benutzerdefiniert“ wählen."),
      h("li", null, "Alle Transaktionen, den Zeitraum (höchstens 12 Monate) und als Format CSV wählen. Die Berichtsfelder so lassen, wie PayPal sie vorgibt; "
        + "Artikel, Rechnungsnummer und Bankreferenz dürfen dazukommen."),
      h("li", null, "Den Bericht erstellen. PayPal schickt eine E-Mail, sobald er bereitliegt. Dann herunterladen; ein ZIP vorher entpacken."),
      h("li", null, "Die CSV unverändert in Paperless ablegen. „PayPal“ muss im Titel, beim Korrespondenten oder in einem Tag stehen."),
      h("li", null, "Hier „Neu suchen“ wählen, den Auszug ankreuzen und die Vorschau ansehen.")),
    h("p", { class: "klein" }, "Zeiträume dürfen sich überschneiden: Jede Zahlung kommt nur einmal ins Konto. Derselbe Auszug lässt sich später noch einmal "
      + "einlesen, etwa wenn inzwischen Lastschriften auf dem Bankkonto angekommen sind."),
    h("p", { class: "klein" }, "Mehrere PayPal-Konten: Kontor erkennt das Konto an der eigenen E-Mail-Adresse im Auszug und fragt nur bei einer neuen "
      + "Adresse nach. Am besten die Auszüge aller Konten zusammen einlesen; dann findet jede Lastschrift das richtige."));
}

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

function ergebnisKarte(e, einlesen) {
  const werte = [["Neue Zahlungen", e.zahlungen_neu, "zahlungen"], ["Schon vorhandene Zahlungen", e.zahlungen_vorhanden, "vorhanden"],
    ["Bankbuchungen, die auf das PayPal-Konto gehen", e.umbuchungen, "umbuchungen"],
    ["Davon mit mehreren passenden Zahlungen", e.zu_pruefen, "zu-pruefen"], ["Neue Zahlungen ohne Kategorie", e.ohne_kategorie, "ohne-kategorie"],
    ["Übergangen (z. B. Einbehaltungen)", e.uebergangen, "uebergangen"],
    ["Fehlende Bankbuchungen", e.offen.length, "offen"]];
  const stand = (x) => x.kontostand && h("p", { tid: "paypal-kontostand", "data-gleich": x.kontostand.paypal === x.kontostand.kontor ? "ja" : "nein",
    class: x.kontostand.paypal === x.kontostand.kontor ? null : "fehler" }, standText(e, x));
  const nichts = !e.zahlungen_neu && !e.umbuchungen && e.trocken;
  return h("section", { class: "karte", tid: "paypal-ergebnis", "data-trocken": e.trocken ? "ja" : "nein" },
    h("h2", null, e.trocken ? "Vorschau" : "Eingelesen"),
    h("dl", { class: "werte paypal-werte" }, werte.flatMap(([text, n, name]) => [h("dt", null, text),
      h("dd", { tid: `paypal-zahl-${name}`, "data-anzahl": String(n) }, String(n))])),
    e.konten.map(stand),
    e.offen.length ? [h("h3", null, "Fehlende Bankbuchungen"), h("p", { class: "klein" }, "Zu diesen Einzügen und Abbuchungen hat Kontor keine Bankbuchung. "
      + "Um ihren Betrag weicht der Kontostand ab. Gibt es die Bankbuchung doch, zählt der Betrag in den Berichten doppelt, bis du ihr dieses PayPal-Konto "
      + "als Kategorie gibst. Kommt sie erst noch, den Auszug später noch einmal einlesen."), offenTabelle(e.offen)] : null,
    e.bank_uebrig.length ? [h("h3", null, "PayPal-Buchungen der Bank ohne Gegenstück"), h("p", { class: "klein" }, "Diese Bankbuchungen nennen PayPal, aber kein "
      + "gewählter Auszug enthält sie. Sie bleiben, wie sie sind. Vielleicht gehören sie zu einem weiteren PayPal-Konto."), uebrigTabelle(e.bank_uebrig)] : null,
    e.trocken ? [nichts ? h("p", null, "Aus dieser Auswahl ist nichts mehr zu übernehmen.") : h("p", { class: "klein" },
      "Die Bankbuchungen gleichen die Zahlungen im PayPal-Konto aus; übrig bleibt der PayPal-Stand. Ihre Kategorien, Tags, Kommentare und "
      + "Dokumente gehen auf die Zahlungen über. Passen mehrere, geht nur die Kategorie mit, als „vorläufig“ zum Prüfen. Alle anderen Zahlungen bleiben "
      + "„Unkategorisiert“; eine Kategorie bekommen sie nur von dir. Das Einlesen lässt sich als Ganzes rückgängig machen."),
    knopfLeiste(einlesen)] : knopfLeiste(...e.konten.map((k) => h("a", { class: "knopf", href: `/konten/${k.konto_id}`, tid: `paypal-zum-konto-${k.konto_id}` }, `Zu „${k.name}“`))));
}

export async function paypalSeite(seite) {
  const anfang = await api("GET", "/api/paypal").catch((e) => { if (istDatenschutz(e)) return null; throw e; });
  const kopf = h("div", { class: "seiten-kopf" }, h("h1", null, "PayPal-Auszüge"));
  seite.append(kopf);
  if (!anfang) { seite.append(geschuetzteFlaeche("PayPal-Auszüge")); return { titel: "PayPal-Auszüge" }; }
  const suchen = knopf("Neu suchen", { tid: "paypal-suchen", hidden: !anfang.paperless, onclick: () => laden() });
  const inhalt = h("div", { tid: "paypal-auszuege", "aria-live": "polite", "data-geladen": "nein" });
  const ausgabe = h("div", { "aria-live": "polite" });
  const pruefen = knopf("Vorschau", { tid: "paypal-vorschau", class: "knopf knopf-haupt", disabled: true, onclick: () => vorschau() });
  const gewaehlt = new Set();
  const neuEl = h("div", { tid: "paypal-adressen" });
  let liste = [], konten = anfang.konten;
  const eingaben = new Map();   // neue Adresse → { wahl, name }
  let nr = 0;

  const fehlerZeigen = (ort, e) => ort.replaceChildren(h("p", { class: "fehler", role: "alert", tid: "paypal-fehler" }, e.message || String(e)));
  const wahlGeaendert = () => { pruefen.disabled = !gewaehlt.size; ausgabe.replaceChildren(); adressenZeichnen(); };
  /** Je gewählter, noch unbekannter Adresse: neues Konto mit Namen oder ein vorhandenes PayPal-Konto. */
  function adressenZeichnen() {
    const neu = [...new Set(liste.filter((a) => gewaehlt.has(a.paperless_id) && a.adresse && !a.konto_id).map((a) => a.adresse))];
    const verwerfen = () => ausgabe.replaceChildren();
    neuEl.replaceChildren(...neu.map((adresse, i) => {
      if (!eingaben.has(adresse)) {
        const name = h("input", { type: "text", maxlength: "200", tid: `paypal-name-${i}`, value: neu.length + konten.length > 1 ? `PayPal ${adresse.split("@")[0]}` : "PayPal" });
        const wahl = h("select", { tid: `paypal-konto-${i}` }, h("option", { value: "" }, "Neues PayPal-Konto"),
          konten.map((k) => h("option", { value: String(k.konto_id) }, k.name)));
        const nameFeld = feld("Name des Kontos", name);
        wahl.addEventListener("change", () => { nameFeld.hidden = wahl.value !== ""; verwerfen(); });
        name.addEventListener("input", verwerfen);
        eingaben.set(adresse, { wahl, name, el: h("fieldset", { class: "paypal-adresse" }, h("legend", null, "Neue Adresse ", h("strong", null, adresse)),
          konten.length ? feld("Gehört zu", wahl) : null, nameFeld) });
      }
      return eingaben.get(adresse).el;
    }));
  }
  const kontenWahl = () => [...eingaben].map(([adresse, { wahl, name }]) => (wahl.value ? { adresse, konto_id: Number(wahl.value) }
    : { adresse, name: name.value.trim() || "PayPal" }));
  const kontoName = (id) => (konten.find((k) => k.konto_id === id) || {}).name || "";
  const zeile = (a) => {
    const lesbar = a.stand !== "ungueltig";
    const wahl = h("input", { type: "checkbox", tid: `paypal-wahl-${a.paperless_id}`, disabled: !lesbar, "aria-label": `„${a.titel}“ auswählen` });
    wahl.checked = gewaehlt.has(a.paperless_id);
    wahl.addEventListener("change", () => { if (wahl.checked) gewaehlt.add(a.paperless_id); else gewaehlt.delete(a.paperless_id); wahlGeaendert(); });
    const einzelheiten = [a.neu && a.stand !== "neu" ? `${a.neu} neu` : null, a.offen ? `${a.offen} ohne Bankbuchung` : null].filter(Boolean).join(", ");
    return h("tr", { tid: `paypal-auszug-${a.paperless_id}`, "data-stand": a.stand }, h("td", null, wahl),
      h("td", null, a.titel || "(ohne Titel)", a.adresse ? h("div", { class: "klein" }, a.konto_id ? kontoName(a.konto_id) : "Neues PayPal-Konto", " · ", a.adresse) : null,
        a.hinweis ? h("div", { class: lesbar ? "klein" : "klein fehler" }, a.hinweis) : null),
      h("td", null, a.von ? `${datumText(a.von)} – ${datumText(a.bis)}` : "–"),
      h("td", { class: "zahl" }, lesbar ? String(a.zahlungen) : "–"),
      h("td", null, STAND[a.stand], einzelheiten ? h("div", { class: "klein" }, einzelheiten) : null));
  };
  async function laden(ergebnisBehalten) {
    const meine = ++nr;
    inhalt.dataset.geladen = "nein";
    suchen.disabled = true;
    if (!inhalt.childElementCount) inhalt.append(h("p", { role: "status" }, "Suche in Paperless …"));
    try {
      const [{ auszuege }, stand] = await Promise.all([api("GET", "/api/paypal/auszuege"), api("GET", "/api/paypal")]);
      if (meine !== nr) return;
      liste = auszuege;
      konten = stand.konten;
      eingaben.clear();
      gewaehlt.clear();
      for (const a of auszuege) if (a.stand === "neu" || a.stand === "teilweise") gewaehlt.add(a.paperless_id);
      pruefen.disabled = !gewaehlt.size;
      if (!ergebnisBehalten) ausgabe.replaceChildren();
      inhalt.replaceChildren(auszuege.length ? h("div", { class: "tabelle-rahmen" }, h("table", { class: "tabelle" },
        h("thead", null, h("tr", null, h("th", { scope: "col" }, h("span", { class: "nur-vorleser" }, "Auswahl")), h("th", { scope: "col" }, "Auszug"),
          h("th", { scope: "col" }, "Zeitraum"), h("th", { scope: "col", class: "zahl" }, "Zahlungen"), h("th", { scope: "col" }, "Stand"))),
        h("tbody", null, auszuege.map(zeile))))
        : h("p", { class: "leer" }, "In Paperless liegt noch keine CSV von PayPal."));
      adressenZeichnen();
    } catch (e) {
      if (meine === nr) fehlerZeigen(inhalt, e);
    } finally {
      if (meine === nr) { inhalt.dataset.geladen = "ja"; suchen.disabled = false; }
    }
  }
  const senden = (trocken) => api("POST", "/api/paypal/einlesen", { paperless_ids: [...gewaehlt], konten: kontenWahl(), trocken });
  async function vorschau() {
    pruefen.disabled = true;
    ausgabe.replaceChildren(h("p", { role: "status" }, "Auszüge werden durchgerechnet …"));
    try {
      const e = await senden(true);
      const los = knopf("Jetzt einlesen", { tid: "paypal-einlesen", class: "knopf knopf-haupt", disabled: !e.zahlungen_neu && !e.umbuchungen, onclick: async () => {
        los.disabled = true;
        try {
          await aktion(() => senden(false), { erfolg: (r) => `${mehrzahl(r.zahlungen_neu, "Zahlung", "Zahlungen")} eingelesen.`,
            danach: (r) => ausgabe.replaceChildren(ergebnisKarte(r)) });
        } catch (f) { los.disabled = false; }   // schon gemeldet
      } });
      ausgabe.replaceChildren(ergebnisKarte(e, los));
    } catch (e) { fehlerZeigen(ausgabe, e); } finally { pruefen.disabled = !gewaehlt.size; }
  }

  seite.append(anleitung(!anfang.konten.length),
    h("section", { class: "karte" }, h("h2", null, "CSV in Paperless"), inhalt, neuEl,
      anfang.paperless ? knopfLeiste(pruefen, suchen) : null), ausgabe);
  if (anfang.paperless) laden();
  else {
    inhalt.dataset.geladen = "ja";
    inhalt.append(h("p", { class: "leer" }, "Kontor liest die Auszüge aus Paperless. ", h("a", { href: "/einstellungen?bereich=daten" }, "Paperless einrichten")));
  }
  return { titel: "PayPal-Auszüge", aktualisieren: async () => { if (anfang.paperless) await laden(true); } };
}

export const zuPaypal = () => oberflaeche.gehe("/paypal");

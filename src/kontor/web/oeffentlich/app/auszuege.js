/* Kontor – gemeinsamer Aufbau der Seiten, die Auszüge als CSV aus Paperless einlesen: PayPal (`paypal.js`, D-372) und
 * Verrechnungskonten (`kontoumsaetze.js`, D-381): Liste mit Stand, Wahl des Kontos für Unbekanntes, Vorschau, Einlesen.
 * Gelesen wird nur auf Knopfdruck. Alle Texte über h()/textContent.
 *
 * `art` beschreibt die Seite: name (Vorsilbe der data-testids), pfad, titel, leer, spalte, anzahl(a), anleitung(offen), angaben(a, konten),
 * einzelheiten(a), waehlbar(a), schluessel(a), frage(schluessel, zahl, stand) → { titel, ziele, neu, name, label }, schluesselFeld,
 * ergebnis(e, knopf), nichts(e), erfolg(r). */
import { aktion, api, datumText, geschuetzteFlaeche, h, istDatenschutz } from "./kern.js";
import { feld, knopf, knopfLeiste } from "./ui.js";

const STAND = { neu: "Neu", teilweise: "Teilweise eingelesen", eingelesen: "Eingelesen", ungueltig: "Nicht lesbar" };
export const mehrzahl = (n, eins, viele) => `${n} ${n === 1 ? eins : viele}`;

/** Zahlenliste des Ergebnisses: [[Text, Zahl, Name], …] */
export const zahlenListe = (name, werte) => h("dl", { class: "werte auszug-werte" }, werte.flatMap(([text, n, was]) => [h("dt", null, text),
  h("dd", { tid: `${name}-zahl-${was}`, "data-anzahl": String(n) }, String(n))]));

export const anleitungKarte = (name, offen, schritte, ...hinweise) => h("details", { class: "karte", tid: `${name}-anleitung`, open: offen || null },
  h("summary", null, h("h2", { class: "auszug-titel" }, "So kommt ein Auszug nach Kontor")),
  h("ol", null, schritte.map((s) => h("li", null, s))), hinweise.map((x) => h("p", { class: "klein" }, x)));

export async function auszugSeite(seite, art) {
  const { name, pfad, titel } = art;
  const anfang = await api("GET", pfad).catch((e) => { if (istDatenschutz(e)) return null; throw e; });
  const kopf = h("div", { class: "seiten-kopf" }, h("h1", null, titel));
  seite.append(kopf);
  if (!anfang) { seite.append(geschuetzteFlaeche(titel)); return { titel }; }
  const suchen = knopf("Neu suchen", { tid: `${name}-suchen`, hidden: !anfang.paperless, onclick: () => laden() });
  const inhalt = h("div", { tid: `${name}-auszuege`, "aria-live": "polite", "data-geladen": "nein" });
  const ausgabe = h("div", { "aria-live": "polite" });
  const pruefen = knopf("Vorschau", { tid: `${name}-vorschau`, class: "knopf knopf-haupt", disabled: true, onclick: () => vorschau() });
  const gewaehlt = new Set();
  const neuEl = h("div", { tid: `${name}-adressen` });
  let liste = [], stand = anfang;
  const eingaben = new Map();   // unbekannter Schlüssel (Adresse, IBAN) → { wahl, name, el }
  let nr = 0;

  const fehlerZeigen = (ort, e) => ort.replaceChildren(h("p", { class: "fehler", role: "alert", tid: `${name}-fehler` }, e.message || String(e)));
  const verwerfen = () => ausgabe.replaceChildren();
  const wahlGeaendert = () => { pruefen.disabled = !gewaehlt.size; verwerfen(); unbekannteZeichnen(); };
  /** Je gewähltem, noch unbekanntem Schlüssel: neues Konto mit Namen oder ein vorhandenes. */
  function unbekannteZeichnen() {
    const neu = [...new Set(liste.filter((a) => gewaehlt.has(a.paperless_id) && art.schluessel(a) && !a.konto_id).map(art.schluessel))];
    neuEl.replaceChildren(...neu.map((schluessel, i) => {
      if (!eingaben.has(schluessel)) {
        const f = art.frage(schluessel, neu.length, stand);
        const eingabe = h("input", { type: "text", maxlength: "200", tid: `${name}-name-${i}`, value: f.name });
        const wahl = h("select", { tid: `${name}-konto-${i}` }, h("option", { value: "" }, f.neu),
          f.ziele.map((k) => h("option", { value: String(k.konto_id) }, k.name)));
        const nameFeld = feld("Name des Kontos", eingabe);
        wahl.addEventListener("change", () => { nameFeld.hidden = wahl.value !== ""; verwerfen(); });
        eingabe.addEventListener("input", verwerfen);
        eingaben.set(schluessel, { wahl, name: eingabe, vorgabe: f.vorgabe, el: h("fieldset", { class: "auszug-adresse" }, h("legend", null, `${f.titel} `, h("strong", null, schluessel)),
          f.ziele.length ? feld("Gehört zu", wahl) : null, nameFeld) });
      }
      return eingaben.get(schluessel).el;
    }));
  }
  const kontenWahl = () => [...eingaben].map(([schluessel, x]) => ({ [art.schluesselFeld]: schluessel,
    ...(x.wahl.value ? { konto_id: Number(x.wahl.value) } : { name: x.name.value.trim() || x.vorgabe }) }));
  const zeile = (a) => {
    const lesbar = a.stand !== "ungueltig";
    const wahl = h("input", { type: "checkbox", tid: `${name}-wahl-${a.paperless_id}`, disabled: !lesbar || !art.waehlbar(a), "aria-label": `„${a.titel}“ auswählen` });
    wahl.checked = gewaehlt.has(a.paperless_id);
    wahl.addEventListener("change", () => { if (wahl.checked) gewaehlt.add(a.paperless_id); else gewaehlt.delete(a.paperless_id); wahlGeaendert(); });
    const angaben = art.angaben(a, stand);
    const einzelheiten = art.einzelheiten(a);
    return h("tr", { tid: `${name}-auszug-${a.paperless_id}`, "data-stand": a.stand }, h("td", null, wahl),
      h("td", null, a.titel || "(ohne Titel)", angaben ? h("div", { class: "klein" }, angaben) : null,
        a.hinweis ? h("div", { class: lesbar ? "klein" : "klein fehler" }, a.hinweis) : null),
      h("td", null, a.von ? `${datumText(a.von)} – ${datumText(a.bis)}` : "–"),
      h("td", { class: "zahl" }, lesbar ? String(art.anzahl(a)) : "–"),
      h("td", null, STAND[a.stand], einzelheiten ? h("div", { class: "klein" }, einzelheiten) : null));
  };
  async function laden(ergebnisBehalten) {
    const meine = ++nr;
    inhalt.dataset.geladen = "nein";
    suchen.disabled = true;
    if (!inhalt.childElementCount) inhalt.append(h("p", { role: "status" }, "Suche in Paperless …"));
    try {
      const [{ auszuege }, neuerStand] = await Promise.all([api("GET", `${pfad}/auszuege`), api("GET", pfad)]);
      if (meine !== nr) return;
      liste = auszuege;
      stand = neuerStand;
      eingaben.clear();
      gewaehlt.clear();
      for (const a of auszuege) if ((a.stand === "neu" || a.stand === "teilweise") && art.waehlbar(a)) gewaehlt.add(a.paperless_id);
      pruefen.disabled = !gewaehlt.size;
      if (!ergebnisBehalten) verwerfen();
      inhalt.replaceChildren(auszuege.length ? h("div", { class: "tabelle-rahmen" }, h("table", { class: "tabelle" },
        h("thead", null, h("tr", null, h("th", { scope: "col" }, h("span", { class: "nur-vorleser" }, "Auswahl")), h("th", { scope: "col" }, "Auszug"),
          h("th", { scope: "col" }, "Zeitraum"), h("th", { scope: "col", class: "zahl" }, art.spalte), h("th", { scope: "col" }, "Stand"))),
        h("tbody", null, auszuege.map(zeile))))
        : h("p", { class: "leer" }, art.leer));
      unbekannteZeichnen();
    } catch (e) {
      if (meine === nr) fehlerZeigen(inhalt, e);
    } finally {
      if (meine === nr) { inhalt.dataset.geladen = "ja"; suchen.disabled = false; }
    }
  }
  const senden = (trocken) => api("POST", `${pfad}/einlesen`, { paperless_ids: [...gewaehlt], konten: kontenWahl(), trocken });
  async function vorschau() {
    pruefen.disabled = true;
    ausgabe.replaceChildren(h("p", { role: "status" }, "Auszüge werden durchgerechnet …"));
    try {
      const e = await senden(true);
      const los = knopf("Jetzt einlesen", { tid: `${name}-einlesen`, class: "knopf knopf-haupt", disabled: art.nichts(e), onclick: async () => {
        los.disabled = true;
        try {
          await aktion(() => senden(false), { erfolg: art.erfolg, danach: (r) => ausgabe.replaceChildren(karte(r)) });
        } catch (f) { los.disabled = false; }   // schon gemeldet
      } });
      ausgabe.replaceChildren(karte(e, los));
    } catch (e) { fehlerZeigen(ausgabe, e); } finally { pruefen.disabled = !gewaehlt.size; }
  }
  const karte = (e, los) => h("section", { class: "karte", tid: `${name}-ergebnis`, "data-trocken": e.trocken ? "ja" : "nein" },
    h("h2", null, e.trocken ? "Vorschau" : "Eingelesen"), art.ergebnis(e),
    e.trocken ? [art.nichts(e) ? h("p", null, "Aus dieser Auswahl ist nichts mehr zu übernehmen.") : h("p", { class: "klein" }, art.erklaerung), knopfLeiste(los)]
      : knopfLeiste(...e.konten.map((k) => h("a", { class: "knopf", href: `/konten/${k.konto_id}`, tid: `${name}-zum-konto-${k.konto_id}` }, `Zu „${k.name}“`))));

  seite.append(art.anleitung(!anfang.konten.length),
    h("section", { class: "karte" }, h("h2", null, "CSV in Paperless"), inhalt, neuEl,
      anfang.paperless ? knopfLeiste(pruefen, suchen) : null), ausgabe);
  if (anfang.paperless) laden();
  else {
    inhalt.dataset.geladen = "ja";
    inhalt.append(h("p", { class: "leer" }, "Kontor liest die Auszüge aus Paperless. ", h("a", { href: "/einstellungen?bereich=daten" }, "Paperless einrichten")));
  }
  return { titel, aktualisieren: async () => { if (anfang.paperless) await laden(true); } };
}

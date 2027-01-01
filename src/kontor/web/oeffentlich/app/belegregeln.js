/* Kontor – Buchungen mit Paperless abgleichen (Feature „belegregeln“, D-380, oberflaeche.md 80).
 *
 * `abgleichDialog` zeigt zu den gewählten Buchungen, was das Regelwerk in Paperless findet, mit Häkchen und Link je Dokument; erst der Knopf
 * hängt an (eine Änderung). `regelwerkDialog` bearbeitet das Regelwerk. Alle Texte über h()/textContent. */
import { aktion, api, betragEl, datumText, fehlerText, h, melde, neueId } from "./kern.js";
import { bestaetigen, dialog, feld, imDialog, knopf, knopfLeiste } from "./ui.js";
import { AusdruckEingabe } from "./ausdruck.js";

const JE_ANFRAGE = 10;
const zahl = (n, eins, viele) => (n === 1 ? `1 ${eins}` : `${n} ${viele}`);
const GRUND = { keine_regel: "Keine Regel passt zu dieser Buchung.", kein_begriff: "Im Buchungstext steht nichts, wonach die Regel suchen könnte.",
  nichts_gefunden: "Nichts gefunden.", nichts_passt: "Gefunden, aber die Regel wählt nichts davon aus.", schon_alle: "Hängt schon an der Buchung." };

// ---------------------------------------------------------------- Zuordnungsliste

function dokumentZeile(z, t, geaendert) {
  const name = `${z.buchung_id}-${t.paperless_id}`;
  const haken = h("input", { type: "checkbox", id: neueId("abgleich"), tid: `abgleich-wahl-${name}`, onchange: geaendert });
  haken.checked = t.gewaehlt || t.schon;
  haken.disabled = t.schon;
  haken.zuordnung = [z.buchung_id, t.paperless_id];
  const angaben = [t.korrespondent, t.typ, t.datum ? datumText(t.datum) : null, t.schon ? "hängt schon an der Buchung" : null].filter(Boolean).join(" · ");
  return h("li", { class: "abgleich-dokument", tid: `abgleich-dokument-${name}` }, haken,
    h("label", { for: haken.id, class: "paperless-angaben" }, h("span", null, t.titel || "(ohne Titel)"), h("span", { class: "klein" }, angaben),
      t.tags.length ? h("span", { class: "paperless-gruende" }, t.tags.map((x) => h("span", { class: "paperless-grund" }, x))) : null),
    h("a", { class: "knopf knopf-klein", href: t.adresse, target: "_blank", rel: "noopener", tid: `abgleich-ansehen-${name}`,
      "aria-label": `„${t.titel || "ohne Titel"}“ in Paperless ansehen` }, "Ansehen"));
}

function buchungTeil(z, geaendert) {
  const suche = z.begriffe.length ? `, gesucht: ${z.begriffe.map((x) => `„${x}“`).join(", ")}` : "";
  return h("section", { class: "abgleich-buchung", tid: `abgleich-buchung-${z.buchung_id}`, "data-grund": z.grund || "" },
    h("h3", null, h("span", null, `${datumText(z.datum)} · ${z.empfaenger || z.verwendungszweck || "ohne Empfänger"}`), betragEl("span", z.betrag)),
    z.regel ? h("p", { class: "klein" }, `Regel „${z.regel}“${suche}`) : null,
    z.grund ? h("p", { class: "klein", tid: `abgleich-grund-${z.buchung_id}` }, GRUND[z.grund]) : null,
    z.gekuerzt ? h("p", { class: "klein" }, "Es gibt mehr Treffer, als Kontor prüft. Grenze die Suche in der Regel enger ein.") : null,
    z.dokumente.length ? h("ul", { class: "paperless-auswahl" }, z.dokumente.map((t) => dokumentZeile(z, t, geaendert))) : null);
}

export function abgleichDialog(ids, ausloeser) {
  return dialog("abgleich-dialog", "Mit Paperless abgleichen", (inhalt, d) => {
    const stand = h("p", { role: "status", tid: "abgleich-stand" });
    const liste = h("div", { class: "abgleich-liste", tid: "abgleich-liste", "data-geladen": "nein" });
    let lauf = 0;
    const gewaehlt = () => [...liste.querySelectorAll("input:checked:not(:disabled)")].map((x) => x.zuordnung);
    const anhaengen = knopf("Anhängen", { tid: "abgleich-anhaengen", class: "knopf knopf-haupt", disabled: true });
    const zeigen = () => {
      const n = gewaehlt().length;
      anhaengen.textContent = n ? `${zahl(n, "Dokument", "Dokumente")} anhängen` : "Anhängen";
      anhaengen.disabled = !n || liste.dataset.geladen !== "ja";
    };
    const laden = async () => {
      const meiner = ++lauf;
      const gilt = () => meiner === lauf && d.offen;
      liste.dataset.geladen = "nein";
      liste.replaceChildren();
      d.fehler("");
      zeigen();
      let mit = 0;
      try {
        for (let i = 0; i < ids.length; i += JE_ANFRAGE) {
          stand.textContent = `Suche in Paperless … ${i} von ${zahl(ids.length, "Buchung", "Buchungen")}`;
          const r = await api("POST", "/api/paperless/zuordnung", { buchung_ids: ids.slice(i, i + JE_ANFRAGE) });
          if (!gilt()) return;
          mit += r.buchungen.filter((z) => !z.grund).length;
          liste.append(...r.buchungen.map((z) => buchungTeil(z, zeigen)));
        }
        stand.textContent = `Neue Dokumente für ${mit} von ${zahl(ids.length, "Buchung", "Buchungen")}. Angehängt wird erst mit dem Knopf unten.`;
      } catch (e) {
        if (!gilt()) return;
        stand.textContent = "Die Suche wurde abgebrochen.";
        d.fehler(fehlerText(e));
        if (e.code === "paperless_nicht_eingerichtet") {
          liste.replaceChildren(h("p", null, h("a", { href: "/einstellungen?bereich=daten", onclick: () => d.schliessen(null) }, "Paperless einrichten")));
        }
      }
      liste.dataset.geladen = "ja";
      zeigen();
    };
    anhaengen.addEventListener("click", async () => {
      const je = new Map();
      for (const [b, p] of gewaehlt()) je.set(b, [...(je.get(b) || []), p]);
      const zuordnungen = [...je].map(([buchung_id, paperless_ids]) => ({ buchung_id, paperless_ids }));
      d.sperren(true);
      try {
        await aktion(() => api("POST", "/api/paperless/zuordnen", { zuordnungen }), {
          erfolg: (r) => `${zahl(r.dokumente, "Dokument", "Dokumente")} an ${zahl(r.buchungen, "Buchung", "Buchungen")} gehängt.`,
          danach: () => d.schliessen(true) });
      } catch (e) {
        d.sperren(false);
        if (d.offen) d.fehler(fehlerText(e));
      }
    });
    inhalt.append(stand, liste, knopfLeiste(anhaengen,
      knopf("Regelwerk …", { tid: "abgleich-regelwerk", onclick: (e) => regelwerkDialog(e.currentTarget, laden) }),
      knopf("Abbrechen", { tid: "abgleich-abbrechen", onclick: () => d.schliessen(null) })));
    laden();
  }, { schliessenKnopf: "abgleich-schliessen", klasse: "dialog-breit", ausloeser });
}

// ---------------------------------------------------------------- Regelwerk

/** Wie `feld`, für ein Ausdrucksfeld: Die Beschriftung gehört zur Eingabe, nicht zu ihrer Hülle. */
const ausdruckFeld = (beschriftung, a, hinweis) => h("div", { class: "feld" }, h("label", { for: a.eingabe.id }, beschriftung), a.el,
  h("small", { class: "hinweis" }, hinweis));

const NEU = { name: "", aktiv: true, wenn: "", muster: null, suche: "{stichwort}", tage_vor: null, tage_nach: null, dokumente: "", sonst: "alle" };

/** Eine Regel als aufklappbare Karte; `karte.lesen()` liefert ihre Werte, `karte.zeigeFehler(feld, text)` springt zur Stelle. */
function regelKarte(r, umsortieren) {
  const text = (tid, wert, max) => h("input", { type: "text", tid, value: wert || "", maxlength: String(max), autocomplete: "off", spellcheck: "false" });
  const tage = (tid, wert, name) => h("input", { type: "number", min: "0", max: "3650", tid, value: wert === null ? "" : String(wert), "aria-label": name, placeholder: "egal" });
  const name = text("regelwerk-name", r.name, 100);
  const aktiv = h("input", { type: "checkbox", tid: "regelwerk-aktiv" });
  aktiv.checked = r.aktiv;
  const wenn = new AusdruckEingabe({ kontext: "regel", zeilen: 2, tid: "regelwerk-wenn", wert: r.wenn, beschriftung: "Wenn: Bedingung an die Buchung", platzhalter: '"amazon" in empf' });
  const muster = text("regelwerk-muster", r.muster, 500);
  const suche = text("regelwerk-suche", r.suche, 200);
  const vor = tage("regelwerk-vor", r.tage_vor, "Tage vor der Buchung");
  const nach = tage("regelwerk-nach", r.tage_nach, "Tage nach der Buchung");
  const dokumente = new AusdruckEingabe({ kontext: "dokument", zeilen: 2, tid: "regelwerk-dokumente", wert: r.dokumente,
    beschriftung: "Dann: Bedingung an die Dokumente", platzhalter: '"Rechnung" in tags' });
  const sonst = h("select", { tid: "regelwerk-sonst" }, h("option", { value: "alle" }, "alle gefundenen anhängen"), h("option", { value: "keine" }, "keins, nächste Regel versuchen"));
  sonst.value = r.sonst;
  const titel = h("span", { class: "regelwerk-titel" });
  const fehler = h("p", { class: "fehler", role: "alert", tid: "regelwerk-regel-fehler", hidden: true });
  const beschriften = () => { titel.textContent = `${name.value.trim() || "Neue Regel"}${aktiv.checked ? "" : " (aus)"}`; };
  name.addEventListener("input", beschriften);
  aktiv.addEventListener("change", beschriften);
  beschriften();
  const ordnen = (zeichen, was, tid, schritt) => knopf(zeichen, { tid, class: "knopf knopf-klein", "aria-label": was, onclick: () => umsortieren(karte, schritt) });
  const karte = h("details", { class: "regelwerk-regel", tid: "regelwerk-regel" }, h("summary", null, titel),
    fehler, feld("Name", name), h("label", { class: "haken" }, aktiv, " Regel anwenden"),
    ausdruckFeld("Wenn für die Buchung gilt …", wenn, 'Wie im Filter und bei Regeln, z. B. "amazon" in empf or vwz.search(r"KD-\\d+"). Immer: True'),
    feld("… dann suche in Paperless nach", suche, "{treffer} = Fund des regulären Ausdrucks, {empfänger}, {stichwort} = erstes Wort des Empfängers, {betrag}"),
    feld("Regulärer Ausdruck für {treffer}", muster, "Durchsucht Empfänger, Verwendungszweck und Notiz. Mit Klammern zählt die erste Gruppe, sonst der ganze Fund."),
    h("div", { class: "feld" }, h("span", { class: "klein" }, "Datum des Dokuments"), h("span", { class: "regelwerk-tage" }, "höchstens ", vor, " Tage vor und ", nach, " Tage nach der Buchung")),
    ausdruckFeld("… und hänge die Dokumente an, für die gilt", dokumente, 'Felder: titel, inhalt, dateiname, korrespondent, typ, tags, betrag_passt. Beispiel: "Rechnung" in tags and not "Mahnung" in titel. Leer = alle'),
    feld("Wenn keins passt", sonst),
    knopfLeiste(ordnen("↑", "Regel nach oben", "regelwerk-hoch", -1), ordnen("↓", "Regel nach unten", "regelwerk-runter", 1),
      knopf("Regel löschen", { tid: "regelwerk-loeschen", class: "knopf knopf-gefahr", onclick: () => umsortieren(karte, 0) })));
  const zahlOderLeer = (x) => (x.value.trim() === "" ? null : Number(x.value));
  karte.lesen = () => ({ name: name.value.trim(), aktiv: aktiv.checked, wenn: wenn.wert, muster: muster.value || null, suche: suche.value.trim(),
    tage_vor: zahlOderLeer(vor), tage_nach: zahlOderLeer(nach), dokumente: dokumente.wert, sonst: sonst.value });
  const stellen = { name, wenn: wenn.eingabe, muster, suche, tage_vor: vor, tage_nach: nach, dokumente: dokumente.eingabe };
  karte.zeigeFehler = (wo, meldung) => {
    fehler.hidden = !meldung;
    fehler.textContent = meldung || "";
    if (!meldung) return;
    karte.open = true;
    if (stellen[wo]) stellen[wo].focus();
  };
  return karte;
}

/** Fehler des Servers → [Nummer der Regel, Feld, Meldung]; null, wenn er keiner Regel gilt. */
function fehlerStelle(e) {
  if (e.code === "regelwerk_ungueltig") return [e.details.regel, e.details.feld, e.details.meldung];
  const f = e.code === "validierung" && Array.isArray(e.details) ? e.details.find((x) => Array.isArray(x.ort) && x.ort[1] === "regeln" && x.ort.length > 3) : null;
  return f ? [f.ort[2], f.ort[3], f.meldung] : null;
}

export async function regelwerkDialog(ausloeser, danach) {
  let werk;
  try { werk = await api("GET", "/api/paperless/regelwerk"); } catch (e) { melde("fehler", fehlerText(e)); return null; }
  return dialog("regelwerk-dialog", "Regelwerk für Paperless", (inhalt, d) => {
    const liste = h("div", { tid: "regelwerk-liste" });
    const umsortieren = (karte, schritt) => {
      if (!schritt) { karte.remove(); neu.focus(); return; }
      const nachbar = schritt < 0 ? karte.previousElementSibling : karte.nextElementSibling;
      if (nachbar) { if (schritt < 0) nachbar.before(karte); else nachbar.after(karte); }
    };
    const neu = knopf("Neue Regel", { tid: "regelwerk-neu", onclick: () => {
      const k = regelKarte(NEU, umsortieren);
      liste.append(k);
      k.open = true;
      k.querySelector("input").focus();
    } });
    liste.append(...werk.regeln.map((r) => regelKarte(r, umsortieren)));
    const sichern = async (regeln, meldung) => {
      await api("PUT", "/api/paperless/regelwerk", { regeln });
      d.schliessen(true);
      melde("erfolg", meldung);
      if (danach) await danach();
    };
    const speichern = knopf("Speichern", { tid: "regelwerk-speichern", class: "knopf knopf-haupt", onclick: () => imDialog(d, speichern, async () => {
      const karten = [...liste.children];
      karten.forEach((k) => k.zeigeFehler(null, null));
      if (!karten.length) throw new Error("Lege mindestens eine Regel an oder stelle die Vorgabe wieder her.");
      try {
        await sichern(karten.map((k) => k.lesen()), "Regelwerk gespeichert.");
      } catch (e) {
        const stelle = fehlerStelle(e);
        if (!stelle) throw e;
        karten[stelle[0]].zeigeFehler(stelle[1], stelle[2]);
      }
    }) });
    const vorgabe = werk.vorgabe ? null : knopf("Vorgabe wiederherstellen", { tid: "regelwerk-vorgabe", onclick: async (e) => {
      if (!(await bestaetigen("Deine Regeln werden durch die mitgelieferten ersetzt. Das lässt sich nicht rückgängig machen.",
        { ja: "Vorgabe wiederherstellen", ausloeser: e.currentTarget }))) return;
      await imDialog(d, vorgabe, () => sichern([], "Es gelten wieder die mitgelieferten Regeln."));
    } });
    inhalt.append(...[h("p", null, "Kontor geht die Regeln von oben nach unten durch. Es gilt die erste, die Dokumente auswählt."),
      werk.vorgabe ? h("p", { class: "klein", tid: "regelwerk-ist-vorgabe" }, "Das sind die mitgelieferten Regeln. Ändere sie nach Bedarf.") : null,
      liste, neu, knopfLeiste(speichern, vorgabe, knopf("Abbrechen", { tid: "regelwerk-abbrechen", onclick: () => d.schliessen(null) }))].filter(Boolean));
  }, { schliessenKnopf: "regelwerk-schliessen", klasse: "dialog-breit", ausloeser });
}

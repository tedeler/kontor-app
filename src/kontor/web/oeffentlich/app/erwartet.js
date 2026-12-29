/* Kontor – „Was kommt noch?“: erwartete Zahlungen aus Bestell- und Zahlungsmails (Feature mail-abgleich, D-128). */
import { sym,
  aktion, api, betragEl, betragLesen, betragText, datumEl, datumText, h, kategorien, kontoNach, kontoPfad, melde, oberflaeche,
  stamm, tid,
} from "./kern.js";
import { bestaetigen, dialog, feld, imDialog, knopf, knopfLeiste, kontextmenue, menuePosition } from "./ui.js";
import { ANNAHME, betrachter, hochladen, unterlagenAbschnitt } from "./dokumente.js";
import { paperlessDialog } from "./paperless.js";

const GRUND = { bestellung: "Bestellung", paypal: "PayPal", rueckerstattung: "Rückerstattung",
  manuell: "Geplant" };
const WIEDERHOLUNG = { keine: "einmalig", monatlich: "monatlich", vierteljaehrlich: "vierteljährlich", halbjaehrlich: "halbjährlich",
  jaehrlich: "jährlich" };
const ZUSTAND = { offen: "offen", erfuellt: "erfüllt", guthaben: "aus Guthaben", storniert: "storniert",
  erledigt: "erledigt" };
// Schnellfilter „Zustand“: Vorgabe ist „Offen“ (enthält die überfälligen); „Erledigt“ fasst die Abschlüsse zusammen
const ZUSTAND_CHIPS = [["offen", "Offen", ["offen"]], ["ueberfaellig", "Überfällig", ["ueberfaellig"]],
  ["erfuellt", "Erfüllt", ["erfuellt"]], ["geschlossen", "Geschlossen", ["guthaben", "storniert", "erledigt"]]];
const ERSTATTUNG_FRIST = 30;   // Tage bis „überfällig“, Vorgabe bei Erstattungen (D-359)
const FAELLIG = [["", "Alle"], ["0", "Heute"], ["7", "7 Tage"], ["30", "30 Tage"]];

const plusTage = (tage) => {
  const d = new Date();
  d.setDate(d.getDate() + tage);
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
};

function zustandLesen(suche) {
  const p = new URLSearchParams(suche || "");
  const gruende = p.getAll("grund").filter((g) => GRUND[g]);
  const zustaende = p.getAll("zustand").filter((z) => ZUSTAND_CHIPS.some((c) => c[0] === z));
  return { gruende, zustaende: zustaende.length ? zustaende : ["offen"], faellig: p.get("faellig") || "",
    suche: p.get("suche") || "" };
}

function zustandSchreiben(f) {
  const p = new URLSearchParams();
  for (const g of f.gruende) p.append("grund", g);
  if (!(f.zustaende.length === 1 && f.zustaende[0] === "offen")) for (const z of f.zustaende) p.append("zustand", z);
  if (f.faellig) p.set("faellig", f.faellig);
  if (f.suche) p.set("suche", f.suche);
  const q = p.toString();
  history.replaceState(null, "", "/erwartet" + (q ? "?" + q : ""));
  if (oberflaeche.urlGeaendert) oberflaeche.urlGeaendert();
}

function apiParameter(f) {
  const p = new URLSearchParams();
  for (const g of f.gruende) p.append("grund", g);
  for (const c of ZUSTAND_CHIPS) if (f.zustaende.includes(c[0])) for (const z of c[2]) p.append("zustand", z);
  if (f.faellig !== "") p.set("faellig_bis", plusTage(Number(f.faellig)));
  if (f.suche) p.set("suche", f.suche);
  return p.toString();
}

const chip = (text, an, tidWert, onclick) => h("button", { type: "button", class: "chip" + (an ? " an" : ""),
  "aria-pressed": an ? "true" : "false", tid: tidWert, onclick }, text);

// ------------------------------------------------------------------ Anlegen/Bearbeiten
/** Kategorie des Eingangs (D-359). Werte: Konto-ID, `unter-<id>` (Unterkategorie „Erstattung“, entsteht bei Bedarf)
 *  oder leer. `vorschlag` ist die gemeinsame Kategorie der Ausgaben. */
function kategorieFeld(e, vorschlag) {
  const gewaehlt = e && e.erstattung ? e.erstattung.kategorie_id : null;
  const wahl = h("select", { tid: "erwartung-kategorie" }, h("option", { value: "" }, "nicht festlegen"));
  if (vorschlag) {
    const vorhanden = stamm.konten.find((k) => k.eltern_id === vorschlag && k.name.trim().toLowerCase() === "erstattung");
    if (!vorhanden) {
      wahl.append(h("option", { value: `unter-${vorschlag}` }, `${kontoPfad(kontoNach(vorschlag))}:Erstattung (neu)`));
    }
    wahl.dataset.vorgabe = vorhanden ? String(vorhanden.id) : `unter-${vorschlag}`;
  }
  wahl.append(...kategorien().map(({ konto }) => h("option", { value: String(konto.id) }, kontoPfad(konto))));
  wahl.value = gewaehlt ? String(gewaehlt) : (!e && wahl.dataset.vorgabe) || "";
  return wahl;
}

/** Zahlung planen oder bearbeiten. `o.auslagen`: `{ ids, summe, kategorie }` – daraus wird eine erwartete Erstattung
 *  dieser Ausgaben (D-359); `o.danach` läuft nach dem Speichern. */
export function zahlungDialog(e, ausloeser, o = {}) {
  const auslagen = o.auslagen || null;
  const titel = e ? "Erwartete Zahlung bearbeiten" : auslagen ? "Erstattung erwarten" : "Zahlung planen";
  return dialog("erwartung-dialog", titel, (inhalt, d) => {
    const richtung = h("select", { tid: "erwartung-richtung", disabled: !!e || !!auslagen },
      h("option", { value: "ausgabe" }, "Ausgabe (Geld geht ab)"), h("option", { value: "eingang" }, "Eingang (Erstattung)"));
    richtung.value = e ? e.richtung : auslagen ? "eingang" : "ausgabe";
    const haendler = h("input", { tid: "erwartung-haendler", value: e ? e.haendler : "", maxlength: "200" });
    const cent = e ? e.betrag : auslagen ? auslagen.summe : null;
    const betrag = h("input", { tid: "erwartung-betrag", inputmode: "decimal",
      value: cent ? betragText(cent).replace(/\s?€$/, "").replace(/\./g, "") : "" });
    const datum = h("input", { type: "date", tid: "erwartung-datum", value: e ? e.datum : "" });
    const frist = h("input", { type: "date", tid: "erwartung-frist", value: e ? e.frist : auslagen ? plusTage(ERSTATTUNG_FRIST) : "" });
    const beschreibung = h("input", { tid: "erwartung-beschreibung", value: e ? e.beschreibung : "", maxlength: "2000" });
    const kategorie = kategorieFeld(e, auslagen && auslagen.kategorie);
    const kategorieZeile = feld("Kategorie des Eingangs", kategorie, "Bekommt die Bankbuchung beim Zuordnen, wenn sie noch keine eigene hat.");
    // D-238: Wiederholung nur für von Hand angelegte Zahlungen
    const geplant = !e || e.grund === "manuell";
    const wdh = h("select", { tid: "erwartung-wiederholung" },
      Object.entries(WIEDERHOLUNG).map(([w, t]) => h("option", { value: w }, t)));
    wdh.value = e && e.wiederholung ? e.wiederholung.rhythmus : "keine";
    const wdhBis = h("input", { type: "date", tid: "erwartung-wiederholung-bis", value: e && e.wiederholung && e.wiederholung.bis ? e.wiederholung.bis : "" });
    const wdhBisFeld = feld("Wiederholen bis", wdhBis, "leer: ohne Ende");
    const zeigen = () => {
      wdhBisFeld.hidden = wdh.value === "keine";
      kategorieZeile.hidden = !geplant || richtung.value !== "eingang";
    };
    wdh.addEventListener("change", zeigen);
    richtung.addEventListener("change", zeigen);
    zeigen();
    // D-360: Unterlagen gleich beim Anlegen, als Datei oder aus Paperless; später über die Einzelheiten (dort auch E-Mail)
    const unterlagen = h("input", { type: "file", tid: "erwartung-unterlagen-datei", accept: ANNAHME, multiple: true });
    const ausPaperless = new Map();
    const gemerkt = h("ul", { class: "details-dokumente-liste", tid: "erwartung-aus-paperless-liste" });
    const gemerktZeichnen = () => gemerkt.replaceChildren(...[...ausPaperless.values()].map((t) => h("li", { class: "details-dokument" },
      sym("dokument"), h("span", null, t.titel || "(ohne Titel)"), h("button", { type: "button", class: "mini-knopf", "aria-label": `„${t.titel}“ doch nicht anhängen`,
        onclick: () => { ausPaperless.delete(t.paperless_id); gemerktZeichnen(); } }, "×"))));
    const paperlessKnopf = knopf("Aus Paperless wählen…", { class: "knopf knopf-klein", tid: "erwartung-aus-paperless", onclick: (ev) =>
      paperlessDialog({ merken: (t) => { ausPaperless.set(t.paperless_id, t); gemerktZeichnen(); } }, ev.currentTarget, "") });
    const ok = knopf(e ? "Speichern" : "Anlegen", { tid: "erwartung-ok", class: "knopf knopf-haupt" });
    ok.addEventListener("click", () => imDialog(d, ok, async () => {
      const wert = betragLesen(betrag.value);
      if (wert === null || wert === "" || wert <= 0) throw new Error("Bitte einen positiven Betrag eingeben.");
      const k = { haendler: haendler.value, betrag: wert, beschreibung: beschreibung.value };
      if (datum.value) k.datum = datum.value;
      if (frist.value) k.frist = frist.value;
      const hatte = !!(e && e.wiederholung);
      if (geplant && (wdh.value !== "keine" || hatte)) {
        k.wiederholung = wdh.value;
        if (wdh.value !== "keine" && (wdhBis.value || (hatte && e.wiederholung.bis))) k.wiederholung_bis = wdhBis.value || null;
      }
      if (auslagen) k.auslage_ids = auslagen.ids;
      if (!kategorieZeile.hidden) {
        if (kategorie.value.startsWith("unter-")) k.erstattung_unter = Number(kategorie.value.slice(6));
        else if (kategorie.value || (e && e.erstattung)) k.kategorie_id = kategorie.value ? Number(kategorie.value) : null;
      }
      const dateien = [...unterlagen.files];
      const neu = await aktion(() => (e ? api("PATCH", `/api/erwartungen/${e.id}`, k)
        : api("POST", "/api/erwartungen", { ...k, richtung: richtung.value })), { danach: () => d.schliessen(true) });
      if (!e && dateien.length) await hochladen({ erwartung: neu.id }, dateien, "upload");
      for (const t of ausPaperless.values()) {
        // Schlägt es fehl, steht die Zahlung schon; die Meldung kommt von aktion()
        try { await aktion(() => api("POST", "/api/dokumente/aus-paperless", { paperless_id: t.paperless_id, erwartung_id: neu.id })); } catch { /* gemeldet */ }
      }
      if (o.danach) await o.danach();
    }));
    inhalt.append(...(auslagen ? [h("p", { tid: "erwartung-auslagen-info" },
      `Für ${auslagen.ids.length === 1 ? "eine Ausgabe" : `${auslagen.ids.length} Ausgaben`} über ${betragText(auslagen.summe)}. `
      + "Bekommst du nur einen Teil zurück, passe den Betrag an.")] : []),
    ...(auslagen ? [] : [feld("Richtung", richtung)]), feld("Von wem oder an wen", haendler, "Händler, Arbeitgeber, Bekannte – so, wie der Name in der Bankbuchung steht"),
    feld("Betrag (Bankanteil)", betrag), feld("Datum", datum, "leer: heute; darf in der Zukunft liegen"),
    feld("Fällig bis", frist, "leer: Datum + Frist aus den Einstellungen"), kategorieZeile, feld("Beschreibung", beschreibung),
    ...(e ? [] : [feld("Unterlagen", unterlagen, "z. B. der Erstattungsantrag. Kontor überträgt sie nach Paperless, wenn es eingerichtet ist; beim Zuordnen gehen sie an die Buchung."), paperlessKnopf, gemerkt]),
    ...(geplant && !auslagen ? [feld("Wiederholung", wdh, "Ist die Zahlung da oder erledigt, entsteht die nächste. „Storniert“ beendet die Wiederholung."), wdhBisFeld] : []),
    knopfLeiste(ok, knopf("Abbrechen", { onclick: () => d.schliessen(null) })));
  }, { ausloeser, ...(auslagen ? { fokus: (box) => tid("erwartung-haendler", box) } : {}) });
}

// ------------------------------------------------------------------ Seite
export async function erwartetSeite(seite, _param, suche) {
  const f = zustandLesen(suche);
  const kopfEl = h("div", { class: "seiten-kopf" }, h("h1", null, "Was kommt noch?"),
    h("div", { class: "werkzeuge" },
      knopf("Jetzt abgleichen", { tid: "erwartet-abgleichen", onclick: abgleichen }),
      knopf("Zahlung planen…", { tid: "erwartet-neu", title: "Erwartete Zahlung von Hand anlegen, einmalig oder mit Wiederholung", onclick: (e) => bearbeiten(null, e.currentTarget) })));
  const filterEl = h("div", { class: "chip-leiste", tid: "erwartet-filter" });
  const sucheEl = h("input", { type: "search", tid: "erwartet-suche", placeholder: "Händler, Bestellnummer, Artikel",
    "aria-label": "Suche", value: f.suche });
  const infoEl = h("p", { tid: "erwartet-summe", class: "klein" });
  const listeEl = h("div", { tid: "erwartet-liste" });
  seite.append(kopfEl, filterEl, infoEl, listeEl);

  let zeitgeber = null;
  sucheEl.addEventListener("input", () => {
    clearTimeout(zeitgeber);
    zeitgeber = setTimeout(() => { f.suche = sucheEl.value.trim(); zustandSchreiben(f); laden(); }, 250);
  });

  function filterZeichnen() {
    const umschalten = (liste, wert) => (liste.includes(wert) ? liste.filter((x) => x !== wert) : [...liste, wert]);
    filterEl.replaceChildren(
      h("span", { class: "chip-gruppe", role: "group", "aria-label": "Grund" }, h("span", { class: "chip-titel" }, "Grund"),
        Object.entries(GRUND).map(([g, t]) => chip(t, f.gruende.includes(g), `erwartet-grund-${g}`, () => {
          f.gruende = umschalten(f.gruende, g); neu();
        }))),
      h("span", { class: "chip-gruppe", role: "group", "aria-label": "Zustand" }, h("span", { class: "chip-titel" }, "Zustand"),
        ZUSTAND_CHIPS.map(([z, t]) => chip(t, f.zustaende.includes(z), `erwartet-zustand-${z}`, () => {
          const n = umschalten(f.zustaende, z);
          f.zustaende = n.length ? n : ["offen"]; neu();
        }))),
      h("span", { class: "chip-gruppe", role: "group", "aria-label": "Fällig bis" },
        h("span", { class: "chip-titel" }, "Fällig bis"),
        FAELLIG.map(([w, t]) => chip(t, f.faellig === w, `erwartet-faellig-${w || "alle"}`, () => { f.faellig = w; neu(); }))),
      h("span", { class: "chip-gruppe" }, sucheEl));
  }
  function neu() { zustandSchreiben(f); filterZeichnen(); laden(); }

  async function laden() {
    const daten = await api("GET", "/api/erwartungen?" + apiParameter(f));
    seite.dataset.aktiv = daten.aktiv ? "ja" : "nein";
    tid("erwartet-abgleichen", kopfEl).hidden = !daten.aktiv;   // geplante Zahlungen ordnet Kontor von selbst zu (D-359)
    infoEl.replaceChildren(
      daten.aktiv ? "" : h("strong", null, "Der Mail-Abgleich ist ausgeschaltet (KONTOR_MAIL_ABGLEICH=1 schaltet ihn ein). "),
      `${daten.anzahl} ${daten.anzahl === 1 ? "Eintrag" : "Einträge"}`,
      daten.ueberfaellig ? h("span", { class: "warnung" }, ` · ${daten.ueberfaellig} überfällig`) : "",
      " · noch offen: ", betragEl("strong", daten.summe_offen));
    listeEl.replaceChildren(daten.eintraege.length
      ? h("table", { class: "tabelle", tid: "erwartet-tabelle" },
        h("thead", null, h("tr", null, ["Fällig", "Grund", "Händler", "Kennung", "Betrag", "Zustand", ""].map((s) =>
          h("th", { scope: "col", class: s === "Betrag" ? "zahl" : null }, s || h("span", { class: "nur-sr" }, "Aktionen"))))),
        h("tbody", null, daten.eintraege.map(zeile)))
      : h("p", { class: "leer", tid: "erwartet-leer" }, "Nichts erwartet – keine passenden Einträge."));
  }

  function zeile(e) {
    const mehr = knopf("…", { class: "knopf-flach", tid: `erwartung-menue-${e.id}`, "aria-haspopup": "menu",
      "aria-label": `Aktionen für ${e.haendler}`,
      onclick: (ev) => { const [x, y] = menuePosition(null, ev.currentTarget); menue(e, x, y, ev.currentTarget); } });
    const zustandText = e.ueberfaellig ? "überfällig" : (ZUSTAND[e.zustand] || e.zustand)
      + (e.zustand === "offen" && e.zugeordnet ? ` (Rest ${betragText(e.offen_betrag)})` : "");
    const tr = h("tr", { tid: `erwartung-${String(e.id).replace(/[^a-z0-9-]/gi, "-")}`, tabindex: "0", class: "klickbar" + (e.ueberfaellig ? " ueberfaellig" : ""),
      "data-zustand": e.ueberfaellig ? "ueberfaellig" : e.zustand, "data-grund": e.grund },
    datumEl("td", e.frist, { class: "e-frist" }), h("td", { class: "e-grund" }, h("span", { class: "marke grund-marke" }, GRUND[e.grund] || e.grund)),
    h("td", { class: "e-haendler" }, h("div", null, e.haendler,
      // D-238: geplante Zahlung mit Wiederholung
      e.wiederholung ? h("span", { class: "marke e-wiederholung", tid: `erwartung-wiederholung-${e.id}`,
        title: e.wiederholung.bis ? `wiederholt sich bis ${datumText(e.wiederholung.bis)}` : "wiederholt sich ohne Ende" },
      sym("abruf"), WIEDERHOLUNG[e.wiederholung.rhythmus] || e.wiederholung.rhythmus) : null),
    e.dokument_ids && e.dokument_ids.length ? h("span", { class: "klein", tid: `erwartung-unterlagen-${e.id}`, title: `${e.dokument_ids.length} Unterlage(n)`, role: "img", "aria-label": `${e.dokument_ids.length} Unterlage(n)` }, sym("klammer")) : null,
    e.beschreibung ? h("small", { class: "klein" }, e.beschreibung) : null),
    h("td", { class: "e-kennung" }, e.kennung || e.referenz || ""),
    betragEl("td", e.vorzeichen_betrag, { class: "zahl e-betrag" }), h("td", { class: "e-zustand" }, zustandText),
    h("td", { class: "aktionen e-aktionen" }, mehr));
    tr.addEventListener("dblclick", () => details(e.id, tr));
    tr.addEventListener("keydown", (ev) => {
      if (ev.target !== tr) return;
      if (ev.key === "Enter") { ev.preventDefault(); details(e.id, tr); }
      if ((ev.key === "F10" && ev.shiftKey) || ev.key === "ContextMenu") {
        ev.preventDefault(); const [x, y] = menuePosition(null, tr); menue(e, x, y, tr);
      }
    });
    tr.addEventListener("contextmenu", (ev) => { ev.preventDefault(); menue(e, ev.clientX, ev.clientY, tr); });
    return tr;
  }

  function menue(e, x, y, ausloeser) {
    const offen = e.zustand === "offen";
    kontextmenue(x, y, [
      { tid: "km-erwartung-details", text: "Details und Zuordnung…", tun: () => details(e.id, ausloeser) },
      { tid: "km-erwartung-bearbeiten", text: "Bearbeiten…", tun: () => bearbeiten(e, ausloeser) },
      ...(offen ? [
        { tid: "km-erwartung-erledigt", text: "Als erledigt schließen", tun: () => zustandSetzen(e, "erledigt") },
        { tid: "km-erwartung-guthaben", text: e.richtung === "eingang" ? "Verbleibt im Guthaben" : "Aus Guthaben bezahlt",
          tun: () => zustandSetzen(e, "guthaben") },
        { tid: "km-erwartung-storniert", text: "Storniert", tun: () => zustandSetzen(e, "storniert") },
      ] : []),
      ...(["guthaben", "storniert", "erledigt"].includes(e.zustand)
        ? [{ tid: "km-erwartung-oeffnen", text: "Wieder öffnen", tun: () => zustandSetzen(e, "offen") }] : []),
      ...(e.grund === "manuell" ? [{ tid: "km-erwartung-loeschen", text: "Löschen", tun: () => loeschen(e, ausloeser) }] : []),
    ], ausloeser);
  }

  async function abgleichen() {
    try {
      const r = await aktion(() => api("POST", "/api/erwartungen/abgleich", {}));
      melde("erfolg", `Abgeglichen: ${r.neu || 0} neu erkannt, ${r.zugeordnet || 0} zugeordnet.`);
    } catch (e) { melde("fehler", e.message); }
    await laden();
  }

  async function zustandSetzen(e, zustand) {
    try { await aktion(() => api("POST", `/api/erwartungen/${e.id}/zustand`, { zustand })); }
    catch (err) { melde("fehler", err.message); }
    await laden();
  }

  async function loeschen(e, ausloeser) {
    if (!await bestaetigen(`Erwartete Zahlung „${e.haendler}“ löschen?`, { ja: "Löschen", ausloeser })) return;
    try { await aktion(() => api("DELETE", `/api/erwartungen/${e.id}`)); } catch (err) { melde("fehler", err.message); }
    await laden();
  }

  const bearbeiten = (e, ausloeser) => zahlungDialog(e, ausloeser, { danach: laden });

  // ---------------------------------------------------------------- Details, Zuordnung
  async function details(id, ausloeser) {
    let e;
    try { e = await api("GET", `/api/erwartungen/${id}`); } catch (err) { melde("fehler", err.message); return; }
    const d = dialog("erwartung-details", `${GRUND[e.grund] || e.grund}: ${e.haendler}`, (inhalt) => {
      inhalt.append(h("dl", { class: "angaben" },
        h("dt", null, "Betrag"), h("dd", null, betragEl("span", e.vorzeichen_betrag),
          e.guthaben ? ` (gesamt ${betragText(e.gesamt)}, davon ${betragText(e.guthaben)} aus Guthaben)` : ""),
        h("dt", null, "Datum / fällig bis"), h("dd", null, `${datumText(e.datum)} / ${datumText(e.frist)}`),
        h("dt", null, "Zustand"), h("dd", { tid: "erwartung-zustand" }, e.ueberfaellig ? "überfällig" : ZUSTAND[e.zustand]),
        e.kennung ? [h("dt", null, "Kennung"), h("dd", null, e.kennung)] : null,
        e.referenz ? [h("dt", null, "Bestellnummer beim Händler"), h("dd", null, e.referenz)] : null,
        e.beschreibung ? [h("dt", null, "Artikel / Beschreibung"), h("dd", null, e.beschreibung)] : null,
        e.erstattung && e.erstattung.kategorie_id ? [h("dt", null, "Kategorie des Eingangs"),
          h("dd", { tid: "erwartung-kategorie-text" }, kontoPfad(kontoNach(e.erstattung.kategorie_id)))] : null));
      if (e.auslagen) {
        inhalt.append(h("h3", null, "Ausgaben dazu"), h("ul", { tid: "erwartung-auslagen" }, e.auslagen.map((b) => h("li", null,
          `${datumText(b.datum)} · ${b.konto || "Konto"} · `, betragEl("span", b.betrag), ` · ${b.empfaenger || b.verwendungszweck || ""} `,
          knopf("Zeigen", { class: "knopf-flach", onclick: () => { d.schliessen(null); oberflaeche.gehe(`/konten/${b.konto_id}?buchung=${b.id}`); } }),
          knopf("Entfernen", { class: "knopf-flach", tid: `erwartung-auslage-entfernen-${b.id}`, onclick: async () => {
            const ids = e.erstattung.auslage_ids.filter((x) => x !== b.id);
            try { await aktion(() => api("PATCH", `/api/erwartungen/${e.id}`, { auslage_ids: ids })); } catch (err) { d.fehler(err.message); return; }
            d.schliessen(null); await laden(); details(e.id, ausloeser);
          } })))));
      }
      if (e.mail_eintraege.length) {
        inhalt.append(h("h3", null, "Mails"), h("ul", { tid: "erwartung-mails" }, e.mail_eintraege.map((m) =>
          h("li", null, `${datumText(m.empfangen)} – ${m.betreff || "(ohne Betreff)"}`,
            m.spiegel_id ? "" : " (nicht mehr im Postfach-Spiegel)"))));
      }
      const buchungen = h("ul", { tid: "erwartung-buchungen" }, e.buchungen.map((b) => h("li", null,
        `${datumText(b.datum)} · ${b.konto || "Konto"} · `, betragEl("span", b.betrag),
        ` · ${b.empfaenger || b.verwendungszweck || ""} `,
        knopf("Zeigen", { class: "knopf-flach", onclick: () => { d.schliessen(null); oberflaeche.gehe(`/konten/${b.konto_id}?buchung=${b.id}`); } }),
        knopf("Lösen", { class: "knopf-flach", tid: `erwartung-loesen-${b.id}`, onclick: async () => {
          try { await aktion(() => api("DELETE", `/api/erwartungen/${e.id}/buchungen/${b.id}`)); } catch (err) { d.fehler(err.message); return; }
          d.schliessen(null); await laden(); details(e.id, ausloeser);
        } }))));
      inhalt.append(h("h3", null, "Zugeordnete Buchungen"), e.buchungen.length ? buchungen : h("p", { class: "leer" }, "Noch keine."));
      if (e.grund === "manuell") {
        inhalt.append(unterlagenAbschnitt(e, ausloeser, async () => { d.schliessen(null); await laden(); details(e.id, ausloeser); }));
      } else if (e.dokument_ids.length) {
        inhalt.append(knopf(`Belege ansehen (${e.dokument_ids.length})`, { tid: "erwartung-belege", onclick: async (ev) => {
          const liste = [];
          for (const did of e.dokument_ids) { try { liste.push(await api("GET", `/api/dokumente/${did}`)); } catch { /* entfernt */ } }
          if (liste.length) betrachter(liste, 0, ev.currentTarget);
        } }));
      }
      if (e.zustand === "offen") {
        const kandEl = h("div", { tid: "erwartung-kandidaten" }, h("p", { class: "klein" }, "Kandidaten werden gesucht…"));
        inhalt.append(h("h3", null, "Passende Buchungen"), kandEl);
        api("GET", `/api/erwartungen/${e.id}/kandidaten`).then((k) => {
          kandEl.replaceChildren(k.eintraege.length ? h("ul", null, k.eintraege.map((b) => h("li", { tid: `kandidat-${b.id}` },
            `${datumText(b.datum)} · ${b.konto || "Konto"} · `, betragEl("span", b.betrag),
            ` · ${b.empfaenger || ""} ${b.verwendungszweck || ""} `,
            b.kennung_passt ? h("span", { class: "marke" }, "Kennung") : null,
            b.betrag_gleich ? h("span", { class: "marke" }, "Betrag") : null,
            knopf("Zuordnen", { class: "knopf knopf-haupt", tid: `kandidat-zuordnen-${b.id}`, onclick: async () => {
              try { await aktion(() => api("POST", `/api/erwartungen/${e.id}/buchungen`, { buchung_ids: [b.id] })); }
              catch (err) { d.fehler(err.message); return; }
              melde("erfolg", e.mail_eintraege.length ? "Zugeordnet; die Mails hängen jetzt an der Buchung." : "Zugeordnet.");
              d.schliessen(true); await laden();
            } }))))
            : h("p", { class: "leer" }, `Keine passende Bankbuchung gefunden (gleicher Betrag oder Kennung, bis ${e.grund === "manuell" && e.richtung === "eingang" && !e.wiederholung ? 180 : 45} Tage nach dem Datum).`));
        }).catch((err) => kandEl.replaceChildren(h("p", { class: "dialog-fehler" }, err.message)));
      }
      inhalt.append(knopfLeiste(knopf("Schließen", { onclick: () => d.schliessen(null) })));
    }, { ausloeser, klasse: "dialog-breit", schliessenKnopf: "erwartung-details-schliessen" });
    return d;
  }

  filterZeichnen();
  await laden();
  const p = new URLSearchParams(suche || "");
  if (p.get("id")) details(Number(p.get("id")), tid("erwartet-tabelle"));
  return { titel: "Was kommt noch?", aktualisieren: laden };
}

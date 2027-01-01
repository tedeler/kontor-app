/* Kontor – Seiten außer der Kontoansicht (oberflaeche.md 6, 13, 14). */
import { monatKarte, naechsteKarte, offenKarte, startLeer, vermoegenKarte } from "./start.js";
import {
  BESTAND, STATUS_TEXT, abfrage, aktion, anmeldung, api, baumFolge, betragEingabe, betragEl, betragLesen, betragText, datumEl,
  datumText, h, kategorien, kontoNach, kontoPfad, melde, mobilKarten, nachName, nameAnzeige, neueId, oberflaeche, ohnePersonText, PERSONEN, personFarbe, personLesen, personTag, personVonTag, pfadVon, sichtbar, stamm, tid, zeitEl,
  zeitText, inhaberText, vorzeichen,
} from "./kern.js";
import {
  abstimmungDialog, bestaetigen, dialog, dubletteAufloesen, feld, imDialog, knopf, knopfLeiste, kontextmenue,
  kontoDialog, menuePosition, zuordnungDialog,
} from "./ui.js";
import { kontoMenue, langeBeruehrung } from "./baum.js";
import { regelEditor, regelnSeite } from "./regeleditor.js";

const kopf = (seite, titel, ...werkzeuge) => {
  seite.append(h("div", { class: "seiten-kopf" }, h("h1", null, titel),
    werkzeuge.length ? h("div", { class: "werkzeuge" }, werkzeuge) : null));
};
const abschnitt = (titel, ...inhalt) => h("section", { class: "karte" }, h("h2", null, titel), inhalt);
const leer = (text) => h("p", { class: "leer" }, text);
/** Spaltenköpfe: über Zahlenspalten rechtsbündig wie die Werte, ohne Text mit Bezeichnung für Vorleser (D-361). */
const kopfZeile = (spalten, zahlen = []) => h("thead", null, h("tr", null, spalten.map((s, i) =>
  h("th", { scope: "col", class: zahlen.includes(i) ? "zahl" : null }, s))));
const nurVorleser = (text) => h("span", { class: "nur-vorleser" }, text);
const tabelle = (attrs, spalten, zeilen, rollen) => {
  const erste = [zeilen].flat(Infinity).find((z) => z instanceof Element);
  const zahlen = erste ? [...erste.children].flatMap((z, i) => (z.classList.contains("zahl") ? [i] : [])) : [];
  const t = h("table", { class: "tabelle", ...(attrs || {}) }, kopfZeile(spalten, zahlen), h("tbody", null, zeilen));
  return rollen ? mobilKarten(t, rollen) : t;
};

// ------------------------------------------------------------------ Finanzübersicht (6, 22.1)
const KATEGORIEN_OFFEN = "kontor.uebersicht.kategorien";
const KATEGORIE_GRUPPEN = [["aufwand", "Ausgaben", 1], ["ertrag", "Einnahmen", -1], ["eigenkapital", "Sonstige", -1]];

const speicherLesen = (schluessel) => { try { return localStorage.getItem(schluessel); } catch { return null; } };
const speicherSchreiben = (schluessel, wert) => { try { localStorage.setItem(schluessel, wert); } catch { /* ohne Speicher */ } };

// Zeilen eines Kontobaums (6): Baumreihenfolge, aria-level, geschlossene nur mit `mit`, Klick/Enter/Kontextmenü.
// `zellen(k, name)` liefert die Zellen nach der Namenszelle; `vz` kehrt nur die Anzeige um (22.1).
function kontoZeilen(konten, mit, praefix, zellen) {
  const nachId = new Map(konten.map((k) => [k.konto_id, k]));
  const sichtbar = konten.filter((k) => mit || !k.geschlossen).map((k) => ({ id: k.konto_id, name: k.name,
    eltern_id: k.eltern_id && nachId.has(k.eltern_id) && (mit || !nachId.get(k.eltern_id).geschlossen) ? k.eltern_id : null }));
  return baumFolge(sichtbar).map(({ konto, ebene }) => {
    const k = nachId.get(konto.id);
    const name = h("td", { "data-feld": "name", class: "name", stil: { "--stufe": String(ebene - 1) } }, k.name);
    const tr = h("tr", { tid: `${praefix}-${k.konto_id}`, "aria-level": String(ebene), tabindex: "0",
      class: "klickbar" + (k.geschlossen ? " geschlossen" : ""), "data-geschlossen": k.geschlossen ? "ja" : null },
    name, zellen(k));
    const oeffnen = () => oberflaeche.gehe(`/konten/${k.konto_id}`);
    const menue = (x, y) => kontoMenue(kontoNach(k.konto_id) || { id: k.konto_id, name: k.name, art: k.art,
      eltern_id: k.eltern_id }, x, y, tr, { namensZelle: () => name });
    tr.addEventListener("click", (e) => { if (!e.target.closest("input")) oeffnen(); });
    tr.addEventListener("keydown", (e) => {
      if (e.target !== tr) return;
      if (e.key === "Enter") { e.preventDefault(); oeffnen(); }
      else if ((e.key === "F10" && e.shiftKey) || e.key === "ContextMenu") {
        e.preventDefault(); const [x, y] = menuePosition(null, tr); menue(x, y);
      }
    });
    tr.addEventListener("contextmenu", (e) => { if (e.target.closest("input")) return; e.preventDefault(); menue(e.clientX, e.clientY); });
    return tr;
  });
}

// Betrag mit Rohwert in data-betrag, Anzeige mit Vorzeichen `vz` (22.1: Einnahmen und Sonstige umgekehrt).
function anzeigeBetrag(tag, roh, vz, attrs) {
  const el = betragEl(tag, roh * vz, attrs);
  el.setAttribute("data-betrag", String(roh));
  return el;
}

const UEB_ROLLEN = ["titel", "info-", "betrag", "info:Buchungen"];

export async function uebersicht(seite) {
  const u = await api("GET", "/api/kontenuebersicht");
  kopf(seite, "Finanzübersicht");
  const bestand = u.konten.filter((k) => BESTAND.has(k.art));
  const geschlossene = h("input", { type: "checkbox", tid: "uebersicht-geschlossene", id: "uebersicht-geschlossene" });
  const tbody = h("tbody");
  const kategorienInhalt = h("div", { id: "uebersicht-kategorien-inhalt", class: "kategorien-inhalt" });
  let uebTabelle = null;
  const zeichnen = () => {
    const mit = geschlossene.checked;
    tbody.replaceChildren(...kontoZeilen(bestand, mit, "uebersicht-konto", (k) => [
      // D-332 (ersetzt D-317): Saldo wie gespeichert und wie er in die Summe eingeht; Kreditkonten also negativ
      h("td", null, ARTEN[k.art] || k.art), anzeigeBetrag("td", k.saldo_gesamt, 1, { "data-feld": "saldo", class: "zahl" }),
      h("td", { class: "zahl" }, String(k.anzahl_buchungen))]));
    kategorienInhalt.replaceChildren(...KATEGORIE_GRUPPEN.flatMap(([art, titel, vz]) => {
      const liste = u.konten.filter((k) => k.art === art);
      if (!liste.length) return [];
      const summe = liste.reduce((a, k) => a + k.saldo, 0);
      return [h("table", { role: "treegrid", class: "tabelle kategorien-gruppe", tid: `uebersicht-gruppe-${art}` },
        h("caption", null, titel),
        kopfZeile(["Kategorie", "Saldo", "Buchungen"], [1, 2]),
        h("tbody", null, kontoZeilen(liste, mit, "uebersicht-kategorie", (k) => [
          anzeigeBetrag("td", k.saldo_gesamt, vz, { "data-feld": "saldo", class: "zahl" }),
          h("td", { class: "zahl" }, String(k.anzahl_buchungen))])),
        h("tfoot", null, h("tr", null, h("th", { scope: "row" }, `Summe ${titel}`),
          anzeigeBetrag("td", summe, vz, { tid: `uebersicht-summe-${art}`, class: "zahl" }), h("td"))))];
    }));
    if (uebTabelle) mobilKarten(uebTabelle, UEB_ROLLEN);
    for (const t of kategorienInhalt.querySelectorAll("table")) mobilKarten(t, ["titel", "betrag", "info:Buchungen"]);
  };
  geschlossene.addEventListener("change", zeichnen);
  zeichnen();
  // Kategorien: abgesetzter, einklappbarer Bereich (22.1), Zustand im Browser-Speicher
  const umschalten = h("button", { type: "button", class: "knopf", tid: "uebersicht-kategorien-umschalten",
    "aria-controls": "uebersicht-kategorien-inhalt" });
  const setzen = (offen) => {
    umschalten.setAttribute("aria-expanded", offen ? "true" : "false");
    umschalten.textContent = (offen ? "▾ " : "▸ ") + (offen ? "Kategorien ausblenden" : "Kategorien einblenden");
    kategorienInhalt.hidden = !offen;
  };
  setzen(speicherLesen(KATEGORIEN_OFFEN) === "ja");
  umschalten.addEventListener("click", () => {
    const offen = umschalten.getAttribute("aria-expanded") !== "true";
    speicherSchreiben(KATEGORIEN_OFFEN, offen ? "ja" : "nein");
    setzen(offen);
  });
  for (const t of [tbody, kategorienInhalt]) {
    langeBeruehrung(t, (x) => x.closest("tr[tabindex]"), (tr, x, y) => tr.dispatchEvent(new MouseEvent("contextmenu",
      { bubbles: true, cancelable: true, clientX: x, clientY: y })));
  }
  const neben = h("div", { class: "start-neben" });
  if (bestand.length) neben.append(monatKarte(), naechsteKarte(), offenKarte(u.konten));
  seite.append(h("div", { class: "start-raster" }, h("div", { class: "start-haupt" },
    bestand.length ? vermoegenKarte(u.summe_bestand) : startLeer(),
    h("section", { class: "karte" }, h("div", { class: "start-kopf" }, h("h2", null, "Konten"),
      h("label", { class: "wahl" }, geschlossene, " geschlossene Konten anzeigen")),
    uebTabelle = mobilKarten(h("table", { role: "treegrid", class: "tabelle", tid: "uebersicht-tabelle" },
      kopfZeile(["Konto", "Art", "Saldo", "Buchungen"], [2, 3]),
      tbody,
      h("tfoot", null, h("tr", null, h("th", { scope: "row", colspan: "2" }, "Summe der Bestandskonten"),
        betragEl("td", u.summe_bestand, { tid: "uebersicht-summe", class: "zahl" }), h("td")))), UEB_ROLLEN),
    h("p", { class: "klein" }, "Saldo = Summe aller Splits je Konto einschließlich Unterkonten. Kreditkonten erscheinen mit dem Vorzeichen,"
      + " mit dem sie in die Summe eingehen (Schulden negativ).")),
    h("section", { class: "karte uebersicht-kategorien", tid: "uebersicht-kategorien" },
      h("div", { class: "seiten-kopf" }, h("h2", null, "Kategorien"), umschalten),
      kategorienInhalt,
      h("p", { class: "klein" }, "Ausgaben, Einnahmen und Sonstige über alle Buchungen; Einnahmen positiv angezeigt."))), neben));
  // D-128: Kachel „Was kommt noch?“ (mit eingeschaltetem Mail-Abgleich oder offenen Einträgen), auch der Zugang auf dem Handy
  try {
    const e = await api("GET", "/api/erwartungen?grund=bestellung&grund=paypal&grund=rueckerstattung&grund=manuell");
    if (e.aktiv || e.anzahl) {   // D-359: geplante Zahlungen auch ohne Mail-Abgleich
      neben.append(h("a", { href: "/erwartet", class: "karte kachel-erwartet", tid: "kachel-erwartet" },
        h("strong", null, "Was kommt noch?"), h("span", { class: "kachel-zahl" }, `${e.anzahl} offen`), e.ueberfaellig ? h("span", { class: "warnung" }, ` · ${e.ueberfaellig} überfällig`) : "",
        " · ", betragEl("span", e.summe_offen)));
    }
  } catch { /* ohne Kachel */ }
  return { titel: "Finanzübersicht" };
}

const ARTEN = { girokonto: "Girokonto", sparkonto: "Sparkonto", kreditkonto: "Kreditkonto", aufwand: "Ausgaben",
  ertrag: "Einnahmen" };

// ------------------------------------------------------------------ Konten (13.3)
export async function konten(seite) {
  const u = await api("GET", "/api/kontenuebersicht");
  const saldo = new Map(u.konten.map((k) => [k.konto_id, k]));
  kopf(seite, "Konten", knopf("Konto anlegen", { tid: "konto-anlegen", onclick: (e) => kontoDialog({ titel: "Konto anlegen",
    arten: ["girokonto", "sparkonto", "kreditkonto"], iban: true }, e.currentTarget) }));
  const zeilen = baumFolge(stamm.konten.filter((k) => BESTAND.has(k.art))).map(({ konto: k, ebene }) => {
    const name = h("td", { class: "name", stil: { "--stufe": String(ebene - 1) } }, h("a", { href: `/konten/${k.id}` }, k.name));
    const tr = h("tr", { tid: `kontenbaum-konto-${k.id}`, "aria-level": String(ebene), class: k.geschlossen ? "geschlossen" : "" },
      name, h("td", null, ARTEN[k.art]), h("td", { class: "iban" }, k.iban || ""),
      h("td", { "data-feld": "inhaber" }, inhaberText(k)),
      // D-312: Kreditkonten zeigen den Kontostand umgedreht (Schulden positiv), data-betrag bleibt gespeichert
      anzeigeBetrag("td", (saldo.get(k.id) || { saldo_gesamt: 0 }).saldo_gesamt, vorzeichen(k),
        { class: "zahl", "data-feld": "saldo" }),
      h("td", null, knopf("Abstimmen…", { tid: `kontenbaum-abstimmen-${k.id}`, "aria-label": `Konto ${k.name} abstimmen`,
        onclick: (e) => abstimmungDialog(k, e.currentTarget) })));
    tr.addEventListener("contextmenu", (e) => {
      e.preventDefault();
      kontoMenue(k, e.clientX, e.clientY, tr, { namensZelle: () => name });
    });
    tr.addEventListener("keydown", (e) => {   // D-370: auf dem Link oder Knopf der Zeile
      if (!e.target.matches("a, button") || !((e.key === "F10" && e.shiftKey) || e.key === "ContextMenu")) return;
      e.preventDefault();
      kontoMenue(k, ...menuePosition(null, e.target), e.target, { namensZelle: () => name });
    });
    return tr;
  });
  langeBeruehrung(seite, (t) => t.closest("tr[data-testid]"), (tr, x, y) => tr.dispatchEvent(new MouseEvent("contextmenu",
    { bubbles: true, cancelable: true, clientX: x, clientY: y })));
  seite.append(zeilen.length ? tabelle({ tid: "kontenbaum", role: "treegrid" }, ["Konto", "Art", "IBAN", "Inhaber", "Saldo", "Abstimmung"], zeilen,
    ["titel", "info-", "info-", "info-", "betrag", "aktion2"])
    : h("div", { tid: "kontenbaum" }, leer("Noch keine Konten.")));
  return { titel: "Konten" };
}

// ------------------------------------------------------------------ Kategorien (13.1, D-311: eigenes Modul)
export { kategorienSeite } from "./kategorien.js";

// ------------------------------------------------------------------ Konfiguration (D-235)
/** Zeigt die Konfiguration der Instanz (Umgebungsdatei und geltende Werte). Nur lesend; zieht später in einen
 *  Entwicklermodus um. */
export async function konfigurationSeite(seite) {
  kopf(seite, "Konfiguration");
  const k = await api("GET", "/api/konfiguration");
  const wert = (w) => (w === null || w === undefined ? h("span", { class: "klein" }, "–")
    : w === true ? "ja" : w === false ? "nein" : h("code", null, String(w)));
  const nurGeaendert = h("input", { type: "checkbox", tid: "konfiguration-nur-geaendert" });
  const wirksam = h("div", { tid: "konfiguration-wirksam-rahmen" });
  const wirksamZeichnen = () => {
    const liste = k.wirksam.filter((e) => !nurGeaendert.checked || e.geaendert);
    wirksam.replaceChildren(tabelle({ class: "tabelle konfiguration-tabelle", tid: "konfiguration-wirksam" },
      ["Einstellung", "Gilt", "Vorgabe", "Variable"], liste.map((e) => h("tr", {
        tid: `konfiguration-${e.name}`, "data-geaendert": e.geaendert ? "ja" : "nein", class: e.geaendert ? "konfiguration-geaendert" : null },
      h("td", null, h("code", null, e.name)), h("td", null, wert(e.wert)), h("td", null, wert(e.vorgabe)),
      h("td", null, h("code", { class: e.gesetzt ? null : "klein" }, e.variable), e.gesetzt ? " (gesetzt)" : ""))),
      ["titel", "info:Gilt", "info:Vorgabe", "info:Variable"]));
  };
  nurGeaendert.addEventListener("change", wirksamZeichnen);
  seite.append(
    h("p", { class: "hinweis-kasten", tid: "konfiguration-hinweis" },
      "Nur zum Nachsehen: Diese Seite zeigt, was in der Umgebungsdatei steht und was daraus gilt. Ändern lässt es sich nur "
      + "in der Datei, danach Kontor neu starten. Die Seite zieht später in einen Entwicklermodus um."),
    h("section", { class: "karte" }, h("h2", null, "In der Umgebung gesetzt"),
      k.umgebung.length ? tabelle({ class: "tabelle konfiguration-tabelle", tid: "konfiguration-umgebung" }, ["Variable", "Wert"],
        k.umgebung.map((e) => h("tr", { tid: `umgebung-${e.variable}`, "data-bekannt": e.bekannt ? "ja" : "nein" },
          h("td", null, h("code", null, e.variable), e.bekannt ? "" : h("span", { class: "klein", title: "Kontor kennt diese Variable nicht (Tippfehler oder veraltet?)" }, " unbekannt")),
          h("td", null, e.verborgen ? h("span", { class: "klein" }, "verborgen") : h("code", null, e.wert)))),
        ["titel", "info:Wert"])
        : leer("Keine KONTOR_-Variable gesetzt; es gelten die Vorgaben (oder die Instanz wurde ohne Umgebungsdatei gestartet).")),
    h("section", { class: "karte" }, h("h2", null, "Was gilt"),
      h("label", { class: "wahl" }, nurGeaendert, " nur Abweichungen von der Vorgabe"), wirksam));
  wirksamZeichnen();
  return { titel: "Konfiguration" };
}

// ------------------------------------------------------------------ Tags (D-225)
function tagDialog(t, ausloeser) {
  dialog("tag-dialog", t ? `Tag „${t.name}“ umbenennen` : "Tag anlegen", (inhalt, d) => {
    const n = h("input", { type: "text", value: t ? t.name : "", maxlength: "100", tid: "tag-name" });
    const ok = knopf("Speichern", { class: "knopf knopf-haupt", tid: "tag-speichern" });
    ok.addEventListener("click", () => imDialog(d, ok, () => aktion(
      () => (t ? api("PATCH", `/api/tags/${t.id}`, { name: n.value.trim() }) : api("POST", "/api/tags", { name: n.value.trim() })),
      { stillBeiFehler: true, danach: () => d.schliessen(true), erfolg: t ? "Tag umbenannt." : "Tag angelegt." })));
    n.addEventListener("keydown", (e) => { if (e.key === "Enter") { e.preventDefault(); ok.click(); } });
    inhalt.append(feld("Name", n), knopfLeiste(ok, knopf("Abbrechen", { onclick: () => d.schliessen(null) })));
  }, { ausloeser });
}

/** Tags wie die Kategorien als eigene Ansicht: Liste aller Tags, darunter die Buchungen des gewählten Tags. */
export async function tagsSeite(seite, _p, suche) {
  kopf(seite, "Tags", knopf("Tag anlegen", { tid: "tag-anlegen", onclick: (e) => tagDialog(null, e.currentTarget) }));
  const liste = stamm.tags.slice().sort(nachName);
  if (!liste.length) { seite.append(leer("Noch keine Tags.")); return { titel: "Tags" }; }
  let gewaehlt = Number(new URLSearchParams(suche || "").get("tag")) || null;
  if (!liste.some((t) => t.id === gewaehlt)) gewaehlt = null;
  const inhalt = h("section", { class: "karte", tid: "tag-buchungen", "aria-live": "polite" });
  const zeilen = new Map();
  const zeigen = async () => {
    for (const [id, tr] of zeilen) {
      tr.classList.toggle("gewaehlt", id === gewaehlt);
      tr.setAttribute("aria-selected", id === gewaehlt ? "true" : "false");
    }
    history.replaceState(null, "", "/tags" + abfrage(gewaehlt ? { tag: gewaehlt } : {}));
    if (oberflaeche.urlGeaendert) oberflaeche.urlGeaendert();
    const t = liste.find((x) => x.id === gewaehlt);
    if (!t) { inhalt.replaceChildren(h("p", { class: "leer" }, "Ein Tag wählen, um seine Buchungen zu sehen.")); return; }
    inhalt.replaceChildren(h("h2", null, `Buchungen mit „${t.name}“`), h("p", { class: "leer" }, "Buchungen werden geladen…"));
    try {
      const r = await api("GET", `/api/buchungen${abfrage({ tag_id: t.id, sortierung: "-datum", pro_seite: MAX_EINZELBUCHUNGEN })}`);
      if (gewaehlt !== t.id) return;
      const summe = r.eintraege.reduce((n, b) => n + b.splits.filter((s) => BESTAND.has((kontoNach(s.konto_id) || {}).art))
        .reduce((m, s) => m + s.betrag, 0), 0);
      inhalt.replaceChildren(h("h2", null, `Buchungen mit „${t.name}“`),
        h("p", { class: "klein", tid: "tag-summe" }, `${r.gesamt} ${r.gesamt === 1 ? "Buchung" : "Buchungen"} · Summe `, betragEl("span", summe),
          r.gesamt > r.eintraege.length ? ` (der neuesten ${r.eintraege.length})` : ""),
        r.eintraege.length ? buchungsTabelle(r.eintraege, new Set(), "tag") : h("p", { class: "leer" }, "Keine Buchung trägt dieses Tag."));
    } catch (e) {
      inhalt.replaceChildren(h("p", { class: "fehler", role: "alert" }, e.message));
    }
  };
  const tab = tabelle({ class: "tabelle tag-liste", tid: "tag-liste" }, ["Tag", "Buchungen", nurVorleser("Aktionen")], liste.map((t) => {
    const person = personVonTag(t.name);
    const tr = h("tr", { tid: `tag-zeile-${t.id}`, "data-id": String(t.id), class: "klickbar", tabindex: "0", "aria-selected": "false" },
      h("td", null, h("span", { class: person ? "tag tag-person" : "tag", "data-person": person, "data-farbe": personFarbe(person) }, t.name)),
      h("td", { class: "zahl" }, String(t.anzahl_buchungen)),
      h("td", { class: "zeilen-aktionen" }, knopf("Umbenennen…", { class: "knopf knopf-klein", tid: `tag-umbenennen-${t.id}`,
        "aria-label": `Tag ${t.name} umbenennen`, onclick: (e) => tagDialog(t, e.currentTarget) }),
        knopf("Löschen", { class: "knopf knopf-klein knopf-loeschen", tid: `tag-loeschen-${t.id}`, "aria-label": `Tag ${t.name} löschen`, onclick: async (e) => {
          if (!(await bestaetigen(`Tag „${t.name}“ löschen? Es wird von ${t.anzahl_buchungen} Buchungen entfernt.`,
            { ja: "Löschen", ausloeser: e.currentTarget }))) return;
          try { await aktion(() => api("DELETE", `/api/tags/${t.id}`), { erfolg: "Tag gelöscht." }); } catch (f) { /* gemeldet */ }
        } })));
    const waehlen = () => { gewaehlt = gewaehlt === t.id ? null : t.id; zeigen(); };
    tr.addEventListener("click", (e) => { if (!e.target.closest("button")) waehlen(); });
    tr.addEventListener("keydown", (e) => { if (e.target === tr && (e.key === "Enter" || e.key === " ")) { e.preventDefault(); waehlen(); } });
    zeilen.set(t.id, tr);
    return tr;
  }), ["titel", "info:Buchungen", "aktion"]);
  seite.append(h("p", { class: "klein" }, "Ein Tag anklicken zeigt seine Buchungen."), tab, inhalt);
  await zeigen();
  return { titel: "Tags" };
}

// ------------------------------------------------------------------ Kredite (13.4)
const zinsText = (millionstel) => {
  const ganz = Math.trunc(millionstel / 10000);
  const rest = String(millionstel % 10000).padStart(4, "0").replace(/0+$/, "");
  return ganz + (rest ? "," + rest : "") + " %";
};

export async function kredite(seite) {
  const [liste, staende] = await Promise.all([api("GET", "/api/kredite"), api("GET", "/api/kredite/stand")]);
  const gebucht = new Map(staende.map((x) => [x.kredit_id, x.restschuld]));
  kopf(seite, "Kredite", knopf("Kredit anlegen", { tid: "kredit-anlegen", onclick: (e) => kreditDialog(null, e.currentTarget) }));
  const ul = h("ul", { class: "karten-liste", tid: "kredite-liste" }, liste.map((k) => {
    return h("li", null, h("a", { href: `/kredite/${k.id}`, tid: `kredit-${k.id}`, class: "karte klickbar kredit-karte" + (k.aktiv ? "" : " kredit-inaktiv"), "data-aktiv": k.aktiv ? "ja" : "nein" },
    h("strong", null, k.name), h("span", null, " · Restschuld "), betragEl("span", gebucht.has(k.id) ? gebucht.get(k.id) : k.restschuld, { "data-feld": "restschuld" }),
    h("span", null, " · Rate "), betragEl("span", k.rate), h("span", null, " · Sollzins " + zinsText(k.sollzins)),
    k.aktiv ? null : h("span", { class: "kredit-marke" }, "inaktiv")));
  }));
  seite.append(...[ul, liste.length ? null : leer("Noch keine Kredite.")].filter(Boolean));
  return { titel: "Kredite" };
}

const ZINSMETHODEN = [["30/360", "30/360 (üblich in Deutschland)"], ["act/360", "act/360 (taggenau, 360 Tage)"],
  ["act/365", "act/365 (taggenau, 365 Tage)"]];
const KREDIT_FELDER = [["empfaenger", "Empfänger"], ["verwendungszweck", "Verwendungszweck"]];
const KREDIT_OPS = [["enthaelt", "enthält"], ["gleich", "ist genau"], ["beginnt_mit", "beginnt mit"]];
const auswahl = (attrs, eintraege, wert) => {
  const el = h("select", attrs, eintraege.map(([w, t]) => h("option", { value: w }, t)));
  el.value = wert;
  return el;
};

/** Liste gleichartiger Eingabezeilen mit „×“ je Zeile und einem Knopf zum Hinzufügen (kreditDialog). */
function zeilenListe(testid, titel, hinweis, hinzu, zeileBauen, anfang) {
  const zeilen = [];
  const kasten = h("div", { class: "kredit-zeilen" });
  const plus = knopf(hinzu, { tid: `${testid}-neu`, class: "knopf knopf-klein", onclick: () => neu(null).fokus.focus() });
  function neu(wert) {
    const z = zeileBauen(wert, zeilen.length);
    z.el = h("div", { class: "bk-zeile", role: "group", "aria-label": titel }, z.eingaben,
      h("button", { type: "button", class: "knopf-flach", "aria-label": `${titel}: Zeile entfernen`,
        onclick: () => { zeilen.splice(zeilen.indexOf(z), 1); z.el.remove(); plus.focus(); } }, "×"));
    zeilen.push(z);
    kasten.append(z.el);
    return z;
  }
  (anfang || []).forEach(neu);
  return { el: h("fieldset", { class: "kredit-gruppe", tid: testid }, h("legend", null, titel),
    hinweis ? h("small", { class: "hinweis" }, hinweis) : null, kasten, plus), lesen: () => zeilen.map((z) => z.lesen()) };
}

/** Kredit anlegen (`k` = null) oder bearbeiten (kredite.md 2.1, 2.2). Das Darlehenskonto ist nach dem Anlegen fest. */
function kreditDialog(k, ausloeser) {
  dialog("kredit-dialog", k ? "Kredit bearbeiten" : "Kredit anlegen", (inhalt, d) => {
    const opt = (filter) => baumFolge(stamm.konten.filter(filter)).map(({ konto }) => [String(konto.id), kontoPfad(konto)]);
    const waehlen = (testid, filter, id) => { const o = opt(filter); return auswahl({ tid: testid }, o, id ? String(id) : (o[0] || [""])[0]); };
    const betrag = (testid, cent) => h("input", { type: "text", inputmode: "decimal", tid: testid, value: betragEingabe(cent) });
    const datum = (testid, wert) => h("input", { type: "date", tid: testid, value: wert || "" });
    const name = h("input", { type: "text", maxlength: "200", tid: "kredit-name", value: k ? k.name : "" });
    const konto = waehlen("kredit-konto", (x) => x.art === "kreditkonto", k && k.konto_id);
    konto.disabled = !!k;
    const zahlung = waehlen("kredit-zahlungskonto", (x) => BESTAND.has(x.art), k && k.zahlungskonto_id);
    const zins = waehlen("kredit-zinskonto", (x) => x.art === "aufwand", k && k.zins_konto_id);
    const rest = betrag("kredit-restschuld", k && k.restschuld);
    const stand = datum("kredit-stand", k && k.stand_datum);
    const satz = h("input", { type: "text", inputmode: "decimal", placeholder: "3,45", tid: "kredit-sollzins",
      value: k ? zinsText(k.sollzins).replace(" %", "") : "" });
    const methode = auswahl({ tid: "kredit-zinsmethode" }, ZINSMETHODEN, k ? k.zinsmethode : "30/360");
    const rate = betrag("kredit-rate", k && k.rate);
    const erste = datum("kredit-erste", k && k.erste_faelligkeit);
    const aktiv = h("input", { type: "checkbox", tid: "kredit-aktiv", checked: !k || k.aktiv });
    const bedingungen = zeilenListe("kredit-bedingungen", "Rate erkennen an",
      "Alle Bedingungen müssen zutreffen; dazu müssen Betrag und Fälligkeit zum Plan passen.", "+ Bedingung", (b) => {
        const f = auswahl({ "aria-label": "Feld" }, KREDIT_FELDER, b ? b.feld : "empfaenger");
        const o = auswahl({ "aria-label": "Vergleich" }, KREDIT_OPS, b ? b.operator : "enthaelt");
        const w = h("input", { type: "text", maxlength: "200", "aria-label": "Text", value: b ? b.wert : "" });
        return { eingaben: [f, o, w], fokus: w, lesen: () => ({ feld: f.value, operator: o.value, wert: w.value.trim() }) };
      }, k ? k.bedingungen : [null]);
    const sonder = zeilenListe("kredit-sondertilgungen", "Sondertilgungen",
      "Wirken nur im Tilgungsplan; die Zahlung selbst wird als Umbuchung auf das Kreditkonto gebucht.", "+ Sondertilgung", (x) => {
        const t = h("input", { type: "date", "aria-label": "Datum", value: x ? x.datum : "" });
        const b = h("input", { type: "text", inputmode: "decimal", "aria-label": "Betrag (€)", placeholder: "Betrag (€)",
          value: betragEingabe(x && x.betrag) });
        return { eingaben: [t, b], fokus: t, lesen: () => ({ datum: t.value, betrag: betragLesen(b.value) }) };
      }, k ? k.sondertilgungen : []);
    const koerper = () => {
      const m = /^(\d+)(?:,(\d{1,4}))?$/.exec(satz.value.trim().replace(/\s*%$/, ""));
      const body = { name: name.value.trim(), zahlungskonto_id: Number(zahlung.value), zins_konto_id: Number(zins.value),
        restschuld: betragLesen(rest.value), stand_datum: stand.value,
        sollzins: m ? Number(m[1]) * 10000 + Number((m[2] || "0").padEnd(4, "0")) : null, zinsmethode: methode.value,
        rate: betragLesen(rate.value), erste_faelligkeit: erste.value, bedingungen: bedingungen.lesen(),
        sondertilgungen: sonder.lesen(), aktiv: aktiv.checked };
      const positiv = (x) => typeof x === "number" && x > 0;
      const fehlt = !body.name ? "einen Namen" : !konto.value ? "ein Kreditkonto (zuerst unter „Konten“ anlegen)"
        : !zahlung.value ? "ein Zahlungskonto" : !zins.value ? "eine Kategorie für die Zinsen"
        : !positiv(body.restschuld) ? "die Restschuld als Betrag über 0" : !body.stand_datum ? "das Datum der Restschuld"
        : body.sollzins === null ? "den Sollzins, z. B. 3,45" : !positiv(body.rate) ? "die Rate als Betrag über 0"
        : !body.erste_faelligkeit ? "die erste Fälligkeit"
        : !body.bedingungen.length || body.bedingungen.some((b) => !b.wert) ? "woran die Rate erkannt wird"
        : body.sondertilgungen.some((x) => !x.datum || !positiv(x.betrag)) ? "je Sondertilgung Datum und Betrag" : null;
      if (fehlt) throw new Error(`Bitte ${fehlt} angeben.`);
      return k ? body : { ...body, konto_id: Number(konto.value) };
    };
    const speichern = knopf(k ? "Speichern" : "Anlegen", { class: "knopf knopf-haupt", tid: "kredit-speichern" });
    speichern.addEventListener("click", () => imDialog(d, speichern, async () => {
      const body = koerper();
      await aktion(() => k ? api("PATCH", `/api/kredite/${k.id}`, body) : api("POST", "/api/kredite", body),
        { stillBeiFehler: true, danach: () => d.schliessen(true), erfolg: k ? "Kredit geändert." : "Kredit angelegt." });
    }));
    const paar = (...felder) => h("div", { class: "kredit-paar" }, felder);
    inhalt.append(feld("Name", name), feld("Kreditkonto", konto, k ? "Nach dem Anlegen nicht mehr änderbar." : null),
      paar(feld("Zahlungskonto", zahlung), feld("Zinskonto", zins)),
      paar(feld("Restschuld (€)", rest), feld("Stand am", stand)),
      ...(k ? [h("p", { class: "klein" }, "Änderungen wirken auf den Tilgungsplan und künftige Raten. Vorhandene Buchungen bleiben, wie sie sind.")] : []),
      paar(feld("Sollzins p. a. (%)", satz), feld("Zinsmethode", methode)),
      paar(feld("Rate (€)", rate), feld("Erste Fälligkeit", erste)),
      bedingungen.el, sonder.el,
      h("label", { class: "kredit-aktiv" }, aktiv, " Aktiv: Raten beim Abruf automatisch aufteilen"),
      knopfLeiste(speichern, knopf("Abbrechen", { onclick: () => d.schliessen(null) })));
  }, { ausloeser, klasse: "dialog-breit" });
}

/** Vorhandene Buchungen als Raten zuordnen (kredite.md 4.3): erst Probelauf mit Liste, dann ausführen. */
async function ratenZuordnen(k, ausloeser) {
  let p;
  try { p = await api("POST", `/api/kredite/${k.id}/zuordnen`, { trocken: true }); } catch (e) { melde("fehler", e.message); return; }
  dialog("kredit-zuordnen-dialog", "Raten zuordnen", (inhalt, d) => {
    const schliessen = knopf(p.anzahl ? "Abbrechen" : "Schließen", { onclick: () => d.schliessen(null) });
    if (!p.anzahl) {
      inhalt.append(h("p", { tid: "kredit-zuordnen-leer" }, p.geprueft
        ? `${p.geprueft} Buchung(en) erfüllen die Bedingungen, aber keine passt in Betrag und Datum (±5 Tage) zu einer offenen Rate des Plans.`
        : "Keine Buchung auf dem Zahlungskonto erfüllt die Bedingungen des Kredits. Schon aufgeteilte, abgestimmte und bereits zugeordnete Buchungen zählen nicht mit."),
      knopfLeiste(schliessen));
      return;
    }
    const ok = knopf(p.anzahl === 1 ? "1 Rate zuordnen" : `${p.anzahl} Raten zuordnen`, { class: "knopf knopf-haupt", tid: "kredit-zuordnen-ok" });
    ok.addEventListener("click", () => imDialog(d, ok, () => aktion(
      () => api("POST", `/api/kredite/${k.id}/zuordnen`, { buchung_ids: p.zuordnungen.map((z) => z.buchung_id) }),
      { stillBeiFehler: true, danach: () => d.schliessen(true), erfolg: (a) => `${a.anzahl} Rate(n) zugeordnet.` })));
    inhalt.append(h("p", null, "Diese Buchungen passen zu Raten des Tilgungsplans. Sie werden in Zins und Tilgung aufgeteilt; ihre bisherige Kategorie entfällt."),
      h("div", { class: "kredit-zuordnen-liste" }, tabelle({ tid: "kredit-zuordnen-liste" }, ["Fälligkeit", "Rate", "Zins", "Tilgung"],
        p.zuordnungen.map((z) => h("tr", { tid: `kredit-zuordnen-${z.buchung_id}` }, datumEl("td", z.faelligkeit),
          betragEl("td", z.zins + z.tilgung, { class: "zahl" }), betragEl("td", z.zins, { class: "zahl" }),
          betragEl("td", z.tilgung, { class: "zahl" }))), ["titel", "betrag", "info", "info"])),
      knopfLeiste(ok, schliessen));
  }, { ausloeser });
}

async function kreditLoeschen(k, ausloeser) {
  if (!(await bestaetigen(`Kredit „${k.name}“ löschen? Tilgungsplan, Zuordnung der Raten und Jahresabgleiche entfallen. Konto und Buchungen bleiben.`,
    { titel: "Kredit löschen", ja: "Löschen", ausloeser }))) return;
  try {
    await aktion(() => api("DELETE", `/api/kredite/${k.id}`), { ohneNeuLaden: true, erfolg: "Kredit gelöscht." });
    await oberflaeche.gehe("/kredite", true);
    await oberflaeche.bestandGeaendert();
  } catch (e) { /* gemeldet */ }
}

/** Ergebnis des Probelaufs eines Jahresabgleichs: Vergleich Auszug/berechnet und Vorschau der Korrekturbuchung. */
function abgleichErgebnis(a, buchen, verwerfen) {
  const stimmt = !a.differenz_restschuld && !a.differenz_zinsen;
  const diff = (wert, t) => betragEl("td", wert, { tid: t,
    class: "zahl abgleich-differenz " + (wert ? "abgleich-abweichung" : "abgleich-ok") });
  const zeile = (titel, auszug, berechnet, tBerechnet, differenz, tDifferenz) => h("tr", null, h("th", { scope: "row" }, titel),
    betragEl("td", auszug, { class: "zahl" }), betragEl("td", berechnet, { class: "zahl", tid: tBerechnet }), diff(differenz, tDifferenz));
  const vergleich = h("table", { class: "tabelle abgleich-vergleich" },
    h("thead", null, h("tr", null, h("th", { scope: "col" }, nurVorleser("Angabe")), h("th", { scope: "col", class: "zahl" }, "Laut Auszug"),
      h("th", { scope: "col", class: "zahl" }, "Gebucht"), h("th", { scope: "col", class: "zahl" }, "Differenz"))),
    h("tbody", null,
      zeile("Restschuld", a.restschuld, a.restschuld_berechnet, "abgleich-restschuld-berechnet", a.differenz_restschuld, "abgleich-differenz-restschuld"),
      zeile("Zinsen", a.zinsen, a.zinsen_berechnet, "abgleich-zinsen-berechnet", a.differenz_zinsen, "abgleich-differenz-zinsen")));
  const kontoName = (s) => s.konto_id ? pfadVon(s.konto_id) : "Korrekturen (wird angelegt)";
  const korrektur = a.korrektur_splits.length ? [
    h("h3", { class: "abgleich-titel" }, `Korrekturbuchung zum 31.12.${a.jahr}`),
    h("table", { class: "tabelle abgleich-korrektur" },
      h("thead", null, h("tr", null, h("th", { scope: "col" }, "Konto"), h("th", { scope: "col" }, "Zweck"),
        h("th", { scope: "col", class: "zahl" }, "Betrag"))),
      h("tbody", null, a.korrektur_splits.map((s, i) => h("tr", { tid: `abgleich-korrektur-${i}` },
        h("td", null, kontoName(s)), h("td", { class: "klein" }, s.memo || "Ausgleich der Differenzen"),
        betragEl("td", s.betrag, { class: "zahl" }))))),
  ] : [];
  return h("div", { tid: "abgleich-ergebnis", class: "abgleich-ergebnis", "data-stimmt": stimmt ? "ja" : "nein" },
    h("p", { class: "abgleich-status", role: "status" }, h("span", { class: "abgleich-symbol", "aria-hidden": "true" }, stimmt ? "✓" : "!"),
      stimmt ? `Der gebuchte Stand stimmt mit dem Auszug ${a.jahr} überein. Es ist keine Korrektur nötig.`
        : `Der gebuchte Stand weicht vom Auszug ${a.jahr} ab. Kontor schlägt diese Korrekturbuchung vor.`),
    vergleich, ...korrektur, knopfLeiste(buchen, verwerfen));
}

export async function kredit(seite, id) {
  const [k, plan, staende] = await Promise.all([api("GET", `/api/kredite/${id}`), api("GET", `/api/kredite/${id}/plan`),
    api("GET", "/api/kredite/stand")]);
  const gebucht = staende.find((x) => x.kredit_id === k.id);
  kopf(seite, k.name, knopf("Bearbeiten…", { tid: "kredit-bearbeiten", onclick: (e) => kreditDialog(k, e.currentTarget) }),
    knopf("Raten zuordnen…", { tid: "kredit-zuordnen", onclick: (e) => ratenZuordnen(k, e.currentTarget) }),
    knopf("Löschen…", { tid: "kredit-loeschen", onclick: (e) => kreditLoeschen(k, e.currentTarget) }));
  if (!k.aktiv) seite.append(h("p", { class: "hinweis-kasten", tid: "kredit-inaktiv" },
    "Dieser Kredit ist inaktiv: Neue Raten werden beim Abruf nicht aufgeteilt."));
  // Geänderte Parameter buchen nichts (kredite.md 2.2): passt der gebuchte Stand am Stichtag nicht mehr, sagt es die Seite
  if (gebucht && gebucht.restschuld_stand_datum !== k.restschuld) seite.append(h("p", { class: "hinweis-kasten", tid: "kredit-abweichung" },
    "Am ", datumText(k.stand_datum), " sind ", betragEl("span", gebucht.restschuld_stand_datum), " Restschuld gebucht, der Kredit nennt ",
    betragEl("span", k.restschuld), ". Bitte die Buchung „Anfangsbestand“ im ",
    h("a", { href: `/konten/${k.konto_id}` }, "Kreditkonto"), " oder die Angaben des Kredits anpassen."));
  seite.append(abschnitt("Parameter", h("dl", { class: "werte" },
    h("dt", null, "Kreditkonto"), h("dd", null, pfadVon(k.konto_id)),
    h("dt", null, "Zahlungskonto"), h("dd", null, pfadVon(k.zahlungskonto_id)),
    h("dt", null, "Zinskonto"), h("dd", null, pfadVon(k.zins_konto_id)),
    h("dt", null, "Restschuld heute"), h("dd", null, gebucht ? betragEl("strong", gebucht.restschuld, { tid: "kredit-restschuld-heute" }) : "–", " (gebucht)"),
    h("dt", null, "Restschuld zu Beginn"), h("dd", null, betragEl("span", k.restschuld), " am ", datumText(k.stand_datum)),
    h("dt", null, "Sollzins"), h("dd", null, zinsText(k.sollzins), " (", k.zinsmethode, ")"),
    h("dt", null, "Rate"), h("dd", null, betragEl("span", k.rate), " ab ", datumText(k.erste_faelligkeit)))));
  // Jahresabgleich (K 10)
  const jahr = h("input", { type: "number", tid: "abgleich-jahr", min: "1900", max: "2999", step: "1" });
  const rest = h("input", { type: "text", inputmode: "decimal", tid: "abgleich-restschuld" });
  const zinsen = h("input", { type: "text", inputmode: "decimal", tid: "abgleich-zinsen" });
  const ergebnis = h("div", { class: "abgleich-ausgabe", "aria-live": "polite" });
  const koerper = () => {
    const r = betragLesen(rest.value);
    const z = betragLesen(zinsen.value);
    rest.setAttribute("aria-invalid", typeof r === "number" ? "false" : "true");
    zinsen.setAttribute("aria-invalid", typeof z === "number" ? "false" : "true");
    if (typeof r !== "number" || typeof z !== "number" || !/^\d{4}$/.test(jahr.value)) return null;
    return { jahr: Number(jahr.value), restschuld: r, zinsen: z };
  };
  const pruefen = knopf("Prüfen", { tid: "abgleich-pruefen", onclick: async () => {
    const body = koerper();
    if (!body) { melde("fehler", "Bitte Jahr, Restschuld und Zinsen laut Jahresauszug angeben."); return; }
    let a;
    try { a = await api("POST", `/api/kredite/${id}/jahresabgleich`, { ...body, trocken: true }); }
    catch (e) { ergebnis.replaceChildren(); melde("fehler", e.message); return; }
    const best = knopf("Abgleich buchen", { tid: "abgleich-bestaetigen", class: "knopf knopf-haupt", onclick: async () => {
      try {
        await aktion(() => api("POST", `/api/kredite/${id}/jahresabgleich`, body), { erfolg: `Jahresabgleich ${body.jahr} gebucht.` });
      } catch (e) { /* gemeldet */ }
    } });
    ergebnis.replaceChildren(abgleichErgebnis(a, best, knopf("Verwerfen", { onclick: () => ergebnis.replaceChildren() })));
  } });
  seite.append(abschnitt("Jahresabgleich",
    h("p", { class: "klein abgleich-hinweis" }, "Werte aus dem Jahresauszug der Bank zum 31.12. eintragen und prüfen. "
      + "Kontor vergleicht sie mit dem gebuchten Stand und schlägt eine Korrekturbuchung vor."),
    h("div", { class: "formular-zeile abgleich-eingabe" }, feld("Jahr", jahr),
      feld("Restschuld laut Auszug (€)", rest), feld("Zinsen laut Auszug (€)", zinsen), pruefen), ergebnis,
    h("h3", { class: "abgleich-titel" }, "Bisherige Abgleiche"),
    k.abgleiche.length ? h("table", { class: "tabelle abgleich-tabelle" },
      h("thead", null, h("tr", null, h("th", { scope: "col" }, "Jahr"), h("th", { scope: "col", class: "zahl" }, "Restschuld"),
        h("th", { scope: "col", class: "zahl" }, "Zinsen"))),
      h("tbody", null, k.abgleiche.map((a) => h("tr", { tid: `abgleich-${a.jahr}` }, h("td", null, String(a.jahr)),
        betragEl("td", a.restschuld, { class: "zahl" }), betragEl("td", a.zinsen, { class: "zahl" })))))
      : leer("Noch kein Jahresabgleich.")));
  seite.append(abschnitt("Tilgungsplan", tabelle({ tid: "tilgungsplan" }, ["Nr.", "Fälligkeit", "Rate", "Zins", "Tilgung", "Sondertilgung", "Restschuld"],
    plan.zeilen.map((z) => h("tr", { tid: `plan-zeile-${z.nr}` }, h("td", null, String(z.nr)), datumEl("td", z.faelligkeit),
      betragEl("td", z.rate, { class: "zahl" }), betragEl("td", z.zins, { class: "zahl" }), betragEl("td", z.tilgung, { class: "zahl" }),
      betragEl("td", z.sondertilgung, { class: "zahl" }), betragEl("td", z.restschuld_nachher, { class: "zahl" }))),
    ["info:Nr.", "titel", "betrag", "info", "info", "info", "info"])));
  return { titel: k.name };
}

// ------------------------------------------------------------------ Diagramme mit Plotly (D-113)
// plotly.js (Basis-Paket, MIT) liegt unter /oeffentlich/vendor und wird erst auf der Berichtsseite geladen. Beträge
// bleiben ganze Cent: Plotly bekommt Cent-Werte, die Achsenbeschriftung entsteht mit betragText (Ganzzahlarithmetik).
let plotlyVersprechen = null;
export function plotlyLaden() {
  if (window.Plotly) return Promise.resolve(window.Plotly);
  if (!plotlyVersprechen) {
    plotlyVersprechen = new Promise((ok, fehler) => {
      const el = document.createElement("script");
      el.src = "/oeffentlich/vendor/plotly-basic.min.js";
      el.onload = () => (window.Plotly ? ok(window.Plotly) : fehler(new Error("Plotly fehlt")));
      el.onerror = () => { plotlyVersprechen = null; fehler(new Error("Plotly nicht ladbar")); };
      document.head.append(el);
    });
  }
  return plotlyVersprechen;
}

/** Ganzzahlige, „runde“ Achsenteilung in Cent (1, 2, 5 · 10^k) mit höchstens etwa sechs Strichen. */
export function centAchse(werte) {
  const min = Math.min(0, ...werte);
  const max = Math.max(0, ...werte) === min ? min + 100 : Math.max(0, ...werte);
  const striche = (st) => Math.ceil(max / st) - Math.floor(min / st);
  let schritt = 1;
  for (let basis = 1; schritt === 1 || striche(schritt) > 6; basis *= 10) {
    schritt = [1, 2, 5].map((f) => f * basis).find((st) => striche(st) <= 6) || 10 * basis;
    if (striche(schritt) <= 6) break;
  }
  const unten = Math.floor(min / schritt) * schritt;
  const oben = Math.ceil(max / schritt) * schritt;
  const vals = [];
  for (let v = unten; v <= oben; v += schritt) vals.push(v);
  return { tickvals: vals, ticktext: vals.map((v) => betragText(v)), range: [unten, oben] };
}

export function farben() {
  const cs = getComputedStyle(document.documentElement);
  const v = (n, x) => (cs.getPropertyValue(n) || "").trim() || x;
  return { text: v("--text", "#1a1d21"), text2: v("--text-2", "#4a525c"), rand: v("--rand", "#c9d0d9"),
    hg: v("--hg", "#ffffff"), erfolg: v("--erfolg", "#1e6b34"), gefahr: v("--gefahr", "#a8231d"), akzent: v("--akzent", "#1f5f8b") };
}

export function plotlyLayout(f, achse, extra) {
  return {
    margin: { l: 100, r: 16, t: 36, b: 40 }, height: 320, separators: ",.", paper_bgcolor: "rgba(0,0,0,0)", plot_bgcolor: "rgba(0,0,0,0)",
    font: { color: f.text, family: "inherit" }, hovermode: "x unified", showlegend: true,
    // Tooltip in den Farben des Themas: ohne Angabe nimmt Plotly einen hellen Hintergrund
    hoverlabel: { bgcolor: f.hg, bordercolor: f.rand, font: { color: f.text, family: "inherit" } },
    legend: { orientation: "h", x: 0, y: 1.02, yanchor: "bottom" },
    xaxis: { type: "date", gridcolor: f.rand, linecolor: f.rand, tickformat: "%d.%m.%Y", hoverformat: "%d.%m.%Y" },
    yaxis: { tickmode: "array", tickvals: achse.tickvals, ticktext: achse.ticktext, range: achse.range, gridcolor: f.rand,
      zeroline: true, zerolinecolor: f.text2, fixedrange: true },
    ...(extra || {}),
  };
}

export const PLOTLY_OPTIONEN = { displaylogo: false, responsive: true, showSendToCloud: false, showEditInChartStudio: false,
  showLink: false, plotlyServerURL: "", topojsonURL: "/oeffentlich/vendor/",
  modeBarButtonsToRemove: ["select2d", "lasso2d", "autoScale2d", "toggleSpikelines"] };

/** Kontostandsverlauf als Liniendiagramm (Bericht „Kontostand“, D-338). */
export async function diagrammZeichnen(rahmen, b) {
  const beschr = b ? `Kontostandsverlauf ${b.reihen.map((r) => r.name).join(", ")} von ${datumText(b.von)} bis ${datumText(b.bis)}`
    : "Kontostandsverlauf (keine Konten gewählt)";
  const el = h("div", { tid: "bericht-diagramm", role: "img", "aria-label": beschr, class: "diagramm plotly-diagramm mb-diagramm",
    "data-reihen": b ? String(b.reihen.length) : "0" });
  if (!b || !b.stichtage.length) {
    rahmen.replaceChildren(el);
    el.append(h("p", { class: "leer" }, b ? "Keine Daten im Zeitraum." : "Bitte Konten wählen."));
    return;
  }
  let Plotly = null;
  try { Plotly = await plotlyLaden(); } catch (e) { /* offline: einfaches SVG */ }
  if (!Plotly) { rahmen.replaceChildren(svgDiagramm(b)); return null; }
  rahmen.replaceChildren(el);
  const f = farben();
  const spuren = b.reihen.map((r, j) => ({
    type: "scatter", mode: b.stichtage.length > 60 ? "lines" : "lines+markers", name: r.name, x: b.stichtage, y: r.werte,
    line: { color: FARBEN[j % FARBEN.length], width: 2, shape: "hv" }, marker: { size: 5 },
    customdata: r.werte.map((v) => betragText(v)), hovertemplate: "%{fullData.name}: %{customdata}<extra></extra>",
  }));
  if (b.reihen.length > 1) {
    const summe = b.stichtage.map((_, i) => b.reihen.reduce((s, r) => s + r.werte[i], 0));
    spuren.push({ type: "scatter", mode: "lines", name: "Summe", x: b.stichtage, y: summe, line: { color: f.text2, width: 1.5, dash: "dot", shape: "hv" },
      customdata: summe.map((v) => betragText(v)), hovertemplate: "Summe: %{customdata}<extra></extra>" });
  }
  const achse = centAchse(spuren.flatMap((s) => s.y));
  await Plotly.newPlot(el, spuren, plotlyLayout(f, achse), PLOTLY_OPTIONEN);
  return el;
}

const MAX_EINZELBUCHUNGEN = 500;

/** Buchungen im Zeitraum mit Split auf einem der Konten `ids` (ohne Konten: alle), nach Datum. */
async function einzelbuchungen(ids, von, bis) {
  const anfragen = (ids.length ? ids : [null]).map((k) => api("GET", "/api/buchungen" + abfrage({ konto_id: k, von, bis,
    sortierung: "datum", pro_seite: MAX_EINZELBUCHUNGEN })));
  const listen = await Promise.all(anfragen);
  const nachId = new Map();
  for (const l of listen) for (const e of l.eintraege) nachId.set(e.id, e);
  const alle = [...nachId.values()].sort((a, b) => (a.datum < b.datum ? -1 : a.datum > b.datum ? 1 : a.id - b.id));
  return { eintraege: alle, unvollstaendig: listen.some((l) => l.gesamt > l.eintraege.length) };
}

/**
 * Macht die Zeilen einer Berichtstabelle aufklappbar: Aufgeklappt folgt eine Zeile mit den Einzelbuchungen des
 * Zeitraums `bereich(i)` und je beteiligtem Konto einem Knopf, der die Buchung im Kontoblatt zeigt (`?buchung=`).
 * Die Detailzeile entsteht erst beim Aufklappen; der Text der ersten Zelle bleibt unverändert.
 */
export function aufklappbar(zeilen, bereich, ids, { spalten, praefix, ohneUmbuchungen }) {
  const gewaehlt = new Set(ids);
  zeilen.forEach((tr, i) => {
    const zelle = tr.firstElementChild;
    const k = h("button", { type: "button", class: "aufklapp-knopf", tid: `${praefix}-aufklappen-${i}`,
      "aria-expanded": "false", "aria-label": "Einzelbuchungen zeigen" });
    zelle.prepend(k);
    k.addEventListener("click", async () => {
      const offen = tr.dataset.offen !== "ja";
      tr.dataset.offen = offen ? "ja" : "nein";
      k.setAttribute("aria-expanded", String(offen));
      k.setAttribute("aria-label", offen ? "Einzelbuchungen ausblenden" : "Einzelbuchungen zeigen");
      if (!offen) { if (tr.detailZeile) tr.detailZeile.hidden = true; return; }
      if (tr.detailZeile) { tr.detailZeile.hidden = tr.hidden; return; }
      const inhalt = h("td", { colspan: String(spalten) }, h("p", { class: "klein" }, "Lade Buchungen …"));
      tr.detailZeile = h("tr", { class: "bericht-details", tid: `${praefix}-details-${i}` }, inhalt);
      tr.after(tr.detailZeile);
      const { von, bis } = bereich(i);
      try {
        const { eintraege, unvollstaendig } = await einzelbuchungen(ids, von, bis);
        const liste = ohneUmbuchungen ? eintraege.filter((e) => !e.ist_umbuchung) : eintraege;
        inhalt.replaceChildren(buchungsTabelle(liste, gewaehlt, praefix),
          unvollstaendig ? h("p", { class: "klein" }, `Nur die ersten ${MAX_EINZELBUCHUNGEN} Buchungen je Konto.`) : null);
      } catch (e) {
        inhalt.replaceChildren(h("p", { class: "fehler", role: "alert" }, e.message));
      }
    });
  });
}

function buchungsTabelle(liste, gewaehlt, praefix) {
  if (!liste.length) return h("p", { class: "leer" }, "Keine Buchungen in diesem Zeitraum.");
  // Betrag: Wirkung auf die gewählten Konten, ohne Auswahl auf alle Bestandskonten
  const zaehlt = (s) => (gewaehlt.size ? gewaehlt.has(s.konto_id) : BESTAND.has((kontoNach(s.konto_id) || {}).art));
  return tabelle({ class: "tabelle einzelbuchungen" }, ["Datum", "Empfänger", "Verwendungszweck", "Betrag", "Im Konto zeigen"],
    liste.map((e) => {
      const konten = [...new Set(e.splits.map((s) => s.konto_id))]
        .sort((a, b) => Number(gewaehlt.has(b)) - Number(gewaehlt.has(a)));
      return h("tr", { tid: `${praefix}-buchung-${e.id}`, "data-id": String(e.id) },
        datumEl("td", e.datum), h("td", null, e.empfaenger ? nameAnzeige(e.empfaenger.name) : "–"), h("td", null, e.verwendungszweck || ""),
        betragEl("td", e.splits.filter(zaehlt).reduce((n, s) => n + s.betrag, 0), { class: "zahl" }),
        h("td", { class: "konto-knoepfe" }, konten.map((kid) => kontoSprung(e.id, kid, praefix))));
    }), ["info-", "titel", "zeile", "betrag", "aktion2"]);
}

/** Link „Buchung im Konto zeigen“ (Berichte, Dubletten). */
function kontoSprung(buchungId, kid, praefix) {
  const k = kontoNach(kid);
  const a = h("a", { class: "knopf knopf-flach klein", href: `/konten/${kid}?buchung=${buchungId}`,
    tid: `${praefix}-buchung-${buchungId}-konto-${kid}`, title: `Buchung im Konto ${k ? kontoPfad(k) : kid} zeigen` },
  k ? k.name : `Konto ${kid}`);
  // Wie „Gehe zur Gegenbuchung“: auch in einem schon offenen Tab des Kontos die Buchung wählen und fokussieren
  // (der Abfrageteil wirkt nur beim ersten Laden). Mit Strg/Mittelklick bleibt es ein normaler Link.
  a.addEventListener("click", (ev) => {
    if (ev.button !== 0 || ev.ctrlKey || ev.metaKey || ev.shiftKey || ev.altKey) return;
    ev.preventDefault();
    oberflaeche.zurBuchung(kid, buchungId);
  });
  return a;
}

/** Zeitpunkt eines Plotly-Datums („2024-03-15“ oder „2024-03-15 12:30:00.5“) oder einer Zahl (ms) in Ortszeit. */
function plotlyZeit(w) {
  if (typeof w === "number") return w;
  const t = String(w).replace(" ", "T");
  return Date.parse(t.length === 10 ? t + "T00:00" : t);
}

/**
 * Tabelle unter einem Diagramm zeigt nur die Zeilen, deren Datum im sichtbaren Bereich der x-Achse liegt (Zoom,
 * Verschieben). Doppelklick ins Diagramm (Autorange) zeigt wieder alle. `datum(tr, i)` liefert das Datum der Zeile
 * so, wie es im Diagramm als x-Wert steht.
 */
export function zoomFolgen(plot, zeilen, datum, hinweis) {
  if (!plot || typeof plot.on !== "function") return;
  const anwenden = () => {
    const ax = (plot.layout && plot.layout.xaxis) || {};
    const r = !ax.autorange && Array.isArray(ax.range) ? ax.range.map(plotlyZeit) : null;
    let sichtbar = 0;
    zeilen.forEach((tr, i) => {
      const t = plotlyZeit(datum(tr, i));
      tr.hidden = !!r && (t < r[0] || t > r[1]);
      if (tr.detailZeile) tr.detailZeile.hidden = tr.hidden || tr.dataset.offen !== "ja";
      if (!tr.hidden) sichtbar += 1;
    });
    hinweis.hidden = !r;
    if (r) {
      const tag = (ms) => { const d = new Date(ms); return `${String(d.getDate()).padStart(2, "0")}.${String(d.getMonth() + 1).padStart(2, "0")}.${d.getFullYear()}`; };
      hinweis.textContent = `Tabelle zeigt den Ausschnitt ${tag(r[0])} – ${tag(r[1])} (${sichtbar} von ${zeilen.length} Zeilen). `
        + "Doppelklick ins Diagramm zeigt wieder alles.";
    }
  };
  plot.on("plotly_relayout", (ev) => { if (Object.keys(ev || {}).some((k) => k.startsWith("xaxis."))) anwenden(); });
}

const SVGNS = "http://www.w3.org/2000/svg";
const svg = (tag, attrs, ...kinder) => {
  const el = document.createElementNS(SVGNS, tag);
  for (const [k, v] of Object.entries(attrs || {})) el.setAttribute(k, String(v));
  for (const k of kinder) {
    if (k instanceof Node) el.append(k);
    else { const text = sichtbar(k); if (text.trim() !== "") el.append(document.createTextNode(text)); }
  }
  return el;
};
const FARBEN = ["#1f5f8b", "#c9781e", "#2e7d32", "#8e24aa", "#c62828", "#00838f"];

function svgDiagramm(b) {
  const B = 640;
  const H = 240;
  const rand = 40;
  const beschr = b ? `Kontostandsverlauf ${b.reihen.map((r) => r.name).join(", ")} von ${datumText(b.von)} bis ${datumText(b.bis)}`
    : "Kontostandsverlauf (keine Konten gewählt)";
  const el = svg("svg", { viewBox: `0 0 ${B} ${H}`, role: "img", "aria-label": beschr, class: "diagramm",
    preserveAspectRatio: "none" });
  el.dataset.testid = "bericht-diagramm";
  if (!b || !b.stichtage.length) return el;
  const werte = b.reihen.flatMap((r) => r.werte).concat([0]);
  const min = Math.min(...werte);
  const max = Math.max(...werte);
  const spanne = max - min || 1;
  const n = b.stichtage.length;
  const x = (i) => rand + (n === 1 ? 0 : (i * (B - 2 * rand)) / (n - 1));
  const y = (v) => H - rand / 2 - ((v - min) * (H - rand)) / spanne;
  el.append(svg("line", { x1: rand, x2: B - rand, y1: y(0), y2: y(0), class: "basislinie" }));
  b.reihen.forEach((r, j) => {
    el.append(svg("polyline", { fill: "none", stroke: FARBEN[j % FARBEN.length], "stroke-width": 2,
      points: r.werte.map((v, i) => `${x(i).toFixed(1)},${y(v).toFixed(1)}`).join(" ") },
    svg("title", null, `${r.name}: ${betragText(r.werte[r.werte.length - 1])} am ${datumText(b.stichtage[n - 1])}`)));
  });
  return el;
}

// ------------------------------------------------------------------ Import (13.7)
export async function importSeite(seite) {
  kopf(seite, "Import");
  const format = h("select", { tid: "import-format" }, h("option", { value: "kmymoney" }, "KMyMoney (.kmy)"),
    h("option", { value: "gnucash" }, "GnuCash (.gnucash, XML oder SQLite)"),
    h("option", { value: "alfbanco" }, "ALF-BanCo (QIF-Export, eine Datei je Konto)"));
  const datei = h("input", { type: "file", tid: "import-datei" });
  // ALF-BanCo (D-123): Zielkonto wählen, die QIF-Datei enthält nur die Umsätze eines Kontos
  const konto = h("select", { tid: "import-konto" }, h("option", { value: "" }, "– Konto wählen –"),
    baumFolge(stamm.konten.filter((k) => BESTAND.has(k.art))).map(({ konto: k }) => h("option", { value: String(k.id) },
      kontoPfad(k))));
  const kontoFeld = feld("Konto", konto);
  const hinweis = h("p", { class: "klein", tid: "import-hinweis-alfbanco" }, "In ALF-BanCo je Konto „Datei > Export > "
    + "Umsätze > QIF-Format“ wählen. Kategorien werden übernommen (gleichnamige vorhandene Kategorien wiederverwendet); "
    + "doppelte Kategorien lassen sich danach unter „Kategorien“ markieren und zusammenführen.");
  const formatZeigen = () => { kontoFeld.hidden = hinweis.hidden = format.value !== "alfbanco"; };
  format.addEventListener("change", formatZeigen);
  formatZeigen();
  const ausgabe = h("div", { "aria-live": "polite" });
  const starten = knopf("Import starten", { tid: "import-starten", class: "knopf knopf-haupt" });
  starten.addEventListener("click", async () => {
    if (!datei.files.length) { melde("fehler", "Bitte zuerst eine Datei wählen."); return; }
    const fd = new FormData();
    fd.append("datei", datei.files[0], datei.files[0].name);
    if (format.value === "alfbanco") {
      if (!konto.value) { melde("fehler", "Bitte das Konto wählen, zu dem die Datei gehört."); return; }
      fd.append("konto_id", konto.value);
    }
    starten.disabled = true;
    try {
      const e = await aktion(() => api("POST", `/api/import/${format.value}`, undefined, { formular: fd }),
        { erfolg: (r) => (r.erfolgreich ? "Import abgeschlossen." : "Import fehlgeschlagen.") });
      ausgabe.replaceChildren(importErgebnis(e));
    } catch (e) {
      ausgabe.replaceChildren(h("div", { tid: "import-ergebnis", "data-erfolgreich": "nein", class: "karte" },
        h("ul", null, h("li", { tid: "import-meldung" }, `${e.code}: ${e.message}`))));
    } finally { starten.disabled = false; }
  });
  seite.append(abschnitt("Datei importieren", feld("Format", format), kontoFeld, hinweis, feld("Datei", datei), starten,
    h("p", { class: "klein" }, "Der Import ist wie jede Änderung rückgängig zu machen (Strg+Z).")), ausgabe,
  abschnitt("PayPal", h("p", null, "Ein eigenes PayPal-Konto, gefüllt aus den CSV-Auszügen in Paperless."),
    h("a", { class: "knopf", href: "/paypal", tid: "import-paypal" }, "PayPal-Auszüge einlesen")),
  abschnitt("Verrechnungskonto", h("p", null, "Das Verrechnungskonto eines Depots, gefüllt aus den CSV „Kontoumsätze“ in Paperless."),
    h("a", { class: "knopf", href: "/kontoumsaetze", tid: "import-kontoumsaetze" }, "Kontoumsätze einlesen")));
  if (document.querySelector(".mock-hinweis")) {
    // D-184: Lerndaten des Mock-Modus (3000 synthetische Buchungen mit Kategorien)
    const laden = knopf("Lerndaten laden (3.000 Buchungen)", { tid: "mock-lerndaten-laden" });
    laden.addEventListener("click", async () => {
      laden.disabled = true;
      try {
        await aktion(() => api("POST", "/api/mock/lerndaten"), { erfolg: (r) =>
          `${r.buchungen} Buchungen geladen; ${r.pruefbuchungen} davon stehen noch auf „Unkategorisiert“.` });
      } catch (e) { /* gemeldet */ } finally { laden.disabled = false; }
    });
    seite.append(abschnitt("Lerndaten (Mock-Modus)", h("p", { class: "klein" },
      "Ein Girokonto mit 3.000 erfundenen Buchungen von 09/2022 bis 10/2026 nach Mustern echter Kontoauszüge "
      + "(Supermärkte, PayPal, Amazon, Lastschriften, Gutschriften, Umbuchungen). Die älteren 80 % sind kategorisiert, "
      + "die neuesten 20 % stehen auf „Unkategorisiert“ – zum Ausprobieren des Lernmodells. Nur in einen Bestand "
      + "ohne Buchungen."), laden));
  }
  return { titel: "Import", aktualisieren: async () => {} };      // Ergebnis bleibt stehen
}

const ZAEHLFELDER = ["konten_neu", "konten_vorhanden", "kategorien_neu", "kategorien_vorhanden", "empfaenger_neu",
  "empfaenger_vorhanden", "tags_neu", "tags_vorhanden", "buchungen_neu", "buchungen_vorhanden", "buchungen_zusammengefuehrt",
  "buchungen_zur_pruefung", "buchungen_uebersprungen", "splits_neu"];

function importErgebnis(e) {
  return h("div", { tid: "import-ergebnis", "data-erfolgreich": e.erfolgreich ? "ja" : "nein", class: "karte" },
    h("p", null, h("strong", null, e.erfolgreich ? "Import erfolgreich" : "Import fehlgeschlagen"), e.format ? ` (${e.format})` : ""),
    h("dl", { class: "werte" }, ZAEHLFELDER.flatMap((f) => [h("dt", null, f.replace(/_/g, " ")),
      h("dd", { tid: `import-zahl-${f}`, "data-anzahl": String(e[f]) }, String(e[f]))])),
    e.fehler.length || e.warnungen.length ? h("ul", { class: "meldungsliste" },
      [...e.fehler, ...e.warnungen].map((m) => h("li", { tid: "import-meldung" }, `${m.code}: ${m.meldung}`
        + (m.referenz ? ` (${m.referenz})` : "")))) : null);
}

// ------------------------------------------------------------------ Protokoll (13.9, D-294): in aenderung.js
export { protokollSeite as protokoll } from "./aenderung.js";

// ------------------------------------------------------------------ Empfänger (13.10)
/** Personen, die den Empfänger bestätigt haben (Tags „<Name>-Bestätigt“, D-262). */
function personTags(e) {
  return (e.tags || []).map((t) => personVonTag(t.name)).filter(Boolean).map((name) => ({ name }));
}

export async function empfaenger(seite) {
  const liste = stamm.empfaenger;
  let ids = liste.map((e) => e.id);   // sichtbare Empfänger (Suche, D-236)
  // Mehrfachauswahl wie im Kontoblatt (D-166): Klick wählt eine, Strg/⌘ schaltet um, Umschalt markiert einen Bereich
  const auswahl = new Set();
  let anker = null;
  let fokusId = null;
  const zeilen = new Map();
  const gewaehlt = () => liste.filter((x) => auswahl.has(x.id));
  const zusammen = knopf("Zusammenführen…", { tid: "empfaenger-zusammenfuehren", disabled: true,
    onclick: (e) => zusammenfuehren(gewaehlt(), e.currentTarget) });
  const markieren = knopf("Bestätigen", { tid: "empfaenger-bestaetigen", disabled: true, hidden: !PERSONEN.length });
  const anzahl = h("span", { tid: "empfaenger-auswahl-anzahl", "data-anzahl": "0", class: "auswahl-anzahl", "aria-live": "polite" });
  const pruefen = () => {
    for (const [id, z] of zeilen) {
      const an = auswahl.has(id);
      z.setAttribute("aria-selected", an ? "true" : "false");
      z.tabIndex = id === (fokusId ?? ids[0]) ? 0 : -1;
      const wahl = z.querySelector("input[type=checkbox]");
      if (wahl) wahl.checked = an;
    }
    anzahl.dataset.anzahl = String(auswahl.size);
    anzahl.textContent = auswahl.size ? `${auswahl.size} ausgewählt` : "keine Auswahl";
    zusammen.disabled = auswahl.size < 2;   // 22.3: ab zwei ausgewählten
    const name = personLesen();
    const g = gewaehlt();
    const alle = !!(name && g.length && g.every((e) => personTags(e).some((t) => t.name === name)));
    markieren.disabled = !name || !g.length;
    markieren.textContent = alle ? `Bestätigung von ${name} zurücknehmen` : (name ? `Auswahl als ${name} bestätigen` : "Bestätigen");
    markieren.dataset.zurueck = alle ? "ja" : "nein";
  };
  const bereich = (a, b) => {
    let i = ids.indexOf(a);
    let j = ids.indexOf(b);
    if (i < 0) i = j;
    if (i > j) [i, j] = [j, i];
    return ids.slice(i, j + 1);
  };
  const umschalten = (id) => { if (auswahl.has(id)) auswahl.delete(id); else auswahl.add(id); anker = id; };
  const fokussieren = (id, mitDom = true) => {
    fokusId = id;
    pruefen();
    const z = zeilen.get(id);
    if (z && mitDom) { z.focus({ preventScroll: true }); z.scrollIntoView({ block: "nearest" }); }
  };
  const allein = (id) => { if (!auswahl.has(id)) { auswahl.clear(); auswahl.add(id); anker = id; } };
  const klick = (id, e) => {
    const strg = e.ctrlKey || e.metaKey;
    if (strg && e.shiftKey) {
      if (anker !== null) for (const x of bereich(anker, id)) auswahl.add(x);
      else { auswahl.add(id); anker = id; }
    } else if (strg || (oberflaeche.istMobil() && !e.shiftKey)) umschalten(id);   // mobil: Tippen schaltet um
    else if (e.shiftKey && anker !== null) { auswahl.clear(); for (const x of bereich(anker, id)) auswahl.add(x); }
    else { auswahl.clear(); auswahl.add(id); anker = id; }
    fokussieren(id);
  };
  const menue = async (e, x, y, ausloeser) => {
    allein(e.id);
    fokussieren(e.id, false);
    const ziele = auswahl.size > 1 ? gewaehlt() : [e];
    // „Anzeigen im Konto“ (D-220): Bestandskonten mit Buchungen dieses Empfängers, die meistbenutzten zuerst
    let konten = [];
    if (ziele.length === 1) {
      try { konten = await api("GET", `/api/empfaenger/${e.id}/konten`); } catch { konten = []; }
    }
    const imKonto = (k) => oberflaeche.gehe(`/konten/${k.konto_id}${abfrage({ empfaenger_id: e.id })}`);
    const kontoText = (k) => `${pfadVon(k.konto_id) || `Konto ${k.konto_id}`} (${k.anzahl})`;
    const wer = personLesen();
    const alle = !!(wer && ziele.every((z) => personTags(z).some((t) => t.name === wer)));
    kontextmenue(x, y, [
      ziele.length > 1 ? { tid: "em-zusammenfuehren", text: `${ziele.length} Empfänger zusammenführen…`,
        tun: () => zusammenfuehren(ziele, ausloeser) } : null,
      wer ? { tid: "em-bestaetigen", text: alle ? `Bestätigung von ${wer} zurücknehmen` : `Als ${wer} bestätigen`,
        tun: () => empfaengerMarkieren(ziele, !alle) } : null,
      ziele.length === 1 ? { tid: "em-bearbeiten", text: "Bearbeiten…", tun: () => empfaengerDialog(e, ausloeser) } : null,
      ziele.length === 1 ? { tid: "em-regel", text: "Regel erstellen…", tun: () => regelFuerEmpfaenger(e, ausloeser) } : null,
      ziele.length !== 1 ? null
        : konten.length === 1 ? { tid: "em-im-konto", text: `Anzeigen im Konto ${kontoText(konten[0])}`, tun: () => imKonto(konten[0]) }
          : { tid: "em-im-konto", text: "Anzeigen im Konto", aktiv: konten.length > 0,
            kinder: konten.map((k) => ({ tid: `em-im-konto-${k.konto_id}`, text: kontoText(k), tun: () => imKonto(k) })) },
    ].filter(Boolean), ausloeser);
  };
  markieren.addEventListener("click", () => empfaengerMarkieren(gewaehlt(), markieren.dataset.zurueck !== "ja"));
  kopf(seite, "Empfänger", markieren, zusammen);
  if (!liste.length) { seite.append(leer("Noch keine Empfänger.")); pruefen(); return { titel: "Empfänger" }; }
  // D-236: Suche über Name und Aliase, Buchungszahl je Empfänger; die Bedienhinweise stehen im Tooltip
  const suchFeld = h("input", { type: "search", tid: "empfaenger-suche", class: "listen-suche", placeholder: "Name oder Alias …",
    "aria-label": "Empfänger durchsuchen", maxlength: "200" });
  const trefferEl = h("span", { tid: "empfaenger-treffer", "aria-live": "polite" });
  const suchen = () => {
    const w = vergleich(suchFeld.value).split(" ").filter(Boolean);
    let n = 0;
    const sichtbar = [];
    for (const e of liste) {
      const text = vergleich([e.name, ...(e.aliase || [])].join(" "));
      const passt = w.every((x) => text.includes(x));
      const z = zeilen.get(e.id);
      if (z) z.hidden = !passt;
      if (passt) { n += 1; sichtbar.push(e.id); } else auswahl.delete(e.id);
    }
    ids = sichtbar;
    trefferEl.textContent = w.length ? `${n} von ${liste.length}` : `${liste.length} Empfänger`;
    trefferEl.dataset.anzahl = String(w.length ? n : liste.length);   // D-248 (E-306)
    pruefen();
  };
  suchFeld.addEventListener("input", suchen);
  seite.append(h("div", { class: "listen-werkzeug" }, suchFeld, h("span", { class: "klein" }, trefferEl, " · ", anzahl),
    h("span", { class: "klein hilfe-marke", tabindex: "0", title: "Markieren wie im Kontoblatt: Klick, Strg/⌘-Klick, Umschalt-Klick, "
      + "Pfeiltasten, Leertaste, Strg+A. Rechtsklick oder ⋯ öffnet das Menü (ab zwei markierten: Zusammenführen)." }, "Bedienung ⓘ")));
  const zahlen = new Map();
  api("GET", "/api/empfaenger/anzahlen").then((r) => {
    for (const x of r) zahlen.set(x.empfaenger_id, x.anzahl);
    for (const [id, z] of zeilen) {
      const zelle = z.querySelector("[data-feld=anzahl]");
      if (zelle) { zelle.textContent = String(zahlen.get(id) || 0); zelle.dataset.anzahl = String(zahlen.get(id) || 0); }
    }
  }).catch(() => { /* Spalte bleibt leer */ });
  const tab = tabelle({ class: "tabelle empfaenger-liste", tid: "empfaenger-liste", role: "grid", "aria-multiselectable": "true",
    "data-personen": PERSONEN.length ? null : "keine" },   // D-324: ohne Personen ohne Spalte „Bestätigt“
    [nurVorleser("Auswahl"), "Name", "Bestätigt", "Aliase", "Buchungen", nurVorleser("Aktionen")],
    liste.map((e) => zeileEmpfaenger(e)),
    ["auswahl", "titel", "info:Bestätigt", "info:Aliase", "info:Buchungen", "aktion"]);
  suchen();
  const zeileVon = (t) => t && t.closest && t.closest("tr[data-id]");
  tab.addEventListener("mousedown", (e) => { if (e.shiftKey && zeileVon(e.target)) e.preventDefault(); });   // keine Textauswahl
  tab.addEventListener("click", (e) => {
    if (e.target.closest("button, input, select, a")) return;
    const z = zeileVon(e.target);
    if (z) klick(Number(z.dataset.id), e);
  });
  tab.addEventListener("dblclick", (e) => {
    const z = zeileVon(e.target);
    if (z && !e.target.closest("button, input")) empfaengerDialog(liste.find((x) => x.id === Number(z.dataset.id)), z);
  });
  tab.addEventListener("keydown", (e) => {
    const z = zeileVon(e.target);
    if (!z || e.target !== z) return;
    const id = Number(z.dataset.id);
    const i = ids.indexOf(id);
    const strg = e.ctrlKey || e.metaKey;
    const ziel = { ArrowDown: ids[i + 1], ArrowUp: ids[i - 1], Home: ids[0], End: ids[ids.length - 1] }[e.key];
    if (["ArrowDown", "ArrowUp", "Home", "End"].includes(e.key)) {
      e.preventDefault();
      if (ziel === undefined) return;
      if (strg && !e.shiftKey) { fokussieren(ziel); return; }
      if (e.shiftKey) {
        if (anker === null) anker = id;
        auswahl.clear();
        for (const x of bereich(anker, ziel)) auswahl.add(x);
      } else { auswahl.clear(); auswahl.add(ziel); anker = ziel; }
      fokussieren(ziel);
    } else if (e.key === " ") { e.preventDefault(); umschalten(id); fokussieren(id); }
    else if (strg && (e.key === "a" || e.key === "A")) { e.preventDefault(); for (const x of ids) auswahl.add(x); pruefen(); }
    else if (e.key === "Enter" || e.key === "F2") { e.preventDefault(); empfaengerDialog(liste.find((x) => x.id === id), z); }
    else if ((e.key === "F10" && e.shiftKey) || e.key === "ContextMenu") {
      e.preventDefault();
      const [x, y] = menuePosition(null, z);
      menue(liste.find((x2) => x2.id === id), x, y, z);
    }
  });
  tab.addEventListener("contextmenu", (e) => {
    const z = zeileVon(e.target);
    if (!z || e.target.closest("input, button")) return;
    e.preventDefault();
    if (oberflaeche.istMobil()) return;   // mobil öffnet die lange Berührung das Menü (nicht doppelt)
    menue(liste.find((x) => x.id === Number(z.dataset.id)), e.clientX, e.clientY, z);
  });
  langeBeruehrung(tab, zeileVon, (z, x, y) => menue(liste.find((e) => e.id === Number(z.dataset.id)), x, y, z));
  seite.append(tab);
  pruefen();
  const escape = () => {
    if (!auswahl.size) return false;
    auswahl.clear();
    pruefen();
    return true;
  };
  return { titel: "Empfänger", escape };

  function zeileEmpfaenger(e) {
    const wahl = h("input", { type: "checkbox", tid: `empfaenger-auswahl-${e.id}`, "aria-label": `${e.name} auswählen`, tabindex: "-1" });
    wahl.addEventListener("change", () => {
      if (wahl.checked) auswahl.add(e.id); else auswahl.delete(e.id);
      anker = e.id;
      fokussieren(e.id, false);
    });
    const namen = personTags(e).map((t) => t.name);
    const name = personLesen();
    const hat = name && namen.includes(name);
    const tr = h("tr", { tid: `empfaenger-${e.id}`, "data-id": String(e.id), class: "empfaenger-zeile", "aria-selected": "false", tabindex: "-1" },
      h("td", null, wahl), h("td", null, e.name),
      h("td", { "data-feld": "bestaetigt" }, namen.map((n) => h("span", { class: "tag tag-person", tid: "tag",
        "data-person": n, "data-farbe": personFarbe(n), title: `Bestätigt von ${n}` }, personTag(n)))),
      h("td", null, (e.aliase || []).join(", ")),
      h("td", { class: "zahl", "data-feld": "anzahl" }),
      h("td", { class: "zeilen-aktionen" }, knopf(hat ? `Bestätigung von ${name} zurücknehmen` : `Als ${name || "…"} bestätigen`, {
        class: "knopf knopf-klein knopf-bestaetigen", tid: `empfaenger-bestaetigen-${e.id}`, disabled: !name, hidden: !PERSONEN.length,
        "aria-label": hat ? `Bestätigung von ${name} für ${e.name} zurücknehmen` : `${e.name} als ${name || "Person"} bestätigen`,
        onclick: () => empfaengerMarkieren([e], !hat) }),
      // „⋯“ öffnet dasselbe Menü wie der Rechtsklick (Bearbeiten, Regel erstellen, Anzeigen im Konto)
      knopf("⋯", { class: "knopf knopf-klein knopf-flach", tid: `empfaenger-menue-${e.id}`, "aria-haspopup": "menu",
        "aria-label": `Menü für Empfänger ${e.name}`, title: "Bearbeiten, Regel erstellen, im Konto anzeigen",
        onclick: (ev) => { const r = ev.currentTarget.getBoundingClientRect(); menue(e, r.left, r.bottom, ev.currentTarget); } })));
    if (namen.length) tr.dataset.bestaetigt = namen.join(" ");
    zeilen.set(e.id, tr);
    return tr;
  }
}

async function empfaengerMarkieren(liste, hinzu) {
  const name = personLesen();
  if (!name) { melde("hinweis", ohnePersonText()); return; }
  if (!liste.length) return;
  try {
    await aktion(async () => {
      let t = stamm.tags.find((x) => x.name === personTag(name));
      if (!t && hinzu) t = await api("POST", "/api/tags", { name: personTag(name) });
      if (!t) return null;
      for (const e of liste) {
        const ids = new Set((e.tags || []).map((x) => x.id));
        if (hinzu) ids.add(t.id);
        else ids.delete(t.id);
        await api("PATCH", `/api/empfaenger/${e.id}`, { tag_ids: [...ids] });
      }
      return true;
    }, { erfolg: hinzu ? `Als ${name} bestätigt.` : `Bestätigung von ${name} zurückgenommen.` });
  } catch { /* gemeldet */ }
}

/** Regel für einen Empfänger und seine Aliase (D-219): öffnet den Regeleditor mit vorbelegter Bedingung. */
function regelFuerEmpfaenger(e, ausloeser) {
  const namen = [e.name, ...(e.aliase || [])].filter((n, i, a) => n && a.indexOf(n) === i);
  const ausdruck = namen.map((n) => `empf == ${JSON.stringify(n)}`).join(" or ");
  return regelEditor({ id: null, name: e.name, ausdruck, aktiv: true, tag_ids: [] }, ausloeser);
}

function empfaengerDialog(e, ausloeser) {
  dialog("empfaenger-dialog", `Empfänger „${e.name}“`, (inhalt, d) => {
    const name = h("input", { type: "text", value: e.name, maxlength: "200" });
    const aliase = h("input", { type: "text", value: (e.aliase || []).join(", ") });
    const speichern = knopf("Speichern", { class: "knopf knopf-haupt" });
    speichern.addEventListener("click", () => imDialog(d, speichern, async () => {
      const body = { name: name.value.trim(), aliase: aliase.value.split(",").map((x) => x.trim()).filter(Boolean) };
      await aktion(() => api("PATCH", `/api/empfaenger/${e.id}`, body), { stillBeiFehler: true, danach: () => d.schliessen(true), erfolg: "Empfänger gespeichert." });
    }));
    inhalt.append(feld("Name", name), feld("Aliase (durch Komma getrennt)", aliase),
      knopfLeiste(speichern, knopf("Abbrechen", { onclick: () => d.schliessen(null) })));
  }, { ausloeser });
}

// Vergleichsschlüssel für die Vorschau (wie `ekey` des Servers: Groß-/Kleinschreibung und Leerraum egal).
const vergleich = (t) => (t || "").normalize("NFKC").toLowerCase().replace(/\s+/g, " ").trim();

/** Aliase nach dem Zusammenführen (buchhaltungspflege.md 2.4, 10) – nur als Vorschau, maßgeblich ist der Server. */
function aliasVorschau(ziel, quellen, name) {
  const neu = name !== ziel.name;
  const zielKey = vergleich(neu ? name : ziel.name);
  const gesehen = new Set();
  const aus = [];
  const kandidaten = [...(ziel.aliase || []), ...(neu ? [ziel.name] : []),
    ...quellen.slice().sort((a, b) => a.id - b.id).flatMap((q) => [q.name, ...(q.aliase || [])])];
  for (const k of kandidaten) {
    const key = vergleich(k);
    if (!key || key === zielKey || gesehen.has(key)) continue;
    gesehen.add(key);
    aus.push(k);
  }
  return aus.sort();
}

/** 22.3: Ziel (vorbelegt mit den meisten Buchungen), neuer Name, Vorschau der Aliase. */
function zusammenfuehren(gewaehlt, ausloeser) {
  dialog("zusammenfuehren-dialog", "Empfänger zusammenführen", (inhalt, d) => {
    const ziel = h("select", { tid: "zusammenfuehren-ziel" },
      gewaehlt.map((e) => h("option", { value: String(e.id) }, e.name)));
    const name = h("input", { type: "text", tid: "zusammenfuehren-name", maxlength: "200", value: gewaehlt[0].name });
    const vorschau = h("ul", { tid: "zusammenfuehren-aliase", class: "alias-vorschau", "aria-live": "polite" });
    let nameGeaendert = false;
    const zielObj = () => gewaehlt.find((e) => String(e.id) === ziel.value) || gewaehlt[0];
    const zeigen = () => {
      const z = zielObj();
      const aliase = aliasVorschau(z, gewaehlt.filter((e) => e.id !== z.id), name.value.trim() || z.name);
      vorschau.replaceChildren(...(aliase.length ? aliase.map((a) => h("li", null, a)) : [h("li", { class: "leer" }, "keine")]));
    };
    const zielSetzen = (id) => {
      ziel.value = String(id);
      if (!nameGeaendert) name.value = zielObj().name;
      zeigen();
    };
    ziel.addEventListener("change", () => zielSetzen(ziel.value));
    name.addEventListener("input", () => { nameGeaendert = true; zeigen(); });
    zeigen();
    // Buchungszahl je Empfänger; Ziel = meiste Buchungen, bei Gleichstand kleinste id
    Promise.all(gewaehlt.map((e) => api("GET", `/api/buchungen${abfrage({ empfaenger_id: e.id, pro_seite: 1 })}`)
      .then((r) => [e.id, r.gesamt]).catch(() => [e.id, 0]))).then((zahlen) => {
      if (!d.offen) return;
      zahlen.sort((a, b) => b[1] - a[1] || a[0] - b[0]);
      zielSetzen(zahlen[0][0]);
    });
    const los = knopf("Zusammenführen", { class: "knopf knopf-haupt", tid: "zusammenfuehren-ausfuehren" });
    los.addEventListener("click", () => imDialog(d, los, async () => {
      const z = zielObj();
      const body = { quelle_ids: gewaehlt.filter((e) => e.id !== z.id).map((e) => e.id) };
      const neuerName = name.value.trim();
      if (neuerName !== z.name) body.name = neuerName;
      await aktion(() => api("POST", `/api/empfaenger/${z.id}/zusammenfuehren`, body),
        { stillBeiFehler: true, danach: () => d.schliessen(true), erfolg: "Empfänger zusammengeführt." });
    }));
    inhalt.append(feld("Ziel (bleibt bestehen)", ziel), feld("Neuer Name", name),
      h("div", { class: "feld" }, h("span", null, "Suchtexte (Aliase) danach"), vorschau),
      knopfLeiste(los, knopf("Abbrechen", { onclick: () => d.schliessen(null) })));
  }, { ausloeser });
}

// ------------------------------------------------------------------ Regeln (D-185: regeleditor.js), Vorlagen (13.10)
export async function regeln(seite) {
  return regelnSeite(seite, kopf);
}

function empfaengerBedingung(v) {
  const b = (v.bedingungen || []).find((x) => x.feld === "empfaenger" && x.wert);
  return b ? String(b.wert) : "";
}

/** Splitbetrag ist der Gesamtbetrag der Teile. Die Differenz landet auf einem Teil, nie als Gleitkommazahl. */
function teileFuerSplitbetrag(teile, splitbetrag) {
  const kopie = teile.map((t) => ({ kategorie_id: t.kategorie_id, betrag: t.betrag, memo: t.memo || "" }));
  if (kopie.length < 2 || kopie.some((t) => typeof t.betrag !== "number" || !t.kategorie_id)) return null;
  const summe = kopie.reduce((s, t) => s + t.betrag, 0);
  const delta = -splitbetrag - summe;
  if (delta !== 0) {
    const i = kopie.findIndex((t) => t.betrag + delta !== 0);
    if (i < 0) return null;
    kopie[i] = { ...kopie[i], betrag: kopie[i].betrag + delta };
  }
  if (kopie.some((t) => t.betrag === 0) || kopie.reduce((s, t) => s + t.betrag, 0) === 0) return null;
  return kopie;
}

function vorlageKarte(v) {
  const empfaenger = empfaengerBedingung(v);
  const empFeld = h("input", { type: "text", tid: `vorlage-empfaenger-feld-${v.id}`, maxlength: "200",
    value: empfaenger, "aria-label": "Empfänger" });
  const betragFeld = h("input", { type: "text", inputmode: "decimal", tid: `vorlage-splitbetrag-feld-${v.id}`,
    value: betragEingabeText(v.gesamtbetrag), "aria-label": "Splitbetrag in Euro" });
  const speichern = knopf("Regel speichern", { tid: `vorlage-regel-speichern-${v.id}`,
    "aria-label": `Regel der Vorlage ${v.name} speichern` });
  speichern.addEventListener("click", async () => {
    const name = empFeld.value.trim();
    const cent = betragLesen(betragFeld.value);
    if (!name) { melde("fehler", "Bitte einen Empfänger eingeben."); return; }
    if (typeof cent !== "number") { melde("fehler", "Bitte den Splitbetrag in Euro eingeben, zum Beispiel -80,00."); return; }
    const teile = teileFuerSplitbetrag(v.teile, cent);
    if (!teile) {
      melde("fehler", "Der Splitbetrag passt nicht zu den Teilen: kein Teil darf 0 werden, die Summe der Teile nicht 0.");
      return;
    }
    try {
      await aktion(() => api("PATCH", `/api/vorlagen/${v.id}`, {
        bedingungen: [{ feld: "empfaenger", operator: "gleich", wert: name }], teile,
      }), { erfolg: "Regel gespeichert." });
    } catch (e) { /* gemeldet */ }
  });
  const loeschen = knopf("Löschen", { tid: `vorlage-loeschen-${v.id}`, "aria-label": `Vorlage ${v.name} löschen` });
  loeschen.addEventListener("click", async (e) => {
    if (!(await bestaetigen(`Split-Vorlage „${v.name}“ löschen?`, { ja: "Löschen", ausloeser: e.currentTarget }))) return;
    try { await aktion(() => api("DELETE", `/api/vorlagen/${v.id}`), { erfolg: "Split-Vorlage gelöscht." }); }
    catch (f) { /* gemeldet */ }
  });
  return h("li", { tid: `vorlage-${v.id}`, class: "karte" },
    h("strong", null, v.name),
    h("p", { tid: `vorlage-regel-${v.id}` }, "Empfänger ",
      h("strong", { tid: `vorlage-empfaenger-${v.id}` }, empfaenger || "—"),
      " · Splitbetrag ", betragEl("strong", v.gesamtbetrag, { tid: `vorlage-splitbetrag-${v.id}` })),
    h("p", { class: "klein" }, "Die Vorlage gilt, wenn Empfänger und Splitbetrag übereinstimmen. Angewendet über „Vorlagen anwenden“ und beim Import."),
    h("ul", { class: "klein" }, v.teile.map((t) => {
      const id = t.kategorie_id !== undefined && t.kategorie_id !== null ? t.kategorie_id : t.konto_id;
      const betrag = t.betrag !== undefined && t.betrag !== null ? betragEl("span", t.betrag) : (t.rest ? "Rest" : "");
      return h("li", null, `${pfadVon(id)}: `, betrag, t.memo ? ` – ${t.memo}` : "");
    })),
    h("div", { class: "formular-zeile" }, feld("Empfänger", empFeld), feld("Splitbetrag", betragFeld), speichern, loeschen));
}

export async function vorlagen(seite) {
  const liste = await api("GET", "/api/vorlagen");
  kopf(seite, "Split-Vorlagen", knopf("Vorlagen anwenden", { tid: "vorlagen-anwenden", onclick: async () => {
    try { await aktion(() => api("POST", "/api/vorlagen/anwenden", {}), { erfolg: "Vorlagen angewendet." }); } catch (e) { /* gemeldet */ }
  } }));
  seite.append(liste.length ? h("ul", { class: "karten-liste" }, liste.map(vorlageKarte)) : leer("Noch keine Split-Vorlagen."));
  return { titel: "Split-Vorlagen" };
}

function betragEingabeText(c) {
  const neg = c < 0;
  const a = Math.abs(c);
  return (neg ? "-" : "") + Math.trunc(a / 100) + "," + String(a % 100).padStart(2, "0");
}

// ------------------------------------------------------------------ Dubletten (13.10)
/** Konten einer Buchung für den Sprung: Bestandskonten zuerst, sonst alle. */
function sprungKonten(b) {
  const alle = [...new Set((b.splits || []).map((s) => s.konto_id))];
  const bestand = alle.filter((kid) => BESTAND.has((kontoNach(kid) || {}).art));
  return bestand.length ? bestand : alle;
}

export async function dubletten(seite) {
  const liste = await api("GET", "/api/dubletten?status=offen&vorschlaege=ja");
  kopf(seite, "Dubletten", knopf("Umbuchungen erkennen", { onclick: async () => {
    try { await aktion(() => api("POST", "/api/umbuchungen/erkennen", {}), { erfolg: "Umbuchungen geprüft." }); } catch (e) { /* gemeldet */ }
  } }));
  seite.append(h("p", { class: "hinweis", tid: "dubletten-regel" },
    "Vorschläge: gleicher Betrag in Cent, gleiches Buchungsdatum und gleicher Empfänger. "
    + "Buchungen ohne Empfänger gelten nicht als gleich. Zwei Buchungssätze einer Buchung sind keine zwei Buchungen."));
  const zeilen = await Promise.all(liste.map(async (v) => {
    const bs = await Promise.all([v.buchung_id, ...v.kandidat_ids].map((id) => api("GET", `/api/buchungen/${id}`).catch(() => null)));
    const vorschlag = !!v.vorschlag;
    const schluessel = v.id != null ? `verdacht-${v.id}` : `vorschlag-${[v.buchung_id, ...v.kandidat_ids].join("-")}`;
    const aufloesen = async (body) => {
      try { await aktion(() => dubletteAufloesen(v, body), { erfolg: "Dublettenverdacht aufgelöst." }); }
      catch (e) { /* gemeldet */ }
    };
    // D-236: Gegenüberstellung – eine Spalte je Buchung, abweichende Angaben hervorgehoben
    const da = bs.filter(Boolean);
    const konten = (b) => sprungKonten(b).map((kid) => (kontoNach(kid) || {}).name || `Konto ${kid}`).join(", ");
    const felder = [
      ["Datum", (b) => datumText(b.datum), (b) => b.datum],
      ["Empfänger", (b) => (b.empfaenger ? b.empfaenger.name : "ohne Empfänger"), (b) => (b.empfaenger ? b.empfaenger.id : null)],
      ["Betrag", (b) => betragEl("span", b.betrag), (b) => b.betrag],
      ["Zweck", (b) => b.verwendungszweck || "–", (b) => b.verwendungszweck || ""],
      ["Konto", konten, konten],
    ];
    const vergleichEl = h("table", { class: "tabelle dubletten-vergleich", tid: `dublette-vergleich-${schluessel}` },
      h("tbody", null,
        felder.map(([titel, zeigen, wert]) => {
          const anders = new Set(da.map((b) => JSON.stringify(wert(b)))).size > 1;
          return h("tr", { "data-feld": titel.toLowerCase(), "data-abweichung": anders ? "ja" : "nein" }, h("th", { scope: "row" }, titel),
            da.map((b) => h("td", null, zeigen(b))));
        }),
        h("tr", { class: "dubletten-aktionen" }, h("th", { scope: "row" }, nurVorleser("Aktionen")),
          da.map((b) => h("td", { tid: `dublette-buchung-${b.id}` },
            // D-222: zur Buchung springen, zuerst in ihre Bestandskonten
            h("span", { class: "konto-knoepfe" }, "Zeigen in: ", sprungKonten(b).map((kid) => kontoSprung(b.id, kid, "dublette"))), " ",
            knopf("Diese behalten", { "aria-label": `Buchung ${b.id} behalten, die andere löschen`, title: "Die andere Buchung wird gelöscht.",
              onclick: () => aufloesen({ entscheidung: "zusammenfuehren", behalten_id: b.id }) }))))));
    const GRUND_TEXT = { aehnlich: "ähnliche Buchung schon vorhanden", mehrdeutig: "mehrere mögliche Gegenstücke" };
    return h("li", { tid: schluessel, class: "karte", "data-vorschlag": vorschlag ? "ja" : "nein", "data-grund": v.grund },
      h("p", { class: "dubletten-titel" }, vorschlag ? "Vorschlag: gleicher Betrag, gleiches Datum, gleicher Empfänger"
        : `Verdacht beim Bankabruf: ${GRUND_TEXT[v.grund] || v.grund}`,
      h("small", { class: "klein" }, " · „Diese behalten“ löscht die andere Buchung.")),
      vergleichEl,
      knopf("Keine Dublette", { onclick: () => aufloesen({ entscheidung: "keine_dublette" }) }));
  }));
  seite.append(zeilen.length ? h("ul", { class: "karten-liste", tid: "dubletten-liste" }, zeilen) : leer("Keine offenen Dublettenverdachte."));
  return { titel: "Dubletten" };
}

// ------------------------------------------------------------------ Synchronisation (13.10)
const LAUFSTATUS = { laeuft: "läuft", erfolgreich: "erfolgreich", fehlgeschlagen: "fehlgeschlagen", wartet_auf_tan: "wartet auf TAN",
  abgebrochen: "abgebrochen" };

export async function syncSeite(seite, _p, _s, kontext) {
  const [st, laeufe, konten] = await Promise.all([api("GET", "/api/sync/status"), api("GET", "/api/sync/laeufe"),
    api("GET", "/api/sync/konten")]);
  kopf(seite, "Synchronisation", knopf("Jetzt synchronisieren", { onclick: () => kontext.synchronisieren() }));
  seite.append(abschnitt("Status", h("p", { tid: "sync-status", "data-laeuft": st.laeuft ? "ja" : "nein" },
    st.laeuft ? "Ein Lauf ist aktiv." : "Kein Lauf aktiv.", st.automatisch ? ` Automatisch alle ${st.intervall_minuten} Minuten.` : " Automatik aus.",
    st.naechster_lauf ? ` Nächster Lauf: ${zeitText(st.naechster_lauf)}.` : "",
    st.offene_tan_anforderung ? h("a", { href: `/tan/${st.offene_tan_anforderung.id}` }, " Offene TAN-Freigabe") : null)));
  seite.append(abschnitt("Bankkonten", konten.length ? h("ul", null, konten.map((k) => {
    const li = h("li", { tid: `bankkonto-${k.iban}`, "data-status": k.status || "aktiv" }, `${k.iban} → ${pfadVon(k.konto_id)}`,
      ` · ${k.status || "aktiv"}`, k.letzter_abruf_bis ? ` · abgerufen bis ${datumText(k.letzter_abruf_bis)}` : "",
      saldoAbgleich(k, laeufe));
    if (k.status === "konto_fehlt") {
      const entscheiden = async (body) => {
        try { await api("POST", `/api/sync/konten/${encodeURIComponent(k.iban)}/entscheidung`, body); melde("erfolg", "Entscheidung gespeichert."); await oberflaeche.neuLaden(); }
        catch (e) { melde("fehler", e.message); }
      };
      li.append(" ", knopf("Wiederherstellen (alle)", { onclick: () => entscheiden({ aktion: "wiederherstellen", buchungen: "alle" }) }),
        knopf("Wiederherstellen (nur neue)", { onclick: () => entscheiden({ aktion: "wiederherstellen", buchungen: "nur_neue" }) }),
        knopf("Ignorieren", { onclick: () => entscheiden({ aktion: "ignorieren", buchungen: "alle" }) }));
    }
    return li;
  })) : leer("Noch keine Bankkonten synchronisiert.")));
  // D-111: Bankkonten, die der letzte Lauf übersprungen hat, weil sie noch keinem Konto zugeordnet sind
  const letzter = laeufe.slice().sort((a, b) => b.id - a.id)[0];
  const offen = ((letzter && letzter.uebersprungen) || []).filter((u) => u.status === "nicht_zugeordnet"
    && !stamm.konten.some((k) => k.iban === u.iban));
  if (offen.length) {
    seite.append(abschnitt("Nicht zugeordnete Bankkonten", h("ul", { tid: "sync-nicht-zugeordnet" }, offen.map((u) =>
      h("li", { tid: `nicht-zugeordnet-${u.iban}` }, `${u.name || ""} · ${u.iban} `,
        knopf("Zuordnen…", { tid: `zuordnen-${u.iban}`, onclick: async (e) => {
          if (await zuordnungDialog(u, e.currentTarget)) await kontext.synchronisieren();
        } }))))));
  }
  if (st.jetzt && document.querySelector('[data-testid="mock-hinweis"]')) {
    const zeit = h("input", { type: "datetime-local", step: "1" });
    seite.append(abschnitt("Mock-Uhr", h("p", null, "Simulierte Zeit des Servers: ", zeitEl("span", st.jetzt)),
      h("div", { class: "formular-zeile" }, feld("Neue Zeit (UTC)", zeit), knopf("Setzen", { onclick: async () => {
        if (!zeit.value) return;
        try { await api("PUT", "/api/mock/zeit", { jetzt: (zeit.value.length === 16 ? zeit.value + ":00" : zeit.value) + "Z" }); await oberflaeche.neuLaden(); }
        catch (e) { melde("fehler", e.message); }
      } }))));
  }
  seite.append(abschnitt("Läufe", laeufe.length ? h("ul", { class: "laeufe" }, laeufe.slice().reverse().map((l) => h("li", { tid: `lauf-${l.id}`,
    "data-status": l.status }, zeitEl("span", l.gestartet_am), ` · ${LAUFSTATUS[l.status] || l.status}`,
  l.fehler ? ` · ${l.fehler.meldung || l.fehler.code}` : "",
  l.tan_anforderung_id && l.status === "wartet_auf_tan" ? h("a", { href: `/tan/${l.tan_anforderung_id}` }, " TAN eingeben") : null)))
    : leer("Noch keine Läufe.")));
  return { titel: "Synchronisation" };
}

// 22.4: Saldoabgleich des letzten Laufs, in dem das Bankkonto erfolgreich verarbeitet wurde (kontostand.md 2.1).
const SALDO_TEXT = { aus: "Kontostandsabgleich aus", nicht_verfuegbar: "Bank meldet keinen Kontostand",
  stimmt: "Kontostand stimmt", ausgeglichen: "Kontostand ausgeglichen" };
function saldoAbgleich(k, laeufe) {
  let sa = null;
  for (const l of laeufe.slice().sort((a, b) => b.id - a.id)) {
    const x = (l.konten || []).find((y) => y.iban === k.iban && y.status === "erfolgreich" && y.saldo_abgleich);
    if (x) { sa = { ...x.saldo_abgleich, konto_id: x.konto_id }; break; }
  }
  const el = h("span", { tid: "bankkonto-saldo", class: "bankkonto-saldo", "data-status": sa ? sa.status : "" });
  if (!sa) return el;
  el.append(" · ", SALDO_TEXT[sa.status] || sa.status);
  if (sa.status === "stimmt" || sa.status === "ausgeglichen") {
    el.append(": Bank ", betragEl("span", sa.bank_saldo), ` am ${datumText(sa.stichtag)}, Differenz `,
      betragEl("span", sa.differenz));
  }
  if (sa.status === "ausgeglichen") {
    // D-280: ohne neue Buchung hat der Abgleich eine frühere Ausgleichsbuchung aufgehoben
    el.append(" ", h("a", { href: `/konten/${sa.konto_id}`, tid: `bankkonto-ausgleich-${k.iban}` },
      sa.buchung_id === null && sa.aufgehoben_buchung_id ? "frühere Ausgleichsbuchung aufgehoben" : "Ausgleichsbuchung prüfen"));
  }
  return el;
}

// ------------------------------------------------------------------ Benachrichtigungen (13.10)
export async function benachrichtigungen(seite) {
  const liste = await api("GET", "/api/benachrichtigungen");
  kopf(seite, "Benachrichtigungen");
  seite.append(liste.length ? h("ul", { class: "karten-liste" }, liste.map((b) => h("li", { tid: `benachrichtigung-${b.id}`,
    "data-gelesen": b.gelesen ? "ja" : "nein", class: "karte" + (b.gelesen ? " gelesen" : "") },
  h("div", { class: "benachrichtigung-kopf" }, h("strong", null, b.titel), zeitEl("span", b.erstellt_am, { class: "klein" })), h("p", null, b.text),
  b.link ? h("a", { href: b.link, tid: `benachrichtigung-link-${b.id}` }, "Öffnen") : null, " ",
  b.gelesen ? null : knopf("Als gelesen markieren", { tid: `benachrichtigung-gelesen-${b.id}`, onclick: async () => {
    try { await api("POST", `/api/benachrichtigungen/${b.id}/gelesen`); await oberflaeche.neuLaden(); await oberflaeche.benachrichtigungen(); }
    catch (e) { melde("fehler", e.message); }
  } })))) : leer("Keine Benachrichtigungen."));
  return { titel: "Benachrichtigungen" };
}

// ------------------------------------------------------------------ Suche (13.8)
export async function suche(seite, _p, suchtext) {
  const q = new URLSearchParams(suchtext).get("q") || "";
  kopf(seite, "Suche");
  if (!q.trim()) { seite.append(h("p", { tid: "suche-anzahl", "data-anzahl": "0" }, "Bitte einen Suchbegriff eingeben.")); return { titel: "Suche" }; }
  const e = await api("GET", "/api/suche" + abfrage({ q, limit: 200, verdacht: "ja" }));
  const feldEl = tid("suche-feld");
  if (feldEl && document.activeElement !== feldEl) feldEl.value = q;
  seite.append(h("p", { tid: "suche-anzahl", "data-anzahl": String(e.buchungen_gesamt) }, `Suche nach „${q}“: ${e.buchungen_gesamt} Buchungen`));
  if (e.konten.length) seite.append(abschnitt("Konten", h("ul", null, e.konten.map((k) => h("li", { tid: `treffer-konto-${k.id}` },
    h("a", { href: `/konten/${k.id}` }, kontoPfad(k)))))));
  if (e.empfaenger.length) seite.append(abschnitt("Empfänger", h("ul", null, e.empfaenger.map((x) => h("li", { tid: `treffer-empfaenger-${x.id}` }, x.name)))));
  if (e.tags.length) seite.append(abschnitt("Tags", h("ul", null, e.tags.map((t) => h("li", { tid: `treffer-tag-${t.id}` }, t.name)))));
  const raster = h("div", { role: "grid", class: "buchungsliste treffer", "aria-label": "Gefundene Buchungen", "data-kompakt": "nein" },
    h("div", { role: "row", class: "liste-kopf" }, ["Datum", "Empfänger", "Verwendungszweck", "Kategorie", "Betrag"].map((t) => h("div", { role: "columnheader", class: "zelle" }, t))),
    e.buchungen.map((b) => {
      const z = h("div", { role: "row", tid: `buchung-${b.id}`, class: "zeile", tabindex: "0", "data-status": b.status, "aria-selected": "false" },
        datumEl("div", b.datum, { role: "gridcell", class: "zelle", "data-feld": "datum" }),
        h("div", { role: "gridcell", class: "zelle", "data-feld": "empfaenger" }, b.empfaenger ? nameAnzeige(b.empfaenger.name) : "",
          b.verdacht ? h("span", { class: "tag tag-verdacht", tid: "verdacht", "data-grund": b.verdacht.grund,
            title: b.verdacht.text, "aria-label": b.verdacht.text }, "Verdächtig") : null),
        h("div", { role: "gridcell", class: "zelle", "data-feld": "verwendungszweck" }, b.verwendungszweck),
        h("div", { role: "gridcell", class: "zelle", "data-feld": "kategorie" }, b.kategorie_id ? pfadVon(b.kategorie_id) : ""),
        betragEl("div", b.betrag, { role: "gridcell", class: "zelle zahl", "data-feld": "betrag" }));
      const konto = b.splits.map((s) => kontoNach(s.konto_id)).find((k) => k && BESTAND.has(k.art));
      z.addEventListener("dblclick", () => { if (konto) oberflaeche.gehe(`/konten/${konto.id}`); });
      // mobil (D-141): Tippen zeigt die Buchung im Konto (Doppeltippen ist auf dem Handy unüblich)
      z.addEventListener("click", () => { if (konto && oberflaeche.istMobil()) oberflaeche.zurBuchung(konto.id, b.id); });
      z.addEventListener("keydown", (ev) => { if (ev.key === "Enter" && konto) oberflaeche.gehe(`/konten/${konto.id}`); });
      return z;
    }));
  seite.append(abschnitt("Buchungen", raster));
  return { titel: "Suche" };
}

// ------------------------------------------------------------------ TAN-Seite (14, K 6)
const ENDUNG = { "image/png": "png", "image/jpeg": "jpg", "image/gif": "gif" };

export async function tan(seite, id, _s, kontext) {
  const a = await api("GET", `/api/tan-anforderungen/${id}`);
  kopf(seite, "TAN-Freigabe");
  seite.append(h("p", null, "Status: ", h("strong", { tid: "tan-status", "data-status": a.status }, TANSTATUS[a.status] || a.status),
    " · gültig bis ", zeitEl("span", a.gueltig_bis, { tid: "tan-gueltig-bis" })),
  h("p", { tid: "tan-challenge", class: "challenge" }, a.challenge));
  if (a.status !== "offen") return { titel: "TAN-Freigabe" };
  if (a.hat_bild) {
    const r = await api("GET", `/api/tan-anforderungen/${id}/bild`, undefined, { roh: true });
    const blob = await r.blob();
    const typ = blob.type || r.headers.get("content-type") || "application/octet-stream";
    const name = `kontor-tan-${id}.${ENDUNG[typ.split(";")[0].trim()] || "bin"}`;
    const url = URL.createObjectURL(blob);
    const datei = new File([blob], name, { type: typ.split(";")[0].trim() });
    const teilbar = typeof navigator.canShare === "function" && typeof navigator.share === "function"
      && (() => { try { return navigator.canShare({ files: [datei] }); } catch (e) { return false; } })();
    const speichern = knopf("QR-Code speichern", { tid: "tan-bild-speichern", onclick: () => {
      const link = h("a", { href: url, download: name, hidden: true });
      document.body.append(link);
      link.click();
      link.remove();
    } });
    const teilen = knopf("Teilen", { tid: "tan-bild-teilen", hidden: !teilbar, onclick: async () => {
      try { await navigator.share({ files: [datei], title: "TAN-Freigabe" }); }
      catch (e) { if (e && e.name !== "AbortError") melde("fehler", "Teilen ist fehlgeschlagen."); }
    } });
    seite.append(h("figure", { class: "tan-bild-rahmen" }, h("img", { tid: "tan-bild", src: url, alt: "QR-Code bzw. Grafik der TAN-Freigabe",
      class: "tan-bild" })), knopfLeiste(speichern, teilen));
  }
  const eingabe = h("input", { type: "text", tid: "tan-eingabe", autocomplete: "one-time-code", inputmode: "numeric", value: "",
    maxlength: "64", spellcheck: "false" });
  const fehler = h("p", { tid: "tan-fehler", role: "alert", class: "fehler", hidden: true });
  const senden = knopf("TAN senden", { tid: "tan-senden", class: "knopf knopf-haupt" });
  const absenden = async () => {
    const wert = eingabe.value.trim();
    eingabe.value = "";
    fehler.hidden = true;
    if (!wert) return;
    senden.disabled = true;
    try {
      const lauf = await api("POST", `/api/tan-anforderungen/${id}/antwort`, { tan: wert });
      await kontext.neuZeigen();
      const s = tid("seite-tan");
      if (s) s.append(h("p", { tid: "tan-ergebnis", "data-lauf-status": lauf.status }, `Synchronisation: ${LAUFSTATUS[lauf.status] || lauf.status}`));
    } catch (e) {
      if (e.code === "tan_ungueltig" || e.status === 422) { fehler.textContent = e.message || "Die TAN wurde abgelehnt."; fehler.hidden = false; eingabe.focus(); }
      else melde("fehler", e.message);
    } finally { senden.disabled = false; }
  };
  senden.addEventListener("click", absenden);
  eingabe.addEventListener("keydown", (e) => { if (e.key === "Enter") { e.preventDefault(); absenden(); } });
  const abbrechen = knopf("Abbrechen", { tid: "tan-abbrechen", onclick: async (e) => {
    if (!(await bestaetigen("Die TAN-Freigabe abbrechen?", { ja: "Freigabe abbrechen", ausloeser: e.currentTarget }))) return;
    try { await api("POST", `/api/tan-anforderungen/${id}/abbrechen`); await kontext.neuZeigen(); }
    catch (f) { melde("fehler", f.message); }
  } });
  seite.append(feld("TAN", eingabe), fehler, knopfLeiste(senden, abbrechen));
  return { titel: "TAN-Freigabe" };
}

const TANSTATUS = { offen: "offen", beantwortet: "beantwortet", abgelaufen: "abgelaufen", abgebrochen: "abgebrochen" };

// ------------------------------------------------------------------ Postfach (13.10)
const ANMELDESTATUS = { nicht_erforderlich: "keine Anmeldung nötig", fehlt: "nicht angemeldet", angemeldet: "angemeldet",
  abgelaufen: "abgelaufen", widerrufen: "widerrufen" };

export async function postfach(seite, id) {
  const [p, st] = await Promise.all([api("GET", `/api/mail/postfaecher/${id}`), api("GET", `/api/mail/postfaecher/${id}/status`)]);
  kopf(seite, p.adresse);
  const ort = h("div", { "aria-live": "polite" });
  const antwort = h("input", { type: "url", tid: "postfach-antwort-url", maxlength: "8192", autocomplete: "off" });
  seite.append(abschnitt("Status", h("p", { tid: "postfach-status", "data-anmeldung": st.anmeldung }, ANMELDESTATUS[st.anmeldung] || st.anmeldung,
    st.laeuft_ab_am ? ` · läuft ab am ${zeitText(st.laeuft_ab_am)}` : "", ` · ${st.nachrichten} Nachrichten`,
    st.letzter_fehler ? ` · letzter Fehler: ${st.letzter_fehler.meldung || st.letzter_fehler.code}` : "")),
  appPasswortAbschnitt(id, p),
  abschnitt("Anmeldung (OAuth2)", h("p", { class: "klein" }, "Alternative zum App-Passwort; braucht ein eigenes Google-Cloud-Projekt."), knopf("Anmeldung starten", { tid: "postfach-anmelden", onclick: async () => {
    try {
      const s = await api("POST", `/api/mail/postfaecher/${id}/anmeldung`);
      ort.replaceChildren(h("p", null, h("a", { tid: "postfach-autorisierung-link", href: s.autorisierung_url, target: "_blank",
        rel: "noopener noreferrer" }, "Anmeldung beim Mail-Anbieter öffnen"), ` (gültig bis ${zeitText(s.gueltig_bis)})`));
    } catch (e) { melde("fehler", e.message); }
  } }), ort, feld("Umleitungs-URL nach der Zustimmung", antwort),
  knopf("Anmeldung abschließen", { tid: "postfach-abschliessen", onclick: async () => {
    try { await api("POST", "/api/mail/anmeldung/abschluss", { antwort_url: antwort.value.trim() }); antwort.value = ""; melde("erfolg", "Postfach angemeldet."); await oberflaeche.neuLaden(); }
    catch (e) { melde("fehler", e.message); }
  } })),
  loeschenAbschnitt(id, p, st));
  return { titel: p.adresse };
}

// D-244: Postfach löschen. Rückfrage nennt, was entfällt und was bleibt; danach zurück zu den Mail-Einstellungen.
function loeschenAbschnitt(id, p, st) {
  const loeschen = knopf("Postfach löschen …", { tid: "postfach-loeschen", class: "knopf knopf-gefahr", onclick: async (e) => {
    const ausloeser = e.currentTarget;
    const n = st.nachrichten === 1 ? "1 gespeicherte Mail" : `${st.nachrichten} gespeicherte Mails`;
    const ok = await bestaetigen(`„${p.adresse}“ löschen? Es entfallen ${n} und die Anmeldung (App-Passwort bzw. OAuth). `
      + "Dokumente, die schon an Buchungen hängen, und erwartete Zahlungen bleiben. Im Postfach selbst wird nichts gelöscht.",
    { titel: "Postfach löschen", ja: "Löschen", ausloeser });
    if (!ok) return;
    try {
      await aktion(() => api("DELETE", `/api/mail/postfaecher/${id}`), {
        erfolg: "Postfach gelöscht.", danach: () => oberflaeche.gehe("/einstellungen?bereich=mail", true) });
    } catch (f) { /* gemeldet */ }
  } });
  return abschnitt("Postfach löschen", h("p", { class: "klein" },
    "Entfernt das Postfach aus Kontor samt der hier gespeicherten Mails. Lässt sich über „Rückgängig“ zurücknehmen; "
    + "die gespeicherten Mails und die Anmeldung kommen dabei nicht zurück, ein neuer Abruf holt die Mails wieder."),
  h("div", { class: "knopf-leiste" }, loeschen));
}

// D-130: Zugang mit App-Passwort und Ordner (Gmail-Label), nur lesend
function appPasswortAbschnitt(id, p) {
  const ordner = h("input", { tid: "postfach-ordner", value: p.ordner, maxlength: "200" });
  const pw = h("input", { type: "password", tid: "postfach-app-passwort", autocomplete: "off", spellcheck: "false" });
  const ergebnis = h("p", { tid: "postfach-app-ergebnis", role: "status", "aria-live": "polite" });
  const speichern = knopf("Speichern und Verbindung testen", { tid: "postfach-app-speichern", class: "knopf knopf-haupt",
    onclick: async (e) => {
      const knopfEl = e.currentTarget;   // nach dem ersten await ist currentTarget null (D-141)
      const wert = pw.value;
      pw.value = "";
      if (!wert) { melde("fehler", "Bitte das App-Passwort eingeben."); return; }
      knopfEl.disabled = true;
      ergebnis.textContent = "Verbinde mit dem Mailserver …";
      try {
        if (ordner.value.trim() && ordner.value.trim() !== p.ordner) {
          await api("PATCH", `/api/mail/postfaecher/${id}`, { ordner: ordner.value.trim() });
        }
        const r = await api("PUT", `/api/mail/postfaecher/${id}/app-passwort`, { passwort: wert });
        melde("erfolg", `Verbunden: ${r.nachrichten_im_ordner} Nachricht(en) im Ordner „${r.ordner}“.`);
        await oberflaeche.neuLaden();
      } catch (f) { ergebnis.textContent = `Fehler: ${f.message}`; }
      finally { knopfEl.disabled = false; }
    } });
  const entfernen = knopf("App-Passwort entfernen", { tid: "postfach-app-entfernen", onclick: async () => {
    try { await api("DELETE", `/api/mail/postfaecher/${id}/app-passwort`); melde("erfolg", "App-Passwort entfernt."); await oberflaeche.neuLaden(); }
    catch (f) { melde("fehler", f.message); }
  } });
  return abschnitt("Zugang mit App-Passwort (empfohlen für Gmail)",
    h("ol", { class: "klein" },
      h("li", null, "Im Google-Konto die Bestätigung in zwei Schritten einschalten."),
      h("li", null, "Google-Konto → Sicherheit → App-Passwörter: ein Passwort „Kontor“ erzeugen."),
      h("li", null, "In Gmail einen Filter anlegen, der Mails von Amazon und PayPal mit dem Label „Kontor“ versieht."),
      h("li", null, "Hier Label und App-Passwort eintragen. Kontor öffnet nur diesen Ordner und nur lesend.")),
    feld("Ordner bzw. Gmail-Label", ordner), feld("App-Passwort (16 Zeichen, Leerzeichen egal)", pw),
    h("div", { class: "knopf-leiste" }, speichern, entfernen), ergebnis);
}

// ------------------------------------------------------------------ Buchung (Link aus split_abweichung)
export async function buchung(seite, id) {
  const b = await api("GET", `/api/buchungen/${id}?verdacht=ja`);
  kopf(seite, `Buchung vom ${datumText(b.datum)}`);
  const konto = b.splits.map((s) => kontoNach(s.konto_id)).find((k) => k && BESTAND.has(k.art));
  seite.append(abschnitt("Einzelheiten", h("p", null, b.empfaenger ? b.empfaenger.name : "ohne Empfänger", " · ", b.verwendungszweck,
    " · ", STATUS_TEXT[b.status]), h("ul", null, b.splits.map((s) => h("li", null, pfadVon(s.konto_id), " ", betragEl("span", s.betrag),
    s.memo ? ` – ${s.memo}` : ""))), konto ? h("p", null, h("a", { href: `/konten/${b.splits[0] && konto.id}` }, `Im Konto „${konto.name}“ anzeigen`)) : null));
  return { titel: `Buchung vom ${datumText(b.datum)}` };
}

export const _intern = { nachName, neueId };

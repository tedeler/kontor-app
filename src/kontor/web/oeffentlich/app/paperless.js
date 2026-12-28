/* Kontor – Dokumente in Paperless-ngx (Feature „paperless“, D-357, oberflaeche.md 65).
 *
 * Auswahl eines vorhandenen Dokuments aus Paperless für Buchungen, Abschnitt der Einstellungen (Verbindung, Stand der
 * Übertragung) und die Seite /paperless/<id>, auf die der Link in Paperless zeigt. Das Token wird nur gesendet, nie
 * angezeigt. Alle Texte über h()/textContent. */
import { BESTAND, aktion, api, betragEl, datumText, dokumentZiel, h, kontoNach, melde, oberflaeche, zeitText } from "./kern.js";
import { bestaetigen, dialog, feld, imDialog, knopf, knopfLeiste } from "./ui.js";

const dokumente = (n) => (n === 1 ? "1 Dokument" : `${n} Dokumente`);

// ---------------------------------------------------------------- Auswahl für Buchungen

/** Dokument aus Paperless an Buchungen oder eine geplante Zahlung (`dokumentZiel`) hängen – oder nur
 *  merken (`{ merken: (treffer) => … }`); vorschlag = Suchtext, mit dem die Liste beginnt. */
export function paperlessDialog(buchungIds, ausloeser, vorschlag) {
  return dialog("paperless-auswahl-dialog", "Aus Paperless wählen", (inhalt, d) => {
    const suche = h("input", { type: "search", tid: "paperless-suche", placeholder: "Titel oder Inhalt", value: vorschlag || "",
      "aria-label": "Dokumente in Paperless suchen" });
    const liste = h("ul", { class: "mail-auswahl", tid: "paperless-liste", role: "listbox", "aria-label": "Dokumente in Paperless", "data-geladen": "nein" });
    const mehr = knopf("Weitere laden", { tid: "paperless-mehr", class: "knopf knopf-klein", hidden: true });
    const stand = h("p", { class: "klein", role: "status", tid: "paperless-treffer" });
    let nr = 0;
    let seite = 1;
    let gezeigt = 0;
    const waehlen = async (t) => {
      if (buchungIds.merken) { buchungIds.merken(t); d.schliessen(true); return; }   // D-360: erst beim Anlegen verknüpfen
      d.sperren(true);
      try {
        await aktion(() => api("POST", "/api/dokumente/aus-paperless", { paperless_id: t.paperless_id, ...dokumentZiel(buchungIds).koerper }), {
          erfolg: `„${t.titel}“ verknüpft.`, danach: () => d.schliessen(true) });
      } catch (e) {
        d.sperren(false);
        if (d.offen) d.fehler(e.message || String(e));
      }
    };
    const zeile = (t) => {
      const el = h("li", { role: "option", tabindex: "0", tid: `paperless-dokument-${t.paperless_id}`, class: "mail-eintrag" },
        h("div", { class: "mail-betreff" }, t.titel || "(ohne Titel)"),
        h("div", { class: "klein" }, [t.korrespondent, t.datum ? datumText(t.datum) : null].filter(Boolean).join(" · ")));
      el.addEventListener("click", () => waehlen(t));
      el.addEventListener("keydown", (e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); waehlen(t); } });
      return el;
    };
    const laden = async (weiter) => {
      const meine = ++nr;
      seite = weiter ? seite + 1 : 1;
      liste.dataset.geladen = "nein";
      try {
        const r = await api("GET", `/api/paperless/dokumente?suche=${encodeURIComponent(suche.value.trim())}&seite=${seite}`);
        if (meine !== nr) return;
        if (!weiter) { liste.replaceChildren(); gezeigt = 0; }
        liste.append(...r.treffer.map(zeile));
        gezeigt += r.treffer.length;
        if (!gezeigt) liste.replaceChildren(h("li", { class: "leer" }, "Kein passendes Dokument in Paperless."));
        stand.textContent = r.gesamt > gezeigt ? `${gezeigt} von ${r.gesamt} Dokumenten` : dokumente(gezeigt);
        mehr.hidden = r.gesamt <= gezeigt || !r.treffer.length;
        liste.dataset.geladen = "ja";
      } catch (e) {
        if (meine !== nr) return;
        const einrichten = e.code === "paperless_nicht_eingerichtet"
          ? h("p", null, h("a", { href: "/einstellungen?bereich=daten", onclick: () => d.schliessen(null) }, "Paperless einrichten")) : null;
        liste.replaceChildren(h("li", { class: "leer" }, e.message || String(e), einrichten));
        stand.textContent = "";
        mehr.hidden = true;
        liste.dataset.geladen = "ja";
      }
    };
    let warten;
    suche.addEventListener("input", () => { clearTimeout(warten); warten = setTimeout(() => laden(false), 300); });
    mehr.addEventListener("click", () => laden(true));
    inhalt.append(suche, stand, liste, knopfLeiste(mehr, knopf("Abbrechen", { tid: "paperless-abbrechen", onclick: () => d.schliessen(null) })));
    laden(false).then(() => {   // Vorschlag ohne Treffer: die neuesten Dokumente zeigen
      if (vorschlag && !gezeigt && suche.value === vorschlag && d.offen) { suche.value = ""; laden(false); }
    });
  }, { schliessenKnopf: "paperless-schliessen", klasse: "dialog-breit", ausloeser });
}

// ---------------------------------------------------------------- Seite /paperless/<id> (Link aus Paperless)

export async function paperlessSeite(seite, id) {
  const ziel = await api("GET", `/api/paperless/dokumente/${id}`).catch((e) => { if (e.status === 404) return null; throw e; });
  seite.append(h("div", { class: "seiten-kopf" }, h("h1", null, ziel ? ziel.dateiname : "Dokument aus Paperless")));
  if (!ziel) {
    seite.append(h("p", { class: "leer", tid: "paperless-ohne-buchung" }, "Dieses Dokument hängt an keiner Buchung."));
    return { titel: "Dokument aus Paperless" };
  }
  const buchungen = await Promise.all(ziel.buchung_ids.map((b) => api("GET", `/api/buchungen/${b}`)));
  // D-360: hängt (noch) nur an geplanten Zahlungen, etwa der Antrag an einer Erstattung
  const erwartungen = await Promise.all((ziel.erwartung_ids || []).map((e) => api("GET", `/api/erwartungen/${e}`)));
  if (erwartungen.length) {
    seite.append(h("section", { class: "karte" }, h("h3", null, erwartungen.length === 1 ? "Geplante Zahlung" : `${erwartungen.length} geplante Zahlungen`),
      h("ul", { class: "betrachter-buchungen-liste" }, erwartungen.map((e) => h("li", null, h("a", { href: `/erwartet?id=${e.id}`, tid: `paperless-zur-erwartung-${e.id}` },
        e.haendler, " · ", betragEl("span", e.vorzeichen_betrag)))))));
  }
  if (!buchungen.length) return { titel: ziel.dateiname };
  const konto = (b) => (b.splits.find((s) => { const k = kontoNach(s.konto_id); return k && BESTAND.has(k.art); }) || b.splits[0]).konto_id;
  const adresse = (b) => `/konten/${konto(b)}?buchung=${b.id}`;
  seite.append(h("section", { class: "karte" }, h("h3", null, buchungen.length === 1 ? "Buchung" : `${buchungen.length} Buchungen`),
    h("ul", { class: "betrachter-buchungen-liste" }, buchungen.map((b) => h("li", null, h("a", { href: adresse(b), tid: `paperless-zur-buchung-${b.id}` },
      datumText(b.datum), " · ", b.empfaenger ? b.empfaenger.name : (b.verwendungszweck || "ohne Empfänger"), " · ", betragEl("span", b.betrag)))))));
  if (buchungen.length === 1) setTimeout(() => { if (seite.isConnected) oberflaeche.zurBuchung(konto(buchungen[0]), buchungen[0].id); }, 0);
  return { titel: ziel.dateiname };
}

// ---------------------------------------------------------------- Einstellungen

export function paperlessStand(p) {
  const s = p.stand;
  if (!p.eingerichtet) {
    return { zustand: "offen", text: s.ausstehend ? `Nicht eingerichtet. ${dokumente(s.ausstehend)} ${s.ausstehend === 1 ? "liegt" : "liegen"} noch in Kontor.`
      : "Nicht eingerichtet." };
  }
  if (s.fehler) return { zustand: "fehler", text: `${s.fehler.text} Seit ${zeitText(s.fehler.seit)}.` };
  if (s.abgelehnt.length) return { zustand: "fehler", text: `${dokumente(s.abgelehnt.length)} nicht übertragen.` };
  if (s.ausstehend) return { zustand: "offen", text: `${dokumente(s.ausstehend)} ${s.ausstehend === 1 ? "wird" : "werden"} übertragen.` };
  return { zustand: "ok", text: `${dokumente(s.verweise)} verknüpft, nichts ausstehend.` };
}

/** Abschnitt „Dokumente in Paperless“ (Bereich „Daten und Sicherung“). */
export function paperlessAbschnitt(p) {
  const el = h("section", { class: "karte", "data-einstellung": "paperless", tid: "paperless" });
  const zeichnen = (neu) => {
    const st = paperlessStand(neu);
    el.dataset.zustand = st.zustand;
    const jetzt = knopf("Jetzt übertragen", { tid: "paperless-abgleich", onclick: async () => {
      jetzt.disabled = true;
      try { zeichnen(await api("POST", "/api/paperless/abgleich")); } catch (e) { melde("fehler", e.message); jetzt.disabled = false; }
    } });
    // replaceChildren schreibt null als Wort „null“: leere Teile vorher aussortieren
    el.replaceChildren(...[h("h3", null, "Dokumente in Paperless"),
      h("p", null, "Belege liegen in Paperless-ngx, Kontor verweist darauf. Was du in Kontor anhängst, wird dorthin übertragen; "
        + "in Paperless steht am Dokument der Link zur Buchung."),
      h("p", { class: st.zustand === "fehler" ? "fehler" : null, role: st.zustand === "fehler" ? "alert" : null, tid: "paperless-stand" }, st.text),
      neu.stand.abgelehnt.length ? h("ul", { tid: "paperless-abgelehnt" }, neu.stand.abgelehnt.map((x) => h("li", null, `„${x.dateiname}“: ${x.text}`))) : null,
      knopfLeiste(knopf(neu.eingerichtet ? "Einstellungen …" : "Paperless einrichten …", { tid: "paperless-einrichten",
        onclick: (e) => einrichtenDialog(neu, e.currentTarget, async () => zeichnen(await api("GET", "/api/paperless"))) }),
      neu.eingerichtet ? jetzt : null)].filter(Boolean));
  };
  zeichnen(p);
  return el;
}

function einrichtenDialog(p, ausloeser, neuLaden) {
  return dialog("paperless-dialog", "Paperless einrichten", (inhalt, d) => {
    const eingabe = (tid, wert, platzhalter) => h("input", { type: "url", tid, value: wert || "", placeholder: platzhalter, autocomplete: "off", spellcheck: "false" });
    const url = eingabe("paperless-url", p.url, "");
    const token = h("input", { type: "password", tid: "paperless-token", autocomplete: "new-password",
      placeholder: p.token_gesetzt ? "gespeichert – leer lassen, um es zu behalten" : "" });
    const kontorUrl = eingabe("paperless-kontor-url", p.kontor_url || location.origin, "");
    const linkUrl = eingabe("paperless-link-url", p.link_url, "wie oben");
    const name = h("input", { type: "text", tid: "paperless-feld", value: p.feld, maxlength: "100" });
    const ausgabe = h("div", { "aria-live": "polite", tid: "paperless-pruefung" });
    const koerper = () => ({ url: url.value.trim(), token: token.value.trim() || null, kontor_url: kontorUrl.value.trim() || null,
      link_url: linkUrl.value.trim() || null, feld: name.value.trim() || null });
    const pruefen = knopf("Verbindung prüfen", { tid: "paperless-pruefen", onclick: () => imDialog(d, pruefen, async () => {
      const r = await api("POST", "/api/paperless/pruefen", koerper());
      ausgabe.replaceChildren(r.ok ? h("p", { class: "erfolg", "data-ok": "ja" }, "Verbindung in Ordnung.")
        : h("p", { class: "fehler", role: "alert", "data-ok": "nein" }, r.fehler.text));
    }) });
    const speichern = knopf("Speichern", { tid: "paperless-speichern", class: "knopf knopf-haupt", onclick: () => imDialog(d, speichern, async () => {
      const n = p.eingerichtet ? 0 : p.stand.ausstehend;
      if (n && !(await bestaetigen(`${dokumente(n)} aus Kontor ${n === 1 ? "wird" : "werden"} nach Paperless übertragen. Kontor behält danach nur den `
        + "Verweis; der Inhalt liegt dann nur noch in Paperless.", { ja: "Speichern und übertragen", ausloeser: speichern }))) return;
      await api("PUT", "/api/paperless", koerper());
      d.schliessen(true);
      melde("erfolg", "Paperless ist eingerichtet.");
      await neuLaden();
    }) });
    const entfernen = p.eingerichtet ? knopf("Verbindung entfernen", { tid: "paperless-entfernen", class: "knopf knopf-gefahr", onclick: async (e) => {
      if (!(await bestaetigen("Verweise bleiben, lassen sich aber ohne Verbindung nicht öffnen. In Paperless ändert sich nichts.",
        { ja: "Verbindung entfernen", ausloeser: e.currentTarget }))) return;
      await imDialog(d, entfernen, async () => { await api("DELETE", "/api/paperless"); d.schliessen(true); await neuLaden(); });
    } }) : null;
    inhalt.append(...[feld("Adresse von Paperless", url, "So, wie der Kontor-Server Paperless erreicht: mit http:// oder https:// und Port."),
      feld("API-Token", token, "In Paperless unter „Mein Profil“. Am besten von einem eigenen Benutzer, der Dokumente und "
        + "benutzerdefinierte Felder ansehen, hinzufügen und ändern darf."),
      feld("Adresse von Kontor", kontorUrl, "Steht in den Links, die Paperless zeigt."),
      h("details", null, h("summary", null, "Erweitert"),
        feld("Adresse von Paperless im Browser", linkUrl, "Nur, wenn sie von der Adresse oben abweicht."),
        feld("Feld in Paperless", name, "Benutzerdefiniertes Feld vom Typ URL; Kontor legt es bei Bedarf an.")),
      ausgabe, knopfLeiste(speichern, pruefen, entfernen, knopf("Abbrechen", { onclick: () => d.schliessen(null) }))]);
  }, { ausloeser, klasse: "dialog-breit" });
}

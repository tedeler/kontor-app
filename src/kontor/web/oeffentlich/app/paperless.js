/* Kontor – Dokumente in Paperless-ngx (Feature „paperless“, D-357, oberflaeche.md 65).
 *
 * Auswahl eines vorhandenen Dokuments aus Paperless für Buchungen, Abschnitt der Einstellungen (Verbindung, Stand der
 * Übertragung) und die Seite /paperless/<id>, auf die der Link in Paperless zeigt. Das Token wird nur gesendet, nie
 * angezeigt. Alle Texte über h()/textContent. */
import { BESTAND, aktion, api, betragEl, datumText, dokumentZiel, h, kontoNach, melde, oberflaeche, zeitText } from "./kern.js";
import { bestaetigen, dialog, feld, imDialog, knopf, knopfLeiste, trefferPfeile } from "./ui.js";
import { regelwerkDialog } from "./belegregeln.js";

const dokumente = (n) => (n === 1 ? "1 Dokument" : `${n} Dokumente`);

// ---------------------------------------------------------------- Auswahl für Buchungen

const GRUENDE = { betrag: "Betrag passt", empfaenger: "Empfänger passt" };

/** Dokument aus Paperless an Buchungen oder eine geplante Zahlung (`dokumentZiel`) hängen – oder nur
 *  merken (`{ merken: (treffer) => … }`). Für eine einzelne Buchung stehen passende Dokumente oben (D-368); sonst beginnt die
 *  Liste mit `vorschlag` als Suchtext. */
export function paperlessDialog(buchungIds, ausloeser, vorschlag) {
  const buchung = Array.isArray(buchungIds) && buchungIds.length === 1 ? buchungIds[0] : null;
  const anfang = buchung === null ? vorschlag || "" : "";
  return dialog("paperless-auswahl-dialog", "Aus Paperless wählen", (inhalt, d) => {
    const suche = h("input", { type: "search", tid: "paperless-suche", placeholder: "Titel, Inhalt, Nummer oder Link", value: anfang,
      "aria-label": "Dokumente in Paperless suchen", "aria-describedby": "paperless-suche-hinweis", autocomplete: "off" });
    const dort = h("a", { class: "knopf", target: "_blank", rel: "noopener", tid: "paperless-dort-suchen", hidden: true });
    const passend = h("section", { tid: "paperless-vorschlaege", hidden: true, "aria-labelledby": "paperless-vorschlaege-titel" });
    const titel = h("h3", { class: "klein" }, "Neueste Dokumente");
    const liste = h("ul", { class: "paperless-auswahl", tid: "paperless-liste", "aria-label": "Dokumente in Paperless", "data-geladen": "nein" });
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
    // Kennungen der Vorschläge tragen einen Zusatz: Dasselbe Dokument kann darunter noch einmal in der Liste stehen
    const zeile = (t, zusatz) => {
      const bild = h("img", { src: `/api/paperless/dokumente/${t.paperless_id}/bild`, alt: "", loading: "lazy", class: "paperless-bild" });
      bild.addEventListener("error", () => { bild.classList.add("fehlt"); bild.removeAttribute("src"); });
      const angaben = [t.korrespondent, t.datum ? datumText(t.datum) : null, `Nr. ${t.paperless_id}`,
        t.buchungen ? `hängt an ${t.buchungen === 1 ? "1 Buchung" : `${t.buchungen} Buchungen`}` : null].filter(Boolean).join(" · ");
      return h("li", { class: "paperless-eintrag" },
        h("button", { type: "button", tid: `paperless-${zusatz || ""}dokument-${t.paperless_id}`, class: "paperless-waehlen", onclick: () => waehlen(t) }, bild,
          h("span", { class: "paperless-angaben" }, h("span", { class: "mail-betreff" }, t.titel || "(ohne Titel)"), h("span", { class: "klein" }, angaben),
            (t.gruende || []).length ? h("span", { class: "paperless-gruende" }, t.gruende.map((g) => h("span", { class: "paperless-grund" }, GRUENDE[g]))) : null)),
        h("a", { class: "knopf knopf-klein", href: t.adresse, target: "_blank", rel: "noopener", tid: `paperless-${zusatz || ""}ansehen-${t.paperless_id}`,
          "aria-label": `„${t.titel || "ohne Titel"}“ in Paperless ansehen` }, "Ansehen"));
    };
    const laden = async (weiter) => {
      const meine = ++nr;
      const text = suche.value.trim();
      seite = weiter ? seite + 1 : 1;
      liste.dataset.geladen = "nein";
      try {
        const r = await api("GET", `/api/paperless/dokumente?suche=${encodeURIComponent(text)}&seite=${seite}`);
        if (meine !== nr) return;
        if (!weiter) { liste.replaceChildren(); gezeigt = 0; }
        liste.append(...r.treffer.map((t) => zeile(t)));
        gezeigt += r.treffer.length;
        titel.textContent = text ? "Treffer" : "Neueste Dokumente";
        passend.hidden = !!text || !passend.childElementCount;
        dort.href = r.adresse;
        dort.textContent = text ? "In Paperless suchen" : "Paperless öffnen";
        dort.hidden = false;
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
    let lauf;
    const suchen = () => { clearTimeout(warten); warten = null; lauf = laden(false); return lauf; };
    suche.addEventListener("input", () => { clearTimeout(warten); warten = setTimeout(suchen, 300); });
    trefferPfeile(inhalt, suche, ".paperless-waehlen", () => (warten ? suchen() : lauf));
    mehr.addEventListener("click", () => laden(true));
    inhalt.append(h("div", { class: "paperless-suchzeile" }, suche, dort),
      h("p", { class: "klein", id: "paperless-suche-hinweis" }, "In Paperless gefunden? Füge die Adresse oder Nummer des Dokuments hier ein."),
      passend, titel, stand, liste, knopfLeiste(mehr, knopf("Abbrechen", { tid: "paperless-abbrechen", onclick: () => d.schliessen(null) })));
    suchen().then(() => {   // Vorschlag ohne Treffer: die neuesten Dokumente zeigen
      if (anfang && !gezeigt && suche.value === anfang && d.offen) { suche.value = ""; suchen(); }
    });
    if (buchung !== null) {
      api("GET", `/api/paperless/vorschlaege?buchung_id=${buchung}`).then((r) => {
        if (!r.treffer.length) return;
        passend.append(h("h3", { class: "klein", id: "paperless-vorschlaege-titel" }, "Passt zur Buchung"),
          h("ul", { class: "paperless-auswahl" }, r.treffer.map((t) => zeile(t, "vorschlag-"))));
        passend.hidden = !!suche.value.trim();
      }).catch(() => {});   // Beiwerk; einen Fehler der Verbindung zeigt schon die Liste
    }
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
  if (s.links.fehler.length) return { zustand: "fehler", text: `${dokumente(s.links.fehler.length)} in Paperless ohne aktuellen Link zu Kontor.` };
  if (s.ausstehend) return { zustand: "offen", text: `${dokumente(s.ausstehend)} ${s.ausstehend === 1 ? "wird" : "werden"} übertragen.` };
  if (s.links.gesetzt < s.links.gesamt) return { zustand: "offen", text: `Links in Paperless werden gesetzt: ${s.links.gesetzt} von ${s.links.gesamt}.` };
  return { zustand: "ok", text: `${dokumente(s.verweise)} verknüpft, alle mit Link zurück zu Kontor.` };
}

/** D-368: Kontor ist unter einer anderen Adresse geöffnet, als die Links in Paperless nennen – etwa nach einem Umzug des
 *  Servers. Ein Knopf stellt alle um; von selbst nicht, denn es kann auch nur ein zweiter Weg zu demselben Server sein. */
function umzugHinweis(p, zeichnen) {
  const hier = location.origin;
  if (!p.eingerichtet || p.kontor_url === hier || /^(localhost|127\.|\[::1\])/.test(location.hostname)) return null;
  const n = p.stand.links.gesamt;
  const um = knopf("Links auf diese Adresse umstellen", { tid: "paperless-umstellen", class: "knopf knopf-haupt", onclick: async () => {
    um.disabled = true;
    try {
      zeichnen(await api("PUT", "/api/paperless", { url: p.url, link_url: p.link_url, feld: p.feld, kontor_url: hier }));
      melde("erfolg", n ? `${n === 1 ? "Der Link wird" : `${n} Links werden`} umgestellt.` : "Adresse gespeichert.");
    } catch (e) { melde("fehler", e.message); um.disabled = false; }
  } });
  return h("div", { tid: "paperless-umzug" }, h("p", null, "Die Links in Paperless führen zu ", h("strong", null, p.kontor_url),
    ". Du hast Kontor gerade unter ", h("strong", null, hier), " geöffnet."), um);
}

/** Abschnitt „Dokumente in Paperless“ (Bereich „Daten und Sicherung“). */
export function paperlessAbschnitt(p) {
  const el = h("section", { class: "karte", "data-einstellung": "paperless", tid: "paperless" });
  let uhr;
  const zeichnen = (neu) => {
    const st = paperlessStand(neu);
    el.dataset.zustand = st.zustand;
    clearTimeout(uhr);
    if (st.zustand === "offen" && neu.eingerichtet) {   // Fortschritt zeigen, solange der Abschnitt zu sehen ist
      uhr = setTimeout(async () => {
        if (!el.isConnected) return;
        try { const frisch = await api("GET", "/api/paperless"); if (el.isConnected) zeichnen(frisch); } catch { /* nächstes Öffnen */ }
      }, 2000);
    }
    const jetzt = knopf("Jetzt abgleichen", { tid: "paperless-abgleich", onclick: async () => {
      jetzt.disabled = true;
      try { zeichnen(await api("POST", "/api/paperless/abgleich")); } catch (e) { melde("fehler", e.message); jetzt.disabled = false; }
    } });
    // replaceChildren schreibt null als Wort „null“: leere Teile vorher aussortieren
    el.replaceChildren(...[h("h3", null, "Dokumente in Paperless"),
      h("p", null, "Belege liegen in Paperless-ngx, Kontor verweist darauf. Was du in Kontor anhängst, wird dorthin übertragen; "
        + "in Paperless steht am Dokument unter „Details“ im Feld ", h("strong", null, `„${neu.feld}“`), " der Link zur Buchung."),
      h("p", { class: st.zustand === "fehler" ? "fehler" : null, role: st.zustand === "fehler" ? "alert" : null, tid: "paperless-stand" }, st.text),
      neu.stand.abgelehnt.length ? h("ul", { tid: "paperless-abgelehnt" }, neu.stand.abgelehnt.map((x) => h("li", null, `„${x.dateiname}“: ${x.text}`))) : null,
      neu.stand.links.fehler.length ? h("ul", { tid: "paperless-links-fehler" }, neu.stand.links.fehler.map((x) => h("li", null, `„${x.dateiname}“ (Nr. ${x.paperless_id}): ${x.text}`))) : null,
      umzugHinweis(neu, zeichnen),
      knopfLeiste(knopf(neu.eingerichtet ? "Einstellungen …" : "Paperless einrichten …", { tid: "paperless-einrichten",
        onclick: (e) => einrichtenDialog(neu, e.currentTarget, async () => zeichnen(await api("GET", "/api/paperless"))) }),
      neu.eingerichtet ? jetzt : null,
      neu.eingerichtet ? knopf("Regelwerk …", { tid: "paperless-regelwerk", onclick: (e) => regelwerkDialog(e.currentTarget) }) : null,   // D-380
      neu.eingerichtet ? h("a", { class: "knopf", href: `${neu.link_url || neu.url}/dashboard`, target: "_blank", rel: "noopener", tid: "paperless-oeffnen" }, "Paperless öffnen") : null)].filter(Boolean));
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
      feld("Adresse von Kontor", kontorUrl, "Steht in den Links, die Paperless zeigt. Nach einer Änderung stellt Kontor alle vorhandenen Links um."),
      h("details", null, h("summary", null, "Erweitert"),
        feld("Adresse von Paperless im Browser", linkUrl, "Nur, wenn sie von der Adresse oben abweicht."),
        feld("Feld in Paperless", name, "Benutzerdefiniertes Feld vom Typ URL; Kontor legt es bei Bedarf an.")),
      ausgabe, knopfLeiste(speichern, pruefen, entfernen, knopf("Abbrechen", { onclick: () => d.schliessen(null) }))]);
  }, { ausloeser, klasse: "dialog-breit" });
}

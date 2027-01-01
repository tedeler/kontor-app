/* Kontor – Einstieg der Oberfläche: Router (History API), Grundgerüst, Tastaturkürzel, Befehlspalette, Design,
 * mobiles Menü, Synchronisation mit PIN-Dialog, Service Worker und Offline-Hinweis (oberflaeche.md 1–4, 11, 12,
 * 15.4, 16–19). */
import { paperlessSeite } from "./paperless.js";
import { paypalSeite } from "./paypal.js";
import { kontoumsaetzeSeite } from "./kontoumsaetze.js";
import {
  ApiFehler, BESTAND, aktion, anmeldung, anmeldungLaden, api, beiOffline, betragEl, datumText, dialogOffen, ebeneOeffnen, ebeneSchliessen, ebenen,
  fehlerMelden, geschuetzteFlaeche, h, istDatenschutz, istTexteingabe, kontoNach, melde, nachName, neueId, oberflaeche, obersteEbene, passt, PERSONEN, personFarbe, personenLaden,
  personLesen, personLoeschen, personSchreiben, rueckgaengig, serverKontakt, stamm,
  mitMail, stammLaden, stapelAnzeigen, tid, wiederholen,
} from "./kern.js";
import { bestaetigen, dialog, feld, fokusFalle, imDialog, knopf, knopfLeiste, zuordnungDialog } from "./ui.js";
import { kontoKuerzel, kontoSeite, layoutZuruecksetzen } from "./konto.js";
import * as S from "./seiten.js";
import { einstellungen } from "./einstellungen.js";
import { erwartetSeite } from "./erwartet.js";
import { mailSeite } from "./mail.js";
import { BERICHTSARTEN, berichteSeite } from "./berichte.js";
import { lernmodellSeite } from "./lernmodell.js";
import { sicherungSeite } from "./sicherung.js";
import { Tabs } from "./tabs.js";

const app = tid("app");
const haupt = tid("hauptbereich");
const navigation = tid("navigation");
const menueKnopf = tid("menue-knopf");

// ------------------------------------------------------------------ Design (17)
const THEMA_SCHLUESSEL = "kontor.thema";
const dunkelAbfrage = window.matchMedia("(prefers-color-scheme: dark)");
const thema = {
  lesen() {
    let t = null;
    try { t = localStorage.getItem(THEMA_SCHLUESSEL); } catch (e) { /* Speicher nicht verfügbar: Vorgabe */ }
    return ["system", "hell", "dunkel"].includes(t) ? t : "system";
  },
  setzen(t) {
    try {
      if (t === "system") localStorage.removeItem(THEMA_SCHLUESSEL);
      else localStorage.setItem(THEMA_SCHLUESSEL, t);
    } catch (e) { /* Speicher nicht verfügbar: gilt nur in diesem Fenster */ }
    thema.anwenden();
    const sel = tid("einstellung-thema");
    if (sel) sel.value = t;
  },
  anwenden() {
    const t = thema.lesen();
    const wirksam = t === "system" ? (dunkelAbfrage.matches ? "dunkel" : "hell") : t;
    document.documentElement.dataset.thema = wirksam;
  },
};
thema.anwenden();
dunkelAbfrage.addEventListener("change", () => thema.anwenden());

// ------------------------------------------------------------------ Layout (16.1)
const mobilAbfrage = window.matchMedia("(max-width: 767.98px)");
const istMobil = () => mobilAbfrage.matches;
oberflaeche.istMobil = istMobil;

function layoutSetzen() {
  app.dataset.layout = istMobil() ? "mobil" : "desktop";
  menueSchliessen(false);
  if (!istMobil()) { tabsListe(false); sucheMobil(false); }
  if (aktuell && aktuell.seite && aktuell.seite.layoutGeaendert) aktuell.seite.layoutGeaendert();
}
mobilAbfrage.addEventListener("change", layoutSetzen);
app.dataset.layout = istMobil() ? "mobil" : "desktop";

// ------------------------------------------------------------------ Mobiles Menü (16.2)
const hintergrund = tid("menue-hintergrund");
let menueEbene = null;

function menueOeffnen() {
  if (menueEbene) return;
  app.classList.add("menue-offen");
  hintergrund.hidden = false;
  menueKnopf.setAttribute("aria-expanded", "true");
  menueKnopf.setAttribute("aria-label", "Navigation ausblenden");
  menueEbene = ebeneOeffnen({ art: "menue-mobil", escape: () => menueSchliessen(true),
    tab: (e) => fokusFalle(navigation, e) });
  const erster = navigation.querySelector("a");
  if (erster) erster.focus();
}

function menueSchliessen(fokusZurueck) {
  if (!menueEbene) return;
  ebeneSchliessen(menueEbene);
  menueEbene = null;
  app.classList.remove("menue-offen");
  hintergrund.hidden = true;
  menueKnopf.setAttribute("aria-expanded", "false");
  menueKnopf.setAttribute("aria-label", "Navigation einblenden");
  if (fokusZurueck) menueKnopf.focus();
}

menueKnopf.addEventListener("click", () => (menueEbene ? menueSchliessen(true) : menueOeffnen()));

// ------------------------------------------------------------------ Über Kontor (D-105)
const versionKnopf = tid("version-knopf");

async function ueberOeffnen() {
  menueSchliessen(false);
  let info;
  try { info = await api("GET", "/api/version"); } catch (e) { behandeln(e); return; }
  const zeile = (testid, titel, wert) => h("tr", null, h("th", { scope: "row" }, titel), h("td", { tid: testid }, wert));
  const build = info.entwicklungsstand ? "Entwicklungsstand (nicht über die Release-CI gebaut)"
    : [info.build_datum, info.commit].filter(Boolean).join(" · ") || "–";
  dialog("ueber-dialog", `Über ${info.name}`, (inhalt, d) => {
    inhalt.append(
      h("p", { class: "ueber-version" }, h("strong", { tid: "ueber-version" }, `Version ${info.version}`)),
      h("table", { class: "ueber-tabelle" }, h("tbody", null,
        zeile("ueber-build", "Build", build),
        zweigZeile(),
        zeile("ueber-modus", "Modus", info.modus === "mock" ? "Mock-Modus" : "Echtbetrieb"),
        zeile("ueber-python", "Python", info.python),
        zeile("ueber-datenbank", "Datenbank", info.datenbank),
        zeile("ueber-schema", "Schemaversion", `Datenbank ${info.datenbank_schema} · Sicherung ${info.sicherung_schema}`),
        h("tr", null, h("th", { scope: "row" }, "Quellcode"), h("td", null, h("a", { tid: "ueber-repository",
          href: info.repository, target: "_blank", rel: "noopener noreferrer" }, info.repository))))),
      updateBereich(d, info),
      knopfLeiste(knopf("Schließen", { tid: "ueber-schliessen", onclick: () => d.schliessen(null) })));
  }, { ausloeser: istMobil() ? menueKnopf : versionKnopf, schliessenKnopf: "ueber-x", fokus: (box) => box.querySelector("[data-testid=ueber-schliessen]") });
}
versionKnopf.addEventListener("click", ueberOeffnen);

/** D-178: Entwicklungsstand außerhalb von main – Branch mit Link (vom Server in den Fuß geschrieben). */
function zweigZeile() {
  const link = tid("zweig-link");
  if (!link) return null;
  return h("tr", null, h("th", { scope: "row" }, "Branch"), h("td", { tid: "ueber-zweig" },
    h("a", { href: link.href, target: "_blank", rel: "noopener noreferrer" }, link.dataset.zweig)));
}

// ------------------------------------------------------------------ Aktualisierung (D-107)
const UPDATE_ABFRAGE_MS = 5 * 60 * 1000;
let gemeldeteVersion = null;

/** D-365: Kontor hat sich im Hintergrund aktualisiert; diese Seite stammt noch von der alten Version. Nicht von selbst neu
 *  laden, sonst ginge eine angefangene Eingabe verloren. */
function neuLadenAnbieten(st) {
  const geladen = versionKnopf.dataset.version;
  if (!st || !geladen || geladen === st.version || gemeldeteVersion === st.version) return;
  gemeldeteVersion = st.version;
  melde("hinweis", `Kontor wurde auf Version ${st.version} aktualisiert.`,
    { bleibt: true, knopf: { tid: "meldung-neu-laden", text: "Neu laden", tun: () => location.reload() } });
}

/** Punkt am Versionsknopf (und mobil am Menüknopf), wenn eine neuere Version verfügbar ist. */
function updateAnzeigen(st) {
  const neu = !!(st && st.verfuegbar);
  for (const el of [versionKnopf, menueKnopf]) {
    if (!el) continue;
    if (neu) el.dataset.update = "verfuegbar"; else delete el.dataset.update;
  }
  versionKnopf.title = neu ? `Über Kontor – Version ${st.neueste_version} ist verfügbar` : "Über Kontor";
}

async function updateLaden() {
  try { const st = await api("GET", "/api/update"); updateAnzeigen(st); neuLadenAnbieten(st); return st; } catch (e) { return null; }
}

function zeitText(iso) {
  if (!iso) return "";
  const d = new Date(iso);
  return Number.isNaN(d.getTime()) ? iso : d.toLocaleString("de-DE", { dateStyle: "short", timeStyle: "short" });
}

/** Abschnitt „Aktualisierung“ im About-Dialog: Stand, „Jetzt prüfen“, „Aktualisieren“. */
function updateBereich(d, info) {
  const status = h("p", { tid: "ueber-update-status", "aria-live": "polite" }, "Suche nach Aktualisierungen …");
  const ergebnis = h("p", { tid: "ueber-update-ergebnis", class: "hinweis", hidden: true });
  const pruefen = knopf("Jetzt prüfen", { tid: "ueber-update-pruefen" });
  const installieren = knopf("Aktualisieren", { tid: "ueber-update-installieren", class: "knopf knopf-haupt", hidden: true });
  const bereich = h("section", { class: "ueber-update", tid: "ueber-update", "aria-label": "Aktualisierung" },
    h("h3", null, "Aktualisierung"), status, ergebnis, knopfLeiste(installieren, pruefen));
  if (info.modus === "mock") {
    status.textContent = "Im Mock-Modus wird nicht nach Aktualisierungen gesucht.";
    pruefen.hidden = true;
    return bereich;
  }
  let stand = null;
  const zeigen = (st) => {
    stand = st;
    updateAnzeigen(st);
    bereich.dataset.verfuegbar = st.verfuegbar ? "ja" : "nein";
    let text;
    if (st.laeuft) text = "Die Aktualisierung läuft. Kontor startet danach neu.";
    else if (st.verfuegbar) text = `Version ${st.neueste_version} ist verfügbar (installiert: ${st.version}).`;
    else if (st.fehler) text = `Suche fehlgeschlagen: ${st.fehler}`;
    else if (st.neueste_version) text = `Kontor ist auf dem neuesten Stand (${st.version}).`;
    else text = "Noch nicht nach Aktualisierungen gesucht.";
    if (st.geprueft_um && !st.laeuft) text += ` Zuletzt geprüft: ${zeitText(st.geprueft_um)}.`;
    if (!st.automatisch && !st.laeuft) text += " Automatische Suche abgeschaltet.";
    if (st.installiert_automatisch && !st.laeuft) text += ` Neue Versionen installiert Kontor selbst (Suche alle ${st.intervall_minuten} Minuten).`;
    if (st.verfuegbar && !st.eingerichtet) text += " Der Update-Dienst ist nicht eingerichtet (siehe README).";
    status.textContent = text;
    if (st.verfuegbar && st.release_url) {
      status.append(" ", h("a", { href: st.release_url, target: "_blank", rel: "noopener noreferrer",
        tid: "ueber-update-notizen" }, "Versionshinweise"));
    }
    const e = st.letztes_ergebnis;
    ergebnis.hidden = !e;
    if (e) {
      ergebnis.dataset.erfolg = e.erfolg ? "ja" : "nein";
      ergebnis.textContent = `Letzte Aktualisierung${e.zeit ? ` (${zeitText(e.zeit)})` : ""}: ${e.meldung}`;
    }
    installieren.hidden = !st.installierbar;
    installieren.textContent = st.installierbar ? `Auf ${st.neueste_version} aktualisieren` : "Aktualisieren";
    pruefen.disabled = st.laeuft;
  };
  pruefen.addEventListener("click", () => imDialog(d, pruefen, async () => {
    status.textContent = "Suche nach Aktualisierungen …";
    zeigen(await api("POST", "/api/update/pruefen", {}));
  }));
  installieren.addEventListener("click", async () => {
    if (!stand || !stand.installierbar) return;
    const ziel = stand.neueste_version;
    const ok = await bestaetigen(`Kontor auf Version ${ziel} aktualisieren? Vorher wird eine Datensicherung angelegt; `
      + "danach startet Kontor neu und ist kurz nicht erreichbar.", { ja: "Aktualisieren", ausloeser: installieren });
    if (!ok) return;
    await imDialog(d, installieren, async () => {
      zeigen(await api("POST", "/api/update/installieren", { version: ziel }));
      warteAufNeustart(ziel, status);
    });
  });
  updateLaden().then((st) => { if (st && d.offen) zeigen(st); });
  return bereich;
}

/** Nach dem Auftrag: /api/version abfragen, bis die neue Version antwortet, dann die Seite neu laden. */
function warteAufNeustart(ziel, status) {
  const ende = Date.now() + 20 * 60 * 1000;
  const runde = async () => {
    if (Date.now() > ende) { melde("fehler", "Die Aktualisierung dauert ungewöhnlich lange. Siehe journalctl -u kontor-update."); return; }
    try {
      const v = await api("GET", "/api/version");
      if (v.version === ziel) { location.reload(); return; }
      const st = await api("GET", "/api/update");
      if (!st.laeuft && st.letztes_ergebnis && !st.letztes_ergebnis.erfolg) {
        if (status.isConnected) status.textContent = `Aktualisierung fehlgeschlagen: ${st.letztes_ergebnis.meldung}`;
        melde("fehler", `Aktualisierung fehlgeschlagen: ${st.letztes_ergebnis.meldung}`);
        return;
      }
    } catch (e) { /* Kontor startet gerade neu */ }
    setTimeout(runde, 3000);
  };
  setTimeout(runde, 3000);
}
updateLaden();
setInterval(updateLaden, UPDATE_ABFRAGE_MS);
hintergrund.addEventListener("click", () => menueSchliessen(true));

// ------------------------------------------------------------------ Routen (3)
const ROUTEN = [
  [/^\/$/, "uebersicht", "uebersicht", S.uebersicht],
  [/^\/konten$/, "konten", "konten", S.konten],
  [/^\/konten\/(\d+)$/, "konto", "konten", (seite, id, suche) => kontoSeite(seite, id, suche)],
  [/^\/kategorien$/, "kategorien", "kategorien", S.kategorienSeite],
  [/^\/tags$/, "tags", "tags", S.tagsSeite],
  [/^\/konfiguration$/, "konfiguration", "konfiguration", S.konfigurationSeite],
  [/^\/erwartet$/, "erwartet", "erwartet", erwartetSeite],
  [/^\/mail$/, "mail", "mail", mailSeite],
  [/^\/kredite$/, "kredite", "kredite", S.kredite],
  [/^\/kredite\/(\d+)$/, "kredit", "kredite", S.kredit],
  [/^\/berichte$/, "berichte", "berichte", berichteSeite],
  // frühere Adresse des Monatsberichts (D-206): führt auf die Berichtswahl
  [/^\/berichte\/monat$/, "berichte", "berichte", (el, _p, suche) => {
    history.replaceState(null, "", "/berichte?art=monat" + (suche ? "&" + suche.slice(1) : ""));
    return berichteSeite(el, null, location.search);
  }],
  [/^\/import$/, "import", "import", S.importSeite],
  [/^\/einstellungen$/, "einstellungen", "einstellungen", einstellungen],
  [/^\/protokoll$/, "protokoll", "protokoll", S.protokoll],
  [/^\/sicherung$/, "sicherung", "einstellungen", sicherungSeite],
  [/^\/empfaenger$/, "empfaenger", "empfaenger", S.empfaenger],
  [/^\/regeln$/, "regeln", "regeln", S.regeln],
  [/^\/lernmodell$/, "lernmodell", "regeln", lernmodellSeite],
  [/^\/vorlagen$/, "vorlagen", "vorlagen", S.vorlagen],
  [/^\/dubletten$/, "dubletten", "dubletten", S.dubletten],
  [/^\/sync(?:\/konten)?$/, "sync", "sync", S.syncSeite],
  [/^\/benachrichtigungen$/, "benachrichtigungen", null, S.benachrichtigungen],
  [/^\/suche$/, "suche", null, S.suche],
  [/^\/tan\/(\d+)$/, "tan", null, S.tan],
  [/^\/mail\/postfaecher\/(\d+)$/, "postfach", "einstellungen", S.postfach],
  [/^\/buchungen\/(\d+)$/, "buchung", null, S.buchung],
  [/^\/paperless\/(\d+)$/, "paperless", null, paperlessSeite],   // D-357: Link aus Paperless
  [/^\/paypal$/, "paypal", "import", paypalSeite],   // D-372
  [/^\/kontoumsaetze$/, "kontoumsaetze", "import", kontoumsaetzeSeite],   // D-381
];
const NAV_ZIELE = ["uebersicht", "konten", "kategorien", "kredite", "berichte", "import", "einstellungen"];

let aktuell = null;
let renderNr = 0;
let offline = false;
const kontext = {
  thema,
  abmelden,
  synchronisieren,
  neuZeigen: () => zeigen({ behalten: true }),
};

function navMarkieren(ziel) {
  for (const a of navigation.querySelectorAll("a[data-testid^='nav']")) {
    const id = a.dataset.testid;
    if (ziel && (id === `nav-${ziel}` || id === `navlink-${ziel}`)) a.setAttribute("aria-current", "page");
    else a.removeAttribute("aria-current");
  }
}

class NichtGefunden extends Error {}

// ------------------------------------------------------------------ Tabs (D-119)
// Jede Ansicht ist ein Tab (Schlüssel: Pfad ohne Abfrageteil). Ein offener Tab behält DOM und Seitenobjekt; beim
// Wechsel wird nur das DOM getauscht. Eine Änderung am Buchbestand markiert die übrigen Tabs als veraltet; sie laden
// beim nächsten Zeigen mit dem Stand des Servers neu.
let tabsNavigation = Promise.resolve();   // Navigation nach dem Schließen des aktiven Tabs (D-287)
const tabs = new Tabs(tid("tab-leiste"), haupt, {
  beiWahl: (t) => gehe(t.pfad + t.suche, false, { vonTab: true }),
  beiSchliessen: (t, naechster) => {
    tabsNavigation = naechster ? gehe(naechster.pfad + naechster.suche, true) : gehe("/", true);
  },
});
oberflaeche.urlGeaendert = () => tabs.urlGeaendert();

/** Einen offenen, geladenen Tab wieder zeigen (ohne Neuaufbau). Über Navigation oder Link angefordert (nicht über
 * den Tab selbst oder Zurück/Vor) beginnt die Filterleiste wieder eingeklappt (oberflaeche.md 23.1, E-172). */
async function tabZeigen(t, route, o) {
  haupt.replaceChildren(t.el);
  aktuell = t;
  tabs.aktivieren(t);
  navMarkieren(route ? route[2] : null);
  titelSetzen(t.titel);
  tabs.scrollHerstellen(t);
  if (t.layout !== app.dataset.layout && t.seite && t.seite.layoutGeaendert) t.seite.layoutGeaendert();
  t.layout = app.dataset.layout;
  if (o.inApp && !o.vonTab && t.seite && t.seite.wiederAngefordert) t.seite.wiederAngefordert();
  if (t.veraltet && !offline) {   // offline bleibt der Tab stehen; die Rückkehr lädt ihn neu (D-277)
    t.veraltet = false;
    if (t.seite && t.seite.aktualisieren) {
      try { await stammLaden(); await t.seite.aktualisieren(); } catch (e) { behandeln(e); }
    } else {
      return false;   // Seite ohne eigenes Aktualisieren: neu aufbauen
    }
  }
  app.dataset.bereit = "ja";
  return true;
}

async function zeigen(optionen) {
  const o = optionen || {};
  const nr = ++renderNr;
  // D-247: frühere Adresse des Monatsberichts → Berichte mit ?art=monat, vor der Wahl des Tabs (ein Tab je Pfad)
  if (location.pathname === "/berichte/monat") {
    const rest = location.search ? "&" + location.search.slice(1) : "";
    history.replaceState(history.state, "", "/berichte?art=monat" + rest);
  }
  const pfad = location.pathname;
  let route = null;
  let parameter = null;
  for (const r of ROUTEN) {
    const m = r[0].exec(pfad);
    if (m) { route = r; parameter = m[1]; break; }
  }
  const name = route ? route[1] : "nicht-gefunden";
  const offen = tabs.finden(pfad);
  // Navigation innerhalb der Oberfläche ohne Abfrageteil: der offene Tab behält Filter und Sortierung
  if (o.inApp && offen && location.search === "" && offen.suche) history.replaceState(null, "", pfad + offen.suche);
  const suche = location.search;
  // Kontoansicht bei einem Neuladen nach einer Änderung: Auswahl und Fokus bleiben (7.4)
  if (o.behalten && aktuell && aktuell.name === name && aktuell.pfad === pfad && aktuell.seite && aktuell.seite.aktualisieren
      && aktuell.el.isConnected) {
    tabs.andereVeraltet(aktuell);
    try { await stammLaden(); await aktuell.seite.aktualisieren(); } catch (e) { behandeln(e); }
    return;
  }
  if (o.behalten) tabs.andereVeraltet(aktuell);
  if (aktuell !== offen || !o.behalten) tabs.verlassen();
  // Wechsel zu einem offenen Tab: Zustand bleibt, solange der Abfrageteil passt
  if (!o.behalten && !o.erneut && offen && offen !== aktuell && offen.geladen && offen.el && offen.suche === suche) {
    if (await tabZeigen(offen, route, o)) return;
  }
  const tab = tabs.holen(pfad, suche);
  tab.suche = suche;
  const el = h("section", { class: `seite seite-${name}`, tid: `seite-${name}`, "data-geladen": "nein" });
  const scrollVorher = o.behalten ? haupt.scrollTop : 0;
  const gleich = aktuell === tab && aktuell.name === name;
  if (!o.behalten || !gleich) haupt.replaceChildren(el);
  if (!o.behalten) haupt.scrollTop = 0;
  aktuell = tab;
  Object.assign(tab, { name, el, seite: null, geladen: false, veraltet: false, scroll: null, layout: app.dataset.layout });
  tabs.aktivieren(tab);
  navMarkieren(route ? route[2] : null);
  try {
    if (!route) throw new NichtGefunden();
    if (offline) throw new ApiFehler(0, { meldung: "offline" });
    await stammLaden();
    if (nr !== renderNr) return;
    const seite = await route[3](el, parameter, suche, kontext);
    if (nr !== renderNr) return;
    if (o.behalten) haupt.replaceChildren(el);
    Object.assign(tab, { seite: seite || null, geladen: true });
    const titel = (seite && seite.titel) || titelVon(name);
    tabs.titelSetzen(tab, titel);
    titelSetzen(seite && seite.titel);
    el.dataset.geladen = "ja";
    if (o.behalten) haupt.scrollTop = scrollVorher;
  } catch (e) {
    if (nr !== renderNr) return;
    if (e instanceof NichtGefunden || (e instanceof ApiFehler && e.status === 404)) {
      const nf = h("section", { class: "seite seite-nicht-gefunden", tid: "seite-nicht-gefunden", "data-geladen": "ja" },
        h("h1", null, "Nicht gefunden"), h("p", null, "Diese Seite oder dieses Objekt gibt es nicht. "),
        h("p", null, h("a", { href: "/" }, "Zur Finanzübersicht")));
      haupt.replaceChildren(nf);
      navMarkieren(route && name === "konto" ? "konten" : null);
      Object.assign(tab, { name: "nicht-gefunden", el: nf, seite: null, geladen: false });
      tabs.titelSetzen(tab, "Nicht gefunden");
      titelSetzen("Nicht gefunden");
    } else {
      Object.assign(tab, { el, seite: null, geladen: false });
      if (!el.querySelector("h1")) el.prepend(h("h1", null, titelVon(name)));
      tabs.titelSetzen(tab, tab.titel || titelVon(name));
      titelSetzen(titelVon(name));
      if (istDatenschutz(e)) {   // D-367: die ganze Seite ist geschützt
        el.append(geschuetzteFlaeche());
        el.dataset.geladen = "ja";
      } else behandeln(e);
    }
  }
  app.dataset.bereit = "ja";
}

const TITEL = { uebersicht: "Finanzübersicht", konten: "Konten", konto: "Konto", kategorien: "Kategorien", tags: "Tags", konfiguration: "Konfiguration",
  kredite: "Kredite", kredit: "Kredit", berichte: "Berichte", import: "Import",
  einstellungen: "Einstellungen", protokoll: "Änderungsprotokoll", sicherung: "Sicherungspunkte", empfaenger: "Empfänger", regeln: "Regeln", lernmodell: "Lernmodell",
  vorlagen: "Split-Vorlagen", dubletten: "Dubletten", sync: "Synchronisation", benachrichtigungen: "Benachrichtigungen",
  suche: "Suche", tan: "TAN-Freigabe", postfach: "Postfach", buchung: "Buchung", erwartet: "Was kommt noch?",
  mail: "Mail-Blatt" };
const titelVon = (n) => TITEL[n] || "Kontor";

function titelSetzen(t) {
  document.title = (t || "Kontor") + " – Kontor";
}

function behandeln(e) {
  if (e && e.offline) { offlineSetzen(true); return; }
  if (e && e.message === "offline") return;
  fehlerMelden(e);
}

oberflaeche.neuLaden = async () => { await zeigen({ behalten: true }); await bestandMerken(); };

// ------------------------------------------------------------------ D-284: Stand des Buchbestands
// Ändert sich der Buchbestand ohne eigenes Zutun (Planer: Kontoabruf, Mail-Abruf; anderes Gerät), laden die offenen
// Ansichten neu: die übrigen Tabs beim nächsten Zeigen, die sichtbare Ansicht, sobald niemand darin arbeitet.
let bestandStand = null;
let sichtbareVeraltet = false;

async function bestandLesen() {
  try { return (await api("GET", "/api/bestand/stand")).stand; } catch (e) { return null; }
}

/** Nach einem eigenen Neuladen: der jetzige Stand ist der gezeigte. */
async function bestandMerken() {
  const st = await bestandLesen();
  if (st !== null) bestandStand = st;
}

/** Niemand tippt, kein Fenster und kein Menü ist offen. */
function ruhig() {
  if (document.querySelector(".dialog-huelle, .kontextmenue")) return false;
  const a = document.activeElement;
  return !(a && (a.matches("input, textarea, select") || a.isContentEditable));
}

async function bestandPruefen() {
  if (offline || document.visibilityState === "hidden") return;
  const st = await bestandLesen();
  if (st === null) return;
  if (bestandStand !== null && st !== bestandStand) {
    tabs.andereVeraltet(aktuell);
    sichtbareVeraltet = true;
  }
  bestandStand = st;
  if (!sichtbareVeraltet || !ruhig()) return;   // sonst beim nächsten Anlass
  sichtbareVeraltet = false;
  const t = aktuell;
  if (t && t.seite && t.seite.aktualisieren && t.el && t.el.isConnected) {
    try { await stammLaden(); await t.seite.aktualisieren(); } catch (e) { behandeln(e); }
  }
}

/** Nach einem Vorgang aus der Oberfläche, der den Buchbestand im Hintergrund geändert haben kann (Mail-Abruf). */
oberflaeche.bestandGeaendert = async () => {
  tabs.andereVeraltet(aktuell);
  await bestandMerken();
};
document.addEventListener("visibilitychange", bestandPruefen);
/** Einstellung ohne Neuzeichnen der aktuellen Seite geändert: andere Tabs beim nächsten Zeigen neu laden (D-143). */
oberflaeche.andereVeraltet = () => tabs.andereVeraltet(aktuell);

export function gehe(pfad, ersetzen, optionen) {
  menueSchliessen(false);
  // dieselbe Ansicht erneut aufrufen baut sie neu auf (wie bisher)
  if (pfad === location.pathname + location.search) return zeigen({ erneut: true });
  // aktiver Tab mit Filtern ohne Abfrageteil angefordert: Zustand bleibt, Filterleiste eingeklappt (D-119)
  if (pfad === location.pathname && aktuell && aktuell.pfad === pfad && aktuell.geladen && aktuell.el.isConnected) {
    if (aktuell.seite && aktuell.seite.wiederAngefordert && !(optionen && optionen.vonTab)) aktuell.seite.wiederAngefordert();
    return Promise.resolve();
  }
  tabs.verlassen();
  if (ersetzen) history.replaceState(null, "", pfad); else history.pushState(null, "", pfad);
  return zeigen({ inApp: true, ...(optionen || {}) });
}
oberflaeche.gehe = gehe;

/** Gehe zur Gegenbuchung: Kontoansicht des Kontos (Tab) zeigen und dort die Buchung markieren. */
oberflaeche.zurBuchung = async (kontoId, buchungId) => {
  const ziel = `/konten/${kontoId}`;
  if (location.pathname !== ziel) await gehe(ziel);
  if (aktuell && aktuell.pfad === ziel && aktuell.seite && aktuell.seite.buchungZeigen) await aktuell.seite.buchungZeigen(buchungId);
};

window.addEventListener("popstate", () => {
  // mobil (D-141): die Zurück-Taste beendet zuerst den Auswahlmodus der Kontoansicht
  if (aktuell && aktuell.seite && aktuell.seite.zurueck && aktuell.el && aktuell.el.isConnected && aktuell.seite.zurueck()) return;
  tabs.verlassen();
  zeigen();
});

document.addEventListener("click", (e) => {
  if (e.defaultPrevented || e.button !== 0 || e.ctrlKey || e.metaKey || e.shiftKey || e.altKey) return;
  const a = e.target.closest && e.target.closest("a[href]");
  if (!a || a.target || a.hasAttribute("download")) return;
  const url = new URL(a.href, location.href);
  if (url.origin !== location.origin || url.pathname.startsWith("/api/") || url.pathname.startsWith("/oeffentlich/")
      || url.pathname === "/anmelden") return;
  e.preventDefault();
  gehe(url.pathname + url.search);
});

// ------------------------------------------------------------------ Kopfzeile (4.2)
document.getElementById("suche-form").addEventListener("submit", (e) => {
  e.preventDefault();
  const q = tid("suche-feld").value.trim();
  if (q) gehe("/suche?q=" + encodeURIComponent(q));
});
tid("rueckgaengig-knopf").addEventListener("click", () => rueckgaengig());

// ------------------------------------------------------------------ Kopfzeile mobil (UXMobile, D-141)
// Suche als Lupe: das Suchfeld erscheint erst auf Anforderung als zweite Zeile; leer und ohne Fokus wieder weg.
const sucheKnopf = tid("suche-knopf");
const sucheFeld = tid("suche-feld");
function sucheMobil(offen) {
  app.classList.toggle("suche-offen", offen);
  sucheKnopf.setAttribute("aria-expanded", String(offen));
  sucheKnopf.setAttribute("aria-label", offen ? "Suche ausblenden" : "Suche einblenden");
}
sucheKnopf.addEventListener("click", () => {
  const offen = !app.classList.contains("suche-offen");
  sucheMobil(offen);
  if (offen) sucheFeld.focus();
});
sucheFeld.addEventListener("focus", () => { if (istMobil()) sucheMobil(true); });
sucheFeld.addEventListener("blur", () => {
  // Tippen auf die Lupe schließt selbst; sonst nach dem Verlassen des leeren Felds einklappen
  setTimeout(() => {   // nicht schließen, wenn der Fokus inzwischen wieder im Feld liegt (D-174)
    const a = document.activeElement;
    if (istMobil() && !sucheFeld.value && a !== sucheKnopf && a !== sucheFeld) sucheMobil(false);
  }, 150);
});

// Tabs mobil: statt der Leiste ein Knopf mit der Zahl offener Ansichten; er klappt die Leiste als Liste auf.
const tabsKnopf = tid("tabs-knopf");
let tabsEbene = null;
function tabsListe(offen) {
  if (offen === !!tabsEbene) return;
  app.classList.toggle("tabs-offen", offen);
  tabsKnopf.setAttribute("aria-expanded", String(offen));
  if (offen) {
    tabsEbene = ebeneOeffnen({ art: "tabs-mobil", escape: () => tabsListe(false) });
    const aktiv = tid("tab-leiste").querySelector(".tab-aktiv a") || tid("tab-leiste").querySelector("a");
    if (aktiv) aktiv.focus();
  } else {
    ebeneSchliessen(tabsEbene);
    tabsEbene = null;
  }
}
tabsKnopf.addEventListener("click", () => tabsListe(!tabsEbene));
document.addEventListener("pointerdown", (e) => {
  if (tabsEbene && !tid("tab-leiste").contains(e.target) && !tabsKnopf.contains(e.target)) tabsListe(false);
}, true);
tid("tab-leiste").addEventListener("click", (e) => {
  // Wahl eines Tabs schließt die Liste; Schließen eines Tabs lässt sie offen
  if (tabsEbene && e.target.closest(".tab-titel")) tabsListe(false);
});
oberflaeche.tabsGezeichnet = (anzahl) => {
  tid("tabs-zahl").textContent = String(anzahl);
  tabsKnopf.setAttribute("aria-label", `Geöffnete Ansichten (${anzahl})`);
  if (!anzahl) tabsListe(false);
};
tabs.beiZeichnen = oberflaeche.tabsGezeichnet;
oberflaeche.tabsGezeichnet(tabs.liste.length);

// Mock-Hinweis mobil einzeilig; Tippen zeigt den ganzen Text
const mockHinweis = document.querySelector(".mock-hinweis");
if (mockHinweis) mockHinweis.addEventListener("click", () => mockHinweis.classList.toggle("ganz"));
tid("wiederholen-knopf").addEventListener("click", () => wiederholen());
tid("befehlspalette-knopf").addEventListener("click", (e) => palette(e.currentTarget));
tid("sync-starten").addEventListener("click", () => synchronisieren());

async function benachrichtigungenZaehlen() {
  if (offline) return;
  try {
    const liste = await api("GET", "/api/benachrichtigungen?gelesen=false");
    const z = tid("benachrichtigungen-anzahl");
    z.dataset.anzahl = String(liste.length);
    z.textContent = liste.length ? String(liste.length) : "";
    z.classList.toggle("sichtbar", liste.length > 0);
    tid("benachrichtigungen-knopf").setAttribute("aria-label",
      liste.length ? `Benachrichtigungen (${liste.length} ungelesen)` : "Benachrichtigungen");
  } catch (e) { if (e.offline) offlineSetzen(true); }
}
oberflaeche.benachrichtigungen = benachrichtigungenZaehlen;

// ------------------------------------------------------------------ Synchronisation und PIN (15.4)
let syncLaeuft = false;

async function synchronisieren() {
  if (syncLaeuft) return;
  syncLaeuft = true;
  const knopfEl = tid("sync-starten");
  knopfEl.disabled = true;
  let lauf = null;
  try {
    lauf = await api("POST", "/api/sync", {});
    syncErgebnis(lauf);
  } catch (e) {
    fehlerMelden(e);
  } finally {
    syncLaeuft = false;
    knopfEl.disabled = false;
    await zeigen({ behalten: true });
    await benachrichtigungenZaehlen();
  }
  if (lauf) await zuordnenNachLauf(lauf);
  await ausgleichPaarePruefen();
}

// ------------------------------------------------------------------ Ausgleichsbuchungen zusammenführen (D-280)
// Zwei Ausgleichsbuchungen eines Kontos innerhalb einer Woche mit unterschiedlichem Betrag: Kontor fragt in einem
// Fenster, ob sie zu einer Buchung mit der Summe werden sollen. „Später“ gilt bis zum nächsten Laden der Anwendung.
const paareSpaeter = new Set();
let paareLaeuft = false;

function ausgleichDialog(p) {
  const [a, b] = p.buchungen;
  const d = dialog("ausgleich-dialog", "Ausgleichsbuchungen zusammenführen?", (inhalt, dd) => {
    inhalt.append(
      h("p", null, "Auf „", p.konto_name, "“ stehen zwei Ausgleichsbuchungen kurz nacheinander:"),
      h("ul", { class: "ausgleich-paar" }, [a, b].map((x) => h("li", { tid: `ausgleich-buchung-${x.id}` },
        datumText(x.datum), " · ", betragEl("span", x.betrag)))),
      h("p", null, "Zusammengeführt bleibt eine Buchung über ", betragEl("strong", p.summe, { tid: "ausgleich-summe" }),
        ` am ${datumText(b.datum)}; die frühere entfällt.`),
      knopfLeiste(
        knopf("Zusammenführen", { tid: "ausgleich-zusammenfuehren", class: "knopf knopf-haupt", onclick: () => dd.schliessen("zusammen") }),
        knopf("Getrennt lassen", { tid: "ausgleich-getrennt", onclick: () => dd.schliessen("getrennt") }),
        knopf("Später", { tid: "ausgleich-spaeter", onclick: () => dd.schliessen(null) })));
  }, { fokus: (box) => tid("ausgleich-spaeter", box) });
  return d.ergebnis;
}

async function ausgleichPaarePruefen() {
  if (offline || paareLaeuft || geraet.datenschutz || dialogOffen()) return;   // D-367: Ausgleichsbuchungen nennen Kontostände
  paareLaeuft = true;
  try {
    const liste = await api("GET", "/api/saldoausgleich/paare");
    for (const p of liste) {
      const ids = p.buchungen.map((x) => x.id);
      const schluessel = ids.join(":");
      if (paareSpaeter.has(schluessel) || dialogOffen()) continue;
      const wahl = await ausgleichDialog(p);
      if (wahl === "zusammen") {
        await aktion(() => api("POST", "/api/saldoausgleich/paare/zusammenfuehren", { buchung_ids: ids }),
          { erfolg: "Ausgleichsbuchungen zusammengeführt." }).catch(() => { /* gemeldet */ });
      } else if (wahl === "getrennt") {
        await api("POST", "/api/saldoausgleich/paare/getrennt", { buchung_ids: ids });
      } else paareSpaeter.add(schluessel);
    }
  } catch (e) {
    if (!(e && e.offline)) fehlerMelden(e);
  } finally { paareLaeuft = false; }
}

const LAUF = { erfolgreich: "Synchronisation erfolgreich.", fehlgeschlagen: "Synchronisation fehlgeschlagen.",
  wartet_auf_tan: "Die Bank verlangt eine TAN-Freigabe.", abgebrochen: "Synchronisation abgebrochen.", laeuft: "Synchronisation läuft." };
const PIN_FEHLER = new Set(["bank_pin_fehlt", "bank_pin_falsch"]);

const nichtZugeordnet = (lauf) => (lauf.uebersprungen || []).filter((u) => u.status === "nicht_zugeordnet");

function laufText(lauf) {
  const neu = (lauf.konten || []).reduce((s, k) => s + (k.buchungen_neu || 0), 0);
  const offen = nichtZugeordnet(lauf).length;
  return (LAUF[lauf.status] || lauf.status) + (lauf.status === "erfolgreich" ? ` ${neu === 1 ? "1 neue Buchung" : `${neu} neue Buchungen`}.` : "")
    + (offen ? ` ${offen === 1 ? "Ein Bankkonto ist" : `${offen} Bankkonten sind`} noch keinem Konto zugeordnet.` : "")
    + (lauf.fehler && lauf.fehler.meldung ? " " + lauf.fehler.meldung : "");
}

// D-241: Kommt die PIN über systemd-creds, lässt sie sich in der Oberfläche nicht eingeben (409
// pin_quelle_systemd). Statt des PIN-Dialogs erscheint dann ein Hinweis, was auf dem Server zu tun ist.
const PIN_SYSTEMD = {
  bank_pin_fehlt: "Die Bank-PIN fehlt: Kontor erwartet sie über systemd-creds, der Dienst hat aber keine Datei "
    + "„kontor-bank-pin“ erhalten. Auf dem Server /etc/kontor/kontor-bank-pin.cred anlegen und Kontor neu starten; "
    + "wer die PIN im Browser eingeben will, setzt in /etc/kontor/kontor.env KONTOR_BANK_PIN_QUELLE=eingabe.",
  bank_pin_falsch: "Die Bank hat die PIN aus systemd-creds abgelehnt. Kontor verwendet sie bis zum nächsten Neustart "
    + "des Dienstes nicht mehr. Auf dem Server /etc/kontor/kontor-bank-pin.cred neu anlegen und Kontor neu starten.",
};

async function pinFehlerZeigen(code) {
  let quelle = "eingabe";
  try { quelle = (await api("GET", "/api/sync/status")).pin_quelle || "eingabe"; } catch (e) { /* wie bisher */ }
  if (quelle === "systemd-creds") { melde("fehler", PIN_SYSTEMD[code]); return; }
  if (code === "bank_pin_fehlt") {
    // D-344: Die PIN ist gemerkt, aber Kontor ist gesperrt – dann fehlt das Entsperren, nicht die PIN.
    let st = null;
    try { st = await api("GET", "/api/geheimnisse/schutz"); } catch (e) { /* wie bisher */ }
    if (st && st.gesperrt && st.pin_gemerkt) {
      if (await entsperrDialog(tid("sync-starten"))) await synchronisieren();
      return;
    }
  }
  pinDialog(code === "bank_pin_falsch");
}

function syncErgebnis(lauf, pinDialogOffen) {
  const code = lauf.fehler && lauf.fehler.code;
  if (PIN_FEHLER.has(code)) {
    if (pinDialogOffen) return lauf;
    pinFehlerZeigen(code);
    return lauf;
  }
  if (lauf.status === "wartet_auf_tan" && lauf.tan_anforderung_id) {
    melde("hinweis", LAUF.wartet_auf_tan, { link: { href: `/tan/${lauf.tan_anforderung_id}`, tid: "sync-tan-link", text: "TAN eingeben" } });
  } else {
    melde(lauf.status === "erfolgreich" ? "erfolg" : lauf.status === "fehlgeschlagen" ? "fehler" : "hinweis", laufText(lauf));
  }
  return lauf;
}

/** D-111: Nach einem Lauf für jedes nicht zugeordnete Bankkonto die Zuordnung anbieten, danach erneut abrufen. */
async function zuordnenNachLauf(lauf) {
  const offen = nichtZugeordnet(lauf);
  if (!offen.length || PIN_FEHLER.has(lauf.fehler && lauf.fehler.code)) return;
  let zugeordnet = 0;
  for (const bk of offen) {
    const w = await zuordnungDialog(bk, tid("sync-starten"),
      offen.length > 1 ? `Bankkonto ${offen.indexOf(bk) + 1} von ${offen.length}.` : null);
    if (w === null) break;
    if (w) zugeordnet += 1;
  }
  if (zugeordnet) await synchronisieren();   // Umsätze der eben zugeordneten Bankkonten abrufen
}

/**
 * Statusanzeige während eines Laufs: fragt `GET /api/sync/status` ab, solange `POST /api/sync` läuft, und meldet
 * den Fortschritt je Bankkonto (Zuordnung, Abruf, TAN).
 */
function laufBeobachten(zeigenText) {
  let aktiv = true;
  (async () => {
    await new Promise((r) => setTimeout(r, 400));
    while (aktiv) {
      try {
        const st = await api("GET", "/api/sync/status");
        const l = st.letzter_lauf;
        if (aktiv && l && l.status === "laeuft") {
          const konten = l.konten || [];
          const fertig = konten.filter((k) => k.status !== "ausstehend").length;
          if (!konten.length) zeigenText("verbinden", "Verbinde mit der Bank …");
          else {
            const aktuell = konten.find((k) => k.status === "ausstehend");
            const name = aktuell ? (kontoNach(aktuell.konto_id) || {}).name || aktuell.iban : "";
            zeigenText("abruf", `Rufe Umsätze ab … (${Math.min(fertig + 1, konten.length)} von ${konten.length}${name ? `: ${name}` : ""})`);
          }
        }
      } catch (e) { /* Anzeige bleibt */ }
      await new Promise((r) => setTimeout(r, 700));
    }
  })();
  return { stop() { aktiv = false; } };
}

function pinDialog(falsch) {
  dialog("pin-dialog", "Bank-PIN eingeben", (inhalt, d) => {
    const pin = h("input", { type: "password", tid: "pin-eingabe", autocomplete: "off", maxlength: "64", spellcheck: "false" });
    const senden = knopf("PIN senden und synchronisieren", { tid: "pin-senden", class: "knopf knopf-haupt" });
    const abbrechen = knopf("Abbrechen", { tid: "pin-abbrechen", onclick: () => d.schliessen(null) });
    const anzeige = h("p", { tid: "pin-dialog-status", class: "sync-status", role: "status", "aria-live": "polite", hidden: true });
    const spinner = h("span", { class: "kreisel", "aria-hidden": "true", hidden: true });
    // D-129: mit eingeschaltetem, entsperrtem Schutz lässt sich die PIN unter dem Login-Passwort merken
    const merken = h("input", { type: "checkbox", tid: "pin-merken" });
    const merkenZeile = h("label", { class: "pin-merken", hidden: true }, merken,
      " PIN merken (verschlüsselt mit dem Login-Passwort; nach einem Neustart genügt das Anmelden)");
    api("GET", "/api/geheimnisse/schutz").then((st) => { merkenZeile.hidden = !(st.aktiv && st.entsperrt); }).catch(() => {});
    const status = (art, text) => {
      anzeige.hidden = !text;
      anzeige.dataset.phase = art || "";
      anzeige.textContent = text || "";
      spinner.hidden = !(art === "pin" || art === "verbinden" || art === "abruf");
    };
    if (falsch) d.fehler("Die Bank hat die PIN abgelehnt. Bitte erneut eingeben.");
    let laeuft = false;
    const los = async () => {
      if (laeuft) return;
      const wert = pin.value;
      pin.value = "";
      d.fehler("");
      if (!wert) { d.fehler("Bitte die PIN eingeben."); return; }
      laeuft = true;
      d.sperren(true);
      status("pin", "Übergebe die PIN …");
      let beobachter = null;
      let lauf = null;
      try {
        await api("PUT", merken.checked && !merkenZeile.hidden ? "/api/sync/pin/gemerkt" : "/api/sync/pin", { pin: wert });
        status("verbinden", "Verbinde mit der Bank …");
        beobachter = laufBeobachten(status);
        lauf = await api("POST", "/api/sync", {});
      } catch (e) {
        if (beobachter) beobachter.stop();
        d.sperren(false);
        laeuft = false;
        status("fehler", "");
        d.fehler(e.message || "Die Synchronisation konnte nicht gestartet werden.");
        pin.focus();
        return;
      }
      beobachter.stop();
      const code = lauf.fehler && lauf.fehler.code;
      if (PIN_FEHLER.has(code)) {
        d.sperren(false);
        laeuft = false;
        status("pin_falsch", "");
        d.fehler("Die Bank hat die PIN abgelehnt. Bitte erneut eingeben.");
        pin.focus();
        return;
      }
      if (lauf.status === "wartet_auf_tan") status("tan", "Die Bank verlangt eine TAN-Freigabe.");
      else status(lauf.status === "erfolgreich" ? "fertig" : "fehler", laufText(lauf));
      await new Promise((r) => setTimeout(r, lauf.status === "erfolgreich" ? 900 : 1800));
      d.sperren(false);
      d.schliessen(true);
      syncErgebnis(lauf, true);
      await zeigen({ behalten: true });
      await benachrichtigungenZaehlen();
      await zuordnenNachLauf(lauf);
    };
    senden.addEventListener("click", los);
    pin.addEventListener("keydown", (e) => { if (e.key === "Enter") { e.preventDefault(); los(); } });
    inhalt.append(h("p", null, "Ohne „PIN merken“ wird die PIN nur im Arbeitsspeicher des Servers gehalten, nie gespeichert."),
      feld("PIN", pin), merkenZeile,
      h("div", { class: "sync-status-zeile" }, spinner, anzeige), knopfLeiste(senden, abbrechen));
  });
}

// ------------------------------------------------------------------ Anmeldung (19)
async function abmelden() {
  personLoeschen();
  try { await api("POST", "/api/anmeldung/abmelden"); } catch (e) { /* trotzdem zur Anmeldeseite */ }
  anmeldung.csrf = null;
  location.assign("/anmelden");
}

function personZeigen() {
  const name = personLesen();
  const b = tid("person-knopf");
  if (!b) return;
  const wechseln = PERSONEN.length > 1;
  b.textContent = name || "Wer?";
  b.dataset.person = name;
  b.dataset.kurz = name ? name.slice(0, 1) : "?";
  b.title = name ? (wechseln ? `${name} – Benutzer wechseln` : `Angemeldet als ${name}`) : "Wer bist du?";
  b.setAttribute("aria-label", name ? `Angemeldet als ${name}.${wechseln ? " Benutzer wechseln." : ""}` : "Wer bist du?");
  b.dataset.farbe = personFarbe(name) || "";
  b.disabled = !wechseln;
}

function personDialog(pflicht) {
  const d = dialog("person-dialog", pflicht ? "Wer bist du?" : "Benutzer wechseln", (inhalt) => {
    inhalt.append(
      h("p", null, "Das Passwort gilt für den ganzen Haushalt. Buchungen, die du bestätigst, werden mit deinem Namen markiert."),
      h("div", { class: "knopf-leiste" }, ...PERSONEN.map((name) =>
        knopf(name, { tid: `person-${name.toLowerCase()}`,
          class: "knopf" + (personLesen() === name ? " knopf-haupt" : ""),
          onclick: () => { personSchreiben(name); personZeigen(); d.schliessen(name); if (oberflaeche.neuLaden) oberflaeche.neuLaden(); } }))),
      ...(pflicht ? [] : [knopf("Abbrechen", { tid: "person-abbrechen", onclick: () => d.schliessen(null) })]));
  });
  if (pflicht) d.escape = () => {};
}

/** D-324: ohne Personen kein Knopf und keine Frage; mit genau einer gilt sie ohne Rückfrage (Knopf ohne Wechseln). */
function personEinrichten() {
  if (!PERSONEN.length) return;
  const leiste = document.querySelector(".kopf-knoepfe");
  if (leiste && !tid("person-knopf")) {
    leiste.append(h("button", { type: "button", class: "kopf-knopf person-knopf", tid: "person-knopf",
      onclick: () => personDialog(false) }));
  }
  personZeigen();
  if (!personLesen()) personDialog(true);
}

// ------------------------------------------------------------------ Befehlspalette (12.3)
const BEFEHLE = [
  ["gehe-uebersicht", "Gehe zu: Finanzübersicht", () => gehe("/")],
  ["gehe-konten", "Gehe zu: Konten", () => gehe("/konten")],
  ["gehe-kategorien", "Gehe zu: Kategorien", () => gehe("/kategorien")],
  ["gehe-kredite", "Gehe zu: Kredite", () => gehe("/kredite")],
  ["gehe-berichte", "Gehe zu: Berichte", () => gehe("/berichte")],
  ["gehe-import", "Gehe zu: Import", () => gehe("/import")],
  ["gehe-einstellungen", "Gehe zu: Einstellungen", () => gehe("/einstellungen")],
  ["gehe-protokoll", "Gehe zu: Änderungsprotokoll", () => gehe("/protokoll")],
  ["gehe-sicherung", "Gehe zu: Sicherungspunkte (Backup, Wiederherstellen)", () => gehe("/sicherung")],
  ["gehe-empfaenger", "Gehe zu: Empfänger", () => gehe("/empfaenger")],
  ["gehe-tags", "Gehe zu: Tags", () => gehe("/tags")],
  ["gehe-konfiguration", "Gehe zu: Konfiguration (Umgebungsdatei)", () => gehe("/konfiguration")],
  ["gehe-regeln", "Gehe zu: Regeln", () => gehe("/regeln")],
  ["gehe-vorlagen", "Gehe zu: Split-Vorlagen", () => gehe("/vorlagen")],
  ["gehe-dubletten", "Gehe zu: Dubletten", () => gehe("/dubletten")],
  ["gehe-sync", "Gehe zu: Synchronisation", () => gehe("/sync")],
  ["gehe-erwartet", "Gehe zu: Was kommt noch? (erwartete Zahlungen)", () => gehe("/erwartet")],
  ["gehe-mail", "Gehe zu: Mail-Blatt", () => gehe("/mail"), () => mitMail()],
  ["gehe-benachrichtigungen", "Gehe zu: Benachrichtigungen", () => gehe("/benachrichtigungen")],
  ["rueckgaengig", "Rückgängig", () => rueckgaengig()],
  ["wiederholen", "Wiederholen", () => wiederholen()],
  ["synchronisieren", "Bankkonten jetzt synchronisieren", () => synchronisieren()],
  ["thema-system", "Design: wie System", () => thema.setzen("system")],
  ["thema-hell", "Design: Hell", () => thema.setzen("hell")],
  ["thema-dunkel", "Design: Dunkel", () => thema.setzen("dunkel")],
  ["layout-zuruecksetzen", "Layout zurücksetzen", () => { layoutZuruecksetzen(); melde("erfolg", "Layout zurückgesetzt."); zeigen(); }],
  ["abmelden", "Abmelden", () => abmelden(), () => anmeldung.aktiv],
  // D-370: was sonst nur in der Kopfleiste, am Fuß der Navigation oder hinter einer Taste steckt
  ["hilfe", "Tastaturhilfe", () => tastaturHilfe()],
  ["person", "Benutzer wechseln", () => personDialog(false), () => PERSONEN.length > 1],
  ["datenschutz", "Datenschutzmodus ein/aus", () => datenschutzKnopf.click(), () => !datenschutzKnopf.hidden],
  ["ueber", "Über Kontor (Version, nach Updates suchen)", () => ueberOeffnen()],
  ["gehe-lernmodell", "Gehe zu: Lernmodell", () => gehe("/lernmodell")],
  ["gehe-paypal", "Gehe zu: PayPal-Auszüge einlesen", () => gehe("/paypal")],
  ["gehe-kontoumsaetze", "Gehe zu: Kontoumsätze einlesen (Verrechnungskonto)", () => gehe("/kontoumsaetze")],
  ...BERICHTSARTEN.map(([art, titel]) => [`bericht-${art}`, `Gehe zu Bericht: ${titel}`, () => gehe(`/berichte?art=${art}`)]),
];

/** Knöpfe und Links im Kopf der Seite als Befehle (D-370); das Kontoblatt bringt eigene mit. */
function seitenBefehle() {
  const kopf = kopfZiel();
  if (!kopf) return [];
  return [...kopf.querySelectorAll("button:not([disabled]), a[href]")].filter(sichtbar).map((el, i) => ({ id: `seite-${i}`,
    text: `Auf dieser Seite: ${el.getAttribute("aria-label") || el.textContent.trim()}`, tun: () => el.click() }));
}

// ------------------------------------------------------------------ Bereichswechsel: Vortaste w und F6 (D-287)
// „w“ und danach eine Taste setzen den Fokus in einen Bereich der Oberfläche oder wechseln den Tab. Die Seite
// kann eigene Bereiche melden (`seite.bereiche()`: Taste, Text, Wirkung, Element); sie gehen den allgemeinen vor.
const BEREICH_VORTASTE = "w";
const FOKUSSIERBAR = 'a[href], button:not([disabled]), input:not([disabled]), select:not([disabled]), textarea:not([disabled]), [tabindex]:not([tabindex="-1"])';
const BEREICH_ZIELE = [
  ["n", "Navigation", () => navFokus(), () => navigation],
  ["t", "Tab-Leiste (Pfeile wechseln, Enter zeigt, Entf schließt)", () => tabLeisteFokus(), () => tabs.leiste],
  ["b", "Blatt der Seite", () => blattFokus(), () => haupt],
  ["s", "Suche", () => tid("suche-feld").focus()],
  ["ArrowLeft", "vorheriger Tab", () => tabWechsel(tabs.nachbar(-1))],
  ["ArrowRight", "nächster Tab", () => tabWechsel(tabs.nachbar(1))],
  ["z", "zuletzt aktiver Tab", () => tabWechsel(tabs.zuletzt())],
  ["x", "aktuellen Tab schließen", () => tabSchliessen()],
];
const TASTEN_TEXT = { ArrowLeft: "←", ArrowRight: "→" };
// D-292: Ziele je Blatt für Seiten ohne eigenes `bereiche()`: Name der Seite → [Taste, Text, Selektor]. `w a`
// (Kopf der Seite) und `w b` (Blatt) gibt es überall; `w b` nimmt den Selektor des Blatts, sonst das erste
// Bedienelement. Angeboten wird nur, was auf der Seite sichtbar ist.
const T = (k) => `[data-testid="${k}"]`;
const BLATT_ZIELE = {
  uebersicht: [["b", "Kontentabelle", T("uebersicht-tabelle")], ["k", "Kategorientabellen", T("uebersicht-kategorien")],
    ["o", "offene Zahlungen", T("kachel-erwartet")], ["v", "Verlauf des Vermögens (← → Monat, Enter öffnet ihn)", ".start-regler"]],
  konten: [["b", "Kontentabelle", T("kontenbaum")]],
  kategorien: [["b", "Kategorienbaum", T("kategorienbaum")], ["f", "Suche", T("kategorien-suche")]],
  tags: [["b", "Tag-Liste", T("tag-liste")], ["e", "Buchungen des Tags", T("tag-buchungen")]],
  empfaenger: [["b", "Empfängerliste", T("empfaenger-liste")], ["f", "Suche", T("empfaenger-suche")]],
  mail: [["b", "Mail-Liste", T("mail-liste")], ["f", "Suche und Filter", T("mail-suche")], ["e", "Lesebereich", T("mail-lesen")],
    ["o", "Zuordnungen der Mail", T("mail-zuordnungen")]],
  erwartet: [["b", "Liste", T("erwartet-liste")], ["f", "Suche und Filter", T("erwartet-suche")]],
  berichte: [["b", "Tabelle des Berichts", "table"]],
  regeln: [["b", "Regelliste", T("regel-liste")]],
  einstellungen: [["b", "Liste der Bereiche", T("einstellungen-nav")], ["f", "Einstellung suchen", T("einstellungen-suche")],
    ["e", "Inhalt des Bereichs", '[data-testid^="einstellungen-bereich-"]:not([hidden]):not([data-testid="einstellungen-bereich-titel"])']],
  kredit: [["b", "Tilgungsplan", T("tilgungsplan")]],
  kredite: [["b", "Liste", T("kredite-liste")]],
  protokoll: [["b", "Liste", T("protokoll-liste")]],
  sicherung: [["b", "Liste", T("sicherung-liste")]],
  dubletten: [["b", "Liste", T("dubletten-liste")]],
};

const ZEILE_SEL = 'tr[tabindex], [role="row"][tabindex], [role="treeitem"][tabindex]';

/** Fokus in ein Element: die markierte bzw. fokussierbare Zeile, sonst das erste Bedienelement, sonst das Element. */
function fokusIn(el) {
  if (!el) return;
  if (el.matches(FOKUSSIERBAR) && !el.matches("table, [role=tree], [role=grid]")) { el.focus(); return; }
  // Vorrang: markierte Zeile, dann eine Zeile der Liste, dann irgendein Bedienelement
  for (const sel of ['[aria-selected="true"][tabindex], [aria-current][tabindex]', ZEILE_SEL, FOKUSSIERBAR]) {
    const z = [...el.querySelectorAll(sel)].find(sichtbar);
    if (z) { z.focus(); return; }
  }
  el.tabIndex = -1;
  el.focus();
}

function kopfZiel() {
  const kopf = aktuell && aktuell.el && aktuell.el.isConnected ? aktuell.el.querySelector(".seiten-kopf") : null;
  return kopf && [...kopf.querySelectorAll(FOKUSSIERBAR)].some(sichtbar) ? kopf : null;
}

/** Ziele des angezeigten Blatts: `bereiche()` der Seite oder die Tabelle BLATT_ZIELE. */
function blattZiele() {
  if (!aktuell || !aktuell.el || !aktuell.el.isConnected) return [];
  if (aktuell.seite && aktuell.seite.bereiche) return aktuell.seite.bereiche().map((x) => ({ ...x, blatt: true }));
  const wurzel = aktuell.el;
  const ziele = (BLATT_ZIELE[aktuell.name] || []).map(([taste, text, sel]) => ({
    taste, text, blatt: true, el: () => wurzel.querySelector(sel), tun: () => fokusIn(wurzel.querySelector(sel)) }));
  if (kopfZiel()) ziele.unshift({ taste: "a", text: "Aktionen", blatt: true, el: kopfZiel, tun: () => fokusIn(kopfZiel()) });
  return ziele;
}
let bereichOffen = false;
let bereichHinweis = null;

const sichtbar = (el) => !!(el && el.isConnected && el.getClientRects().length);

/** Alle Ziele der aktuellen Ansicht: die der Seite, dann die allgemeinen (ohne von der Seite belegte Tasten). */
function bereichZiele() {
  // D-292: Ziele des Blatts, die gerade nicht sichtbar sind, fehlen (auch in Hinweis, Hilfe und Palette)
  const s = blattZiele().filter((x) => !x.el || sichtbar(x.el()));
  const allgemein = BEREICH_ZIELE.map(([taste, text, tun, el]) => ({ taste, text, tun, el }));
  return [...allgemein.filter((a) => !s.some((x) => x.taste === a.taste)), ...s];
}

function bereichGehe(taste) {
  const z = bereichZiele().find((x) => x.taste === taste);
  return z ? z.tun() : undefined;
}

function blattFokus() {
  const ziel = aktuell && aktuell.el && aktuell.el.isConnected ? [...aktuell.el.querySelectorAll(FOKUSSIERBAR)].find(sichtbar) : null;
  if (ziel) ziel.focus(); else haupt.focus();
}

function navFokus() {
  if (istMobil()) { menueOeffnen(); return; }
  const ziel = navigation.querySelector('a[aria-current="page"]') || navigation.querySelector("a");
  if (ziel) ziel.focus();
}

function tabLeisteFokus() {
  if (!sichtbar(tabs.leiste)) tabsKnopf.click();   // mobil: Liste der Tabs einblenden
  const ziel = tabs.leiste.querySelector(".tab-aktiv a") || tabs.leiste.querySelector(".tab-titel");
  if (ziel) ziel.focus(); else melde("hinweis", "Es ist kein Tab geöffnet.");
}

// Zähler der Bereichswechsel: Lädt ein Tab noch und der Anwender ist schon weitergegangen, holt ihn der Fokus
// nicht mehr ins Blatt zurück.
let bereichNr = 0;

async function tabWechsel(t) {
  if (!t) { melde("hinweis", "Diesen Tab gibt es nicht."); return; }
  const nr = bereichNr;
  if (t !== tabs.aktiv) await tabs.beiWahl(t);
  if (nr === bereichNr) bereichGehe("b");
}

async function tabSchliessen() {
  if (!tabs.aktiv) return;
  const nr = bereichNr;
  tabs.schliessen(tabs.aktiv);
  await tabsNavigation;
  if (nr === bereichNr) bereichGehe("b");
}

function bereichStarten() {
  bereichOffen = true;
  if (!bereichHinweis) bereichHinweis = h("div", { class: "kuerzel-hinweis", tid: "kuerzel-hinweis", role: "status", "aria-live": "polite" });
  bereichHinweis.dataset.vortaste = BEREICH_VORTASTE;
  bereichHinweis.replaceChildren(h("strong", null, `Bereich (${BEREICH_VORTASTE}) – weiter mit:`),
    h("ul", null, bereichTexte().map(([taste, text]) => h("li", null, h("kbd", null, taste), " ", text))),
    h("span", { class: "klein" }, "Esc bricht ab · F6 wechselt reihum"));
  document.body.append(bereichHinweis);
}

function bereichBeenden() {
  bereichOffen = false;
  if (bereichHinweis) bereichHinweis.remove();
}

/** [zweite Taste, Text] für Hinweis, Hilfe und Befehlspalette. */
function bereichTexte() {
  const z = bereichZiele();
  const rang = (x) => (x.el ? 0 : 1);
  return [...z].sort((a, b) => rang(a) - rang(b)).map((x) => [TASTEN_TEXT[x.taste] || x.taste, x.text])
    .concat([["1 … 9", "Tab mit dieser Nummer"]]);
}

/** Taste außerhalb von Textfeldern und Ebenen; true, wenn sie zum Bereichswechsel gehörte. */
function bereichTaste(e) {
  if (!bereichOffen) {
    // eine offene Vortaste der Seite (Kontoblatt: f, v) hat Vorrang, dort ist „f w“ belegt
    if (e.key !== BEREICH_VORTASTE || (aktuell && aktuell.seite && aktuell.seite.vortaste)) return false;
    bereichStarten();
    return true;
  }
  if (["Shift", "CapsLock"].includes(e.key)) return true;   // Umschalt allein bricht nicht ab
  bereichBeenden();
  bereichNr += 1;
  const nr = /^(Digit|Numpad)[1-9]$/.test(e.code) ? Number(e.code.slice(-1)) : 0;
  const z = nr ? { tun: () => tabWechsel(tabs.nummer(nr)) } : bereichZiele().find((x) => x.taste === e.key);
  if (z) Promise.resolve().then(() => z.tun()).catch(behandeln);
  else melde("hinweis", `„${BEREICH_VORTASTE} ${e.key}“ ist nicht belegt.`);
  return true;
}

/** Bereiche mit eigenem Element, in der Reihenfolge von F6. */
function bereichFolge() {
  return bereichZiele().filter((x) => x.el && sichtbar(x.el()));
}

/** F6 / Umschalt+F6: nächster bzw. vorheriger Bereich; ohne Fokus in einem Bereich das Blatt. */
function bereichReihum(schritt) {
  bereichNr += 1;
  const folge = bereichFolge();
  const a = document.activeElement;
  // von hinten: die Bereiche der Seite liegen im Hauptbereich und stehen hinter dem allgemeinen Blatt
  let i = -1;
  folge.forEach((x, j) => { if (x.el().contains(a)) i = j; });
  if (i < 0) { bereichGehe("b"); return; }
  const z = folge[(i + schritt + folge.length) % folge.length];
  Promise.resolve().then(() => z.tun()).catch(behandeln);
}

/** Der Bereich mit dem Fokus ist sichtbar hervorgehoben (nicht der Hauptbereich als Ganzes). */
function bereichMarkieren() {
  const a = document.activeElement;
  let ziel = null;
  for (const x of bereichFolge()) if (x.el() !== haupt && x.el().contains(a)) ziel = x.el();
  for (const el of document.querySelectorAll(".bereich-aktiv")) if (el !== ziel) el.classList.remove("bereich-aktiv");
  if (ziel) ziel.classList.add("bereich-aktiv");
}
document.addEventListener("focusin", bereichMarkieren);
document.addEventListener("pointerdown", () => { if (bereichOffen) bereichBeenden(); });
// Pfeiltasten in der Navigation
navigation.addEventListener("keydown", (e) => {
  if (!["ArrowDown", "ArrowUp", "Home", "End"].includes(e.key) || e.ctrlKey || e.metaKey || e.altKey) return;
  const links = [...navigation.querySelectorAll("a")].filter(sichtbar);
  const i = links.indexOf(document.activeElement);
  if (i < 0) return;
  e.preventDefault();
  const j = { ArrowDown: Math.min(i + 1, links.length - 1), ArrowUp: Math.max(i - 1, 0), Home: 0, End: links.length - 1 }[e.key];
  links[j].focus();
});

function palette(ausloeser) {
  if (tid("befehlspalette")) return;
  // im Kontoblatt dessen Kürzel als Befehle (D-167), mit der Tastenfolge im Text
  const seite = aktuell && aktuell.seite && aktuell.seite.kuerzelAusfuehren ? aktuell.seite : null;
  const konto = seite ? kontoKuerzel(seite).map((k) => ({ id: `kontoblatt-${k.i}`,
    text: `Kontoblatt (${k.gruppe}): ${k.text} [${k.folge}]`, tun: () => seite.kuerzelAusfuehren(k.i) })) : [];
  const eintraege = BEFEHLE.filter((b) => !b[3] || b[3]()).map(([id, text, tun]) => ({ id, text, tun }))
    .concat(stamm.konten.filter((k) => BESTAND.has(k.art) && !k.geschlossen).sort(nachName)
      .map((k) => ({ id: `konto-${k.id}`, text: `Konto öffnen: ${k.name}`, tun: () => gehe(`/konten/${k.id}`) })))
    .concat(konto, seite ? [] : seitenBefehle())
    .concat(bereichTexte().slice(0, -1).map(([taste, text], i) => ({ id: `bereich-${i}`,
      text: `Bereich: ${text} [${BEREICH_VORTASTE} ${taste}]`, tun: () => bereichGehe(Object.keys(TASTEN_TEXT).find((k) => TASTEN_TEXT[k] === taste) || taste) })));
  dialog("befehlspalette", "Befehlspalette", (inhalt, d) => {
    const listeId = neueId("befehle");
    const eingabe = h("input", { type: "text", tid: "befehlspalette-eingabe", role: "combobox", "aria-expanded": "true",
      "aria-controls": listeId, "aria-autocomplete": "list", "aria-label": "Befehl oder Konto suchen", autocomplete: "off",
      spellcheck: "false" });
    const liste = h("div", { role: "listbox", id: listeId, tid: "befehlspalette-liste", class: "auswahl-liste",
      "aria-label": "Befehle" });
    let treffer = [];
    let aktiv = 0;
    const ausfuehren = (e) => { d.schliessen(true); Promise.resolve().then(() => e.tun()); };
    function zeichnen() {
      treffer = eintraege.filter((e) => passt(eingabe.value, e.text));
      aktiv = 0;
      liste.replaceChildren(...treffer.map((e, i) => {
        const el = h("div", { role: "option", id: `befehl-${e.id}`, tid: `befehl-${e.id}`, class: "option",
          "aria-selected": i === 0 ? "true" : "false" }, e.text);
        el.addEventListener("click", () => ausfuehren(e));
        return el;
      }));
      markieren(0);
    }
    function markieren(i) {
      const els = [...liste.children];
      if (!els.length) { eingabe.removeAttribute("aria-activedescendant"); return; }
      aktiv = Math.max(0, Math.min(i, els.length - 1));
      els.forEach((el, j) => el.setAttribute("aria-selected", j === aktiv ? "true" : "false"));
      eingabe.setAttribute("aria-activedescendant", els[aktiv].id);
      els[aktiv].scrollIntoView({ block: "nearest" });
    }
    eingabe.addEventListener("input", zeichnen);
    eingabe.addEventListener("keydown", (e) => {
      if (e.key === "ArrowDown") { e.preventDefault(); markieren(aktiv + 1); }
      else if (e.key === "ArrowUp") { e.preventDefault(); markieren(aktiv - 1); }
      else if (e.key === "Enter") { e.preventDefault(); if (treffer[aktiv]) ausfuehren(treffer[aktiv]); }
    });
    inhalt.append(eingabe, liste);
    zeichnen();
  }, { ausloeser: ausloeser || document.activeElement, klasse: "dialog-palette",
    fokus: (box) => box.querySelector("[data-testid=befehlspalette-eingabe]") });   // M26 36.5 (D-172)
}

// ------------------------------------------------------------------ Tastaturhilfe je Blatt (D-292)
const HILFE_UEBERALL = [["Strg+K, ⌘+K, Strg+Umschalt+P", "Befehlspalette"], ["h", "diese Hilfe"],
  ["o", "Kontextmenü der gewählten Zeile"],
  ["Strg+Z", "Rückgängig"], ["Strg+Umschalt+Z, Strg+Y", "Wiederholen"], ["Alt+1 … Alt+7", "Finanzübersicht … Einstellungen"],
  ["F6, Umschalt+F6", "nächster / vorheriger Bereich (auch aus Textfeldern)"],
  ["Esc", "Menü/Dialog schließen, sonst Auswahl leeren; aus Navigation, Tab-Leiste und Einzelheiten zurück ins Blatt"]];
const BUCHUNGSLISTE = [["↑ ↓, u d", "Buchung wählen"], ["Umschalt+↑ ↓, U D", "Bereich markieren"],
  ["Strg+↑ ↓", "nur den Fokus bewegen"], ["Pos1, Ende, Bild↑, Bild↓", "erste / letzte Buchung, seitenweise"],
  ["Leertaste", "Buchung zur Auswahl hinzu/weg"], ["Strg+A", "alle Buchungen auswählen"], ["Enter", "Einzelheiten zeigen"],
  ["F2", "Verwendungszweck bearbeiten"], ["Entf", "Auswahl löschen (mit Rückfrage)"],
  ["Umschalt+F10, Kontextmenü-Taste", "Kontextmenü (mit Alt: erweitert)"], ["← → auf einem Gruppenbalken", "Gruppe zu- / aufklappen"]];
const BAUM = [["↑ ↓, u d", "Eintrag wählen"], ["Pos1, Ende", "erster / letzter Eintrag"], ["← →", "zu- / aufklappen"],
  ["Enter", "öffnen"], ["Leertaste", "markieren"], ["v", "verschieben nach … (markierte zusammen; nur Kategorienseite)"],
  ["F2", "umbenennen"], ["Umschalt+F10, Kontextmenü-Taste", "Kontextmenü"]];
// Tasten der Liste je Blatt: [Überschrift, Zeilen]
const HILFE_LISTE = {
  konto: ["Buchungsliste", BUCHUNGSLISTE],
  empfaenger: ["Empfängerliste", [["↑ ↓, u d", "Empfänger wählen"], ["Umschalt+↑ ↓, U D", "Bereich markieren"],
    ["Strg+↑ ↓", "nur den Fokus bewegen"], ["Pos1, Ende", "erster / letzter"], ["Leertaste", "zur Auswahl hinzu/weg"],
    ["Strg+A", "alle auswählen"], ["Enter, F2", "Empfänger bearbeiten"], ["Umschalt+F10, Kontextmenü-Taste", "Kontextmenü"]]],
  konten: ["Kontentabelle", [["↑ ↓, u d", "Konto wählen"], ["Enter", "Konto öffnen"],
    ["Umschalt+F10, Kontextmenü-Taste", "Kontextmenü"]]],
  kategorien: ["Kategorienbaum", BAUM],
  mail: ["Mail-Liste", [["↑ ↓, u d", "vorige / nächste Mail"], ["Enter", "in den Lesebereich"]]],
  erwartet: ["Liste", [["↑ ↓, u d", "Zeile wählen"], ["Enter", "Details und Zuordnung"],
    ["Umschalt+F10, Kontextmenü-Taste", "Kontextmenü"]]],
  tags: ["Tag-Liste", [["↑ ↓, u d", "Tag wählen"], ["Enter, Leertaste", "Buchungen des Tags zeigen"]]],
  berichte: ["Tabelle", [["↑ ↓, u d", "Zeile wählen"], ["Enter, Leertaste", "Einzelbuchungen bzw. Zoom"]]],
  uebersicht: ["Kontentabelle", [["↑ ↓, u d", "Konto wählen"], ["Enter", "Konto öffnen"],
    ["Umschalt+F10, Kontextmenü-Taste", "Kontextmenü"]]],
  regeln: ["Regelliste", [["Alt+↑ ↓ am Griff", "Regel nach oben / unten"]]],
  einstellungen: ["Einstellung suchen", [["Enter", "ersten Treffer öffnen"], ["↓ ↑", "durch die Treffer"], ["Esc", "Suche leeren"]]],
};
const BLATT_NAMEN = { konto: "Kontoblatt", empfaenger: "Empfänger", konten: "Konten", kategorien: "Kategorien", mail: "Mail",
  erwartet: "Was kommt noch?", tags: "Tags", berichte: "Berichte", uebersicht: "Finanzübersicht", regeln: "Regeln",
  einstellungen: "Einstellungen" };
const GRUPPEN_TID = { Filter: "filter", Ansicht: "ansicht", "Markierte Buchungen": "aktionen" };

/** Kürzel des Kontoblatts nach Gruppen; ohne Seite ohne Zustand (für „alle Blätter“). */
function kontoGruppen(seite) {
  const gruppen = new Map();
  for (const k of kontoKuerzel(seite)) {
    if (!gruppen.has(k.gruppe)) gruppen.set(k.gruppe, []);
    gruppen.get(k.gruppe).push(k);
  }
  return gruppen;
}

function tastaturHilfe() {
  if (tid("tastatur-hilfe")) return;
  const zeile = ([k, w, hinweis]) => h("tr", hinweis ? { class: "inaktiv", "aria-disabled": "true" } : null,
    h("th", { scope: "row" }, h("kbd", null, k)), h("td", null, w, hinweis ? h("span", { class: "klein" }, ` – ${hinweis}`) : null));
  const tabelleVon = (kennung, zeilen) => h("table", { class: "tabelle", tid: kennung }, h("tbody", null, zeilen.map(zeile)));
  const name = aktuell && aktuell.el && aktuell.el.isConnected ? aktuell.name : null;
  const ueberschrift = aktuell && aktuell.el && aktuell.el.querySelector("h1") ? aktuell.el.querySelector("h1").textContent : "";
  const blattName = BLATT_NAMEN[name] || ueberschrift || "diese Seite";
  const seite = aktuell && aktuell.seite && aktuell.seite.kuerzelHilfe ? aktuell.seite : null;
  const listeTeil = (n, kennung) => {
    const l = HILFE_LISTE[n];
    return l ? [h("h3", null, l[0]), tabelleVon(kennung, l[1])] : [];
  };
  const kontoTeil = (s, praefix) => [...kontoGruppen(s)].map(([g, liste]) => [h("h3", null, `Kontoblatt – ${g}`),
    tabelleVon(`${praefix}${GRUPPEN_TID[g]}`, liste.map((k) => [k.folge, k.text, k.hinweis]))]).flat();
  dialog("tastatur-hilfe", "Tastaturkürzel", (inhalt, d) => {
    const weitere = h("div", { tid: "tastatur-hilfe-weitere", hidden: true });
    const alle = h("input", { type: "checkbox", tid: "tastatur-hilfe-alle" });
    alle.addEventListener("change", () => {
      if (alle.checked && !weitere.childElementCount) {
        for (const n of Object.keys(HILFE_LISTE)) {
          if (n === name) continue;
          weitere.append(h("h3", { class: "hilfe-blatt" }, BLATT_NAMEN[n]), ...listeTeil(n, `tastatur-hilfe-liste-${n}`));
          if (n === "konto") weitere.append(...kontoTeil(null, "tastatur-hilfe-alle-"));
        }
      }
      weitere.hidden = !alle.checked;
    });
    inhalt.append(
      h("p", { tid: "tastatur-hilfe-blatt", "data-blatt": name || "" }, `Für: ${blattName}`),
      h("h3", null, "Überall"), tabelleVon("tastatur-hilfe-ueberall", HILFE_UEBERALL),
      h("h3", null, "Bereich wechseln"),
      tabelleVon("tastatur-hilfe-bereiche", bereichTexte().map(([k, w]) => [`${BEREICH_VORTASTE} ${k}`, w])),
      ...listeTeil(name, "tastatur-hilfe-liste"),
      ...(seite ? kontoTeil(seite, "tastatur-hilfe-") : []),
      h("label", { class: "klein" }, alle, " alle Blätter zeigen"), weitere,
      knopfLeiste(knopf("Schließen", { onclick: () => d.schliessen(null) })));
  });
}

// ------------------------------------------------------------------ Markierung bewegen: u/d (D-292)
const HILFE_TASTE = "h";
// u/d wie ↑/↓, U/D wie Umschalt+↑/↓: in jeder Liste, die die Pfeiltasten kennt. Die Taste geht als Pfeiltaste an das
// fokussierte Element; liegt der Fokus nicht im Blatt der Seite, setzt der erste Druck ihn dorthin.
const BEWEGUNG = { u: ["ArrowUp", false], d: ["ArrowDown", false], U: ["ArrowUp", true], D: ["ArrowDown", true] };

function bewegen(e) {
  const b = BEWEGUNG[e.key];
  if (!b || (aktuell && aktuell.seite && aktuell.seite.vortaste)) return false;
  const a = document.activeElement;
  const blatt = bereichZiele().find((x) => x.taste === "b");
  const imBlatt = !!(blatt && blatt.el && blatt.el() && blatt.el().contains(a));
  const imMenue = navigation.contains(a) || tabs.leiste.contains(a);
  if (!imBlatt && !imMenue && !(a && a.closest && a.closest('[role="row"], tr, [role="treeitem"]'))) {
    bereichGehe("b");
    return true;
  }
  const [key, shiftKey] = b;
  const ev = new KeyboardEvent("keydown", { key, code: key, shiftKey, bubbles: true, cancelable: true });
  a.dispatchEvent(ev);
  return true;
}

/** `o` (D-370): Kontextmenü der Zeile mit dem Fokus, auch ohne Menütaste. Außerhalb einer Liste führt es wie `u`/`d` zuerst ins Blatt. */
function menueTaste() {
  const a = document.activeElement;
  if (!a || !a.closest(".start-regler, [role='row'], tr, [role='treeitem'], .tab-titel")) { bereichGehe("b"); return; }
  const nicht = a.dispatchEvent(new KeyboardEvent("keydown", { key: "ContextMenu", code: "ContextMenu", bubbles: true, cancelable: true }));
  if (nicht) melde("hinweis", "Hier gibt es kein Kontextmenü.");
}

/** Pfeil auf/ab in einer Tabelle ohne eigene Zeilentastatur (D-292): auf einer fokussierbaren Zeile oder einem
 *  Link bzw. Knopf in ihr geht der Fokus zur Nachbarzeile (zur Zeile selbst, sonst zu ihrem ersten Bedienelement). */
function zeileWeiter(e) {
  if (e.defaultPrevented || (e.key !== "ArrowDown" && e.key !== "ArrowUp") || e.shiftKey) return false;
  const a = e.target;
  if (!a || !a.closest || !a.matches("tr[tabindex], a[href], button")) return false;
  const tr = a.closest("tr");
  const koerper = tr && tr.closest("tbody");
  if (!koerper || !aktuell || !aktuell.el || !aktuell.el.contains(koerper)) return false;
  const ziel = (z) => (z.matches("[tabindex]") ? z : [...z.querySelectorAll(FOKUSSIERBAR)].find(sichtbar));
  const zeilen = [...koerper.children].filter((z) => sichtbar(z) && ziel(z));
  const z = zeilen[zeilen.indexOf(tr) + (e.key === "ArrowDown" ? 1 : -1)];
  e.preventDefault();
  if (z) ziel(z).focus();
  return true;
}

// ------------------------------------------------------------------ Globale Tastatur (12.1)
document.addEventListener("keydown", (e) => {
  if (e.defaultPrevented) return;
  const ebene = obersteEbene();
  const strg = e.ctrlKey || e.metaKey;
  const taste = e.key.length === 1 ? e.key.toLowerCase() : e.key;
  const imText = istTexteingabe(document.activeElement);
  if (e.key === "Escape") {
    if (ebene) { e.preventDefault(); ebene.escape(); return; }
    if (bereichOffen) { e.preventDefault(); bereichBeenden(); return; }
    // D-287: Esc in Navigation oder Tab-Leiste führt zurück ins Blatt
    if (!imText && (navigation.contains(document.activeElement) || tabs.leiste.contains(document.activeElement))) {
      e.preventDefault();
      bereichGehe("b");
      return;
    }
    if (aktuell && aktuell.seite && aktuell.seite.escape) aktuell.seite.escape();
    return;
  }
  if (e.key === "F6" && !strg && !e.altKey) {
    e.preventDefault();
    if (!ebene) { bereichBeenden(); bereichReihum(e.shiftKey ? -1 : 1); }
    return;
  }
  if (e.key === "Tab" && ebene && ebene.tab) { ebene.tab(e); return; }
  if (strg && !e.altKey && (taste === "k" || (e.shiftKey && taste === "p"))) {
    e.preventDefault();
    if (!dialogOffen()) palette();
    return;
  }
  if (strg && !e.altKey && (taste === "z" || taste === "y")) {
    if (imText) return;                         // Text-Undo des Browsers (11)
    e.preventDefault();
    if (ebene) return;                          // bei offenem Dialog/Menü ohne Wirkung
    if (taste === "y" || e.shiftKey) wiederholen(); else rueckgaengig();
    return;
  }
  if (imText || ebene) return;
  if (!strg && !e.altKey && bereichTaste(e)) { e.preventDefault(); return; }
  if (!strg && !e.altKey && bewegen(e)) { e.preventDefault(); return; }
  if (!strg && !e.altKey && zeileWeiter(e)) return;
  // Kürzel der aktuellen Seite (Kontoblatt, D-167) vor den globalen Ein-Tasten-Kürzeln
  if (aktuell && aktuell.seite && aktuell.seite.kuerzel && aktuell.el && aktuell.el.isConnected && aktuell.seite.kuerzel(e)) {
    e.preventDefault();
    return;
  }
  if (e.altKey && !strg && /^Digit[1-9]$/.test(e.code)) {
    const z = NAV_ZIELE[Number(e.code.slice(5)) - 1];   // Alt+1 … Alt+7; Alt+8 ohne Wirkung (M28 2, D-173)
    const link = z ? tid(`nav-${z}`) : null;
    if (link) { e.preventDefault(); link.click(); }
    return;
  }
  if (strg || e.altKey) return;
  if (e.key === HILFE_TASTE) { e.preventDefault(); tastaturHilfe(); }
  if (e.key === "o") { e.preventDefault(); menueTaste(); }
});

// ------------------------------------------------------------------ Tabellen rollen in ihrem Rahmen (D-293)
// Spalten werden nicht mehr mitten im Wort umbrochen; reicht der Platz nicht, rollt die Tabelle waagerecht in einem
// eigenen Rahmen, nicht die ganze Seite. Die Buchungsliste ist keine Tabelle und bleibt unberührt.
function tabelleRahmen(t) {
  const eltern = t.parentElement;
  if (!eltern || eltern.classList.contains("tabelle-rahmen")) return;
  const rahmen = document.createElement("div");
  rahmen.className = "tabelle-rahmen";
  t.replaceWith(rahmen);
  rahmen.append(t);
}

new MutationObserver((liste) => {
  for (const m of liste) {
    for (const n of m.addedNodes) {
      if (n.nodeType !== 1) continue;
      if (n.matches("table.tabelle")) tabelleRahmen(n);
      else if (n.firstElementChild && !n.closest(".buchungsliste")) n.querySelectorAll("table.tabelle").forEach(tabelleRahmen);
    }
  }
}).observe(document.body, { childList: true, subtree: true });
document.querySelectorAll("table.tabelle").forEach(tabelleRahmen);

// ------------------------------------------------------------------ Offline (18)
const offlineHinweis = tid("offline-hinweis");

function offlineSetzen(ja) {
  if (ja === offline) return;
  offline = ja;
  offlineHinweis.hidden = !ja;
  clearTimeout(pruefTimer);
  if (ja) {
    // D-277: Geladene Seiten und Tabs bleiben stehen (der Hinweis nennt sie veraltet); nach der Rückkehr laden sie neu.
    pruefWartezeit = 1000;
    pruefungPlanen();
  }
}

// Rückkehr (D-276): Der Hinweis erscheint auch, wenn nur eine Anfrage scheitert (Handy: Seite war im Hintergrund
// eingefroren). Das Ereignis „online“ kommt dann nie; deshalb prüft die Oberfläche die Verbindung selbst – in
// wachsenden Abständen und sofort, wenn die Seite wieder sichtbar wird.
const PRUEF_HOECHSTENS = 30000;
let pruefTimer = null;
let pruefWartezeit = 1000;
let pruefung = null;

function pruefungPlanen() {
  clearTimeout(pruefTimer);
  if (!offline || document.visibilityState === "hidden") return;   // verborgen: „visibilitychange“ prüft
  pruefTimer = setTimeout(verbindungPruefen, pruefWartezeit);
  pruefWartezeit = Math.min(pruefWartezeit * 2, PRUEF_HOECHSTENS);
}

function verbindungPruefen() {
  if (!offline) return Promise.resolve();
  if (!pruefung) {
    clearTimeout(pruefTimer);
    pruefung = (async () => {
      try { await anmeldungLaden(); } catch (e) { pruefungPlanen(); return; }   // weiter offline (auch 502 des Proxys)
      offlineSetzen(false);
      // geladene Seite: mit dem Stand des Servers neu laden, Auswahl und Rollposition bleiben; andere Tabs veralten
      await zeigen(aktuell && aktuell.geladen ? { behalten: true } : undefined);
      await benachrichtigungenZaehlen();
      sperrStatusPruefen();
    })().finally(() => { pruefung = null; });
  }
  return pruefung;
}
const sofortPruefen = () => { if (offline && document.visibilityState !== "hidden") verbindungPruefen(); };

beiOffline(() => offlineSetzen(true));
window.addEventListener("offline", () => offlineSetzen(true));
window.addEventListener("online", sofortPruefen);
window.addEventListener("pageshow", sofortPruefen);
document.addEventListener("visibilitychange", sofortPruefen);

// ------------------------------------------------------------------ Start
// ------------------------------------------------------------------ D-129: gesperrte Geheimnisse
let sperrLeiste = null;
export async function sperrStatusPruefen() {
  let st;
  try { st = await api("GET", "/api/geheimnisse/schutz"); } catch { return; }
  if (!st.gesperrt) { if (sperrLeiste) sperrLeiste.hidden = true; return; }
  if (!sperrLeiste) {
    sperrLeiste = h("div", { class: "sperr-leiste", tid: "sperr-leiste", role: "status" },
      h("span", null, "Kontor ist gesperrt: Bankabruf und Mail-Abgleich laufen erst nach dem Entsperren mit dem Login-Passwort."),
      knopf("Entsperren …", { tid: "sperr-entsperren", class: "knopf knopf-haupt", onclick: (e) => entsperrDialog(e.currentTarget) }));
    const ziel = document.getElementById("tab-leiste");
    ziel.parentNode.insertBefore(sperrLeiste, ziel);
  }
  sperrLeiste.hidden = false;
}
export function entsperrDialog(ausloeser) {
  return dialog("entsperren-dialog", "Kontor entsperren", (inhalt, d) => {
    const pw = h("input", { type: "password", tid: "entsperren-passwort", autocomplete: "current-password" });
    const ok = knopf("Entsperren", { tid: "entsperren-ok", class: "knopf knopf-haupt" });
    const los = async () => {
      const wert = pw.value;
      pw.value = "";
      if (!wert) { d.fehler("Bitte das Login-Passwort eingeben."); return; }
      try { await api("POST", "/api/geheimnisse/entsperren", { passwort: wert }); }
      catch (e) { d.fehler(e.message); pw.focus(); return; }
      d.schliessen(true);
      melde("erfolg", "Entsperrt.");
      await sperrStatusPruefen();
    };
    ok.addEventListener("click", los);
    pw.addEventListener("keydown", (e) => { if (e.key === "Enter") { e.preventDefault(); los(); } });
    inhalt.append(h("p", null, "Bank-PIN und Mail-Zugänge liegen verschlüsselt vor. Das Login-Passwort öffnet sie; danach öffnet jedes angemeldete Gerät sie auch nach einem Neustart oder Update wieder selbst."),
      feld("Login-Passwort", pw), knopfLeiste(ok, knopf("Abbrechen", { onclick: () => d.schliessen(null) })));
  }, { ausloeser, fokus: (box) => box.querySelector("[data-testid=entsperren-passwort]") }).ergebnis;   // M26 36.5 (D-172)
}

// ------------------------------------------------------------------ Sperr-PIN je Gerät (D-345, geraetesperre.md)
// Der Server entscheidet, ob das Gerät gesperrt ist (fünf Minuten im Hintergrund oder ohne Anfrage) und beantwortet
// dann jede Datenanfrage mit 423. Die Oberfläche meldet nur das Verlassen und die Rückkehr und zeigt die Sperrseite.
// D-351 (Datenschutz, „im Zweifel verdeckt“): Inhalt ist nur zu sehen, wenn der Server die Sitzung ausdrücklich als
// offen bestätigt hat. Schweigt er (offline, Netz nach dem Entsperren des Handys noch nicht da, Proxy-Fehler), bleibt
// die Anwendung verdeckt; ist nach der Uhr des Geräts die Frist ohne bestätigte Antwort abgelaufen, erscheint die
// Sperrseite. Ein Merker im Browser (`kontor.geraet`: nur „PIN vorhanden“ und Frist, nie die PIN) verdeckt schon beim
// ersten Zeichnen (thema.js), bevor ein Modul läuft oder der Server geantwortet hat.
const GERAET_SCHLUESSEL = "kontor.geraet";
const geraetMerker = (() => {
  try { const m = JSON.parse(localStorage.getItem(GERAET_SCHLUESSEL)); return m && m.pin === true ? m : null; } catch (e) { return null; }
})();
const geraet = { pin: !!geraetMerker, sperreNach: (geraetMerker && geraetMerker.frist) || 300, versteckt: null, seite: null,
  warten: null, fertig: null, nachladen: false, taste: null, abdeckung: null, hinweis: null, wiederTimer: null, wiederWarten: 2000,
  datenschutz: null, voll: false };   // D-367: Zustand laut Server; `voll` = die Seite fragt nur nach der vollen Anzeige

function geraetMerken() {
  try {
    if (geraet.pin) localStorage.setItem(GERAET_SCHLUESSEL, JSON.stringify({ pin: true, frist: geraet.sperreNach }));
    else localStorage.removeItem(GERAET_SCHLUESSEL);
  } catch (e) { /* ohne Speicher: verdeckt erst ab der Antwort des Servers */ }
}

// Anwendung zeichnen und bedienbar machen – nur hier, und nur wenn weder Abdeckung noch Sperrseite steht
function geraetInhaltFreigeben() {
  if (geraet.abdeckung || geraet.seite) return;
  delete document.documentElement.dataset.geraet;
  document.documentElement.style.visibility = "";
  const appEl = tid("app");
  appEl.style.visibility = "";
  appEl.inert = false;
  appEl.removeAttribute("aria-hidden");
}

function geraetInhaltSperren() {
  document.documentElement.dataset.geraet = "verdeckt";
  document.documentElement.style.visibility = "";   // vom Kopfskript: ab jetzt verdeckt nur die Anwendung
  const appEl = tid("app");
  appEl.style.visibility = "hidden";                 // unabhängig vom Stylesheet
  appEl.inert = true;
  appEl.setAttribute("aria-hidden", "true");
}

// Frist ohne bestätigte Antwort abgelaufen (nach der Uhr des Geräts): der Server hat dann sicher gesperrt
// D-367 Datenschutzmodus: Zustand vom Server übernehmen. Ein Wechsel lädt die Seite neu, damit kein Tab und kein Dialog Werte
// des anderen Zustands behält; bis dahin bleibt alles verdeckt. Rückgabe true = es wird neu geladen.
const datenschutzKnopf = tid("datenschutz-knopf");
function datenschutzUebernehmen(st) {
  const ein = !!st.datenschutz;
  if (geraet.datenschutz !== null && geraet.datenschutz !== ein) {
    geraetInhaltSperren();
    location.reload();
    return true;
  }
  geraet.datenschutz = ein;
  document.documentElement.dataset.datenschutz = ein ? "ja" : "nein";
  datenschutzKnopf.hidden = !st.verfuegbar;
  datenschutzKnopf.title = ein ? "Datenschutzmodus ist an. Volle Anzeige mit der Sperr-PIN" : "Datenschutzmodus: Kontostände und Einnahmen verdecken";
  datenschutzKnopf.setAttribute("aria-label", datenschutzKnopf.title);
  datenschutzKnopf.firstElementChild.className = `sym sym-auge${ein ? "-zu" : ""}`;
  return false;
}
datenschutzKnopf.addEventListener("click", async () => {
  if (geraet.datenschutz) { geraetSperrseite(""); return; }
  if (!geraet.pin) {
    melde("hinweis", "Lege zuerst eine Sperr-PIN fest. Sie führt aus dem Datenschutzmodus zurück zur vollen Anzeige.");
    gehe("/einstellungen?bereich=sicherheit");
    return;
  }
  try { datenschutzUebernehmen(await api("POST", "/api/geraet/datenschutz")); } catch (e) { behandeln(e); }
});
// Verdeckte Beträge und Flächen: Antippen fragt nach der Sperr-PIN, statt die Zeile dahinter auszulösen
document.addEventListener("click", (e) => {
  if (!geraet.datenschutz || !(e.target instanceof Element) || !e.target.closest(".geschuetzt")) return;
  e.preventDefault();
  e.stopPropagation();
  geraetSperrseite("");
}, true);
window.addEventListener("kontor-volle-anzeige", (e) => { if (geraet.datenschutz) geraetSperrseite(e.detail || ""); else melde("fehler", e.detail); });

const geraetFristAbgelaufen = () => Date.now() - serverKontakt.zeit >= geraet.sperreNach * 1000;

// D-350: Abdeckung beim Verlassen. Geht Kontor in den Hintergrund, verschwindet der Inhalt sofort hinter einer
// deckenden Fläche; erst die Antwort des Servers bei der Rückkehr gibt ihn wieder frei oder zeigt die Sperrseite.
// So blitzt die zuletzt gezeigte Seite (Kontoblatt …) nie vor der PIN-Abfrage auf.
function geraetAbdecken() {
  if (!geraet.pin || geraet.abdeckung || geraet.seite) return;
  geraetInhaltSperren();
  geraet.hinweis = h("p", { class: "geraet-abdeckung-hinweis", tid: "geraet-abdeckung-hinweis", role: "status", hidden: true });
  geraet.abdeckung = h("div", { class: "geraet-sperre geraet-abdeckung", tid: "geraet-abdeckung" },
    h("span", { class: "geraet-abdeckung-marke" }, "Kontor"), geraet.hinweis);
  document.body.append(geraet.abdeckung);
}

function geraetAufdecken() {
  clearTimeout(geraet.wiederTimer);
  geraet.wiederWarten = 2000;
  if (geraet.abdeckung) { geraet.abdeckung.remove(); geraet.abdeckung = null; geraet.hinweis = null; }
  geraetInhaltFreigeben();
}

// Server schweigt: verdeckt bleiben und es wieder versuchen (wachsende Abstände, sofort bei „online“)
function geraetWiederFragen() {
  if (geraet.hinweis) {
    geraet.hinweis.textContent = "Keine Verbindung zum Server. Kontor öffnet sich, sobald der Server die Sitzung bestätigt.";
    geraet.hinweis.hidden = false;
  }
  clearTimeout(geraet.wiederTimer);
  if (document.visibilityState === "hidden") return;   // verborgen: die Rückkehr fragt
  geraet.wiederTimer = setTimeout(geraetRueckkehr, geraet.wiederWarten);
  geraet.wiederWarten = Math.min(geraet.wiederWarten * 2, 30000);
}

async function geraetStatus() {
  const gesendet = Date.now();
  try {
    const st = await api("GET", "/api/geraet");
    geraet.pin = !!(st.verfuegbar && st.pin_gesetzt);
    geraet.sperreNach = st.sperre_nach_sekunden || 300;
    if (geraet.pin && !st.gesperrt) serverKontakt.bestaetigt(gesendet);
    geraetMerken();
    if (datenschutzUebernehmen(st)) return new Promise(() => { /* Seite lädt neu */ });
    return st;
  } catch (e) { return null; }
}

/** Sperrseite. Mit `grund` (Text, auch leer) fragt sie aus dem Datenschutzmodus heraus nach der vollen Anzeige und lässt sich
 *  verlassen (D-367); wird das Gerät inzwischen gesperrt, ersetzt die Sperrseite sie. */
function geraetSperrseite(grund) {
  const voll = grund !== undefined;
  if (geraet.seite && (voll || !geraet.voll)) return geraet.warten;
  if (geraet.seite) geraet.seite.remove();
  geraet.seitSperre = Date.now();   // D-374: nur eine danach gestellte Rückfrage darf die Sperrseite schließen
  geraet.voll = voll;
  geraet.warten = new Promise((r) => { geraet.fertig = r; });
  geraetInhaltSperren();
  const fehler = h("p", { class: "fehler", role: "alert", tid: "geraet-sperre-fehler", hidden: true });
  const zeigeFehler = (text) => { fehler.textContent = text; fehler.hidden = !text; };
  // Kein Eingabefeld (D-349): Ein fokussiertes Feld blendet auf manchen Handys trotz inputmode="none" die
  // Systemtastatur ein, die beim ersten Tippen wieder verschwindet und das Layout springen lässt. Die PIN entsteht
  // im Speicher; eingegeben wird über das eigene Ziffernfeld oder eine echte Tastatur (Ziffern, Rücktaste).
  let wert = "";
  const punkte = h("div", { class: "pin-punkte", tid: "geraet-sperre-pin", role: "status", "aria-live": "polite",
    "data-laenge": "0", "aria-label": "Sperr-PIN, 0 von 4 Ziffern" }, ...[0, 1, 2, 3].map(() => h("span", { class: "pin-punkt" })));
  const anzeigen = () => {
    punkte.dataset.laenge = String(wert.length);
    punkte.setAttribute("aria-label", `Sperr-PIN, ${wert.length} von 4 Ziffern`);
    [...punkte.children].forEach((el, i) => el.classList.toggle("voll", i < wert.length));
  };
  const pw = h("input", { type: "password", autocomplete: "current-password", tid: "geraet-sperre-passwort" });
  const neuPin = h("input", { type: "password", inputmode: "numeric", pattern: "[0-9]{4}", maxlength: "4", autocomplete: "off",
    tid: "geraet-sperre-neue-pin", class: "pin-feld" });
  let laeuft = false;
  const oeffnen = (st) => {
    serverKontakt.zeit = Date.now();
    if (!datenschutzUebernehmen(st)) geraetSperrseiteSchliessen();
  };
  const senden = async () => {
    const versuch = wert;
    if (laeuft || !/^[0-9]{4}$/.test(versuch)) return;
    laeuft = true;
    try {
      const st = await api("POST", "/api/geraet/entsperren", { pin: versuch });
      if (voll && st.datenschutz) zeigeFehler("Das ist die Datenschutz-PIN. Die volle Anzeige öffnet die Sperr-PIN.");
      else oeffnen(st);
    } catch (e) {
      if (e.code === "pin_falsch") {
        const rest = e.details && e.details.versuche_uebrig;
        zeigeFehler(`Falsche PIN. Noch ${rest} ${rest === 1 ? "Versuch" : "Versuche"}, danach wird das Gerät abgemeldet.`);
      } else if (e.offline) zeigeFehler("Keine Verbindung zum Server. Die PIN lässt sich erst prüfen, wenn er erreichbar ist.");
      else zeigeFehler(e.message);
    } finally { laeuft = false; wert = ""; anzeigen(); }
  };
  const tippen = (z) => {
    if (laeuft || wert.length >= 4) return;
    zeigeFehler("");
    wert += z;
    anzeigen();
    if (wert.length === 4) senden();
  };
  const loeschen = () => { if (!laeuft) { wert = wert.slice(0, -1); anzeigen(); } };
  const taste = (text, tidName, tun, label) => {
    const b = h("button", { type: "button", class: "ziffer", tid: tidName, "aria-label": label || text }, text);
    b.addEventListener("click", () => { if (!laeuft) tun(); });
    return b;
  };
  const ziffer = (z) => taste(String(z), `geraet-sperre-taste-${z}`, () => tippen(String(z)));
  const ziffernfeld = h("div", { class: "ziffernfeld", tid: "geraet-sperre-ziffernfeld" },
    ...[1, 2, 3, 4, 5, 6, 7, 8, 9].map(ziffer),
    h("span", { "aria-hidden": "true" }),
    ziffer(0),
    taste("⌫", "geraet-sperre-loeschen", loeschen, "Letzte Ziffer löschen"));
  const pinForm = h("form", { class: "geraet-sperre-form", tid: "geraet-sperre-form" }, punkte, ziffernfeld);
  // echte Tastatur: Ziffern und Rücktaste, solange „PIN vergessen“ nicht offen ist (das Formular dort tippt normal)
  geraet.taste = (e) => {
    if (voll && e.key === "Escape") { e.preventDefault(); zurueck.click(); return; }
    if (vergessenForm.hidden === false || e.ctrlKey || e.metaKey || e.altKey) return;
    if (/^[0-9]$/.test(e.key)) { e.preventDefault(); tippen(e.key); }
    else if (e.key === "Backspace") { e.preventDefault(); loeschen(); }
  };
  pinForm.addEventListener("submit", (e) => { e.preventDefault(); senden(); });
  const vergessenForm = h("form", { class: "geraet-sperre-form", tid: "geraet-sperre-vergessen-form", hidden: true },
    h("p", null, "Mit dem Haushaltspasswort öffnen und eine neue PIN für dieses Gerät festlegen."),
    feld("Haushaltspasswort", pw), feld("Neue PIN (4 Ziffern)", neuPin),
    h("div", { class: "knopf-leiste" }, h("button", { type: "submit", class: "knopf knopf-haupt", tid: "geraet-sperre-vergessen-ok" }, "Öffnen")));
  vergessenForm.addEventListener("submit", async (e) => {
    e.preventDefault();
    const passwort = pw.value, neu = neuPin.value;
    if (!/^[0-9]{4}$/.test(neu)) { zeigeFehler("Die neue PIN besteht aus genau vier Ziffern."); return; }
    pw.value = ""; neuPin.value = "";
    try { oeffnen(await api("POST", "/api/geraet/pin/vergessen", { passwort, pin: neu })); melde("erfolg", "Neue Sperr-PIN festgelegt."); }
    catch (f) { zeigeFehler(f.message); pw.focus(); }
  });
  const vergessen = h("button", { type: "button", class: "knopf-link", tid: "geraet-sperre-vergessen" }, "PIN vergessen?");
  vergessen.addEventListener("click", () => {
    vergessenForm.hidden = false; pinForm.hidden = true; vergessen.hidden = true; zeigeFehler(""); pw.focus();
  });
  const raus = h("button", { type: "button", class: "knopf-link", tid: "geraet-sperre-abmelden" }, "Abmelden");
  raus.addEventListener("click", () => abmelden());
  // Zurück in den Datenschutzmodus: erst abdecken und den Server fragen, das Gerät kann inzwischen gesperrt sein (D-351)
  const zurueck = h("button", { type: "button", class: "knopf-link", tid: "geraet-sperre-zurueck" }, "Zurück");
  zurueck.addEventListener("click", () => { geraet.seite.remove(); geraet.seite = null; geraet.taste = null; geraetRueckkehr(); });
  const titel = h("h1", { id: "geraet-sperre-titel", tabindex: "-1" }, voll ? "Volle Anzeige" : "Kontor ist gesperrt");
  // eigene Seite statt dialog(): kein Schließen mit Esc, die Anwendung dahinter ist inert (D-345)
  geraet.seite = h("section", { class: "geraet-sperre", tid: "geraet-sperre", "aria-labelledby": "geraet-sperre-titel" },
  h("div", { class: "geraet-sperre-box" },
    titel,
    voll && grund ? h("p", { tid: "geraet-sperre-grund" }, grund) : null,
    h("p", null, voll ? "Die Sperr-PIN zeigt auch Kontostände und Einnahmen." : "Bitte die Sperr-PIN dieses Geräts eingeben."),
    pinForm, vergessenForm, fehler, h("div", { class: "geraet-sperre-links" }, voll ? zurueck : null, vergessen, raus)));
  document.body.append(geraet.seite);
  if (geraet.abdeckung) { geraet.abdeckung.remove(); geraet.abdeckung = null; geraet.hinweis = null; }   // Sperrseite ersetzt die Abdeckung
  clearTimeout(geraet.wiederTimer);
  titel.focus({ preventScroll: true });   // Fokus ohne Eingabefeld: keine Systemtastatur
  return geraet.warten;
}

// Tasten erreichen gesperrt nur die Sperrseite (keine Kürzel der Anwendung dahinter)
window.addEventListener("keydown", (e) => {
  if (!geraet.seite) return;
  e.stopImmediatePropagation();
  if (geraet.taste) geraet.taste(e);
}, true);

function geraetSperrseiteSchliessen() {
  if (geraet.seite) { geraet.seite.remove(); geraet.seite = null; geraet.taste = null; }
  geraetAufdecken();
  if (geraet.fertig) { const f = geraet.fertig; geraet.fertig = null; f(true); }
}

async function geraetRueckkehr() {
  if (!geraet.pin) return;
  geraetAbdecken();   // falls das Verlassen nicht gemeldet wurde: erst abdecken, dann fragen
  // Länger weg als die Frist (oder so lange ohne bestätigte Antwort): gleich die Sperrseite, der Server bestätigt
  const lange = (geraet.versteckt !== null && Date.now() - geraet.versteckt >= geraet.sperreNach * 1000)
    || (geraet.versteckt === null && geraetFristAbgelaufen());
  geraet.versteckt = null;
  if (lange) geraetSperrseite();
  let st = null;
  const gesendet = Date.now();
  try { st = await api("POST", "/api/geraet/vordergrund"); } catch (e) {
    // D-351: Server schweigt – nie aufdecken. Verdeckt bleiben, bei abgelaufener Frist die Sperrseite.
    if (!geraet.seite && geraetFristAbgelaufen()) geraetSperrseite();
    else if (!geraet.seite) geraetWiederFragen();
    return;
  }
  if (datenschutzUebernehmen(st)) return;
  if (st.gesperrt) {
    if (!geraet.seite || geraet.voll) await geraetSperrseite();
  } else {
    serverKontakt.bestaetigt(gesendet);
    // D-374: Die Antwort gilt für den Zeitpunkt des Absendens; liegt er weiter zurück als die Frist, öffnet sie nichts
    if (geraetFristAbgelaufen()) geraetSperrseite();
    else if (!geraet.seite || gesendet >= geraet.seitSperre) geraetSperrseiteSchliessen();
  }
}

document.addEventListener("visibilitychange", () => {
  if (!geraet.pin) return;
  if (document.visibilityState === "hidden") {
    geraetAbdecken();
    geraet.versteckt = Date.now();
    clearTimeout(geraet.wiederTimer);
    api("POST", "/api/geraet/hintergrund", undefined, { keepalive: true }).catch(() => { /* ohne Meldung gilt die Frist ohne Anfrage */ });
  } else geraetRueckkehr();
});
window.addEventListener("pageshow", (e) => { if (e.persisted) geraetRueckkehr(); });
window.addEventListener("pagehide", () => geraetAbdecken());
document.addEventListener("freeze", () => geraetAbdecken());
window.addEventListener("online", () => { if (geraet.abdeckung && !geraet.seite) { geraet.wiederWarten = 2000; geraetRueckkehr(); } });
// 423: Sperrseite (falls nicht schon da) und nach dem Öffnen die abgewiesene Seite einmal neu laden
window.addEventListener("kontor-geraet-gesperrt", async () => {
  if (geraet.nachladen) return;
  geraet.nachladen = true;
  try { await geraetSperrseite(); } finally { geraet.nachladen = false; }
  await zeigen({ behalten: true });
});
window.addEventListener("kontor-geraet", async () => {
  await geraetStatus();
  if (!geraet.pin) geraetAufdecken();
});
// D-351: sichtbar, aber ohne bestätigte Antwort über die Frist (offline): sperren wie der Server
setInterval(() => {
  if (geraet.pin && (!geraet.seite || geraet.voll) && document.visibilityState !== "hidden" && geraetFristAbgelaufen()) geraetSperrseite();
}, 15000);

// Start mit Sperr-PIN: verdeckt (seit dem ersten Zeichnen, thema.js), bis der Server antwortet
async function geraetStart() {
  if (geraet.pin) geraetAbdecken();
  const st = anmeldung.aktiv || geraet.pin ? await geraetStatus() : null;
  if (st === null) {
    if (geraet.pin) geraetWiederFragen();   // Server schweigt: verdeckt bleiben (die Seite lädt dahinter)
    else geraetAufdecken();
    return;
  }
  if (st.gesperrt || (geraet.pin && geraetFristAbgelaufen())) await geraetSperrseite();
  else geraetAufdecken();
}

async function start() {
  stapelAnzeigen();
  if (!navigator.onLine) offlineSetzen(true);
  try { await anmeldungLaden(); } catch (e) { behandeln(e); }
  await geraetStart();   // D-345/D-351: gesperrtes Gerät erst öffnen, dann laden; ohne Antwort verdeckt
  try { await personenLaden(); } catch (e) { behandeln(e); }   // D-324: vor der ersten Seite (Bestätigen, Tags)
  await zeigen();
  personEinrichten();
  sperrStatusPruefen();
  window.addEventListener("kontor-sperre", sperrStatusPruefen);
  app.dataset.bereit = "ja";
  benachrichtigungenZaehlen();
  ausgleichPaarePruefen();
  bestandMerken();
  setInterval(() => { benachrichtigungenZaehlen(); sperrStatusPruefen(); ausgleichPaarePruefen(); bestandPruefen(); }, 60000);
  if ("serviceWorker" in navigator) {
    navigator.serviceWorker.register("/sw.js", { scope: "/" }).catch(() => { /* ohne Service Worker weiter */ });
  }
}

window.addEventListener("unhandledrejection", (e) => {
  // Sicherheitsnetz: keine unbehandelten Ablehnungen (1 Nr. 7); Fehler als Meldung zeigen
  e.preventDefault();
  behandeln(e.reason);
});

start();

export { ebenen };

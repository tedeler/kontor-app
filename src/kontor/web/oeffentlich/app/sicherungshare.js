// Share für die Sicherungspunkte (D-341, sicherungspunkte.md 9, oberflaeche.md 53): Kachel auf /sicherung, Fenster
// zum Einrichten (SMB oder eingehängtes Verzeichnis, Verbindung prüfen) und Fenster zum Wiederherstellen aus dem
// Share (Ablagen dieser und früherer Installationen, Punkte, Probelauf, Einspielen). Das Passwort wird nur gesendet,
// nie angezeigt. Alle Texte über h()/textContent.
import { aktion, api, h, melde, zeitText } from "./kern.js";
import { bestaetigen, dialog, feld, imDialog, knopf, knopfLeiste } from "./ui.js";

function anzahl(n, eins, viele) { return n === 1 ? `1 ${eins}` : `${n} ${viele}`; }

/** Kachel „Share“: Ziel, Stand des Spiegels, Knöpfe. */
export function shareKachel(share, st, neuLaden, groesseText) {
  const s = st.share || { eingerichtet: false };
  const einrichten = knopf(share.eingerichtet ? "Einstellungen …" : "Share einrichten …", { tid: "share-einrichten",
    onclick: (e) => shareDialog(share, e.currentTarget, neuLaden) });
  if (!share.eingerichtet) {
    return h("section", { class: "karte sp-kachel", tid: "sicherung-share", "data-zustand": "offen" },
      h("h3", null, "Share"),
      h("p", null, "Kein Share eingerichtet. Die Sicherungen liegen nur auf diesem Server."),
      h("p", { class: "klein" }, "Mit einem Share (zum Beispiel einer Freigabe auf dem NAS) liegt jeder Punkt zusätzlich "
        + "auf einem zweiten Gerät und lässt sich auch nach einem Ausfall dieses Servers wiederherstellen."),
      knopfLeiste(einrichten));
  }
  const fehler = s.fehler;
  let text;
  let zustand;
  if (fehler) {
    text = `${fehler.text} Seit ${zeitText(fehler.seit)}`
      + (s.ausstehend ? ` · ${anzahl(s.ausstehend, "Punkt steht", "Punkte stehen")} aus.` : ".");
    zustand = "fehler";
  } else if (s.ausstehend) {
    text = `${anzahl(s.ausstehend, "Punkt wird", "Punkte werden")} in Kürze übertragen.`;
    zustand = "offen";
  } else if (s.zuletzt_gespiegelt) {
    text = `Alle Punkte liegen auch auf dem Share · zuletzt übertragen ${zeitText(s.zuletzt_gespiegelt)}`;
    zustand = "ok";
  } else {
    text = "Noch nichts übertragen.";
    zustand = "offen";
  }
  const jetzt = knopf("Jetzt übertragen", { tid: "share-spiegeln", onclick: async () => {
    jetzt.disabled = true;
    try {
      const r = await api("POST", "/api/sicherung/share/spiegeln");
      if (r.fehler) melde("fehler", r.fehler.text); else melde("erfolg", "Auf den Share übertragen.");
    } catch (f) { melde("fehler", f.message); }
    jetzt.disabled = false;
    await neuLaden();
  } });
  const zurueck = knopf("Aus dem Share wiederherstellen …", { tid: "share-wiederherstellen",
    onclick: (e) => wiederherstellenDialog(e.currentTarget, neuLaden, groesseText) });
  return h("section", { class: "karte sp-kachel", tid: "sicherung-share", "data-zustand": zustand },
    h("h3", null, "Share"),
    h("p", null, h("code", { tid: "share-ziel" }, share.ziel)),
    h("p", { class: fehler ? "fehler" : null, role: fehler ? "alert" : null, tid: "share-stand" }, text),
    knopfLeiste(jetzt, zurueck, einrichten));
}

// ------------------------------------------------------------------ Einrichten

function eingabe(tid, wert, attrs) {
  return h("input", { type: "text", tid, value: wert === null || wert === undefined ? "" : String(wert), ...(attrs || {}) });
}

export function shareDialog(share, ausloeser, neuLaden) {
  return dialog("share-dialog", "Share für die Sicherung", (inhalt, d) => {
    const art = share.art || "smb";
    const artSmb = h("input", { type: "radio", name: "share-art", value: "smb", tid: "share-art-smb", checked: art === "smb" });
    const artVz = h("input", { type: "radio", name: "share-art", value: "verzeichnis", tid: "share-art-verzeichnis",
      checked: art === "verzeichnis" });
    const server = eingabe("share-server", share.server, { placeholder: "zum Beispiel nas.fritz.box oder 192.168.178.20",
      autocomplete: "off", spellcheck: "false" });
    const port = eingabe("share-port", share.port || 445, { inputmode: "numeric", size: "6" });
    const freigabe = eingabe("share-freigabe", share.freigabe, { placeholder: "zum Beispiel Sicherung" });
    const pfad = eingabe("share-pfad", share.pfad, { placeholder: "zum Beispiel kontor (freiwillig)" });
    const benutzer = eingabe("share-benutzer", share.benutzer, { autocomplete: "off" });
    const domaene = eingabe("share-domaene", share.domaene, { autocomplete: "off" });
    const passwort = h("input", { type: "password", tid: "share-passwort", autocomplete: "new-password",
      placeholder: share.passwort_gesetzt ? "gespeichert – leer lassen, um es zu behalten" : "" });
    const verschluesseln = h("input", { type: "checkbox", tid: "share-verschluesseln",
      checked: share.verschluesseln !== false });
    const verzeichnis = eingabe("share-verzeichnis", share.verzeichnis, { placeholder: "/mnt/nas/sicherung" });
    const smbTeil = h("div", { class: "share-smb" }, feld("Server", server), feld("Port", port), feld("Freigabe", freigabe),
      feld("Unterordner", pfad, "Wird angelegt, wenn es ihn noch nicht gibt."), feld("Benutzer", benutzer),
      feld("Passwort", passwort, "Liegt verschlüsselt im Geheimnisspeicher und erscheint nirgends."),
      h("details", null, h("summary", null, "Erweitert"), feld("Domäne bzw. Arbeitsgruppe", domaene),
        h("label", { class: "schalter-zeile" }, verschluesseln, " SMB-Verschlüsselung verlangen (empfohlen; braucht SMB 3)")));
    const vzTeil = h("div", { class: "share-verzeichnis" }, feld("Verzeichnis", verzeichnis,
      "Ein vom System eingehängter Share. Kontor legt das Verzeichnis selbst nie an; fehlt es, gilt der Share als nicht erreichbar."));
    const umschalten = () => { smbTeil.hidden = !artSmb.checked; vzTeil.hidden = !artVz.checked; };
    artSmb.addEventListener("change", umschalten);
    artVz.addEventListener("change", umschalten);
    umschalten();
    const ausgabe = h("div", { "aria-live": "polite", tid: "share-pruefung" });
    const koerper = () => {
      if (artVz.checked) return { art: "verzeichnis", verzeichnis: verzeichnis.value.trim() };
      const k = { art: "smb", server: server.value.trim(), port: Number(port.value.trim() || 445),
        freigabe: freigabe.value.trim(), pfad: pfad.value.trim() || null, benutzer: benutzer.value.trim() || null,
        domaene: domaene.value.trim() || null, verschluesseln: verschluesseln.checked };
      if (passwort.value) k.passwort = passwort.value;
      return k;
    };
    const pruefen = knopf("Verbindung prüfen", { tid: "share-pruefen", onclick: () => imDialog(d, pruefen, async () => {
      ausgabe.replaceChildren(h("p", { class: "klein" }, "Verbindung wird geprüft …"));
      const r = await api("POST", "/api/sicherung/share/pruefen", koerper());
      ausgabe.replaceChildren(r.ok ? h("p", { class: "erfolg", "data-ok": "ja" }, "Verbindung in Ordnung: schreiben, lesen und löschen gehen.")
        : h("p", { class: "fehler", role: "alert", "data-ok": "nein" }, r.fehler.text));
    }) });
    const speichern = knopf("Speichern", { tid: "share-speichern", class: "knopf knopf-haupt", onclick: () => imDialog(d, speichern, async () => {
      await api("PUT", "/api/sicherung/share", koerper());
      d.schliessen(true);
      const r = await api("POST", "/api/sicherung/share/spiegeln").catch(() => null);
      if (r && r.fehler) melde("fehler", `Gespeichert, aber: ${r.fehler.text}`);
      else melde("erfolg", "Share gespeichert; die Sicherungspunkte werden übertragen.");
      await neuLaden();
    }) });
    const entfernen = share.eingerichtet ? knopf("Share entfernen", { tid: "share-entfernen", class: "knopf knopf-gefahr",
      onclick: async (e) => {
        if (!(await bestaetigen("Kontor überträgt danach nichts mehr auf den Share. Die Dateien dort bleiben liegen.",
          { ja: "Share entfernen", ausloeser: e.currentTarget }))) return;
        await imDialog(d, entfernen, async () => { await api("DELETE", "/api/sicherung/share"); d.schliessen(true); await neuLaden(); });
      } }) : null;
    inhalt.append(
      h("fieldset", { class: "share-art" }, h("legend", null, "Art"),
        h("label", null, artSmb, " SMB-Freigabe (NAS, Windows, Samba) – Kontor verbindet sich selbst"),
        h("label", null, artVz, " Eingehängtes Verzeichnis")),
      smbTeil, vzTeil, ausgabe,
      h("p", { class: "klein" }, "Jeder Sicherungspunkt wird nach dem Anlegen auf den Share übertragen, in einen eigenen "
        + "Ordner dieser Installation. Ausgedünnte Punkte verschwinden dort ebenfalls."),
      knopfLeiste(speichern, pruefen, entfernen, knopf("Abbrechen", { onclick: () => d.schliessen(null) })));
  }, { ausloeser, klasse: "dialog-breit" });
}

// ------------------------------------------------------------------ Wiederherstellen

function ablageText(a) {
  const wer = a.diese ? "Diese Installation" : `Frühere Installation${a.rechner ? ` auf „${a.rechner}“` : ""}`;
  return `${wer} · ${anzahl(a.punkte, "Punkt", "Punkte")}${a.neuester ? ` · neuester ${zeitText(a.neuester)}` : ""}`;
}

export function wiederherstellenDialog(ausloeser, neuLaden, groesseText) {
  return dialog("share-wiederherstellen-dialog", "Aus dem Share wiederherstellen", (inhalt, d) => {
    const ablagenEl = h("div", { tid: "share-ablagen", "data-geladen": "nein" }, h("p", { class: "leer" }, "Wird geladen …"));
    const punkteEl = h("div", { tid: "share-punkte" });
    const ausgabe = h("div", { "aria-live": "polite", tid: "share-wirkung" });

    async function punkteZeigen(a) {
      ausgabe.replaceChildren();
      punkteEl.replaceChildren(h("p", { class: "leer" }, "Wird geladen …"));
      const r = await api("GET", `/api/sicherung/share/ablagen/${a.ablage}/punkte`);
      const basis = `/api/sicherung/share/ablagen/${a.ablage}/punkte`;
      punkteEl.replaceChildren(r.punkte.length ? h("ol", { class: "pr-tag-liste share-punkte" }, r.punkte.map((p) => {
        const einspielen = knopf("Einspielen …", { tid: `share-einspielen-${p.kennung}`, class: "knopf pr-aktion",
          onclick: () => imDialog(d, einspielen, async () => {
            const probe = await api("POST", `${basis}/${p.kennung}/einspielen?trocken=true`);
            if (!probe.geaendert) { ausgabe.replaceChildren(h("p", null, "Dieser Stand entspricht dem aktuellen Bestand.")); return; }
            const ok = await bestaetigen(`Der aktuelle Stand wird vorher gesichert, danach werden alle Daten durch den Stand vom `
              + `${zeitText(p.zeitpunkt)} vom Share ersetzt. Zugangsdaten und Anmeldung bleiben.`,
            { ja: "Bestand ersetzen", ausloeser: einspielen });
            if (!ok) return;
            await aktion(() => api("POST", `${basis}/${p.kennung}/einspielen?bestaetigt=true`),
              { stillBeiFehler: true, danach: () => d.schliessen(true), erfolg: `Stand vom ${zeitText(p.zeitpunkt)} aus dem Share hergestellt.` });
            await neuLaden();
          }) });
        return h("li", { class: "pr-zeile sp-zeile", tid: `share-punkt-${p.kennung}` },
          h("time", { class: "pr-zeit", datetime: p.zeitpunkt }, zeitText(p.zeitpunkt)),
          h("div", { class: "pr-inhalt" }, h("span", { class: "pr-titel" }, p.name || (p.anker ? "vollständige Sicherung" : "Änderungen")),
            h("div", { class: "pr-unter" }, h("span", { class: "pr-hinweis" }, groesseText(p.groesse)))),
          h("div", { class: "pr-aktionen" }, einspielen,
            h("a", { class: "knopf pr-aktion", href: `${basis}/${p.kennung}/datei`, download: "" }, "Herunterladen")));
      })) : h("p", { class: "leer" }, "Diese Ablage enthält keine Punkte."));
    }

    api("GET", "/api/sicherung/share/ablagen").then((r) => {
      ablagenEl.dataset.geladen = "ja";
      if (!r.ablagen.length) { ablagenEl.replaceChildren(h("p", { class: "leer" }, "Auf dem Share liegen noch keine Sicherungen.")); return; }
      const knoepfe = r.ablagen.map((a) => knopf(ablageText(a), { tid: `share-ablage-${a.ablage}`, class: "knopf share-ablage",
        "data-diese": a.diese ? "ja" : "nein", onclick: (e) => {
          for (const k of ablagenEl.querySelectorAll(".share-ablage")) k.setAttribute("aria-pressed", String(k === e.currentTarget));
          punkteZeigen(a).catch((f) => punkteEl.replaceChildren(h("p", { class: "fehler", role: "alert" }, f.message)));
        } }));
      ablagenEl.replaceChildren(h("div", { class: "share-ablagen" }, knoepfe));
      knoepfe[0].click();
    }).catch((f) => { ablagenEl.dataset.geladen = "ja"; ablagenEl.replaceChildren(h("p", { class: "fehler", role: "alert" }, f.message)); });

    inhalt.append(h("p", { class: "klein" }, "Jede Installation hat auf dem Share einen eigenen Ordner. Nach einer Neuinstallation "
      + "finden Sie die Sicherungen der früheren Installation hier."), ablagenEl, punkteEl, ausgabe,
    knopfLeiste(knopf("Schließen", { onclick: () => d.schliessen(null) })));
  }, { ausloeser, klasse: "dialog-breit" });
}

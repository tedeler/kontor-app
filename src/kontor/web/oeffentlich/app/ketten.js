/* Kontor – Ketten zusammengehöriger Buchungen im Kontoblatt (oberflaeche.md 79, D-377): Klammer am linken Rand, Rest der Kette,
 * Sprung zum Partner, Abschnitt der Einzelheiten, verketten und lösen. `s` ist die Kontoansicht (konto.js). */
import { PAYPAL_KONTO } from "./paypal.js";
import { BESTAND, api, betragEl, betragText, datumText, h, istVerdeckt, kontoNach, melde, nameAnzeige, oberflaeche, sym } from "./kern.js";
import { knopf } from "./ui.js";

const partnerText = (n) => (n === 1 ? "einer weiteren Buchung" : `${n} weiteren Buchungen`);

/** Was von der Kette auf diesem Konto bleibt: [Betrag, Wort]; der Betrag ist leer, wenn sie ausgeglichen ist. Null, wenn nur eine
 *  ihrer Buchungen das Konto berührt. */
function restTeile(s, kette) {
  if (kette.rest === undefined) return null;
  if (istVerdeckt(kette.rest)) return [betragText(kette.rest), "Rest"];
  const rest = kette.rest * s.vz;
  if (rest === 0) return ["", "ausgeglichen"];
  if (rest > 0) return [betragText(rest), "übrig"];
  return [betragText(-rest), String(s.konto.extern_id || "").startsWith(PAYPAL_KONTO) ? "aus Guthaben" : "offen"];
}

const restText = (s, kette) => (restTeile(s, kette) || []).filter(Boolean).join(" ");

/** Lage jeder Buchung in ihrer Klammer: Stehen Buchungen einer Kette direkt untereinander, tragen sie `anfang`, `mitte` und
 *  `ende`; `da` nennt die Buchungen derselben Klammer. Balken der Gruppierung unterbrechen sie. */
export function kettenLagen(s) {
  const lagen = new Map();
  let lauf = [];
  const schliessen = () => {
    const da = lauf.map((b) => b.id);
    lauf.forEach((b, i) => lagen.set(b.id, { da, teil: da.length < 2 ? "" : i === 0 ? "anfang" : i === da.length - 1 ? "ende" : "mitte" }));
    lauf = [];
  };
  s.jedenZeitraum((e) => {
    const b = e.typ === "zeile" ? e.buchung : null;
    if (lauf.length && (!b || !b.kette || b.kette.id !== lauf[0].kette.id)) schliessen();
    if (b && b.kette) lauf.push(b);
  });
  schliessen();
  return lagen;
}

/** Zur nächsten Buchung der Kette, die nicht in `da` steht; liegt sie auf einem anderen Konto, in dessen Blatt. */
async function springen(s, b, da) {
  const ids = b.kette.buchung_ids;
  const i = ids.indexOf(b.id);
  const ziel = [...ids.slice(i + 1), ...ids.slice(0, i)].find((x) => !da.includes(x));
  return ziel === undefined ? undefined : zurBuchung(s, ziel);
}

async function zurBuchung(s, id) {
  if (s.eintraege.some((x) => x.id === id)) return s.buchungZeigen(id);
  try {
    const p = await api("GET", `/api/buchungen/${id}`);
    const konten = p.splits.map((x) => x.konto_id);
    if (konten.includes(s.konto.id)) return await s.buchungZeigen(id);
    const ziel = konten.find((k) => BESTAND.has((kontoNach(k) || {}).art));
    return await oberflaeche.zurBuchung(ziel === undefined ? konten[0] : ziel, id);
  } catch (e) { melde("fehler", e.message); return undefined; }
}

/** Klammer und Marke einer Zeile. Stehen alle Partner beieinander, nennt die erste Zeile den Rest der Kette, und ein Klick
 *  wählt sie gemeinsam; sonst steht ein Kettensymbol da, das zum nächsten Partner springt. */
export function ketteZeigen(s, b) {
  const lage = b.kette && s.kettenLage && s.kettenLage.get(b.id);
  if (!lage) return { klammer: null, marke: null };
  const klammer = lage.teil ? h("span", { class: `kette-klammer kette-${lage.teil}`, "aria-hidden": "true" }) : null;
  const fehlen = b.kette.buchung_ids.length - lage.da.length;
  const rest = restText(s, b.kette);
  const [betrag, wort] = restTeile(s, b.kette) || [];
  const gehoert = `Gehört zusammen mit ${partnerText(b.kette.buchung_ids.length - 1)}${rest ? ` – ${rest}` : ""}`;
  if (!fehlen && lage.teil !== "anfang") return { klammer, marke: null };
  const attribute = { type: "button", class: "kette-marke", tid: `kette-marke-${b.id}`, "data-nicht-ziehen": "", tabindex: "-1" };
  if (!fehlen) {
    return { klammer, marke: rest ? h("button", { ...attribute, class: "kette-marke kette-rest", title: gehoert, "aria-label": `${gehoert}. Gemeinsam auswählen`,
      onclick: (e) => { e.stopPropagation(); s.auswahl = new Set(lage.da); s.anker = b.id; s.fokussieren(b.id); } },
      // in schmalen Spalten bricht das Wort in eine verborgene zweite Zeile um; Haken bzw. Betrag bleiben (app.css)
      betrag ? h("span", null, betrag) : sym("haken"), " ", h("span", null, wort)) : null };
  }
  return { klammer, marke: h("button", { ...attribute, "data-fehlen": String(fehlen), title: `${gehoert}. Klick springt hin`,
    "aria-label": `${gehoert}. Hinspringen`, onclick: (e) => { e.stopPropagation(); springen(s, b, lage.da); } },
  sym("kette"), fehlen > 1 ? String(fehlen) : null) };
}

/** Partner der gewählten Buchungen leuchten mit auf. */
export function kettePartner(s) {
  const aus = new Set();
  const gewaehlt = s.auswahl.size ? s.auswahl : new Set(s.fokusId !== null ? [s.fokusId] : []);
  for (const b of s.eintraege) if (b.kette && gewaehlt.has(b.id)) for (const id of b.kette.buchung_ids) if (!gewaehlt.has(id)) aus.add(id);
  return aus;
}

/** Abschnitt „Gehört zusammen mit“ der Einzelheiten: jeder Partner mit Sprung, der Rest und „Aus der Kette lösen“. */
export function ketteAbschnitt(s, b) {
  if (!b.kette) return null;
  const rest = restText(s, b.kette);
  const beschriften = (el, p) => {
    const hier = p.splits.filter((x) => x.konto_id === s.konto.id);
    const sicht = hier.length ? hier : p.splits.filter((x) => BESTAND.has((kontoNach(x.konto_id) || {}).art)).slice(0, 1);
    const verdeckt = sicht.find((x) => istVerdeckt(x.betrag));
    el.replaceChildren(h("span", null, datumText(p.datum)), h("span", { class: "kette-name" }, p.empfaenger ? nameAnzeige(p.empfaenger.name) : p.verwendungszweck || "ohne Empfänger"),
      sicht.length ? betragEl("span", verdeckt ? verdeckt.betrag : sicht.reduce((n, x) => n + x.betrag, 0) * (hier.length ? s.vz : 1)) : "");
  };
  const zeilen = b.kette.buchung_ids.filter((id) => id !== b.id).map((id) => {
    const el = h("button", { type: "button", class: "kette-partner", tid: `kette-partner-${id}`, title: "Zur Buchung springen",
      onclick: () => zurBuchung(s, id) }, "Buchung ansehen");
    const da = s.eintraege.find((x) => x.id === id);
    if (da) beschriften(el, da);
    else api("GET", `/api/buchungen/${id}`).then((p) => beschriften(el, p), () => { /* bleibt ohne Angaben */ });
    return h("li", null, el);
  });
  return h("section", { class: "dk-abschnitt", tid: "dk-kette" },
    h("div", { class: "details-feld dk-block" }, h("span", { class: "details-name" }, "Gehört zusammen mit"),
      rest ? h("span", { class: "details-wert klein", tid: "dk-kette-rest" }, rest) : null),
    h("ul", { class: "kette-liste" }, zeilen),
    knopf("Aus der Kette lösen", { tid: "dk-kette-loesen", class: "knopf knopf-klein", onclick: () => ketteLoesen(s, [b.id]) }));
}

const geladen = (s, ids) => s.eintraege.filter((b) => ids.includes(b.id));

/** Lassen sich die Buchungen (noch) verbinden? */
export function verkettbar(s, ids) {
  const bs = geladen(s, ids);
  return bs.length > 1 && !(bs[0].kette && bs.every((b) => b.kette && b.kette.id === bs[0].kette.id));
}

export const loesbar = (s, ids) => geladen(s, ids).some((b) => b.kette);

export function verketten(s, ids) {
  if (!verkettbar(s, ids)) {
    melde("hinweis", ids.length > 1 ? "Die Buchungen gehören schon zusammen." : "Dafür mindestens zwei Buchungen markieren.");
    return false;
  }
  const alle = [...new Set(geladen(s, ids).flatMap((b) => [b.id, ...(b.kette ? b.kette.buchung_ids : [])]))].sort((x, y) => x - y);
  return s.sofort(alle, (b) => { b.kette = { id: "neu", buchung_ids: alle }; },
    () => api("POST", "/api/buchungen/mehrfach/verketten", { buchung_ids: ids }), { erfolg: `${alle.length} Buchungen verkettet.` });
}

export function ketteLoesen(s, ids) {
  const betroffen = geladen(s, ids).filter((b) => b.kette);
  if (!betroffen.length) { melde("hinweis", "Die Buchung gehört zu keiner Kette."); return false; }
  const weg = new Set(betroffen.map((b) => b.id));
  const alle = [...new Set(betroffen.flatMap((b) => b.kette.buchung_ids))];
  return s.sofort(alle, (b) => {
    const rest = b.kette ? b.kette.buchung_ids.filter((id) => !weg.has(id)) : [];
    if (weg.has(b.id) || rest.length < 2) delete b.kette;
    else b.kette = { id: b.kette.id, buchung_ids: rest };
  }, () => api("POST", "/api/buchungen/mehrfach/kette-loesen", { buchung_ids: [...weg] }), { erfolg: "Kette gelöst." });
}

/** Der Filter „Ohne Partner“ steht, wo Ketten vorkommen: im PayPal-Konto immer, sonst sobald das Blatt welche zeigt. */
export function ketteFilterSinnvoll(s) {
  return String(s.konto.extern_id || "").startsWith(PAYPAL_KONTO) || s.eintraege.some((b) => b.kette);
}

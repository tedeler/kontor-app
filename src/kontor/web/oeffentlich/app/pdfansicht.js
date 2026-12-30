/* Kontor – PDF selbst zeichnen (Feature „pdf-handy“, D-371).
 *
 * Chrome auf Android zeigt PDF nie in einem Rahmen, iOS dort nur die erste Seite. Dann zeichnet PDF.js (Mozilla, Apache 2.0,
 * mitgeliefert unter /oeffentlich/vendor/pdfjs, erst bei Bedarf geladen) die Seiten. Ohne WebAssembly und ohne eval, damit die
 * Inhaltsrichtlinie bleibt, wie sie ist; Skripte und Links im Dokument werden nicht ausgeführt. */
import { h } from "./kern.js";

const ORT = "/oeffentlich/vendor/pdfjs/";
const MAX_PUNKTE = 12e6;          // je Seite; größere Zeichenflächen verweigern manche Handys
const ZOOM_MAX = 5;

let bibliothek = null;
function holen() {
  bibliothek ||= import(`${ORT}pdf.min.js`).then((b) => { b.GlobalWorkerOptions.workerSrc = `${ORT}pdf.worker.min.js`; return b; })
    .catch((e) => { bibliothek = null; throw e; });
  return bibliothek;
}

/** Zeichnet die PDF unter `url`. Liefert `{ el, beenden }`; `ersatz()` liefert die Ansicht, wenn der Inhalt gar keine PDF ist. */
export function pdfSeiten(url, name, ersatz) {
  const seiten = [];
  const abbruch = new AbortController();
  let auftrag = null;
  let zoom = 1;
  let basis = 0;                  // Breite einer Seite bei Zoom 1
  let ende = false;
  let uhr = 0;

  const zaehler = h("span", { class: "klein", tid: "pdf-zaehler", role: "status" });
  const kleiner = h("button", { type: "button", class: "knopf knopf-klein", tid: "pdf-kleiner", "aria-label": "Kleiner", onclick: () => zoomen(zoom / 1.5) }, "−");
  const groesser = h("button", { type: "button", class: "knopf knopf-klein", tid: "pdf-groesser", "aria-label": "Größer", onclick: () => zoomen(zoom * 1.5) }, "+");
  const oeffnen = h("a", { href: url, target: "_blank", rel: "noopener", class: "knopf knopf-klein", tid: "betrachter-oeffnen" }, "PDF öffnen");
  const flaeche = h("div", { class: "pdf-seiten", tid: "pdf-seiten", tabindex: "0", role: "region", "aria-label": `Seiten von ${name}` },
    h("p", { class: "leer", role: "status" }, "Lade PDF …"));
  const el = h("div", { class: "betrachter-flaeche pdf-ansicht" },
    h("div", { class: "pdf-leiste" }, zaehler, h("span", { class: "abstand" }), kleiner, groesser, oeffnen), flaeche);

  const freigeben = (s) => {
    if (s.lauf) { s.lauf.cancel(); s.lauf = null; }
    s.nr_lauf += 1;
    if (s.bild) { s.bild.width = 0; s.bild.remove(); s.bild = null; }
    s.el.dataset.bereit = "nein";
  };

  const zeichnen = async (s) => {
    const nr = (s.nr_lauf += 1);
    if (s.lauf) { s.lauf.cancel(); s.lauf = null; }
    try {
      const seite = s.seite || (s.seite = await s.dok.getPage(s.nr));
      if (ende || nr !== s.nr_lauf) return;
      const eins = seite.getViewport({ scale: 1 });
      s.el.style.aspectRatio = `${eins.width} / ${eins.height}`;
      const wunsch = (basis * zoom * (window.devicePixelRatio || 1)) / eins.width;
      const ausschnitt = seite.getViewport({ scale: Math.min(wunsch, Math.sqrt(MAX_PUNKTE / (eins.width * eins.height))) });
      const bild = h("canvas", { role: "img", "aria-label": `Seite ${s.nr}` });
      bild.width = Math.max(1, Math.round(ausschnitt.width));
      bild.height = Math.max(1, Math.round(ausschnitt.height));
      s.lauf = seite.render({ canvas: bild, viewport: ausschnitt, background: "#fff" });
      await s.lauf.promise;
      if (ende || nr !== s.nr_lauf) return;
      s.lauf = null;
      if (s.bild) s.bild.width = 0;
      s.bild = bild;
      s.el.replaceChildren(bild);
      s.el.dataset.bereit = "ja";
    } catch (e) {
      if (ende || nr !== s.nr_lauf) return;   // abgebrochen, weil weitergeblättert oder gezoomt wurde
      s.lauf = null;
      s.el.replaceChildren(h("p", { class: "fehler" }, `Seite ${s.nr} lässt sich nicht zeichnen.`));
    }
  };

  // Nur zeichnen, was sichtbar oder nah ist; der Rest gibt seinen Speicher frei
  const waechter = new IntersectionObserver((liste) => {
    for (const e of liste) {
      const s = seiten[Number(e.target.dataset.nr) - 1];
      s.nah = e.isIntersecting;
      if (s.nah) { if (!s.bild && !s.lauf) zeichnen(s); } else freigeben(s);
    }
  }, { root: flaeche, rootMargin: "100% 50%" });

  const zaehlen = () => {
    if (!seiten.length) return;
    const mitte = flaeche.scrollTop + flaeche.clientHeight / 2;
    let i = seiten.findIndex((s) => s.el.offsetTop + s.el.offsetHeight >= mitte);
    if (i < 0) i = seiten.length - 1;
    zaehler.textContent = `Seite ${i + 1} von ${seiten.length}`;
  };
  flaeche.addEventListener("scroll", zaehlen, { passive: true });

  const breiteSetzen = () => flaeche.style.setProperty("--seite", `${Math.round(basis * zoom)}px`);
  const nachzeichnen = () => { clearTimeout(uhr); uhr = setTimeout(() => seiten.filter((s) => s.nah).forEach(zeichnen), 120); };

  /** Zoom so ändern, dass der Punkt (x, y) der Fläche unter dem Finger bleibt. */
  function zoomen(neu, x = flaeche.clientWidth / 2, y = flaeche.clientHeight / 2) {
    const z = Math.max(1, Math.min(ZOOM_MAX, neu));
    kleiner.disabled = z <= 1;
    groesser.disabled = z >= ZOOM_MAX;
    if (z === zoom) return;
    const f = z / zoom;
    const [links, oben] = [flaeche.scrollLeft, flaeche.scrollTop];
    zoom = z;
    breiteSetzen();
    flaeche.scrollLeft = (links + x) * f - x;
    flaeche.scrollTop = (oben + y) * f - y;
    nachzeichnen();
  }

  // Zwei Finger vergrößern das Dokument, nicht die ganze Seite
  let griff = null;
  const abstand = (t) => Math.hypot(t[0].clientX - t[1].clientX, t[0].clientY - t[1].clientY);
  flaeche.addEventListener("touchstart", (e) => { griff = e.touches.length === 2 ? { abstand: abstand(e.touches), zoom } : null; }, { passive: true });
  flaeche.addEventListener("touchmove", (e) => {
    if (!griff || e.touches.length !== 2) return;
    e.preventDefault();
    const r = flaeche.getBoundingClientRect();
    const [a, b] = e.touches;
    zoomen((griff.zoom * abstand(e.touches)) / griff.abstand, (a.clientX + b.clientX) / 2 - r.left, (a.clientY + b.clientY) / 2 - r.top);
  }, { passive: false });
  flaeche.addEventListener("touchend", () => { griff = null; }, { passive: true });

  const messen = new ResizeObserver(() => {
    const breit = Math.min(flaeche.clientWidth, 900);
    if (!seiten.length || !breit || breit === basis) return;
    basis = breit;
    breiteSetzen();
    nachzeichnen();
  });

  const start = async () => {
    const [b, antwort] = await Promise.all([holen(), fetch(url, { signal: abbruch.signal })]);
    if (!antwort.ok) throw new Error("inhalt");
    if (!(antwort.headers.get("content-type") || "").startsWith("application/pdf")) {   // z. B. Text aus Paperless
      if (!ende) el.replaceWith(ersatz());
      return;
    }
    const daten = new Uint8Array(await antwort.arrayBuffer());
    if (ende) return;
    auftrag = b.getDocument({ data: daten, useWasm: false, wasmUrl: ORT, standardFontDataUrl: ORT, isEvalSupported: false, enableXfa: false });
    const dok = await auftrag.promise;
    const erste = await dok.getPage(1);
    if (ende) return;
    const mass = erste.getViewport({ scale: 1 });
    for (let nr = 1; nr <= dok.numPages; nr++) {
      const s = { nr, dok, seite: nr === 1 ? erste : null, bild: null, lauf: null, nr_lauf: 0, nah: false };
      s.el = h("div", { class: "pdf-seite", tid: `pdf-seite-${nr}`, "data-nr": String(nr), "data-bereit": "nein" });
      s.el.style.aspectRatio = `${mass.width} / ${mass.height}`;
      seiten.push(s);
    }
    basis = Math.min(flaeche.clientWidth, 900) || 1;
    breiteSetzen();
    flaeche.replaceChildren(...seiten.map((s) => s.el));
    flaeche.dataset.seiten = String(seiten.length);
    kleiner.disabled = true;
    zaehlen();
    seiten.forEach((s) => waechter.observe(s.el));
    messen.observe(flaeche);
  };
  start().catch(() => {
    if (ende) return;
    kleiner.hidden = groesser.hidden = true;
    flaeche.replaceChildren(h("p", { class: "fehler", role: "alert", tid: "pdf-fehler" },
      "Kontor kann diese PDF nicht anzeigen. Mit „PDF öffnen“ zeigt sie der Browser oder eine andere App."));
  });

  return { el, beenden: () => {
    if (ende) return;
    ende = true;
    abbruch.abort();
    clearTimeout(uhr);
    waechter.disconnect();
    messen.disconnect();
    seiten.forEach(freigeben);
    if (auftrag) auftrag.destroy().catch(() => {});
  } };
}

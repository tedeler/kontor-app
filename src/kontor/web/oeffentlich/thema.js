/* Kontor – Design vor dem ersten Zeichnen setzen (D-273).
 * Klassisches, blockierendes Skript im Kopf der Hülle, vor dem Stylesheet: Das Modul der Anwendung läuft erst nach dem
 * Einlesen der Seite, bis dahin wäre sie im hellen Design gezeichnet. Dieselbe Regel wie `thema` in app/haupt.js. */
(function () {
  var t = null;
  try { t = localStorage.getItem("kontor.thema"); } catch (e) { /* Speicher nicht verfügbar: wie das System */ }
  if (t !== "hell" && t !== "dunkel") {
    t = window.matchMedia && window.matchMedia("(prefers-color-scheme: dark)").matches ? "dunkel" : "hell";
  }
  document.documentElement.dataset.thema = t;
  // D-351: Hat dieses Gerät eine Sperr-PIN, bleibt die Anwendung verdeckt, bis der Server die Sitzung als offen
  // bestätigt (app/haupt.js, `geraet…`). Der Merker trägt nur „PIN vorhanden“ und die Frist, nie die PIN.
  var g = null;
  try { g = JSON.parse(localStorage.getItem("kontor.geraet")); } catch (e) { /* ohne Speicher: kein Merker */ }
  if (g && g.pin === true) {
    document.documentElement.dataset.geraet = "verdeckt";
    // ohne Stylesheet wirksam (es kann noch laden oder fehlen): die ganze Seite unsichtbar, bis app/haupt.js abdeckt
    document.documentElement.style.visibility = "hidden";
  }
}());

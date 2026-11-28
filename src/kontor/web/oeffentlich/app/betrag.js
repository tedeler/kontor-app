/* Kontor – Betragseingabe (D-335): Zahlen und mathematische Ausdrücke in Euro → ganze Cent.
 * Rein, ohne DOM (auch unter node prüfbar). Gerechnet wird exakt mit Brüchen aus BigInt, gerundet wird nur das
 * Ergebnis (halbe Cent vom Nullpunkt weg). Keine Gleitkommazahlen. */

// Zahl: mit Tausenderpunkten und optional Dezimalkomma, sonst Ziffern mit optional Komma oder Punkt als Dezimaltrenner.
const ZAHL = /^(?:\d{1,3}(?:\.\d{3})+(?:,\d+)?|\d+(?:[.,]\d+)?)/;

function zahlBruch(text) {
  let t = text;
  if (/^\d{1,3}(?:\.\d{3})+/.test(t)) t = t.replace(/\./g, "");
  const [ganz, nach = ""] = t.split(/[.,]/);
  return [BigInt(ganz + nach), 10n ** BigInt(nach.length)];
}

function zerlegen(s) {
  const teile = [];
  let i = 0;
  while (i < s.length) {
    const c = s[i];
    if (c === " " || c === " ") { i += 1; continue; }
    if ("+-*/()".includes(c)) { teile.push(c); i += 1; continue; }
    if (c === "×") { teile.push("*"); i += 1; continue; }
    if (c === "÷" || c === ":") { teile.push("/"); i += 1; continue; }
    if (c === "−") { teile.push("-"); i += 1; continue; }
    const m = ZAHL.exec(s.slice(i));
    if (!m) return null;
    teile.push(zahlBruch(m[0]));
    i += m[0].length;
  }
  return teile;
}

const kuerzen = ([z, n]) => {
  if (n < 0n) { z = -z; n = -n; }
  let a = z < 0n ? -z : z;
  let b = n;
  while (b) [a, b] = [b, a % b];
  return a > 1n ? [z / a, n / a] : [z, n];
};

/** Wert des Ausdrucks als Bruch [Zähler, Nenner] oder null (Syntaxfehler, Division durch 0). */
function auswerten(teile) {
  let p = 0;
  const kommt = () => teile[p];
  function ausdruck() {
    let links = term();
    while (links && (kommt() === "+" || kommt() === "-")) {
      const op = teile[p++];
      const rechts = term();
      if (!rechts) return null;
      links = kuerzen([links[0] * rechts[1] + (op === "+" ? 1n : -1n) * rechts[0] * links[1], links[1] * rechts[1]]);
    }
    return links;
  }
  function term() {
    let links = faktor();
    while (links && (kommt() === "*" || kommt() === "/")) {
      const op = teile[p++];
      const rechts = faktor();
      if (!rechts) return null;
      if (op === "/" && rechts[0] === 0n) return null;
      links = kuerzen(op === "*" ? [links[0] * rechts[0], links[1] * rechts[1]] : [links[0] * rechts[1], links[1] * rechts[0]]);
    }
    return links;
  }
  function faktor() {
    const t = kommt();
    if (t === "-" || t === "+") {
      p += 1;
      const w = faktor();
      return w && (t === "-" ? [-w[0], w[1]] : w);
    }
    if (t === "(") {
      p += 1;
      const w = ausdruck();
      if (!w || kommt() !== ")") return null;
      p += 1;
      return w;
    }
    if (Array.isArray(t)) { p += 1; return t; }
    return null;
  }
  const w = ausdruck();
  return w && p === teile.length ? w : null;
}

/** Euro-Text (Zahl oder Ausdruck) → ganze Cent; "" bei leerer Eingabe, null wenn ungültig. */
export function betragLesen(text) {
  const s = String(text ?? "").trim();
  if (s === "") return "";
  const teile = zerlegen(s);
  if (!teile || !teile.length) return null;
  const w = auswerten(teile);
  if (!w) return null;
  // Cent = Euro × 100, gerundet: halbe Cent vom Nullpunkt weg
  const [z, n] = [w[0] * 100n, w[1]];
  const neg = z < 0n;
  const a = neg ? -z : z;
  let cent = a / n;
  if ((a % n) * 2n >= n) cent += 1n;
  if (cent > BigInt(Number.MAX_SAFE_INTEGER)) return null;
  return neg ? -Number(cent) : Number(cent);
}

/** true, wenn der Text mehr als eine Zahl ist (Rechnung), z. B. für eine Vorschau des Ergebnisses. */
export function istRechnung(text) {
  const teile = zerlegen(String(text ?? "").trim());
  return !!teile && (teile.filter(Array.isArray).length > 1 || teile.some((t) => t === "*" || t === "/" || t === "("));
}

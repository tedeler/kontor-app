# Oberfläche (Single-Page-Anwendung) – Meilenstein 8, 11, 12, 13, 15 bis 22

Verbindlich für Implementierung und Tests. Umsetzung von K 5
(Benutzeroberfläche, native Bedienung), K 6 (TAN-Seite mit QR-Code,
„QR-Code speichern“/„Teilen“), K 14 (mobile Ansicht) und T 19 (Oberfläche,
Desktop und mobil). Die Oberfläche bedient ausschließlich die
REST-Schnittstelle aus `openapi.yaml` (2.8.0); M8 führt außer
`POST /api/benachrichtigungen/test` (`benachrichtigungen.md` 8, E-138)
keinen Endpunkt ein.
Abkürzungen: K = `konzept.md`, T = `testkonzept.md`, E = `entscheidungen.md`.

Tests sprechen die Oberfläche **nur** über die hier festgelegten Merkmale an:
`data-testid`-Werte (im Folgenden kurz „`x`“ für `[data-testid="x"]`),
ARIA-Rollen und -Attribute, die genannten `data-*`-Attribute, Routen,
Tastaturkürzel und Gesten. Aussehen, Texte (außer den genannten), Aufbau des
DOM, Framework und interner Code sind frei. Zusätzliche Elemente sind
erlaubt. Ein `data-testid` kommt auf einer Seite höchstens einmal vor
(Bezeichner mit `<id>` je Objekt einmal).

## 1. Grundsätze

1. **Single-Page-Anwendung:** Navigation innerhalb der Oberfläche lädt die
   Seite nicht neu (History API, `pushState`); Zurück/Vor des Browsers
   funktioniert. Jede Route aus 3 ist zusätzlich als direkter Aufruf
   (Lesezeichen, Link aus einer Push-Nachricht, Neuladen) erreichbar.
2. **Nur REST:** Alle Daten kommen aus `/api/…` (`fetch`,
   `credentials: "same-origin"`); jede Wirkung entsteht durch die dort
   spezifizierten Operationen. Die Oberfläche hält keinen eigenen
   fachlichen Zustand, der von der REST-Schnittstelle abweichen kann: Nach
   jeder eigenen Änderung zeigt sie den Zustand, den die REST-Antworten
   ergeben (neu laden ist erlaubt).
3. **Keine fremden Quellen:** Skripte, Stile, Schriften, Bilder und Symbole
   kommen von derselben Herkunft (kein CDN, keine externen Schriften, keine
   Analysedienste). Der Browser stellt keine Anfrage an einen anderen Host.
4. **CSP-konform** (`sicherheit.md` 6, 7.2): kein Inline-Skript, keine
   `on…`-Attribute, kein `javascript:`-URL, kein `eval`. Im Browser darf
   keine Verletzung der Content-Security-Policy auftreten.
5. **Texte aus dem Buchbestand** (Namen, Verwendungszwecke, Memos, Tags,
   Meldungen des Servers) werden immer als Text gesetzt (`textContent`,
   Attributwerte), nie als HTML. Ein Verwendungszweck wie
   `<img src=x> & "Café"` erscheint wörtlich.
6. **Sprache:** Deutsch, `<html lang="de">`.
7. **Keine Laufzeitfehler:** Unbehandelte Ausnahmen (`window.onerror`,
   unbehandelte Promise-Ablehnungen) dürfen in keinem Ablauf auftreten.
8. **Fehlerantworten** der REST-Schnittstelle (4xx) werden als Meldung
   (6.3) mit der `meldung` des Servers angezeigt; der angezeigte Zustand
   bleibt der des Servers (keine „optimistische“ Änderung bleibt stehen).

## 2. Auslieferung durch den Server

- Für jede Route aus 3 (auch mit Abfrage, z. B. `/konten/5?von=2024-01-01`)
  liefert `GET` 200 `text/html; charset=utf-8` mit derselben Hülle
  (`sicherheit.md` 7.2: ohne Texte aus dem Buchbestand, `Cache-Control:
  no-store`); bei eingeschalteter Anmeldung ohne Sitzung 303 nach
  `/anmelden?weiter=…` (`sicherheit.md` 3.2).
- Die Hülle enthält:
  - `<meta name="viewport" content="width=device-width, initial-scale=1">`
    (ohne `maximum-scale`, ohne `user-scalable=no`),
  - `<meta name="color-scheme" content="light dark">`,
  - `<link rel="manifest" href="/oeffentlich/manifest.webmanifest">`,
  - Skripte nur als `<script src="…">` derselben Herkunft (z. B.
    `type="module"`),
  - im Mock-Modus den Mock-Hinweis nach `plugins.md` 6 (`id="mock-hinweis"`,
    Text enthält „Mock-Modus“, ohne Skript sichtbar), zusätzlich mit
    `data-testid="mock-hinweis"`; im Echtmodus nicht die Zeichenkette
    `mock-hinweis`.
- Statische Dateien der Oberfläche (Skripte, Stile, Symbole, Manifest)
  liegen unter `/oeffentlich/` (`sicherheit.md` 3.1, 7.3), der Service
  Worker unter `/sw.js` (18).
- `/anmelden` (`sicherheit.md` 3.4) verlinkt ebenfalls das Manifest.

## 3. Routen

| Route | Seite (`seite-<name>`) | Titel (`<h1>`, `document.title` = Titel + „ – Kontor“) | Navigation |
| --- | --- | --- | --- |
| `/` | `seite-uebersicht` | Finanzübersicht | `nav-uebersicht` |
| `/konten` | `seite-konten` | Konten | `nav-konten` |
| `/konten/<id>` | `seite-konto` | Name des Kontos | `nav-konten` |
| `/kategorien` | `seite-kategorien` | Kategorien | `nav-kategorien` |
| `/wiederkehrend` | `seite-wiederkehrend` | Wiederkehrende Buchungen | `nav-wiederkehrend` |
| `/kredite` | `seite-kredite` | Kredite | `nav-kredite` |
| `/kredite/<id>` | `seite-kredit` | Name des Kredits | `nav-kredite` |
| `/berichte` | `seite-berichte` | Berichte | `nav-berichte` |
| `/import` | `seite-import` | Import | `nav-import` |
| `/einstellungen` | `seite-einstellungen` | Einstellungen | `nav-einstellungen` |
| `/protokoll` | `seite-protokoll` | Änderungsprotokoll | `nav-protokoll` |
| `/empfaenger` | `seite-empfaenger` | Empfänger | `nav-empfaenger` |
| `/regeln` | `seite-regeln` | Regeln | `nav-regeln` |
| `/vorlagen` | `seite-vorlagen` | Split-Vorlagen | `nav-vorlagen` |
| `/dubletten` | `seite-dubletten` | Dubletten | `nav-dubletten` |
| `/sync` | `seite-sync` | Synchronisation | `nav-sync` |
| `/benachrichtigungen` | `seite-benachrichtigungen` | Benachrichtigungen | – (Glocke 4.2) |
| `/suche?q=<text>` | `seite-suche` | Suche | – (Suchfeld 4.2) |
| `/tan/<id>` | `seite-tan` | TAN-Freigabe | – (Link aus Benachrichtigung) |
| `/mail/postfaecher/<id>` | `seite-postfach` | Adresse des Postfachs | `nav-einstellungen` |

- Die ersten acht Navigationseinträge entsprechen K 5 in dieser
  Reihenfolge; danach folgen `nav-protokoll`, `nav-empfaenger`,
  `nav-regeln`, `nav-vorlagen`, `nav-dubletten`, `nav-sync`.
- Nicht existierende Objekte (`/konten/999999`) und unbekannte Pfade
  innerhalb der Oberfläche zeigen `seite-nicht-gefunden` (h1 „Nicht
  gefunden“); der Server darf für unbekannte Pfade stattdessen 404 liefern
  (`sicherheit.md` 7.2).
- Jede Seite trägt `data-geladen="ja"`, sobald ihre Daten geladen und
  dargestellt sind, und `data-geladen="nein"`, solange sie (neu) lädt. Das
  Wurzelelement `app` trägt `data-bereit="ja"`, sobald die erste Seite
  dargestellt ist, und `data-layout="desktop"` bzw. `data-layout="mobil"`
  (16). Tests warten auf diese Zustände, nie auf feste Zeiten.

## 4. Grundgerüst

### 4.1 Bereiche

- `app-kopf` (`<header>`, Rolle `banner`), `navigation` (`<nav>`,
  `aria-label="Hauptnavigation"`), `hauptbereich` (`<main>`, genau eines
  je Seite). Jede Seite hat genau ein `<h1>`.
- Navigationseinträge `nav-<ziel>` sind Links (`<a href="/…">`); der
  Eintrag der aktuellen Seite trägt `aria-current="page"`, alle anderen
  nicht.

### 4.2 Kopfzeile (`app-kopf`)

| Element | Zweck |
| --- | --- |
| `mock-hinweis` | Mock-Hinweis (2, im Mock-Modus) – auf jeder Seite, in beiden Layouts ohne Interaktion sichtbar und innerhalb des sichtbaren Bereichs (fest oder klebend oben), nie verdeckt oder einklappbar |
| `menue-knopf` | nur mobil sichtbar (16): blendet die Navigation ein, `aria-expanded`, `aria-controls` |
| `suche-feld` | Suchfeld (Rolle `searchbox`); Enter → `/suche?q=<text>` |
| `sync-starten` | `POST /api/sync` (15.4) |
| `benachrichtigungen-knopf` | Link nach `/benachrichtigungen`; `benachrichtigungen-anzahl` mit `data-anzahl` = Zahl der ungelesenen (`GET /api/benachrichtigungen?gelesen=false`), aktualisiert nach jeder Aktion und mindestens alle 60 s |
| `rueckgaengig-knopf`, `wiederholen-knopf` | wie Strg+Z bzw. Strg+Umschalt+Z (11); `disabled`, wenn der jeweilige Stapel leer ist |
| `befehlspalette-knopf` | öffnet die Befehlspalette (12.3) |

### 4.3 Meldungen

- Bereich `meldungen` mit `role="status"` und `aria-live="polite"`.
  Jede Meldung ist ein Element `meldung` mit `data-art` = `erfolg`,
  `fehler` oder `hinweis`; Fehlermeldungen tragen zusätzlich
  `role="alert"`. Eine Meldung bleibt mindestens 5 s sichtbar oder bis
  `meldung-schliessen`; es sind höchstens drei gleichzeitig sichtbar.
- Erfolgsmeldungen eigener Änderungen enthalten `meldung-rueckgaengig`
  (wie Strg+Z, 11).
- Fehler der REST-Schnittstelle: `data-art="fehler"`, Text enthält die
  `meldung` der Fehlerantwort.

## 5. Darstellung von Werten

- **Beträge:** Text nach `Intl.NumberFormat("de-DE", {style: "currency",
  currency: "EUR"})`, also Vorzeichen `-` (U+002D), Tausenderpunkt,
  Dezimalkomma, zwei Nachkommastellen, geschütztes Leerzeichen (U+00A0),
  `€` – z. B. `-1.234,56 €`, `0,00 €`. Jedes Element, das einen Betrag
  zeigt, trägt `data-betrag` = Betrag in Cent (Ganzzahl, Dezimalziffern
  mit optionalem `-`).
- **Betragseingaben:** deutsche Schreibweise `[-]Ziffern[,Ziffern]` mit
  höchstens zwei Nachkommastellen; Tausenderpunkte (`1.234,56`) sind
  erlaubt; Leerraum am Rand wird ignoriert. Anderes ist ungültig (Feld
  `aria-invalid="true"`, keine Anfrage).
- **Datum:** Text `TT.MM.JJJJ` (zweistellig mit führender Null);
  `data-datum` = ISO `JJJJ-MM-TT`. Zeitpunkte: `TT.MM.JJJJ HH:MM` in der
  Zeitzone des Browsers, `data-zeitpunkt` = Wert der REST-Antwort.
- **Status:** `importiert` → „Importiert“, `vorlaeufig` → „Vorläufig“,
  `bestaetigt` → „Bestätigt“, `abgeglichen` → „Abgeglichen“;
  `data-status` = Wert der REST-Antwort.
- **Kategorien** werden mit ihrem Pfad angezeigt, Ebenen getrennt durch
  ` › ` (U+203A mit Leerzeichen), z. B. „Wohnen › Miete“.

## 6. Finanzübersicht (`/`)

- Tabelle `uebersicht-tabelle` aus `GET /api/kontenuebersicht`: je
  Bestandskonto (Art `girokonto`, `sparkonto`, `kreditkonto`) eine Zeile
  `uebersicht-konto-<konto_id>` mit Zellen `[data-feld="name"]` und
  `[data-feld="saldo"]` (`data-betrag` = `saldo_gesamt`). Unterkonten
  folgen ihrem Elternkonto (Baumreihenfolge, Geschwister nach Name mit
  `localeCompare(…, "de")`) und tragen `aria-level` (Wurzel = 1).
- Geschlossene Konten sind ausgeblendet; das Kontrollkästchen
  `uebersicht-geschlossene` blendet sie ein (`data-geschlossen="ja"`).
- `uebersicht-summe` mit `data-betrag` = `summe_bestand`.
- Ab M11 darunter einklappbar die Kategorien (22.1).
- Klick oder Enter auf eine Zeile → `/konten/<id>`; Rechtsklick bzw. lange
  Berührung → Kontextmenü für Konten (8.2).

## 7. Kontoansicht (`/konten/<id>`)

### 7.1 Filter

- `filter-umschalten` (`aria-expanded`) blendet die Filterleiste
  `filter-leiste` ein und aus (ab M12 in beiden Layouts anfangs
  ausgeblendet, 23.1; bis M11: Desktop anfangs eingeblendet, mobil
  anfangs ausgeblendet). `filter-anzahl` trägt `data-anzahl` = Zahl der
  gesetzten Filter.
- Felder und Abbildung auf `GET /api/buchungen` (immer zusätzlich
  `konto_id=<id>`):

| Element | Art | Parameter |
| --- | --- | --- |
| `filter-von`, `filter-bis` | `<input type="date">` | `von`, `bis` |
| `filter-betrag-min`, `filter-betrag-max` | Texteingabe, Euro (5) | `betrag_min`, `betrag_max` (Cent) |
| `filter-empfaenger` | `<select>`: leer, `ohne` („ohne Empfänger“), je Empfänger dessen ID | `empfaenger_id` bzw. `ohne_empfaenger=true` |
| `filter-verwendungszweck` | Texteingabe | `verwendungszweck` |
| `filter-freitext` | Texteingabe | `suche` |
| `filter-kategorie` | `<select>`: leer, je Kategorie (Art `aufwand`/`ertrag`) deren ID, Beschriftung = Pfad | `kategorie_id` |
| `filter-unterkategorien` | Kontrollkästchen | `unterkategorien=true` |
| `filter-tag` | `<select>`: leer, je Tag dessen ID | `tag_id` |
| `filter-status-<status>` | Kontrollkästchen je Status | `status` (mehrfach) |
| `filter-zuruecksetzen` | Knopf | entfernt alle Filter |

- Wirksam wird ein Filter bei `change` (Auswahlfelder, Datum,
  Kontrollkästchen) bzw. bei Enter oder Verlassen des Feldes
  (Texteingaben). Leere Felder bedeuten „kein Filter“.
- **URL:** Die gesetzten Filter und die Sortierung stehen als Abfrage mit
  genau den REST-Parameternamen in der URL (`replaceState`), z. B.
  `/konten/5?von=2024-03-01&bis=2024-03-31&status=bestaetigt`. Ein direkter
  Aufruf mit Abfrage setzt die Felder entsprechend. Ein Filterwechsel
  behält die Auswahl, soweit die Buchungen zur neuen Liste gehören (D-271, vorher: hebt sie auf); die Buchung mit
  dem Fokus wird in die Mitte gerollt und bekommt den Fokus, außer der Fokus steht gerade in einem Eingabefeld.
- **Nachrücken (D-299):** Fällt beim Neuladen nach einer Änderung (Filter,
  Sortierung und Gruppierung unverändert) die markierte Buchung aus der
  Liste, z. B. weil ihre Kategorie nicht mehr zum Filter passt oder sie
  gelöscht wurde, ist danach die Buchung direkt darunter markiert und hat den
  Fokus; war es die letzte, die darüber. Bei mehreren markierten Buchungen,
  die alle herausfallen, zählt die unterste. Bleibt ein Teil der Auswahl,
  bleibt er markiert, und nur der Fokus geht weiter. Mobil wird die Buchung
  nur markiert, nicht ausgewählt (D-281). Ein Filterwechsel rückt nicht nach
  (D-271).

### 7.2 Buchungsliste

- `buchungsliste` mit `role="grid"` und `aria-multiselectable="true"`;
  Kopfzeile mit Spaltenköpfen (`role="columnheader"`). Sortierbare
  Spalten `spalte-datum`, `spalte-empfaenger`, `spalte-betrag` (Knöpfe
  im Spaltenkopf; der Spaltenkopf trägt `aria-sort` = `ascending`,
  `descending` oder `none`). Vorgabe: `sortierung=-datum`. Klick auf die
  aktive Spalte kehrt die Richtung um, Klick auf eine andere Spalte sortiert
  sie aufsteigend.
- Die Liste zeigt genau die Einträge von `GET /api/buchungen` mit
  `konto_id=<id>`, den Filtern, der Sortierung und `pro_seite=200` in
  derselben Reihenfolge. `buchungsliste-mehr` lädt die nächste Seite und
  hängt sie an; es ist sichtbar, solange weniger als `gesamt` Einträge
  geladen sind.
- `buchungsliste-anzahl` mit `data-anzahl` = `gesamt`;
  `buchungsliste-summe` mit `data-betrag` = `summe`;
  `buchungsliste-leer` sichtbar genau bei `gesamt = 0`.
- Zeile `buchung-<id>` (`role="row"`, `aria-selected="true|false"`,
  `data-status`, `data-vorschlag="ja|nein"`) mit Zellen
  (`role="gridcell"`, `data-feld`):

| `data-feld` | Inhalt |
| --- | --- |
| `datum` | Datum (5), `data-datum` |
| `empfaenger` | Name oder leer, `data-empfaenger-id` (leer ohne Empfänger) |
| `verwendungszweck` | Verwendungszweck |
| `kategorie` | `data-kategorie-id` = `kategorie_id` oder leer; Text: Pfad der Kategorie; ohne `kategorie_id` (`datenmodell.md` 3.2) bei mehreren Gegensplits „Gesplittet“, ohne Gegensplit (Umbuchung zwischen Bestandskonten) „Umbuchung“, sonst der Pfad des einen Gegensplit-Kontos (z. B. „Korrekturen“) |
| `tags` | Tag-Namen, je Tag ein Element `tag` mit `data-tag-id` |
| `status` | Status (5) |
| `betrag` | `betrag` der Listenantwort (`datenmodell.md` 3.3, aus Sicht dieses Kontos), `data-betrag` |

- **Vorschläge** (K 7): Zeilen mit `vorschlag ≠ null` tragen
  `data-vorschlag="ja"`; die Kategoriezelle enthält zusätzlich
  `vorschlag-marke`. Knöpfe zum Annehmen und Ablehnen gibt es in der Zeile
  nicht mehr (D-305); das geht über `a`/`A`, das Kontextmenü
  (`km-vorschlag-annehmen`/`km-vorschlag-ablehnen`), die Mehrfachleiste, die
  Einzelheiten, auf dem Handy außerdem Wischen nach rechts (Bestätigen nimmt
  den Vorschlag an) und nach links (andere Kategorie wählen)
  (`POST /api/buchungen/{id}/vorschlag`).
- Ein Konto mit `ist_kategorie = true` lässt sich ebenso öffnen (alle
  Buchungen dieser Kategorie). Ab M11 mit denselben Funktionen und einer
  Spalte für das Bestandskonto (22.2).

### 7.3 Seitenpanels der Kontoansicht

- **D-266:** `panel-details` dockt rechts (`bereich-rechts`) oder unten (`bereich-unten`, unter der Liste) an;
  `panel-verschieben-details` wechselt (`data-ziel` = `unten` bzw. `rechts`). Unten ist `panel-groesse-details`
  waagerecht (`aria-orientation="horizontal"`) und ändert die Höhe (120–600, Vorgabe 260).
- **D-265:** Das Panel `panel-kategorien` wird im Kontoblatt nicht mehr gezeigt; der folgende Punkt und das
  Ziehen auf Einträge dieses Panels (weiter unten) gelten nicht mehr. `panel-details` bleibt.
- `panel-kategorien`: Kategorienbaum (13.1) als Ablageziel für Drag and
  Drop (10).
- `panel-details`: Einzelheiten der fokussierten Buchung (7.4): alle
  Splits als `details-split-<split_id>` mit Konto (Pfad), `data-betrag`
  und Memo, dazu Tags und Herkunftskennungen.
- Anordnung, Größe und Einklappen: 15.

### 7.4 Auswahl und Fokus (Mehrfachauswahl wie im Dateimanager)

Die Liste hat einen **Fokus** (eine Zeile, `tabindex="0"`, alle anderen
`-1`), einen **Anker** und eine **Auswahl** (Menge von Zeilen,
`aria-selected`). „Bereich(a, b)“ sind alle geladenen Zeilen zwischen a und
b einschließlich, in Anzeigereihenfolge.

| Eingabe | Auswahl | Anker | Fokus |
| --- | --- | --- | --- |
| Klick | {Zeile} | Zeile | Zeile |
| Strg+Klick (macOS ⌘+Klick) | Zeile umschalten (hinzu bzw. weg) | Zeile | Zeile |
| Umschalt+Klick | Bereich(Anker, Zeile); ohne Anker wie Klick | unverändert | Zeile |
| Strg+Umschalt+Klick | bisherige Auswahl ∪ Bereich(Anker, Zeile) | unverändert | Zeile |
| Pfeil ab/auf, Pos1, Ende | {neue Fokuszeile} | neue Fokuszeile | nächste/vorige/erste/letzte Zeile |
| Umschalt+Pfeil ab/auf | Bereich(Anker, neue Fokuszeile) | unverändert | nächste/vorige |
| Strg+Pfeil ab/auf | unverändert | unverändert | nächste/vorige |
| Leertaste | Fokuszeile umschalten | Fokuszeile | unverändert |
| Strg+A (Fokus in der Liste) | alle geladenen Zeilen | unverändert | unverändert |
| Esc (ohne offenes Menü/Dialog) | leer | unverändert | unverändert |

- `auswahl-anzahl` mit `data-anzahl` = Zahl der ausgewählten Zeilen.
- Nach dem Neuladen der Liste nach einer Änderung bleiben Zeilen, die noch
  vorhanden sind, ausgewählt; Fokus und Anker bleiben, wenn ihre Zeile
  noch vorhanden ist.
- Mobil: 16.3.

### 7.5 Mehrfachbearbeitung (K 5)

`mehrfach-leiste` ist genau dann sichtbar, wenn mindestens eine Zeile
ausgewählt ist. Sie enthält:

| Element | Wirkung auf die Auswahl `A` (IDs aufsteigend) |
| --- | --- |
| `mehrfach-kategorie` | Kategorie-Auswahl (9.1); dann bei `|A| = 1` `PUT /api/buchungen/{id}/kategorie`, sonst `POST /api/buchungen/mehrfach/kategorie` mit `buchung_ids = A` |
| `mehrfach-tags` | Tag-Auswahl (9.2): `POST /api/buchungen/mehrfach/tags` mit `buchung_ids = A` und `hinzufuegen` bzw. `entfernen` |
| `mehrfach-vorschlag-annehmen`, `mehrfach-vorschlag-ablehnen` | `POST /api/buchungen/mehrfach/vorschlag` für die Buchungen aus `A` mit Vorschlag; deaktiviert, wenn keine einen Vorschlag hat |
| `mehrfach-loeschen` | Rückfrage (9.5), dann `DELETE /api/buchungen/{id}` je Buchung (aufsteigend); ab M15 bei `\|A\| > 1` eine Anfrage `POST /api/buchungen/mehrfach/loeschen` (25.2) |
| `auswahl-aufheben` | leert die Auswahl |

Schlägt eine Anfrage fehl (z. B. 409 `buchung_gesperrt`), zeigt die
Oberfläche den Fehler; die Mehrfach-Endpunkte sind atomar, die Liste zeigt
danach den Stand des Servers.

### 7.6 Inline-Bearbeitung (K 5)

- Bearbeitbar sind die Zellen `datum`, `verwendungszweck` und `kategorie`
  (nur bei genau einem Gegensplit). Start: Doppelklick auf die Zelle oder
  F2 auf der Fokuszeile (bearbeitet `verwendungszweck`).
- Der Editor ist ein Element `inline-editor` mit `data-feld` in der Zelle:
  `<input type="date">` für `datum`, `<input type="text">` (Text komplett
  markiert) für `verwendungszweck`, `<select>` mit allen Kategorien (Wert
  = ID, Beschriftung = Pfad) für `kategorie`. Er erhält den Fokus.
- **Übernehmen:** Enter, Tab oder Verlassen des Editors; beim `<select>`
  zusätzlich jede Auswahländerung. **Abbrechen:** Esc (kein Request, alter
  Wert).
- Anfragen: `datum`, `verwendungszweck` → `PATCH /api/buchungen/{id}`
  mit genau diesem Feld; `kategorie` → `PUT /api/buchungen/{id}/kategorie`.
  Unveränderter Wert → keine Anfrage. Fehler → Meldung, Zelle zeigt wieder
  den Stand des Servers.
- Gesperrte Buchungen (`abgestimmt` oder Status `abgeglichen`): Die
  Oberfläche darf den Editor gar nicht erst öffnen; öffnet sie ihn, meldet
  sie den Fehler des Servers. In beiden Fällen ändert sich nichts.

## 8. Kontextmenüs (K 5)

### 8.1 Allgemein

- Rechtsklick (Desktop), lange Berührung (mobil, 16.4), Umschalt+F10 oder
  die Kontextmenü-Taste (auf dem fokussierten Element) öffnen ein Menü
  `kontextmenue` (`role="menu"`) mit Einträgen `role="menuitem"`;
  nicht anwendbare Einträge tragen `aria-disabled="true"` und lösen nichts
  aus. Das Browsermenü erscheint dabei nicht (außer in Texteingaben).
- Es ist höchstens ein Menü offen. Beim Öffnen erhält der erste aktive
  Eintrag den Fokus; Pfeil ab/auf wechselt zwischen aktiven Einträgen
  (umlaufend), Enter/Leertaste oder Klick führt aus und schließt; Esc oder
  ein Klick außerhalb schließt ohne Wirkung und gibt den Fokus an das
  auslösende Element zurück. Das Menü liegt vollständig im sichtbaren
  Bereich.
- **Auswahl:** Rechtsklick auf eine Buchung außerhalb der Auswahl setzt
  die Auswahl zuerst auf diese Zeile (wie Klick); innerhalb der Auswahl
  bleibt sie. Das Menü wirkt auf die Auswahl.

### 8.2 Einträge

Buchungen (Zeilen `buchung-<id>`, auch Suchtreffer):

| Eintrag | aktiv, wenn | Wirkung |
| --- | --- | --- |
| `km-kategorie` „Kategorie setzen…“ | immer | wie `mehrfach-kategorie` (7.5) |
| `km-tags` „Tags…“ | immer | wie `mehrfach-tags` |
| `km-splitten` „Splitten…“ | genau eine Buchung | Split-Dialog (9.3) |
| `km-dublette` „Als Dublette markieren…“ | genau eine Buchung, die in einem offenen Dublettenverdacht (`GET /api/dubletten?status=offen`) als `buchung_id` oder in `kandidat_ids` vorkommt | Dubletten-Dialog (9.6) |
| `km-vorschlag-annehmen`, `km-vorschlag-ablehnen` | mindestens eine Buchung mit Vorschlag | wie 7.5 |
| `km-bearbeiten` „Verwendungszweck bearbeiten“ | genau eine Buchung | Inline-Editor (7.6) |
| `km-loeschen` „Löschen…“ | immer | wie `mehrfach-loeschen` |

Ab M12 zusätzlich `km-status` und `km-mehrfach` (23.3), ab M17
`km-gegenbuchung` direkt nach `km-mehrfach` (27.2).

Konten und Kategorien (`uebersicht-konto-<id>`, `kontenbaum-konto-<id>`,
`kategorie-<id>`):

| Eintrag | Wirkung |
| --- | --- |
| `km-konto-oeffnen` | `/konten/<id>` |
| `km-konto-umbenennen` | Eingabe `umbenennen-eingabe` an Ort und Stelle; Enter → `PATCH /api/konten/{id}` `{name}`, Esc bricht ab |
| `km-konto-unterkonto` | Dialog `konto-dialog` mit `konto-name`, `konto-speichern` → `POST /api/konten` mit gleicher `art` und `eltern_id = id` |
| `km-konto-verschieben` „Verschieben nach…“ | Ziel-Auswahl (9.4) → `PATCH /api/konten/{id}` `{eltern_id}` |
| `km-konto-loeschen` „Löschen…“ | 9.7 (`loeschen.md` 5) |

## 9. Dialoge

Alle Dialoge: `role="dialog"`, `aria-modal="true"`, `aria-labelledby` auf
ihre Überschrift; beim Öffnen erhält das erste Eingabefeld (sonst der erste
Knopf) den Fokus; Tab bleibt im Dialog; Esc schließt ohne Wirkung; danach
erhält das auslösende Element den Fokus zurück. Fehler des Servers stehen im
Dialog in `dialog-fehler` (`role="alert"`); der Dialog bleibt dann offen.

**Tastatur in allen Dialogen (D-298):**

- Den Anfangsfokus bekommt nur ein bedienbares Element (nicht deaktiviert,
  sichtbar): das erste Eingabefeld, sonst der erste Knopf, sonst das erste
  andere Bedienelement, sonst der Dialog selbst. Der Fokus steht nach dem
  Öffnen immer im Dialog.
- In einer Knopfleiste wechseln ← und → zwischen den bedienbaren Knöpfen
  (umlaufend), Pos1 und Ende springen zum ersten bzw. letzten Knopf. Enter
  und Leertaste lösen den Knopf aus.
- Auf Knöpfen, Links und Ankreuzfeldern gehen ↑ und ↓ wie Tab und
  Umschalt+Tab zum nächsten bzw. vorigen Bedienelement des Dialogs
  (umlaufend).
- Textfelder, Auswahlfelder, Optionsgruppen, Listen, Bäume, Menüs und Tabs
  behalten ihre eigene Pfeilbedienung (z. B. die Liste der Kategorie-Auswahl,
  9.1). Mit Strg, Alt oder Cmd haben die Pfeile keine Dialogwirkung.

### 9.1 Kategorie-Auswahl (`kategorie-auswahl`)

- `kategorie-auswahl-suche` (Texteingabe, Fokus) filtert die Liste
  `kategorie-auswahl-liste` (`role="listbox"`) mit Einträgen
  `kategorie-option-<id>` (`role="option"`, Beschriftung = Pfad) für alle
  Konten der Art `aufwand` und `ertrag`, in Baumreihenfolge. Filter wie die
  Befehlspalette (12.3) über den Pfad.
- Pfeil ab/auf markiert (`aria-selected`), Enter oder Klick übernimmt sofort
  und schließt; dann wirkt die auslösende Aktion.
- **Neue Kategorie (D-264):** Knopf `kategorie-auswahl-neu` „Neue Kategorie anlegen…“ unter der Liste zeigt
  statt Suche und Liste das Formular `kategorie-neu` mit `kategorie-neu-name` (vorbelegt mit dem Suchtext),
  `kategorie-neu-art` (`aufwand`, `ertrag`), `kategorie-neu-eltern` (leer = oberste Ebene, sonst Kategorien
  derselben Art), `kategorie-neu-anlegen` und `kategorie-neu-zurueck`. Anlegen sendet `POST /api/konten`,
  schließt den Dialog und übernimmt die neue Kategorie wie eine gewählte. Enter im Suchfeld ohne Treffer und mit
  Text öffnet das Formular. Fehler stehen in `dialog-fehler`.
- **Tastatur (D-296):** Der Dialog ist ohne Maus vollständig bedienbar.
  - Im Suchfeld: Pfeil ab/auf markiert den nächsten/vorigen Eintrag (umlaufend; ohne Markierung ab = erster,
    auf = letzter), Bild ab/auf zehn Einträge, Strg+Pos1/Strg+Ende den ersten/letzten. Mit Suchtext ist der erste
    Treffer markiert; Enter übernimmt den markierten Eintrag. Strg+Enter öffnet das Formular „Neue Kategorie“ mit
    dem Suchtext als Namen, auch wenn es Treffer gibt.
  - Tab wechselt zwischen Suchfeld und `kategorie-auswahl-neu`, im Formular durch Name, Art, übergeordnete
    Kategorie und die Knöpfe. Enter in Name, Art oder übergeordneter Kategorie legt an.
  - Esc im Formular führt zurück zur Auswahl (Fokus im Suchfeld), sonst schließt Esc den Dialog ohne Wirkung.
  - Nach dem Schließen liegt der Fokus wieder auf dem auslösenden Element (im Kontoblatt der Buchung).
  - Am Desktop nennt `kategorie-auswahl-tasten` unter der Liste die Tasten; im mobilen Layout fehlt der Hinweis.

### 9.2 Tag-Auswahl (`tag-auswahl`)

- `tag-auswahl-name` (Texteingabe mit Vorschlägen der vorhandenen Tags),
  Knöpfe `tag-auswahl-hinzufuegen` und `tag-auswahl-entfernen`.
- Der Name wird mit vorhandenen Tags nach `casefold` verglichen.
  Hinzufügen eines unbekannten Namens legt den Tag zuerst an
  (`POST /api/tags`), danach `mehrfach/tags` mit `hinzufuegen`. Entfernen
  eines unbekannten Namens → Fehler im Dialog, keine Anfrage.

### 9.3 Split-Dialog (`split-dialog`)

- Je Split eine Zeile `split-zeile-<i>` (`i` = 0, 1, … in Reihenfolge der
  Splits) mit `split-konto-<i>` (seit D-336 ein Eingabefeld mit Liste, Pfad als Wert, gewählte ID in
  `data-konto-id`, siehe 59; bis dahin `<select>`), `split-betrag-<i>` (Euro mit Vorzeichen wie
  gespeichert, 5), `split-memo-<i>` und `split-entfernen-<i>`.
- `split-hinzufuegen` hängt eine leere Zeile an (nächster Index).
  `split-rest` zeigt die Summe aller Beträge (`data-betrag`).
- `split-speichern` ist genau dann aktiv, wenn mindestens zwei Zeilen
  vorhanden sind, jede ein Konto und einen gültigen Betrag hat und die
  Summe 0 ist; es sendet `PUT /api/buchungen/{id}/splits` mit den Zeilen in
  Anzeigereihenfolge (`konto_id`, `betrag`, `memo`). `split-abbrechen`
  schließt ohne Wirkung.

### 9.4 Ziel-Auswahl (`ziel-auswahl`)

Für „Verschieben nach…“: Liste (`role="listbox"`) mit `ziel-option-wurzel`
(„Oberste Ebene“, `eltern_id = null`) und `ziel-option-<id>` für alle
Konten derselben Klasse (`datenmodell.md` 2) außer dem Konto selbst und
seinen Nachfahren. Enter oder Klick übernimmt.

### 9.5 Rückfrage (`bestaetigen-dialog`)

Text mit dem Gegenstand (z. B. „3 Buchungen löschen?“), Knöpfe
`bestaetigen-ja` und `bestaetigen-nein`; anfangs hat `bestaetigen-nein`
den Fokus.

### 9.6 Dubletten-Dialog (`dublette-dialog`)

Zeigt den offenen Verdacht zur Buchung: je Kandidat `dublette-kandidat-<id>`
(Datum, Empfänger, Betrag) mit `dublette-zusammenfuehren-<id>`
(`POST /api/dubletten/{verdacht_id}/aufloesen`
`{"entscheidung": "zusammenfuehren", "behalten_id": <id>}`) und
`dublette-keine` (`{"entscheidung": "keine_dublette"}`).

### 9.7 Konto löschen (`loeschen-dialog`, `loeschen.md` 5)

1. Die Oberfläche ruft zuerst `POST /api/konten/{id}/loeschen` mit
   `{"buchungen": "unkategorisiert", "konflikte": "behalten",
   "trocken": true}` auf.
2. Sind `buchungen_betroffen`, `unterkonten`, `regeln_geaendert` und
   `regeln_geloescht` leer (unbenutztes Konto): Rückfrage (9.5), dann
   `DELETE /api/konten/{id}`.
3. Sonst `loeschen-dialog` mit `loeschen-anzahl-buchungen`,
   `loeschen-anzahl-unterkonten`, `loeschen-anzahl-regeln` (je
   `data-anzahl`: Länge von `buchungen_betroffen`, `unterkonten`,
   `regeln_geaendert` ∪ `regeln_geloescht`) und den Optionsfeldern
   `loeschen-wahl-loeschen`, `loeschen-wahl-elternkonto` (deaktiviert bei
   Wurzelkonten), `loeschen-wahl-unkategorisiert` – **ohne Vorauswahl**.
4. Nach der Wahl Probelauf mit dieser Variante. Gibt es
   `konfliktbuchungen`, zeigt `loeschen-konflikte` je Buchung
   `loeschen-konflikt-<id>` und die Optionsfelder
   `loeschen-konflikte-loeschen` / `loeschen-konflikte-behalten` (ohne
   Vorauswahl, Pflicht). Gibt es `gesperrt`, ist das Kontrollkästchen
   `loeschen-gesperrte-bestaetigen` Pflicht (`gesperrte_einbeziehen`).
5. `loeschen-ausfuehren` ist erst aktiv, wenn alle Pflichtangaben gemacht
   sind; es sendet die Operation ohne `trocken` (`konflikte` ohne
   Konfliktbuchungen: `"behalten"`). `loeschen-abbrechen` schließt ohne
   Wirkung. Danach ist der Vorgang wie jede eigene Änderung rückgängig zu
   machen (11).

### 9.8 Buchung erfassen (`erfassen-dialog`)

In der Kontoansicht öffnet `buchung-erfassen` den Dialog für
`POST /api/buchungen/erfassen` (`buchhaltungspflege.md` 3) mit
`konto_id` = aktuelles Konto: `erfassen-art` (`<select>`: `ausgabe`,
`einnahme`, `umbuchung`, `korrektur`), `erfassen-datum` (date),
`erfassen-betrag` (Euro, positiv), `erfassen-empfaenger` (Text →
`empfaenger_name`, leer → weglassen), `erfassen-verwendungszweck`,
`erfassen-kategorie` (`<select>` Kategorien, für `ausgabe`/`einnahme`),
`erfassen-gegenkonto` (`<select>` Bestandskonten, für `umbuchung`),
`erfassen-speichern`.

## 10. Drag and Drop (K 5)

- **Buchung auf Kategorie:** Eine Zeile der Buchungsliste lässt sich auf
  einen Eintrag `kategorie-<id>` in `panel-kategorien` ziehen. Liegt die
  Zeile in der Auswahl, wird die ganze Auswahl gezogen, sonst wird die
  Auswahl vorher auf diese Zeile gesetzt. Ablegen wirkt wie
  `mehrfach-kategorie` mit dieser Kategorie (7.5).
  Enthält die gezogene Auswahl eine nicht kategorisierbare Buchung
  (`datenmodell.md` 3.2), darf die Oberfläche die Ablage ablehnen (keine
  Anfrage) oder die Anfrage senden und die Ablehnung (422
  `nicht_kategorisierbar`) als Fehlermeldung zeigen; der Bestand bleibt
  unverändert (E-151). Gleiches gilt für Wischen nach links (16.4).
- **Kategorien umsortieren:** Ein Eintrag `kategorie-<id>` (in
  `panel-kategorien` oder auf `/kategorien`) lässt sich auf einen anderen
  Eintrag derselben Klasse ziehen → `PATCH /api/konten/{id}`
  `{"eltern_id": <ziel>}` (wird Unterkategorie), oder auf die
  Gruppenüberschrift `kategorien-gruppe-aufwand` bzw.
  `kategorien-gruppe-ertrag` seiner Klasse → `{"eltern_id": null}`.
  Ablegen auf sich selbst, einen Nachfahren oder eine andere Klasse ändert
  nichts (keine oder abgelehnte Anfrage). Eine Reihenfolge außer der
  Hierarchie gibt es nicht (Geschwister nach Name, E-144).
- **Bedienung:** mit der Maus (Taste drücken, mindestens 4 px bewegen,
  über dem Ziel loslassen). Die Umsetzung ist frei (HTML-Drag-and-Drop
  oder Zeigerereignisse); sie muss mit echten Mausereignissen funktionieren.
  Während des Ziehens zeigt ein Ziel, ob es die Ablage annimmt.
- **Ohne Maus:** Kontextmenü „Kategorie setzen…“ bzw. „Verschieben
  nach…“; mobil Wischen (16.4).
- **Kategorien ordnen (D-326):** Ziehen und „Verschieben nach…“ wirken über
  `POST /api/kategorien/verschieben` (eine Änderung, auch für mehrere).
  - Ablageort je Eintrag nach der Höhe in seiner Zeile: die oberen bzw.
    unteren 6 px (höchstens ein Viertel der Zeile, D-328) = Ebene dieses Eintrags (`eltern_id` = dessen Oberkategorie,
    `data-ablage-ort="davor"` bzw. `"danach"`, Linie über bzw. unter der
    Zeile), Mitte = Unterkategorie (`"hinein"`). Die Gruppenüberschrift bleibt
    Ziel für die oberste Ebene.
  - Ein zugeklappter Eintrag klappt auf, wenn man 700 ms über seiner Mitte
    verweilt. Esc während des Ziehens bricht ab, ohne Anfrage.
  - Liegt der gezogene Eintrag in der Mehrfachauswahl, werden alle markierten
    derselben Gruppe gezogen (Anzeige „n Kategorien“). Ziele unter einer
    gezogenen Kategorie und Ziele, an denen alle schon stehen, nehmen nicht an.
  - Danach bleiben die verschobenen Kategorien markiert, die erste hat den
    Fokus, alle sind kurz hervorgehoben (`data-frisch="ja"`); die neue
    Oberkategorie und ihre Vorfahren sind aufgeklappt. `kategorien-status`
    (`role="status"`) nennt das Ergebnis.
- **Auswahl der Oberkategorie (`ziel-auswahl`, D-326):** Suchfeld
  `ziel-suche` mit dem Fokus; es filtert über den ganzen Pfad (Wörter in
  beliebiger Reihenfolge, Umlaute gefaltet wie in der Befehlspalette),
  Treffer hervorgehoben. Ohne Suchtext stehen oben unter `ziel-zuletzt` die
  bis zu fünf zuletzt gewählten Ziele der Sitzung (`ziel-zuletzt-<id>` bzw.
  `ziel-zuletzt-wurzel`). ↑/↓ wählen (umlaufend), Bild↑/↓ zehn, Enter
  übernimmt die markierte (anfangs die erste), Esc leert die Suche bzw.
  schließt. „– oberste Ebene –“ ist `ziel-option-wurzel`. Nicht angeboten:
  die Kategorien selbst, ihre Nachfahren, andere Klassen. Mit mehreren
  markierten Kategorien heißt der Menüpunkt „n Kategorien verschieben nach…“.
- **Tastenkürzel:** `v` im Kategorienbaum der Seite `/kategorien` öffnet
  „Verschieben nach…“ für die markierten (wenn der fokussierte Eintrag dazu
  gehört) bzw. den fokussierten Eintrag. In `panel-kategorien` ist `v` die
  Vortaste des Kontoblatts.

## 11. Rückgängig und Wiederholen (K 5, K 14)

Rückgängig in der Oberfläche **ist** Rückgängig im Änderungsprotokoll
(`protokoll.md` 6); es gibt keinen zweiten Mechanismus.

- **Stapel:** Die Oberfläche führt je Browser-Tab einen Rückgängig- und
  einen Wiederholen-Stapel (nur im Arbeitsspeicher, beim Neuladen leer).
  Ein Eintrag ist eine nicht leere Liste von Änderungs-IDs.
- **Eintrag anlegen:** Vor jeder eigenen Operation mit Wirkung auf den
  Buchbestand (Inline-Bearbeitung, Kategorie/Tags/Vorschläge setzen,
  Löschen, Splitten, Drag and Drop, Umbenennen, Verschieben, Konto anlegen
  oder löschen, Erfassen, Dubletten, Import, Jahresabgleich) merkt sie die
  höchste Änderungs-ID `m` (`GET /api/aenderungen?pro_seite=1`); nach dem
  Erfolg liest sie die Änderungen mit `id > m` und legt die IDs derjenigen,
  deren `gruppe` nicht mit `sync:` beginnt, als **einen** Eintrag auf den
  Rückgängig-Stapel (bei mehreren Anfragen, z. B. Tag anlegen und zuordnen
  oder Mehrfachlöschen, alle zusammen). Entsteht keine Änderung, entsteht
  kein Eintrag. Jeder neue Eintrag leert den Wiederholen-Stapel.
- **Strg+Z** (⌘+Z), `rueckgaengig-knopf`, `meldung-rueckgaengig`, Befehl
  `rueckgaengig`: obersten Eintrag `E` nehmen; bei einer ID
  `POST /api/aenderungen/{id}/rueckgaengig`, bei mehreren
  `POST /api/aenderungen/rueckgaengig` `{"aenderung_ids": E}`. Erfolg →
  die Antwort `U` (Rückgängig-Änderung) kommt als `[U.id]` auf den
  Wiederholen-Stapel; Meldung „Rückgängig: …“. Fehler (409
  `rueckgaengig_konflikt`, `bereits_rueckgaengig`) → Fehlermeldung, `E`
  wird verworfen. Leerer Stapel → Hinweis, keine Anfrage.
- **Strg+Umschalt+Z** oder **Strg+Y**, `wiederholen-knopf`, Befehl
  `wiederholen`: obersten Eintrag `[U.id]` des Wiederholen-Stapels
  rückgängig machen (`protokoll.md` 6.3); die Antwort `R` kommt als
  `[R.id]` auf den Rückgängig-Stapel.
- Danach lädt die Oberfläche die angezeigten Daten neu.
- Strg+Z in einer Texteingabe (auch im `inline-editor`) bleibt das
  Rückgängig des Browsers für den Text; bei offenem Dialog wirkt Strg+Z
  nicht auf den Stapel.
- Die Seite `/protokoll` bietet unabhängig davon Rückgängig je Änderung
  (13.9).

## 12. Tastatur

### 12.1 Globale Kürzel

> Ab D-292 gilt Abschnitt 46: `h` statt `?`, `/` entfällt (Suche über `w s`), dazu `u`/`d`.

Einbuchstabige Kürzel (`/`, `?`) und Alt-Kürzel wirken nicht, solange der
Fokus in einer Texteingabe, einem Auswahlfeld oder einem Editor liegt.

| Kürzel | Wirkung |
| --- | --- |
| Strg+K, ⌘+K, Strg+Umschalt+P | Befehlspalette öffnen (12.3) |
| `/` | Fokus in `suche-feld` |
| `?` | Tastaturhilfe `tastatur-hilfe` (Dialog mit allen Kürzeln) |
| Strg+Z, ⌘+Z | Rückgängig (11) |
| Strg+Umschalt+Z, ⌘+Umschalt+Z, Strg+Y | Wiederholen (11) |
| Alt+1 … Alt+8 | die ersten acht Navigationsziele (3) in dieser Reihenfolge |
| Esc | oberste Ebene schließen (Menü, Dialog, Palette, mobiles Menü); sonst Auswahl leeren |

### 12.1a Bereich wechseln: Vortaste `w` und F6 (D-287)

> Ab D-292 ergänzt durch Abschnitt 46.2: Ziele je Blatt, `w a` (Aktionen), F6 mit Aktionen.

`w` und danach eine zweite Taste setzen den Fokus in einen Bereich der Oberfläche oder wechseln den Tab. Die
Vortaste wirkt auf jeder Seite, aber wie die übrigen einbuchstabigen Kürzel nicht in Texteingaben, Auswahlfeldern,
Dialogen und Menüs. Ist im Kontoblatt eine Vortaste `f` oder `v` offen, gehört die nächste Taste zu ihr (`f w`).

| Folge | Wirkung |
| --- | --- |
| `w b` | Blatt der Seite: im Kontoblatt das Buchungsblatt (zuletzt fokussierte Buchung, sonst die erste), sonst das erste Bedienelement der Seite |
| `w e` | nur Kontoblatt: Einzelheiten (`panel-details`); ein eingeklapptes Panel klappt auf; Fokus auf dem ersten Bedienelement, sonst auf dem Inhalt |
| `w f` | nur Kontoblatt: Filterausdruck (`ausdruck-filter`) |
| `w n` | Navigation: Fokus auf dem Eintrag der aktuellen Seite, sonst dem ersten; Pfeil auf/ab, Pos1, Ende bewegen den Fokus, Enter öffnet |
| `w t` | Tab-Leiste: Fokus auf dem aktiven Tab (Pfeile, Enter, Entf wie M17) |
| `w s` | Suche (`suche-feld`) |
| `w 1` … `w 9` | Tab mit dieser Nummer in der Leiste |
| `w ←` / `w →` | vorheriger / nächster Tab (reihum) |
| `w z` | zuletzt aktiver Tab |
| `w x` | aktuellen Tab schließen |

- Nach `w` erscheint `kuerzel-hinweis` (`data-vortaste="w"`) mit den Zielen der aktuellen Seite. Esc bricht ab,
  Umschalt allein bricht nicht ab, eine unbelegte zweite Taste wird gemeldet („„w q“ ist nicht belegt.“).
- Nach einem Tabwechsel über `w` liegt der Fokus im Blatt der gezeigten Seite. Gibt es den Tab nicht, erscheint
  ein Hinweis.
- **F6** / **Umschalt+F6** setzen den Fokus in den nächsten bzw. vorherigen Bereich, auch aus einer Texteingabe:
  Navigation → Tab-Leiste → Bereiche der Seite (Kontoblatt: Filter → Buchungsblatt → Einzelheiten) → Navigation.
  Bei offenem Dialog oder Menü ohne Wirkung.
- **Esc** in Navigation oder Tab-Leiste führt ins Blatt der Seite, in den Einzelheiten des Kontoblatts ins
  Buchungsblatt.
- Der Bereich mit dem Fokus trägt die Klasse `bereich-aktiv` (Navigation, Tab-Leiste, Filter, Buchungsblatt,
  Einzelheiten) und ist sichtbar hervorgehoben.
- Die Tastaturhilfe zeigt die Tabelle `tastatur-hilfe-bereiche`; die Befehlspalette hat je Ziel einen Eintrag
  „Bereich: <Text> [w <Taste>]“.

### 12.2 Kürzel der Buchungsliste (Fokus in der Liste)

Pfeiltasten, Pos1, Ende, Leertaste, Strg+A und Umschalt-Varianten nach 7.4;
F2 Inline-Bearbeitung (7.6); Entf „Löschen…“ für die Auswahl (Rückfrage);
Enter öffnet die Einzelheiten (`panel-details` zeigt die Fokuszeile, mobil
als Dialog); Umschalt+F10 oder Kontextmenü-Taste: Kontextmenü.

### 12.3 Befehlspalette

- `befehlspalette` (`role="dialog"`) mit `befehlspalette-eingabe`
  (`role="combobox"`, `aria-expanded`, `aria-controls` auf die Liste,
  `aria-activedescendant` auf den aktiven Eintrag, Fokus beim Öffnen) und
  `befehlspalette-liste` (`role="listbox"`) mit Einträgen `befehl-<id>`
  (`role="option"`; der aktive trägt `aria-selected="true"`).
- **Treffer:** Eingabe und Beschriftung werden normalisiert (Unicode NFKD,
  diakritische Zeichen entfernt nach vorheriger Ersetzung ä→ae, ö→oe,
  ü→ue, ß→ss, dann `casefold`); ein Eintrag passt, wenn jedes Wort der
  Eingabe (durch Leerraum getrennt) Teilzeichenkette der normalisierten
  Beschriftung ist. Leere Eingabe zeigt alle. Reihenfolge: die festen
  Befehle in der Reihenfolge der Tabelle, dann die Konten nach Name.
  Der erste Treffer ist aktiv; Pfeil ab/auf wechselt; Enter oder Klick
  führt aus und schließt; Esc schließt ohne Wirkung (Fokus zurück).
- Feste Befehle:

| `id` | Beschriftung | Wirkung |
| --- | --- | --- |
| `gehe-uebersicht` | Gehe zu: Finanzübersicht | `/` |
| `gehe-konten` | Gehe zu: Konten | `/konten` |
| `gehe-kategorien` | Gehe zu: Kategorien | `/kategorien` |
| `gehe-wiederkehrend` | Gehe zu: Wiederkehrende Buchungen | `/wiederkehrend` |
| `gehe-kredite` | Gehe zu: Kredite | `/kredite` |
| `gehe-berichte` | Gehe zu: Berichte | `/berichte` |
| `gehe-import` | Gehe zu: Import | `/import` |
| `gehe-einstellungen` | Gehe zu: Einstellungen | `/einstellungen` |
| `gehe-protokoll` | Gehe zu: Änderungsprotokoll | `/protokoll` |
| `gehe-empfaenger` | Gehe zu: Empfänger | `/empfaenger` |
| `gehe-regeln` | Gehe zu: Regeln | `/regeln` |
| `gehe-vorlagen` | Gehe zu: Split-Vorlagen | `/vorlagen` |
| `gehe-dubletten` | Gehe zu: Dubletten | `/dubletten` |
| `gehe-sync` | Gehe zu: Synchronisation | `/sync` |
| `gehe-benachrichtigungen` | Gehe zu: Benachrichtigungen | `/benachrichtigungen` |
| `rueckgaengig` | Rückgängig | 11 |
| `wiederholen` | Wiederholen | 11 |
| `synchronisieren` | Bankkonten jetzt synchronisieren | wie `sync-starten` |
| `thema-system` | Design: wie System | 17 |
| `thema-hell` | Design: Hell | 17 |
| `thema-dunkel` | Design: Dunkel | 17 |
| `layout-zuruecksetzen` | Layout zurücksetzen | 15 |
| `abmelden` | Abmelden | nur bei aktiver Anmeldung (19) |

- Dazu je offenes Bestandskonto `konto-<id>` „Konto öffnen: <Name>“ →
  `/konten/<id>`.

## 13. Weitere Seiten

### 13.1 Kategorien (`/kategorien`) und Kategorienbaum

- Baum `kategorienbaum` (`role="tree"`) mit den Gruppen
  `kategorien-gruppe-aufwand` („Ausgaben“) und `kategorien-gruppe-ertrag`
  („Einnahmen“); Einträge `kategorie-<id>` (`role="treeitem"`,
  `aria-level` ab 1 für Wurzelkategorien, `aria-expanded` bei Einträgen mit
  Unterkategorien, Unterkategorien in einem Element `role="group"`
  innerhalb des Eintrags). Geschwister nach Name (`localeCompare(…,
  "de")`). Anfangs ist alles aufgeklappt.
- Derselbe Baum steht in `panel-kategorien` (7.3).
- Drag and Drop nach 10, Kontextmenü nach 8.2; `kategorie-anlegen` legt
  eine Wurzelkategorie an (Dialog `konto-dialog` mit `konto-name` und
  `konto-art` = `aufwand`/`ertrag`).

### 13.2 Einstellungen (`/einstellungen`)

| Element | Zweck |
| --- | --- |
| `einstellung-thema` | `<select>` `system`/`hell`/`dunkel` (17) |
| `layout-zuruecksetzen` | Layout zurücksetzen (15) |
| `zustellung-status` | `GET /api/benachrichtigungen/zustellung`: `data-plugin` = `plugin` |
| `benachrichtigung-test` | „Test-Benachrichtigung senden“: `POST /api/benachrichtigungen/test` (E-138); deaktiviert bei Plugin `keins` |
| `benachrichtigung-test-ergebnis` | Ergebnis: `data-zugestellt` = `ja`/`nein`, `data-gesendet` = `ja`/`nein`; Text nennt bei Fehlschlag die Meldung und den HTTP-Status; im Mock-Modus mit Plugin `mock` einen Hinweis, dass nichts übertragen wurde |
| `pin-status` | `data-vorhanden` = `ja`/`nein` (`GET /api/sync/status`) |
| `pin-verwerfen` | `DELETE /api/sync/pin` |
| `geheimnis-<name>` | je per REST schreibbarem Geheimnis (`ntfy_token`, `oauth_client_secret`, `geheimnisse.md` 4): `data-gesetzt` = `ja`, wenn es in `GET /api/geheimnisse` unter `eintraege` steht, sonst `nein`; `geheimnis-wert-<name>` (`type="password"`, nie vorbelegt, nach dem Speichern geleert) mit `geheimnis-speichern-<name>` (`PUT`) und `geheimnis-loeschen-<name>` (`DELETE`) |
| `sicherung-herunterladen` | Link auf `/api/sicherung` (Download) |
| `sicherung-datei`, `sicherung-pruefen`, `sicherung-einspielen` | `POST /api/sicherung/einspielen` erst als Probelauf, dann nach Rückfrage mit Bestätigung (`sicherung.md` 4) |
| `postfaecher` | Liste der Postfächer mit Links nach `/mail/postfaecher/<id>` |
| `abmelden` | nur bei aktiver Anmeldung (19) |
| `status-modus` | `data-modus` = `modus` aus `GET /api/status` |

### 13.3 Konten (`/konten`)

Baum der Bestandskonten `kontenbaum` mit `kontenbaum-konto-<id>`
(Kontextmenü 8.2); `konto-anlegen` öffnet `konto-dialog` mit `konto-name`,
`konto-art` (`girokonto`, `sparkonto`, `kreditkonto`), `konto-iban`.
`abstimmen` je Konto (`kontenbaum-abstimmen-<id>`) öffnet
`abstimmung-dialog` mit `abstimmung-stichtag`, `abstimmung-saldo`,
`abstimmung-pruefen` (Probelauf) und `abstimmung-speichern`
(`POST /api/abstimmungen`). Bei einer Differenz erscheint
`abstimmung-ausgleich` mit dem Knopf `abstimmung-ausgleichen` („Differenz
ausbuchen und abstimmen“, D-376); geänderte Angaben blenden ihn wieder aus.

### 13.4 Kredite (`/kredite`, `/kredite/<id>`) und Kreditabgleich

- `kredite-liste` mit `kredit-<id>` (Name, `restschuld` und `rate` mit
  `data-betrag`); Klick → `/kredite/<id>`.
- `/kredite/<id>`: Parameter, Tilgungsplan `tilgungsplan` aus
  `GET /api/kredite/{id}/plan` (Zeilen `plan-zeile-<nr>`, `nr` ab 1),
  bisherige Abgleiche `abgleich-<jahr>`.
- **Jahresabgleich** (K 10): `abgleich-jahr` (Zahl), `abgleich-restschuld`,
  `abgleich-zinsen` (Euro, 5), `abgleich-pruefen` → `POST
  /api/kredite/{id}/jahresabgleich` mit `trocken: true`; Ergebnis
  `abgleich-ergebnis` mit `abgleich-restschuld-berechnet`,
  `abgleich-zinsen-berechnet`, `abgleich-differenz-restschuld`,
  `abgleich-differenz-zinsen` (je `data-betrag`) und je Korrektursplit
  `abgleich-korrektur-<i>`. `abgleich-bestaetigen` sendet denselben Abgleich
  ohne `trocken`; danach erscheint `abgleich-<jahr>`. Fehler (409
  `kredit_jahr_abgeglichen`) → Meldung.

### 13.5 Wiederkehrende Buchungen (`/wiederkehrend`)

`wiederkehrend-tabelle` aus `GET /api/wiederkehrend` mit Zeilen
`serie-<schluessel>` (Empfänger, Rhythmus, Betrag und Jahreskosten mit
`data-betrag`, nächste Fälligkeit mit `data-datum`, `data-status`).
Ab M16: Menü je Serie und Begründung (26.3).

### 13.6 Berichte (`/berichte`)

Kontostandsverlauf (K 11): `bericht-konten` (`<select multiple>`, Wert =
Konto-ID), `bericht-von`, `bericht-bis` (`<input type="date">`),
`bericht-intervall` (`<select>`: `tag`, `woche`, `monat`, `jahr`); jede
Änderung lädt den Bericht neu; Diagramm
`bericht-diagramm` (SVG oder Canvas, `role="img"`, `aria-label`) mit einer
Linie je Konto und Tabelle `bericht-tabelle` (Zeile je Stichtag
`bericht-zeile-<datum>`, Zelle je Konto `[data-konto-id]` mit
`data-betrag`) aus `GET /api/berichte/kontostand`. Export: Links
`export-csv` und `export-pdf` auf `/api/export/buchungen.csv` bzw.
`.pdf`.

### 13.7 Import (`/import`)

`import-format` (`kmymoney`/`gnucash`), `import-datei`
(`<input type="file">`), `import-starten` → `POST /api/import/kmymoney`
bzw. `/gnucash`. Ergebnis `import-ergebnis` mit `data-erfolgreich` =
`ja`/`nein` und `import-zahl-<feld>` (`data-anzahl`) für jedes Zählfeld des
`ImportErgebnis` (z. B. `import-zahl-buchungen_neu`), Fehler und Warnungen
als Liste `import-meldung` (Text mit `code`).

### 13.8 Suche (`/suche?q=<text>`)

Aus `GET /api/suche`: `suche-anzahl` (`data-anzahl` = `buchungen_gesamt`),
Treffer `treffer-konto-<id>`, `treffer-empfaenger-<id>`, `treffer-tag-<id>`
und Buchungszeilen `buchung-<id>` (Kontextmenü 8.2).

### 13.9 Änderungsprotokoll (`/protokoll`)

`protokoll-liste` aus `GET /api/aenderungen` (neueste zuerst, 50 je Seite,
`protokoll-mehr`): `aenderung-<id>` mit Zeitpunkt, Quelle, Beschreibung,
`data-quelle`, `data-wirksam` = `ja`/`nein`; bei wirksamen
`aenderung-rueckgaengig-<id>` (`POST /api/aenderungen/{id}/rueckgaengig`). Ab M15
zusätzlich `aenderung-bis-<id>` (25.1). Gestaltung, Gliederung nach Tagen und Filter: 48 (D-294).

### 13.10 Übrige Seiten (Mindestumfang)

| Seite | Mindestens |
| --- | --- |
| `/empfaenger` | `empfaenger-<id>` je Empfänger (Name, Aliase, Standardkategorie); Umbenennen, Aliase, Standardkategorie (`PATCH`), Zusammenführen (`empfaenger-zusammenfuehren`) |
| `/regeln` | `regel-<id>` je Regel; `regeln-anwenden` (`POST /api/regeln/anwenden`) |
| `/vorlagen` | `vorlage-<id>` je Vorlage; `vorlagen-anwenden` |
| `/dubletten` | `verdacht-<id>` je offenem Verdacht mit den Aktionen aus 9.6 |
| `/sync` | `sync-status` (`data-laeuft`), Läufe `lauf-<id>` (`data-status`), Bankkonten `bankkonto-<iban>` mit Entscheidung bei `konto_fehlt` |
| `/benachrichtigungen` | `benachrichtigung-<id>` (`data-gelesen`), Link `benachrichtigung-link-<id>` auf `link` (falls gesetzt), `benachrichtigung-gelesen-<id>` |
| `/mail/postfaecher/<id>` | Status, `postfach-anmelden` (`POST …/anmeldung`, zeigt `autorisierung_url` als Link `postfach-autorisierung-link`), `postfach-antwort-url` und `postfach-abschliessen` |

## 14. TAN-Seite (`/tan/<id>`, K 6)

- Aus `GET /api/tan-anforderungen/{id}`: `tan-status` (`data-status`),
  `tan-challenge` (Anweisungstext der Bank), `tan-gueltig-bis`
  (`data-zeitpunkt`).
- Bei `status = "offen"` und `hat_bild`: Bild `tan-bild` (`<img>` mit
  `src` auf `/api/tan-anforderungen/{id}/bild` oder einer daraus erzeugten
  `blob:`-URL, `alt` nicht leer), im mobilen Layout höchstens so breit wie
  der sichtbare Bereich.
- `tan-bild-speichern` („QR-Code speichern“): lädt genau die Bytes des
  Bildes als Datei `kontor-tan-<id>.<endung>` herunter (`png` für
  `image/png`, `jpg` für `image/jpeg`, `gif` für `image/gif`, sonst `bin`).
- `tan-bild-teilen` („Teilen“): nur sichtbar, wenn
  `navigator.canShare({files: [datei]})` wahr ist; ruft
  `navigator.share({files: [datei], title: "TAN-Freigabe"})` mit derselben
  Datei (Name und Typ wie beim Speichern, Inhalt = Bildbytes). Abbruch
  durch den Anwender (`AbortError`) ist kein Fehler.
- `tan-eingabe` (`autocomplete="one-time-code"`, nicht vorbelegt) und
  `tan-senden` → `POST /api/tan-anforderungen/{id}/antwort`;
  `tan-abbrechen` → Rückfrage, dann `POST …/abbrechen`.
  Erfolg → `tan-status` zeigt den neuen Status, `tan-ergebnis` mit
  `data-lauf-status` = Status des Laufs. `422 tan_ungueltig` →
  `tan-fehler` (`role="alert"`), Eingabe geleert, Anforderung bleibt offen.
- Bei `abgelaufen`, `abgebrochen`, `beantwortet`: kein Bild, keine Eingabe.
- Die TAN steht nie in URL, `localStorage`, `sessionStorage`, IndexedDB oder
  Cache; das Eingabefeld ist nach dem Senden leer. Dasselbe gilt für die
  PIN (15.4).

## 15. Panels und Layout (K 5)

### 15.1 Aufbau

- Die Kontoansicht hat zwei Andockbereiche `bereich-links` und
  `bereich-rechts` neben der Buchungsliste. Panels: `panel-kategorien`
  (Vorgabe: links, Breite 240 px) und `panel-details` (Vorgabe: rechts,
  Breite 320 px), beide ausgeklappt.
- Jedes Panel `panel-<p>` trägt `data-bereich` = `links`/`rechts` und
  `data-eingeklappt` = `ja`/`nein`; es hat einen Kopf `panel-kopf-<p>`
  (Griff zum Verschieben, Überschrift), `panel-einklappen-<p>`
  (`aria-expanded`), `panel-verschieben-<p>` (wechselt den Bereich, für die
  Tastatur) und an der zur Liste zeigenden Kante den Griff
  `panel-groesse-<p>` (`role="separator"`, `aria-orientation="vertical"`,
  `aria-valuenow` = Breite in px, `aria-valuemin="160"`,
  `aria-valuemax="600"`, fokussierbar).
- Panels in einem Bereich stehen nebeneinander; Reihenfolge von außen
  (Fensterrand) nach innen (Liste) nach `position`.

### 15.2 Bedienung

- **Größe ändern:** Ziehen von `panel-groesse-<p>` um `dx` px ändert die
  Breite um `dx` (links: nach rechts = breiter; rechts: nach links =
  breiter), begrenzt auf 160–600 px. Tastatur auf dem fokussierten Griff:
  im linken Bereich Pfeil rechts +16 px, Pfeil links −16 px; im rechten
  Bereich Pfeil links +16 px, Pfeil rechts −16 px; Pos1 = 160, Ende = 600.
  Die gemessene Breite (`getBoundingClientRect().width`) des Panels
  entspricht `aria-valuenow` (±1 px).
- **Einklappen:** `panel-einklappen-<p>` schaltet um; eingeklappt ist das
  Panel höchstens 48 px breit und zeigt nur Kopf/Knopf.
- **Verschieben:** Ziehen von `panel-kopf-<p>` in den anderen Bereich
  (während des Ziehens sind beide Bereiche als Ablage `ablage-links` und
  `ablage-rechts` mindestens 48 px breit sichtbar) oder
  `panel-verschieben-<p>`. Das Panel kommt an die innerste Stelle (größte
  `position`) des Zielbereichs.

### 15.3 Speicherung

- Jede Änderung wird sofort im `localStorage` des Browsers unter dem
  Schlüssel `kontor.layout` gespeichert (E-141):
  `{"version": 1, "panels": {"<p>": {"bereich": "links"|"rechts",
  "position": int, "breite": int, "eingeklappt": bool}}}`.
  Beim Laden gilt dieser Stand; fehlt er oder ist er ungültig, gelten die
  Vorgaben. Das Layout gilt je Browser und Gerät, nicht je Server.
- `layout-zuruecksetzen` (Einstellungen, Befehl) entfernt den Schlüssel
  und stellt die Vorgaben her.
- Im mobilen Layout (16) werden Panels nicht angedockt; das gespeicherte
  Layout bleibt unverändert erhalten.

### 15.4 Synchronisation und PIN

`sync-starten` → `POST /api/sync` `{}`. Ergebnis als Meldung (Status des
Laufs). Wartet der Lauf auf eine TAN, enthält die Meldung den Link
`sync-tan-link` nach `/tan/<tan_anforderung_id>`. Ist `fehler.code`
`bank_pin_fehlt` oder `bank_pin_falsch`, öffnet sich `pin-dialog` mit
`pin-eingabe` (`type="password"`, `autocomplete="off"`) und `pin-senden`
→ `PUT /api/sync/pin`, danach erneut `POST /api/sync`. 409 (`sync_laeuft`,
`tan_ausstehend`) → Meldung.

## 16. Mobile Ansicht (K 14)

### 16.1 Umschaltung

Ist der sichtbare Bereich schmaler als 768 CSS-Pixel, gilt das mobile
Layout (`app` mit `data-layout="mobil"`), sonst das Desktop-Layout. Der
Wechsel geschieht ohne Neuladen.

### 16.2 Navigation und Seiten

- Die Navigation ist anfangs verborgen. `menue-knopf` blendet sie als
  Menü über dem Inhalt ein (`aria-expanded="true"`, Fokus auf den ersten
  Eintrag), dazu `menue-hintergrund`. Ein Eintrag navigiert und schließt
  das Menü; Esc, `menue-hintergrund` oder erneutes Tippen auf
  `menue-knopf` schließen es (Fokus zurück auf `menue-knopf`).
- Navigationseinträge und Knöpfe sind mindestens 44 × 44 px groß.
- Kein waagerechtes Scrollen der Seite: `document.documentElement
  .scrollWidth ≤ window.innerWidth` auf jeder Seite.
- Der Mock-Hinweis bleibt oben sichtbar.

### 16.3 Kompakte Buchungsliste

- `buchungsliste` mit `data-kompakt="ja"` (Desktop `nein`); je Zeile
  mindestens Datum, Empfänger (ohne Empfänger: Verwendungszweck), Betrag
  und Kategorie; Zeilen mindestens 44 px hoch; die Spalte
  `verwendungszweck` darf ausgeblendet sein.
- Tippen auf eine Zeile ohne Auswahl öffnet die Einzelheiten
  (`panel-details` als Dialog mit `details-schliessen`); ist mindestens eine
  Zeile ausgewählt (Auswahlmodus), schaltet Tippen die Zeile um.
- `panel-kategorien` wird nicht angezeigt; die Filterleiste ist anfangs
  ausgeblendet (`filter-umschalten`); `mehrfach-leiste` liegt am unteren
  Rand.

### 16.4 Gesten (ersetzen Rechtsklick und Drag and Drop, E-145)

| Geste | Erkennung | Wirkung |
| --- | --- | --- |
| lange Berührung | Finger ≥ 500 ms ohne Bewegung über 10 px | Kontextmenü wie Rechtsklick (8); kein Tippen danach |
| nach rechts wischen | waagerecht ≥ 80 px nach rechts, senkrecht ≤ 40 px, ≤ 1 000 ms | Buchungszeile: Auswahl der Zeile umschalten (ersetzt Strg+Klick) |
| nach links wischen | wie oben nach links | Buchungszeile: Kategorie-Auswahl (9.1) für die Zeile bzw. die Auswahl, wenn sie darin liegt (ersetzt Drag and Drop auf eine Kategorie) |

- Lange Berührung auf `kategorie-<id>` bzw. Konten öffnet das
  Kontomenü; „Verschieben nach…“ ersetzt dort das Umsortieren per Drag and
  Drop.
- Gesten werden aus Touch- bzw. Pointer-Ereignissen selbst erkannt (Tests
  erzeugen echte Touch-Ereignisse); senkrechtes Scrollen der Liste bleibt
  möglich.

## 17. Helles und dunkles Design (K 5)

- `<html>` trägt `data-thema` = `hell` oder `dunkel` (wirksames Design).
- Einstellung `system` (Vorgabe), `hell` oder `dunkel` in
  `localStorage["kontor.thema"]`; bei `system` folgt das Design
  `prefers-color-scheme` und wechselt bei einer Änderung der
  Systemeinstellung sofort ohne Neuladen.
- Dunkel: Hintergrund des Hauptbereichs mit relativer Leuchtdichte
  (WCAG) < 0,2; hell: > 0,7. Normaler Text hat in beiden Designs ein
  Kontrastverhältnis ≥ 4,5 : 1 zu seinem Hintergrund.

## 18. Installierbare Web-App (PWA, K 5)

- **Manifest** `/oeffentlich/manifest.webmanifest` (öffentlich,
  `Content-Type: application/manifest+json`) mit `id` `/`, `name`
  „Kontor“, `short_name` „Kontor“, `lang` `de`, `start_url` `/`, `scope`
  `/`, `display` `standalone`, `background_color` und `theme_color`
  (`#rrggbb`) und `icons` mit mindestens einem PNG 192 × 192 und einem PNG
  512 × 512 (`purpose` fehlt oder enthält `any`) sowie mindestens einem
  Symbol mit `purpose` `maskable`; alle Symbole unter `/oeffentlich/`, die
  angegebene Größe stimmt mit der Datei überein.
- **Mock-Modus (Testinstanz, D-286):** Damit sich Haupt- und Testinstanz in der Tab-Leiste und als installierte
  Anwendung unterscheiden, heißt die Anwendung im Mock-Modus „Kontor Test“ (`name`, `short_name`), hat ein anderes
  `theme_color` und liefert unter denselben Adressen (`/oeffentlich/icon.svg`, `icon-192.png`, `icon-512.png`,
  `icon-maskable-512.png`) eigene Symbole in denselben Größen, mit `Cache-Control: no-cache` und `ETag` wie alle
  statischen Dateien. Hülle und Anmeldeseite nennen dort dasselbe `theme-color`, tragen
  `<meta name="apple-mobile-web-app-title" content="Kontor Test">` und einen Seitentitel, der mit „Kontor Test“
  beginnt (die Titel der Ansichten bleiben „… – Kontor“). Alle übrigen Angaben des Manifests und alle Adressen
  sind wie im Echtbetrieb.
- **Installierbarkeit:** Chromium meldet für `/` keine Hinderungsgründe
  (`Page.getInstallabilityErrors` leer).
- **Service Worker** `/sw.js` (JavaScript, `Cache-Control: no-cache` oder
  `no-store`), registriert mit Bereich `/`; nach dem Neuladen steuert er die
  Seite (`navigator.serviceWorker.controller`).
- **Offline:** Der Service Worker legt die Hülle und die statischen Dateien
  in Caches mit dem Namenspräfix `kontor-` ab. Navigationen: zuerst Netz,
  bei Netzfehler die zwischengespeicherte Hülle. Ohne Netz zeigt die
  Oberfläche `offline-hinweis` (`role="status"`, Text enthält „offline“
  ohne Beachtung der Groß-/Kleinschreibung). Eine bereits geladene Seite
  bleibt dabei stehen; der Hinweis sagt, dass die angezeigten Daten veraltet
  sein können (D-277, vorher: keine veralteten Daten, die Seite wurde
  geleert). Eine Seite, die offline erst angefordert wird, zeigt nur ihre
  Überschrift. Kommt das Netz zurück, verschwindet der Hinweis und die Seite
  lädt ihre Daten neu; Auswahl und Rollposition bleiben wie bei 7.4.
- **Rückkehr ohne `online` (D-276):** Der Hinweis erscheint auch, wenn nur
  eine Anfrage an den Server scheitert, das Gerät aber online bleibt (Handy:
  Seite war im Hintergrund eingefroren; Server kurz nicht erreichbar). Die
  Oberfläche prüft dann die Verbindung selbst mit `GET /api/anmeldung`: in
  wachsenden Abständen (ab 1 s, höchstens 30 s, nur bei sichtbarer Seite) und
  sofort bei `visibilitychange` (sichtbar), `pageshow` und `online`. Gelingt
  die Prüfung, verschwindet der Hinweis und die Seite lädt ihre Daten, ohne
  Neuladen von Hand.
- **Keine Daten im Browser:** Antworten unter `/api/` werden nie in
  Caches abgelegt. `localStorage`/`sessionStorage` enthalten nur Schlüssel
  mit dem Präfix `kontor.` ohne Texte aus dem Buchbestand; IndexedDB wird
  nicht für Buchbestand genutzt.

## 19. Anmeldung in der Oberfläche (M7)

- Bei aktiver Anmeldung (`GET /api/anmeldung`: `aktiv = true`) sendet die
  Oberfläche bei jeder schreibenden Anfrage `X-Kontor-CSRF` mit dem
  `csrf_token` aus `GET /api/anmeldung` (`sicherheit.md` 4.6). Antwortet
  der Server 401, wechselt sie nach `/anmelden?weiter=<p>` mit dem
  aktuellen Pfad samt Abfrage, kodiert wie `sicherheit.md` 3.2 (alles außer
  `A–Z a–z 0–9 - . _ ~ /` prozentkodiert, z. B. `/anmelden?weiter=/kategorien`);
  bei 403 `csrf_ungueltig` liest sie den Status einmal neu und wiederholt
  die Anfrage einmal.
- Anmeldeseite `/anmelden` (`sicherheit.md` 3.4): Absenden mit Enter im
  Passwortfeld; falsches Passwort → `anmeldung-fehler` (`role="alert"`),
  Feld geleert; 429 → `anmeldung-fehler` mit der Wartezeit. Erfolg →
  `weiter` (3.4).
- `abmelden` (Einstellungen, Befehl) → `POST /api/anmeldung/abmelden`,
  danach `/anmelden`.
- Bei abgeschalteter Anmeldung gibt es `abmelden` nicht.

## 20. Barrierefreiheit

- Landmarken nach 4.1, eine `<h1>` je Seite, Rollen und Zustände nach
  7.2 (Raster), 8 (Menü), 9 (Dialoge), 12.3 (Combobox/Listbox), 13.1
  (Baum), 15.1 (Trenner).
- Jedes bedienbare Element (Links, Knöpfe, Eingaben, Auswahlfelder,
  Elemente mit Rolle `button`, `menuitem`, `option`, `treeitem`,
  `checkbox`, `separator`) hat einen nicht leeren zugänglichen Namen
  (Text, `aria-label`, `aria-labelledby`, `<label>`, `title`, `alt`).
- Der Tastaturfokus ist sichtbar (`outline` oder `box-shadow` am
  fokussierten Element bei Tastaturbedienung).
- Alle Funktionen aus 7–12 sind ohne Maus erreichbar; Drag and Drop und
  Gesten haben die Alternativen aus 10 und 16.4.
- Bei `prefers-reduced-motion: reduce` keine Animationen und Übergänge.
- Die Vergrößerung im Browser ist nicht gesperrt (2).

## 21. Testumgebung (verbindlich für die Tests)

- **Server:** `kontor.app.create_app(config)` mit eigener temporärer
  Datenbank, gestartet mit uvicorn auf `127.0.0.1` und freiem Port im
  Testprozess; Mock-Modus (`mock_heute = 2024-12-31`), wo nicht anders
  angegeben. Wirkungen werden zusätzlich über die REST-Schnittstelle
  derselben laufenden App geprüft (`tests/hilfen/m8.py`).
- **Browser:** Playwright für Python mit Chromium (bzw. installiertem
  Chrome) headless, ohne Proxy; Namensauflösung außer `127.0.0.1` ist
  gesperrt, jede Anfrage an eine andere Herkunft gilt als Fehler. Ohne
  startbaren Browser werden die Browsertests mit Meldung übersprungen
  (Marker `browser`).
- **Desktop:** 1280 × 800, Gerätefaktor 1, ohne Touch. **Handy:** 390 ×
  844, Gerätefaktor 3, `is_mobile`, `has_touch`. Beide mit `locale
  de-DE`, Zeitzone `Europe/Berlin`, `reduced_motion = reduce`, Farbschema
  hell (außer in 17).
- **Gesten:** lange Berührung = `touchStart`, 800 ms halten, `touchEnd`;
  Wischen = `touchStart`, acht `touchMove` über 160 px in etwa 200 ms,
  `touchEnd` (CDP `Input.dispatchTouchEvent`). **Maus-Drag:** Taste
  drücken, 10 px bewegen, in Schritten zum Ziel bewegen, loslassen.
- **Warten:** nur auf Zustände (`data-geladen`, Sichtbarkeit, Attribute,
  REST-Stand), höchstens 10 s je Erwartung.
- In jedem Test werden unbehandelte Fehler der Seite, CSP-Verletzungen und
  Anfragen an fremde Herkünfte erfasst; jedes davon lässt den Test
  scheitern.

## 22. Meilenstein 11: Ergänzungen

Auftrag des Anwenders vom 2026-11-09 (E-158, E-163 bis E-165). Alles aus
1–21 gilt weiter; hier stehen nur Ergänzungen. Tests: `tests/app/m11/`.

### 22.1 Finanzübersicht: Kategorien (ergänzt 6)

- Unter `uebersicht-tabelle` (und nach `uebersicht-summe`), optisch
  abgesetzt (eigene Überschrift „Kategorien“), steht der Bereich
  `uebersicht-kategorien` mit dem Umschalter
  `uebersicht-kategorien-umschalten` (`aria-expanded`, `aria-controls` =
  ID des Inhalts). **Anfangs eingeklappt**; der Zustand bleibt im
  Browser-Speicher wie das Layout (15.3, Schlüssel frei) und überlebt das
  Neuladen. Eingeklappt sind die Zeilen nicht sichtbar (nicht im
  Zugänglichkeitsbaum).
- Inhalt: Gruppen in dieser Reihenfolge `uebersicht-gruppe-aufwand`
  („Ausgaben“), `uebersicht-gruppe-ertrag` („Einnahmen“),
  `uebersicht-gruppe-eigenkapital` („Sonstige“, z. B. „Unkategorisiert“,
  „Korrekturen“; die Gruppe fehlt, wenn es kein solches Konto gibt). Je Konto
  der Art eine Zeile `uebersicht-kategorie-<id>` mit `[data-feld="name"]`
  und `[data-feld="saldo"]`, Baumreihenfolge und `aria-level` wie 6.
- `data-betrag` = `saldo_gesamt` (Rohwert aus `GET /api/kontenuebersicht`).
  Angezeigt wird bei `ertrag` und `eigenkapital` der Wert mit umgekehrtem
  Vorzeichen, bei `aufwand` der Rohwert (Ausgaben und Einnahmen erscheinen
  also positiv; `datenmodell.md` 2 erlaubt das Umkehren zur Anzeige).
- Je Gruppe `uebersicht-summe-<art>` mit `data-betrag` = Summe `saldo`
  aller Konten dieser Art (Rohwert), Anzeige wie die Zeilen.
- Geschlossene Konten wie 6 (ausgeblendet, `uebersicht-geschlossene` blendet
  sie ein). Klick/Enter → `/konten/<id>`, Kontextmenü wie 8.2.
- Die Bestandskonten, `uebersicht-summe` und ihre Reihenfolge bleiben
  unverändert. Zeitraum: wie die Bestandskonten alle Buchungen (kein
  Stichtag); Auswertungen nach Zeitraum bleiben den Berichten (13.6).

### 22.2 Buchungsliste einer Kategorie (ersetzt den letzten Punkt von 7.2)

Die Kontoansicht `/konten/<id>` eines Kontos, das kein Bestandskonto ist
(`aufwand`, `ertrag`, `eigenkapital`), bietet **dieselben Funktionen** wie die
eines Bestandskontos: Filter und URL (7.1), Sortierung, Seiten, Anzahl und
Summe (7.2), Vorschläge, Seitenpanels (7.3), Auswahl (7.4),
Mehrfachbearbeitung (7.5), Inline-Bearbeitung (7.6), Kontextmenüs (8),
Dialoge (9), Drag and Drop (10), Rückgängig (11), Tastatur (12), mobile
Ansicht (16). Abweichungen:

- Die Seite trägt `data-kontoklasse` = Klasse des Kontos (`bestand`,
  `aufwand`, `ertrag`, `eigenkapital`) – auch bei Bestandskonten.
- **Zusätzliche Spalte** `data-feld="konto"` (nach `kategorie`) mit dem
  Bestandskonto der Buchung: Gibt es genau ein Konto der Klasse `bestand`
  unter ihren Splits, dessen Pfad und `data-konto-id`; bei mehreren
  „Mehrere“, ohne eines leer (`data-konto-id` jeweils leer). Die Spalte
  `kategorie` bleibt (nützlich mit Unterkategorien und zum Umkategorisieren).
- **Filter** `filter-kategorie` heißt hier `filter-konto` und listet die
  Bestandskonten (Beschriftung = Pfad); er bildet auf den REST-Parameter
  `kategorie_id` ab (der jedes Konto akzeptiert). `filter-unterkategorien`
  entfällt.
- **Unterkonten:** In der Kontoansicht jedes Kontos (auch Bestandskonten)
  gibt es das Kontrollkästchen `filter-unterkonten` → REST-Parameter
  `unterkonten=true` (`datenmodell.md` 16). Anfangs aus.
- `betrag`, `summe` und die Sortierung nach Betrag sind die Werte der REST-
  Liste aus Sicht dieses Kontos (mit `unterkonten` einschließlich seiner
  Unterkonten): Ausgaben in einer Ausgabenkategorie sind positiv,
  Erstattungen negativ (Rohwerte, keine Umkehr).
- Ablegen per Drag and Drop auf die eigene Kategorie ändert nichts (keine
  oder abgelehnte Anfrage); nach jeder Änderung, durch die eine Buchung die
  Filterbedingung nicht mehr erfüllt (z. B. umkategorisiert), verschwindet
  sie aus der Liste, und Anzahl und Summe werden neu geladen.

### 22.3 Empfänger zusammenführen (ergänzt 13.10)

- Auf `/empfaenger` trägt jede Zeile `empfaenger-<id>` ein Kontrollkästchen
  `empfaenger-auswahl-<id>`. `empfaenger-zusammenfuehren` ist aktiv, sobald
  mindestens zwei ausgewählt sind, und öffnet den Dialog
  `zusammenfuehren-dialog` mit:
  - `zusammenfuehren-ziel` (`<select>` über die ausgewählten Empfänger,
    vorbelegt mit dem mit den meisten Buchungen, bei Gleichstand kleinste
    `id`; Buchungszahl aus `GET /api/buchungen?empfaenger_id=…&pro_seite=1`
    `gesamt` oder einer gleichwertigen Abfrage),
  - `zusammenfuehren-name` (Text, vorbelegt mit dem Namen des Ziels; darf
    geändert werden – neuer Name des zusammengeführten Empfängers),
  - einer Vorschau `zusammenfuehren-aliase`: die Namen und Aliase, die
    danach als Suchtexte (Aliase) gelten,
  - `zusammenfuehren-ausfuehren` → `POST /api/empfaenger/{ziel}/zusammenfuehren`
    mit `quelle_ids` = übrige Ausgewählte und `name` (nur wenn geändert;
    `buchhaltungspflege.md` 2.6). Fehler (z. B. 409 `empfaenger_existiert`)
    erscheinen als Meldung im Dialog; der Dialog bleibt offen.
- Danach zeigt die Liste nur noch das Ziel mit allen Aliasen; Rückgängig
  über das Protokoll (11) stellt alle wieder her.

### 22.4 Synchronisation: Kontostand (ergänzt 13.10 `/sync`)

- Je Bankkonto `bankkonto-<iban>` das Element `bankkonto-saldo` mit
  `data-status` = `saldo_abgleich.status` des letzten Laufs, in dem das
  Konto erfolgreich verarbeitet wurde (leer, wenn es keinen gibt), und bei
  `stimmt`/`ausgeglichen` Bank-Saldo, Stichtag und Differenz; bei
  `ausgeglichen` ein Link `bankkonto-ausgleich-<iban>` auf
  `/konten/<konto_id>` (`kontostand.md` 2); wurde dabei eine frühere
  Ausgleichsbuchung aufgehoben (`kontostand.md` 5.2), lautet sein Text
  „frühere Ausgleichsbuchung aufgehoben“.

## 23. Meilenstein 12: Bearbeiten, Massenänderungen, Filterleiste

Auftrag des Anwenders vom 2026-11-09 (E-167 bis E-173). Alles aus 1–22
gilt weiter; hier stehen nur Ergänzungen. Fachliche Regeln:
`datenmodell.md` 17. Tests: `tests/app/m12/`.

### 23.1 Filterleiste anfangs eingeklappt (ersetzt den Anfangszustand in 7.1)

- Jede Kontoansicht (auch einer Kategorie, 22.2) beginnt mit
  ausgeblendeter `filter-leiste` (nicht sichtbar, nicht im
  Zugänglichkeitsbaum) und `filter-umschalten` mit `aria-expanded="false"`
  und `aria-controls` = ID der Filterleiste – auf Desktop und mobil, beim
  Aufruf, bei Navigation und beim Neuladen, auch wenn die URL Filter
  enthält. Der Zustand wird nicht gespeichert (E-172).
- `filter-umschalten` blendet die Leiste ein und aus und setzt
  `aria-expanded`. Filter setzen, `filter-zuruecksetzen` und das Neuladen
  der Liste nach Änderungen lassen den Zustand unverändert.
- `filter-anzahl` ist auch bei ausgeblendeter Leiste sichtbar (am oder im
  Umschalter) und trägt `data-anzahl` = Zahl der gesetzten Filter (7.1); ist
  sie größer als 0, enthält ihr Text die Zahl.
- Die Filter wirken unabhängig vom Zustand der Leiste (eine aus der URL
  gefilterte Liste ist auch eingeklappt gefiltert).

### 23.2 Inline-Bearbeitung (ergänzt 7.6)

Zusätzlich bearbeitbar sind die Zellen `empfaenger`, `status` und
`betrag`; Start per Doppelklick auf die Zelle. Editor, Übernehmen,
Abbrechen, „unveränderter Wert → keine Anfrage“ und Fehleranzeige wie 7.6;
beim `<select>` übernimmt jede Auswahländerung.

| Zelle | Editor (`inline-editor`, `data-feld`) | Anfrage |
| --- | --- | --- |
| `empfaenger` | `<select>`: Option `""` („ohne Empfänger“), dann je Empfänger aus `GET /api/empfaenger` (Reihenfolge der Antwort) dessen ID, Beschriftung = Name; vorbelegt mit dem aktuellen Wert | `PATCH /api/buchungen/{id}` `{empfaenger_id}` (`""` → `null`) |
| `status` | `<select>` mit den vier Werten in der Reihenfolge `importiert`, `vorlaeufig`, `bestaetigt`, `abgeglichen` (Wert = REST-Wert, Beschriftung wie 5); vorbelegt | `POST /api/buchungen/mehrfach/aendern` `{buchung_ids: [id], status}` |
| `betrag` | `<input type="text">`, Betragseingabe (5), vorbelegt mit dem Betrag der Zeile in Eingabeschreibweise ohne Währungszeichen (z. B. `-20,00`) | `PUT /api/buchungen/{id}/splits` |

- **Status** ist auch bei gesperrten Buchungen bearbeitbar. Ist der
  bisherige Status `abgeglichen` und der neue ein anderer, erscheint zuerst
  die Rückfrage `bestaetigen-dialog` (9.5; der Text sagt, dass die Buchung
  abgeglichen ist und danach bearbeitet werden kann): `bestaetigen-ja`
  sendet die Anfrage mit `entsperren: true`, `bestaetigen-nein` oder Esc
  sendet nichts, die Zelle zeigt wieder den alten Status.
- **Empfänger:** gesperrte Buchungen wie 7.6 (kein Editor oder Fehler des
  Servers, keine Änderung).
- **Betrag** ist genau dann bearbeitbar, wenn die Buchung nicht gesperrt
  ist, genau zwei Splits hat und genau einer davon auf dem Konto der
  Ansicht (`konto_id` der Seite) liegt. Für den eingegebenen Wert `v` (Cent,
  aus Sicht dieses Kontos wie die Spalte) sendet die Oberfläche die beiden
  Splits in bisheriger Reihenfolge mit unveränderten `konto_id` und `memo`:
  der Split auf dem Konto `v`, der andere `−v`. Ungültige Eingabe →
  `aria-invalid="true"`, keine Anfrage. Andere Buchungen öffnen keinen
  Betrags-Editor; für sie gibt es den Split-Dialog (9.3, `km-splitten`).
- Nach Erfolg wird die Liste neu geladen; Fehler → Meldung (4.3) mit der
  `meldung` des Servers, die Zelle zeigt den Stand des Servers.

### 23.3 Mehrfachbearbeitung und Kontextmenü (ergänzt 7.5 und 8.2)

Zusätzlich in `mehrfach-leiste` (Auswahl `A`, IDs aufsteigend; auch bei
`|A| = 1`):

| Element | Wirkung |
| --- | --- |
| `mehrfach-status` | Status-Auswahl (23.4), dann `POST /api/buchungen/mehrfach/aendern` mit `buchung_ids = A` und `status` |
| `mehrfach-bearbeiten` | Bearbeiten-Dialog (23.5) |

Zusätzliche Kontextmenü-Einträge für Buchungen (8.2), eingefügt vor
`km-loeschen` (das der letzte Eintrag bleibt):

| Eintrag | aktiv, wenn | Wirkung |
| --- | --- | --- |
| `km-status` „Status setzen…“ | immer | wie `mehrfach-status` |
| `km-mehrfach` „Bearbeiten…“ | immer | wie `mehrfach-bearbeiten` |

- **Bestätigung:** Enthält `A` Buchungen mit Status `abgeglichen` und ist
  der gewählte Status ein anderer, erscheint vor der Anfrage
  `bestaetigen-dialog` (Text nennt die Zahl dieser Buchungen);
  `bestaetigen-ja` sendet mit `entsperren: true`, `bestaetigen-nein` sendet
  nichts.
- Erfolg → Erfolgsmeldung mit `meldung-rueckgaengig` (4.3), Liste neu
  geladen, Auswahl wie 7.4. Fehler (z. B. 409 `buchung_gesperrt`) →
  Fehlermeldung mit der `meldung` des Servers; da der Endpunkt atomar ist,
  ändert sich nichts.

### 23.4 Status-Auswahl (`status-auswahl`)

Dialog (9) mit den Knöpfen `status-waehlen-importiert`,
`status-waehlen-vorlaeufig`, `status-waehlen-bestaetigt`,
`status-waehlen-abgeglichen` (in dieser Reihenfolge, Beschriftung wie 5).
Ein Klick schließt den Dialog und löst die Aktion aus (mit Bestätigung wie
23.3). Esc schließt ohne Wirkung.

### 23.5 Bearbeiten-Dialog (`mehrfach-dialog`)

- `mehrfach-dialog-anzahl` mit `data-anzahl` = `|A|`.
- Je Feld `f` aus `status`, `datum`, `empfaenger`, `verwendungszweck` ein
  Kontrollkästchen `mehrfach-an-<f>` (anfangs aus) und eine Eingabe
  `mehrfach-wert-<f>`: `status` als `<select>` wie 23.2, `datum` als
  `<input type="date">`, `empfaenger` als `<select>` wie 23.2 (`""` = ohne
  Empfänger), `verwendungszweck` als Texteingabe. Eine Eingabe in
  `mehrfach-wert-<f>` setzt `mehrfach-an-<f>`.
- `mehrfach-entsperren` (Kontrollkästchen, anfangs aus) ist genau dann
  sichtbar, wenn `mehrfach-an-status` gesetzt ist, `A` Buchungen mit Status
  `abgeglichen` enthält und der gewählte Status ein anderer ist.
- `mehrfach-uebernehmen` ist genau dann aktiv, wenn mindestens ein
  Kontrollkästchen `mehrfach-an-<f>` gesetzt ist, ein gesetztes `datum`
  nicht leer ist und ein sichtbares `mehrfach-entsperren` gesetzt ist. Es
  sendet **eine** Anfrage `POST /api/buchungen/mehrfach/aendern` mit
  `buchung_ids = A` und genau den angehakten Feldern (`empfaenger` →
  `empfaenger_id`, `""` → `null`; `verwendungszweck` darf leer sein), dazu
  `entsperren: true`, wenn `mehrfach-entsperren` sichtbar und gesetzt ist.
  Erfolg schließt den Dialog (Meldung, Liste wie 23.3); Fehler stehen in
  `dialog-fehler`, der Dialog bleibt offen (9).
- `mehrfach-abbrechen` und Esc schließen ohne Wirkung.


## 24. Meilenstein 13: Versionsanzeige und About-Fenster

Freigegebene Meilenstein-Definition vom 2026-11-10 (`version.md`, E-176 bis
E-180). Alles aus 1–23 gilt weiter; hier stehen nur Ergänzungen. Tests:
`tests/app/m13/`.

### 24.1 Versionsanzeige (`version-knopf`)

- In der Hauptnavigation (`navigation`) steht als letztes Element ein Knopf
  (`<button>`, `data-testid` `version-knopf`, `aria-haspopup="dialog"`) mit
  dem Text `Version <Version>`, z. B. `Version 0.01` (`<Version>` wie
  `GET /api/version` → `version`, `version.md` 1.1). „Als letztes Element“
  heißt: innerhalb von `navigation` und in Dokumentreihenfolge nach allen
  Navigationseinträgen `nav-<ziel>` (E-179).
- Er ist **kein Navigationseintrag**: keine `data-testid` mit Präfix `nav-`;
  die Liste der Navigationseinträge aus 3 (Bezeichner und Reihenfolge) bleibt
  unverändert.
- Desktop: am unteren Rand der Navigationsleiste, ohne Interaktion sichtbar
  (unterhalb des letzten Navigationseintrags, innerhalb der Leiste). Mobil:
  im eingeblendeten Menü (16.2) unten, mit einer Trefferfläche von mindestens
  44 px Höhe.
- Die Anzeige steht bereits in der **ausgelieferten Hülle** (2), also auch
  offline: Die Hülle enthält genau ein Element mit `data-testid`
  `version-knopf`, ein `<button>` mit dem Text `Version <Version>`
  (Leerraum zusammengefasst). Wo es in der Hülle steht, ist frei, solange es
  in der laufenden Oberfläche nach 24.1 in der Navigation steht. Die Version
  ist kein Text aus dem Buchbestand (`sicherheit.md` 7.2 bleibt erfüllt).

### 24.2 About-Fenster (`ueber-dialog`)

- Klick (oder Enter/Leertaste) auf `version-knopf` lädt `GET /api/version`
  und öffnet danach einen modalen Dialog (9: `role="dialog"`,
  `aria-modal="true"`, `aria-labelledby` auf die Überschrift, `data-testid`
  `ueber-dialog`, Titel „Über Kontor“). Die Angaben werden bei jedem Öffnen
  neu geladen (E-179). Mobil wird dabei zuerst das Menü geschlossen
  (`menue-knopf` mit `aria-expanded="false"`).
- Inhalt (Werte aus der Antwort von `GET /api/version`):

| `data-testid` | Inhalt |
| --- | --- |
| `ueber-version` | genau `Version <version>` |
| `ueber-build` | Release-Build (`entwicklungsstand = false`): Build-Datum (Format frei) und Commit (enthält `commit` wörtlich); sonst „Entwicklungsstand (nicht über die Release-CI gebaut)“ |
| `ueber-modus` | genau „Mock-Modus“ (`modus = mock`) oder „Echtbetrieb“ (`modus = echt`) |
| `ueber-python` | enthält `python` |
| `ueber-datenbank` | enthält `datenbank` (Pfad der aktiven Datenbank) |
| `ueber-schema` | genau `Datenbank <datenbank_schema> · Sicherung <sicherung_schema>` (Mittelpunkt U+00B7, Leerraum zusammengefasst) |
| `ueber-repository` | Link (`<a>`) mit `href` = `repository`, `target="_blank"`, `rel` mit `noopener` |

### 24.3 Bedienung

- Knopf „Schließen“ (`ueber-schliessen`) erhält beim Öffnen den Fokus (geht
  der Regel aus 9 „erstes Eingabefeld, sonst erster Knopf“ vor).
- `ueber-schliessen`, das Schließen-Kreuz (`ueber-x`, Knopf mit
  zugänglichem Namen) und Esc schließen den Dialog ohne Wirkung.
- Danach hat auf dem Desktop `version-knopf` den Fokus, mobil `menue-knopf`
  (das Menü bleibt geschlossen; geht der Regel aus 9 „das auslösende Element“
  vor, weil der Auslöser im geschlossenen Menü verborgen ist).
- Tab und Umschalt+Tab bleiben im Dialog (9). Mobil kein waagerechtes
  Scrollen (16.2), auch nicht bei geöffnetem Dialog.

### 24.4 Fehlerfall

Schlägt `GET /api/version` fehl, öffnet sich kein Dialog; es erscheint die
übliche Fehlermeldung (4.3, `data-art="fehler"`; bei 4xx mit der `meldung`
des Servers, 1 Nr. 8), bei 401 die Weiterleitung zur Anmeldung (19:
`/anmelden?weiter=<aktueller Pfad>`).

## 25. Meilenstein 15: Sammelpaket Bedienung

Freigegebene Meilenstein-Definition vom 2026-11-10 (E-181 bis E-188). Alles
aus 1–24 gilt weiter; hier stehen nur Ergänzungen. Fachliche Regeln:
`protokoll.md` 6.2a, `datenmodell.md` 18, `synchronisation.md` 20. Tests:
`tests/app/m15/`. Nicht Teil der Abnahme: Optik (Farben, Kreisel, genaue
Zeiten der Ergebnisanzeige) und das Aussehen der Diagramme (25.7).

### 25.1 Änderungsprotokoll: Rückgängig bis hierher (ergänzt 13.9)

- Jeder Eintrag `aenderung-<id>` der geladenen Liste hat zusätzlich den
  Knopf `aenderung-bis-<id>` „Bis hierher rückgängig“, solange in der
  geladenen Liste eine wirksame Änderung mit ID `≥ id` steht (die neueste
  Änderung ist stets wirksam, E-182).
- Zeiger oder Fokus auf `aenderung-bis-<id>` heben alle Einträge
  `aenderung-<k>` der Liste mit `k ≥ id` hervor (Klasse `bis-markiert`),
  alle anderen nicht; danach (Zeiger weg, Fokus weg) trägt kein Eintrag die
  Klasse.
- Klick: zuerst `bestaetigen-dialog` (9.5). `bestaetigen-ja` sendet
  `POST /api/aenderungen/rueckgaengig` mit genau `{"bis_id": id}`;
  `bestaetigen-nein` sendet nichts.
- Erfolg: Erfolgsmeldung (4.3, `data-art="erfolg"`), deren Text die Anzahl
  der zurückgenommenen Änderungen (`rueckgaengig_von` der Antwort) als Zahl
  enthält; die Liste wird neu geladen. Fehler (409, 404, 422): Fehlermeldung
  mit der `meldung` des Servers.

### 25.2 Mehrere Buchungen löschen (ersetzt die Anfrage in 7.5)

- `mehrfach-leiste` → `mehrfach-loeschen` und Kontextmenü `km-loeschen`
  (8.2): nach der Rückfrage (9.5) bei `|A| > 1` genau **eine** Anfrage
  `POST /api/buchungen/mehrfach/loeschen` mit `buchung_ids = A`
  (aufsteigend), bei `|A| = 1` wie bisher `DELETE /api/buchungen/{id}`.
  Kein weiteres `DELETE`.
- Im Änderungsprotokoll erscheint genau ein Eintrag (`mehrfach_loeschen`);
  Strg+Z (11) nimmt ihn in einem Schritt zurück (eine Anfrage
  `POST /api/aenderungen/{id}/rueckgaengig`).
- Fehler (409 `buchung_gesperrt`) → Fehlermeldung mit der `meldung` des
  Servers; nichts ändert sich.

### 25.3 Buchungen verschieben (Dialog `verschieben-dialog`)

- In der Kontoansicht eines **Bestandskontos** (`data-kontoklasse =
  "bestand"`, 22.2) gibt es `mehrfach-verschieben` in `mehrfach-leiste`,
  den Kontextmenü-Eintrag `km-verschieben` „Verschieben…“ für Buchungen
  (wirkt auf die Auswahl, 8.1) und `konto-verschieben` im Seitenkopf (auch ohne Auswahl).
  In der Ansicht einer Kategorie (kein Bestandskonto) fehlen alle drei.
- Alle öffnen `verschieben-dialog` (9) für das angezeigte Konto (Quellkonto)
  mit:
  - `verschieben-ziel`: `<select>` mit einer leeren ersten Option (Wert
    `""`, anfangs gewählt) und danach je anderem Bestandskonto (Art
    `girokonto`, `sparkonto`, `kreditkonto`, ohne das Quellkonto) einer
    Option mit Wert = Konto-ID und Beschriftung = Pfad (5), in
    Baumreihenfolge (6).
  - `verschieben-auswahl` (Radio) „die n ausgewählten Buchungen“, nur aktiv
    (nicht `disabled`) mit Auswahl.
  - `verschieben-herkunft` (Radio) „alle Buchungen dieses Kontos aus einem
    Import oder einer Synchronisation“ mit `verschieben-herkunft-wahl`
    (`<select>`, Werte = `gruppe` aus `GET /api/konten/{id}/herkunft` in
    deren Reihenfolge; eine leere erste Option mit Wert `""` ist erlaubt).
    Die Auswahl ist nur aktiv, wenn die Liste nicht leer ist.
  - `verschieben-ok` ist erst aktiv, wenn ein Ziel gewählt ist und ein
    Umfang (bei `verschieben-herkunft` mit gewählter Gruppe). Es sendet
    genau eine Anfrage `POST /api/buchungen/mehrfach/verschieben` mit
    `von_konto_id` = Quellkonto, `nach_konto_id` = Ziel und entweder
    `buchung_ids` = Auswahl (aufsteigend) oder `gruppe`.
  - Esc schließt ohne Wirkung (9).
- Erfolg: Der Dialog schließt, Erfolgsmeldung (4.3) mit
  `meldung-rueckgaengig`, Liste neu geladen (die verschobenen Buchungen
  fehlen). Rückgängig wie jede Aktion (11). Fehler stehen in
  `dialog-fehler`; der Dialog bleibt offen.
- Trägt das Quellkonto eine IBAN, weist der Dialog darauf hin, dass künftige
  Umsätze weiter in diesem Konto landen, bis das Synchronisationskonto
  geändert wird (Text frei, kein Prüfmerkmal).

### 25.4 Zuordnung unbekannter Bankkonten und Kontoeinstellungen

**Nach jedem Lauf aus der Oberfläche** (`sync-starten`, PIN-Dialog 25.5,
Synchronisationsseite): Für jedes Bankkonto in `uebersprungen` mit `status
= "nicht_zugeordnet"` öffnet sich nacheinander (Reihenfolge der Liste) der
Dialog `zuordnung-dialog` (9). Sein Text nennt Name und IBAN des
Bankkontos (IBAN mit oder ohne Leerzeichen-Gruppen). Inhalt:

- Radio `zuordnung-vorhanden` mit `zuordnung-konto` (`<select>`, Wert =
  Konto-ID; Optionen: alle Bestandskonten ohne IBAN, Beschriftung = Pfad).
  Gibt es ein Bestandskonto ohne IBAN mit genau dem Namen des Bankkontos,
  ist `zuordnung-vorhanden` gewählt und dieses Konto vorgewählt.
- Radio `zuordnung-neu` mit `zuordnung-name` (Texteingabe, Vorgabe: Name des
  Bankkontos) und `zuordnung-art` (`<select>` mit `girokonto`, `sparkonto`,
  `kreditkonto`; Vorgabe: `art` des Bankkontos).
- `zuordnung-ok`: bei `zuordnung-vorhanden` `PATCH /api/konten/{id}` mit
  genau `{"iban": <iban>}`, bei `zuordnung-neu` `POST /api/konten` mit
  `{name, art, iban}`; danach der nächste Dialog. Fehler stehen in
  `dialog-fehler`, der Dialog bleibt offen.
- `zuordnung-spaeter` überspringt dieses Bankkonto (keine Anfrage), Esc
  bricht die ganze Reihe ab (keine Anfrage).
- Wurde in der Reihe mindestens ein Bankkonto zugeordnet, startet die
  Oberfläche nach dem letzten Dialog bzw. dem Abbruch sofort einen weiteren
  Lauf (`POST /api/sync` `{}`); für ihn gilt dasselbe.

**Synchronisationsseite** `/sync` (ergänzt 13.10): Abschnitt
`sync-nicht-zugeordnet` mit je einem Eintrag `nicht-zugeordnet-<iban>` für
die Bankkonten mit `status = "nicht_zugeordnet"` aus `uebersprungen` des
letzten Laufs (`GET /api/sync/status` → `letzter_lauf`), deren IBAN kein
Konto trägt, jeweils mit dem Knopf `zuordnen-<iban>` (öffnet
`zuordnung-dialog` für dieses Bankkonto). Ohne solche Bankkonten ist der
Abschnitt leer oder fehlt.

**Kontoeinstellungen** (Dialog `konto-einstellungen`), erreichbar über den
Kontextmenü-Eintrag `km-konto-einstellungen` „Einstellungen…“ für Konten und
Kategorien (8.2) und den Knopf `konto-einstellungen-oeffnen` im Seitenkopf
der Kontoansicht:

| Element | Inhalt |
| --- | --- |
| `einstellungen-name` | Texteingabe, vorbelegt mit `name` |
| `einstellungen-sync` | nur bei Bestandskonten: `<select>` „Synchronisationskonto“ mit `""` (keins), je bekanntem Bankkonto (IBANs aus `GET /api/sync/konten` sowie `konten` und `uebersprungen` des letzten Laufs) einer Option mit Wert = IBAN, und `"*"` „Andere IBAN eingeben…“. Optionen von IBANs, die ein **anderes** Konto trägt, sind `disabled`. Vorgewählt ist die IBAN des Kontos bzw. `""` |
| `einstellungen-iban` | Texteingabe, sichtbar genau bei `einstellungen-sync = "*"` |
| `einstellungen-eroeffnet` | `<input type="date">`, vorbelegt mit `eroeffnet_am` (leer bei null) |
| `einstellungen-geschlossen` | Kontrollkästchen, vorbelegt mit `geschlossen` |
| `einstellungen-notiz` | Texteingabe (auch mehrzeilig), vorbelegt mit `notiz` |

- `einstellungen-speichern` sendet `PATCH /api/konten/{id}` mit **genau den
  geänderten Feldern** (`name`, `iban` – `""` → `null`, Wert des Selects
  bzw. bei `"*"` die Eingabe –, `eroeffnet_am` – leer → `null` –,
  `geschlossen`, `notiz`). Ohne Änderung schließt der Dialog ohne Anfrage.
  Erfolg schließt den Dialog; Fehler (z. B. 422 `iban_ungueltig`, 409
  `iban_existiert`) stehen in `dialog-fehler`, der Dialog bleibt offen.
- Esc schließt ohne Wirkung (9).

### 25.5 PIN-Dialog gesperrt mit Statusanzeige (ergänzt 15.4)

- Nach `pin-senden` bzw. Enter in `pin-eingabe` ist `pin-dialog` bis zum
  Ergebnis gesperrt: `data-gesperrt="ja"` und `aria-busy="true"` am Dialog;
  `pin-eingabe`, `pin-senden` und `pin-abbrechen` (Knopf „Abbrechen“ des
  Dialogs, ab M15 mit dieser Kennung) sind `disabled`; Esc schließt nicht. Sonst trägt der Dialog `data-gesperrt="nein"`.
- `pin-dialog-status` (`role="status"`) zeigt die Phase in `data-phase`:

| `data-phase` | Text (Inhalt der Zahlen frei) |
| --- | --- |
| `pin` | „Übergebe die PIN …“ |
| `verbinden` | „Verbinde mit der Bank …“ |
| `abruf` | „Rufe Umsätze ab … (n von m: Konto)“ – aus dem laufenden Lauf in `GET /api/sync/status` (`letzter_lauf.konten`), höchstens etwa jede Sekunde abgefragt |
| `tan` | „Die Bank verlangt eine TAN-Freigabe.“ |
| `fertig` | Ergebnistext (neue Buchungen, nicht zugeordnete Bankkonten) |
| `fehler` | Fehlertext |

  Während `pin`, `verbinden` und `abruf` dreht ein Kreisel (bei
  `prefers-reduced-motion: reduce` steht er still).
- PIN falsch oder fehlend (Lauf mit `fehler.code` `bank_pin_falsch` bzw.
  `bank_pin_fehlt`): Der Dialog bleibt offen und wird entsperrt
  (`data-gesperrt="nein"`), `dialog-fehler` meldet „Die Bank hat die PIN
  abgelehnt. Bitte erneut eingeben.“, und der Fokus steht in `pin-eingabe`.
- Sonst schließt der Dialog nach kurzer Anzeige des Ergebnisses (etwa 1 s,
  bei Fehler oder TAN etwa 2 s). Danach Meldung wie bisher (15.4, TAN mit
  Link `sync-tan-link`), dann 25.4.

### 25.6 Vorschläge je Zeile (ergänzt 7.2 und 7.3)

Für Zeilen mit `vorschlag ≠ null`:

- Die Kategoriezelle zeigt den Pfad der vorgeschlagenen Kategorie
  (`vorschlag.kategorie_id`) in einem Element mit der Klasse
  `vorschlag-kategorie`.
- `vorschlag-marke` trägt `data-quelle` (= `vorschlag.quelle`) und
  `data-sicherheit` (= `vorschlag.sicherheit` in Promille, leer ohne
  Sicherheit). Text: bei `lernmodell` die Sicherheit in ganzen Prozent,
  kaufmännisch gerundet `⌊(Promille + 5) / 10⌋` mit Prozentzeichen („87 %“,
  Leerzeichen auch geschützt), bei `regel` „Regel“, bei
  `standardkategorie` „Empf.“. `title` bzw. `aria-label` nennen die Quelle
  ausführlich: „Vorschlag des Lernmodells, Sicherheit 87 %“, „Vorschlag der
  Regel „<Name>““, „Vorschlag: Standardkategorie des Empfängers“.
- ~~`vorschlag-annehmen-<id>` und `vorschlag-ablehnen-<id>` in der Zelle~~ –
  entfallen (D-305, 7.2).
- Einzelheiten (`panel-details` bzw. mobiler Dialog, 7.3): Abschnitt
  `details-vorschlag` mit `data-quelle` zeigt die vorgeschlagene Kategorie,
  die Quelle mit Sicherheit und das vorherige Konto
  (`vorher_konto_id`, Pfad) sowie die Knöpfe `details-vorschlag-annehmen`
  und `details-vorschlag-ablehnen` (wie 7.2). Dazu die Liste
  `details-vorschlag-kandidaten` mit den Kandidaten des Lernmodells für diese
  Buchung (`POST /api/lernmodell/vorhersage` mit `{buchung_id}`, ohne
  Wirkung) mit einer Sicherheit ab 1 % (≥ 10 Promille). Je Kandidat außer
  dem vorgeschlagenen gibt es den Knopf `details-kandidat-<kategorie_id>`
  „Übernehmen“: `PUT /api/buchungen/{id}/kategorie` mit dieser Kategorie.

### 25.7 Berichtsgrafiken (ergänzt 13.6)

- `bericht-diagramm` bleibt `role="img"` mit nicht leerem `aria-label`.
  Ohne gewählte Konten oder ohne Daten zeigt es einen Hinweistext. Mit Daten
  ist es ein interaktives Diagramm (Plotly) mit einer Stufenlinie je Konto
  (bei mehreren Konten zusätzlich „Summe“), Legende, Tooltip mit Betrag und
  Zoom; `data-reihen` = Anzahl der gewählten Konten (ohne „Summe“).
- Einnahmen und Ausgaben: Der Abschnitt hat einen Knopf mit dem
  zugänglichen Namen „berechnen“ (Groß-/Kleinschreibung frei); danach
  erscheint über der Tabelle `bericht-ea-diagramm` (`role="img"`, nicht
  leeres `aria-label`) mit Balken für Einnahmen (positiv) und Ausgaben
  (negativ) je Zeitraum und einer Linie für den Saldo
  (`GET /api/berichte/einnahmen-ausgaben`).
- Achsen und Tooltips zeigen Beträge im Format 5 („1.234,56 €“); Werte und
  Achsenteilung beruhen auf ganzen Cent.
- Alle Ressourcen kommen von Kontor selbst (`/oeffentlich/…`), keine
  Anfrage an eine andere Herkunft (1 Nr. 3, 21); die CSP bleibt unverändert
  (`sicherheit.md` 6). Ist die Grafikbibliothek nicht ladbar (offline),
  erscheint das bisherige einfache Diagramm (weiter mit `role="img"` und
  `aria-label`).

## 26. Meilenstein 16: Begründung wiederkehrender Buchungen

Freigegebene Meilenstein-Definition vom 2026-11-11, Abschnitt 3 (E-192,
E-196). Alles aus 1–25 gilt weiter; hier stehen nur Ergänzungen. Fachliche
Regeln: `wiederkehrend.md` 2.2 und 8. Tests: `tests/app/m16/`. Nicht Teil
der Abnahme: Wortlaut der Sätze (`text`), Gestaltung (Farben,
Hervorhebungsdauer) und ob Alt+Rechtsklick in einer Desktopumgebung den
Browser erreicht (manche Fenstermanager fangen ihn ab; die Tests lösen das
Menü mit Alt über Playwright aus).

### 26.1 Begründungsdialog (`wiederkehrend-begruendung`)

Dialog `wiederkehrend-begruendung` (`role="dialog"`) mit den Daten aus `GET
/api/buchungen/{id}/wiederkehrend` (Stichtag: Vorgabe *heute*):

- `wk-urteil` mit `data-urteil` = Gesamturteil. Text beginnt mit
  „Wiederkehrend? Ja“ (bei `wiederkehrend`) bzw. „Wiederkehrend? Nein“
  (sonst), gefolgt von einer kurzen Erläuterung. Darunter steht der Stichtag
  (Datum nach 5).
- Ohne Einträge: `wk-text` mit dem `text` der Antwort.
- Je Eintrag `wk-eintrag` mit `data-urteil`, Gruppenbeschriftung,
  `wk-eintrag-text` (Satz des Eintrags) und einem Hinweis auf Gruppengröße
  und Toleranz.
- Je Eintrag eine einklappbare Liste `wk-buchungen` mit allen Buchungen der
  Gruppe: Zeilen `wk-buchung` mit `data-id` und `data-rolle`, Spalten Datum,
  Betrag und Rolle („Glied n“, „zusätzlich“, „vor Beginn“, „–“). Die
  angefragte Buchung ist mit „(diese Buchung)“ gekennzeichnet und hat die
  Klasse `wk-betroffen`.
- Je geprüftem Rhythmus ein einklappbarer Abschnitt `wk-rhythmus-<rhythmus>`
  mit Kopfzeile (Länge, Mindestanzahl, erfüllt/nicht erfüllt) und dem
  Kettenprotokoll als nummerierte Liste von `wk-schritt` mit
  `data-ergebnis` und `data-grund`. Der zuletzt geprüfte Rhythmus ist
  aufgeklappt. Schritte, an denen die angefragte Buchung beteiligt ist (als
  `von`, `vorgaenger`, übersprungen oder `fremd`), haben die Klasse
  `wk-betroffen`.
- `wk-ausgeschlossen` je ausgeschlossenem Konto.
- `wk-schliessen` „Schließen“ und Escape schließen den Dialog. Der Fokus
  kehrt zum Auslöser zurück.

### 26.2 Kontoblatt: versteckter Eintrag (ergänzt 8.2 und 12.3)

- Rechtsklick auf eine Buchung **mit gedrückter Alt-Taste**, ebenso
  Alt+Umschalt+F10 und Alt+Menütaste: Das Kontextmenü (`kontextmenue`)
  enthält zusätzlich als letzten Eintrag `km-wiederkehrend` „Warum (nicht)
  wiederkehrend?“. Er ist nur bei genau einer gewählten Buchung aktiv und
  öffnet 26.1 für diese Buchung.
- Ohne Alt fehlt der Eintrag. Das Menü ist sonst unverändert (8.2).
- Befehlspalette: Ist auf einer Kontoansicht genau eine Buchung gewählt, gibt
  es den Eintrag `befehl-wiederkehrend-warum` „Markierte Buchung: Warum
  (nicht) wiederkehrend?“, sonst fehlt er. Das ist der Weg auf dem
  Smartphone.

### 26.3 Seite „Wiederkehrende Buchungen“ (ergänzt 13.5)

- Jede Zeile `serie-<schluessel>` ist fokussierbar und hat als letzte Zelle
  einen Knopf `wk-menue-<schluessel>` („…“, `aria-haspopup="menu"`,
  `aria-label` mit dem Empfängernamen). Die Kopfzeile hat dafür eine Spalte,
  deren Beschriftung nur für Screenreader sichtbar ist. Die Testkennung
  beginnt bewusst nicht mit `serie-`.
- Dasselbe Menü (`kontextmenue`) öffnen der Knopf, Rechtsklick auf die Zeile,
  Umschalt+F10 oder Menütaste auf der fokussierten Zeile und lange Berührung
  (mobil). Einträge:
  - `km-serie-begruendung` „Warum wiederkehrend?“ öffnet 26.1 für die jüngste
    Buchung der Serie (letzte ID in `buchung_ids`).
  - `km-serie-springen` „Letzte Buchung im Kontoblatt zeigen“ öffnet
    `/konten/<konto_id>?buchung=<id>` mit derselben Buchung (26.4).
- Bei einer leeren Liste enthält `wiederkehrend-tabelle` keine Zeilen
  `serie-<schluessel>`, und außerhalb von Seitenkopf (mit „Jetzt prüfen“),
  Summenzeile und Tabellenkopf steht als Text nur der Hinweis „Keine
  wiederkehrenden Buchungen erkannt.“; nirgends erscheint „null“ (E-204).
  Seitenkopf, Knopf und Summenzeile bleiben wie bisher.

### 26.4 Sprungziel im Kontoblatt (ergänzt 7.1)

- Der Query-Parameter `buchung=<id>` der Kontoansicht ist kein Filter. Nach
  dem Laden lädt die Ansicht bei Bedarf weitere Seiten nach, bis die Buchung
  in der Liste ist oder alle Seiten geladen sind.
- Dann ist genau diese Buchung gewählt (`aria-selected="true"`) und
  fokussiert, in den sichtbaren Bereich gerollt (ab M21: in die vertikale Mitte, 31.4) und kurz hervorgehoben. Der
  Parameter wird aus der Adresse entfernt (`replaceState`). Die übrigen
  Filterparameter bleiben.
- Ist die Buchung mit den Filtern nicht in der Liste, erscheint ein Hinweis
  (Meldung 4.3 mit `data-art="hinweis"`, E-196), und nichts ist gewählt.
- Ein ungültiger Wert (keine Ganzzahl) wird ignoriert.

## 27. Meilenstein 17: Tabs der Ansichten und Gehe zur Gegenbuchung

Freigegebene Meilenstein-Definition vom 2026-11-11 (Feature
`tabs-gegenbuchung`, dort als M16 bezeichnet, E-199 bis E-202). Alles aus
1–26 gilt weiter; hier stehen nur Ergänzungen. Reine Oberfläche: keine
neuen Endpunkte, Felder oder Konfigurationsschlüssel (`openapi.yaml`
unverändert), kein fachlicher Zustand, nichts im Protokoll oder in der
Sicherung. Tests: `tests/app/m17/`.

### 27.1 Tabs der Ansichten

#### 27.1.1 Grundsatz

- Jede Ansicht (jede Route aus 3, auch die Kontoansicht einer Kategorie und
  „Nicht gefunden“) wird in einem Tab gezeigt. Ein Tab gehört zu genau
  einem **Pfad ohne Abfrageteil**; `/konten/3?status=offen` und
  `/konten/3` sind derselbe Tab.
- Höchstens ein Tab je Pfad. Wird eine Ansicht angefordert, deren Tab offen
  ist, wird dieser Tab aktiv; sonst entsteht ein neuer Tab **rechts neben
  dem bisher aktiven** und wird aktiv.
- Genau ein Tab ist aktiv. Im Hauptbereich steht nur die Ansicht des
  aktiven Tabs; jede `data-testid` einer Ansicht kommt im Dokument
  höchstens einmal vor (inaktive Tabs hängen nicht im Dokument).
- Die URL in der Adresszeile ist immer die des aktiven Tabs (Pfad und
  dessen aktueller Abfrageteil).

#### 27.1.2 Tab-Leiste

(Rollen und `aria-selected` ersetzt durch 69, D-361.)

- `tab-leiste` (`role="tablist"`, mit `aria-label`) steht über dem
  Hauptbereich, außerhalb von `hauptbereich`, sichtbar, sobald mindestens
  ein Tab offen ist – auf Desktop und mobil. Passen nicht alle Tabs in die
  Breite, ist die Leiste waagrecht scrollbar; der aktive Tab wird in den
  sichtbaren Bereich gebracht.
- Je Tab ein Element `tab` (`role="tab"`) mit
  - `data-pfad` = Pfad ohne Abfrageteil,
  - `aria-selected="true"` für den aktiven, sonst `"false"`,
  - einem Link `tab-titel` (`href` = Pfad samt gespeichertem Abfrageteil)
    mit dem Titel des Tabs,
  - einem Knopf `tab-schliessen` mit `aria-label`, das den Titel enthält.
- Titel: in der Kontoansicht (Konto oder Kategorie) der Name des Kontos;
  sonst der Seitentitel der Ansicht (3, z. B. „Finanzübersicht“, „Nicht
  gefunden“), nie leer.
- Reihenfolge der Tabs = Reihenfolge des Öffnens nach 27.1.1.

#### 27.1.3 Zustand eines offenen Tabs

- Solange die Seite geöffnet ist, behält ein offener Tab beim Wechsel zu
  einem anderen Tab seinen vollständigen Zustand: Filter und Sortierung
  (samt Abfrageteil der URL), Auswahl und Fokuszeile (7.4), nachgeladene
  Seiten der Buchungsliste, aufgeklappte Filterleiste, Inhalt der Panels und
  Scrollstände.
- **Wechsel über den Tab** (Klick auf `tab-titel`, Leertaste auf dem
  fokussierten Tab) sowie **Zurück/Vor** des Browsers zeigen den Tab genau
  in diesem Zustand, ohne ihn neu aufzubauen.
- **Anfordern über Navigation oder Link** (Navigationsleiste, Links und
  Zeilen in Ansichten, Befehlspalette, „Gehe zur Gegenbuchung“) ohne
  Abfrageteil aktiviert den offenen Tab mit Filtern, Sortierung, Auswahl und
  Scrollstand; die Filterleiste der Kontoansicht beginnt dabei aber
  eingeklappt (23.1, E-172). Das gilt auch, wenn der angeforderte Tab
  bereits aktiv ist und eigene Filter hat.
- Ein Link **mit** Abfrageteil, der sich vom gespeicherten unterscheidet,
  baut die Ansicht mit diesem Abfrageteil neu auf (frischer Zustand, Filter
  aus der URL).
- Dieselbe Ansicht mit exakt der aktuellen URL erneut anfordern baut sie wie
  bisher neu auf.
- Ein **direkter Aufruf** (Adresszeile, Neuladen, Lesezeichen) zeigt immer
  genau den Abfrageteil der URL, auch wenn für den Pfad ein Tab mit anderen
  Filtern gespeichert ist.

#### 27.1.4 Aktualität

- Eine Änderung am Buchbestand aus irgendeinem Tab (alle Operationen nach
  7.4) wirkt in den anderen Tabs spätestens beim nächsten Zeigen: Ein bereits
  geladener anderer Tab zeigt dann den Stand des Servers (Zahlen, Beträge,
  Zeilen) und behält Filter, Sortierung und – soweit die Buchungen noch
  vorhanden sind – die Auswahl.
- Offline (18) behalten geladene Tabs ihren Stand und lassen sich zeigen
  (D-277, vorher: verworfen); nach der Rückkehr lädt der aktive Tab sofort
  neu, die anderen beim nächsten Zeigen.

#### 27.1.5 Schließen und Wiederöffnen

- Schließen über `tab-schliessen`, Mittelklick auf den Tab oder Entf auf
  dem fokussierten Tab. Ein inaktiver Tab verschwindet, der aktive bleibt
  unverändert.
- Wird der aktive Tab geschlossen, wird sein **rechter Nachbar** aktiv, ohne
  rechten Nachbarn der linke; war es der letzte Tab, öffnet die
  Finanzübersicht (`/`) in einem neuen Tab. Die URL folgt dem neuen aktiven
  Tab.
- Ein geschlossener Tab hat keinen Zustand mehr; später angefordert öffnet
  er als neuer Tab mit frischem Zustand (keine Auswahl, keine Filter außer
  denen der angeforderten URL).

#### 27.1.6 Speicherung

- Die Liste der offenen Tabs (Pfad, Abfrageteil, Titel), ihre Reihenfolge
  und der aktive Tab werden im Browser gespeichert (Gerätezustand wie Layout
  und Design, kein fachlicher Zustand, nicht im Protokoll und nicht in der
  Sicherung, E-141). Gespeichert werden höchstens 40 Tabs. Ort und Format
  der Speicherung sind frei.
- Nach dem Neuladen oder einem neuen Aufruf der Anwendung im selben Browser
  stehen die gespeicherten Tabs wieder in der Leiste. Aktiv ist der Tab der
  aufgerufenen URL (27.1.3, direkter Aufruf); die übrigen Tabs laden ihre
  Ansicht erst, wenn sie aktiv werden, und zwar mit ihrem gespeicherten
  Abfrageteil.
- Auswahl, Fokus, nachgeladene Seiten und Scrollstände werden nicht
  gespeichert.
- Ist der Browser-Speicher nicht verfügbar oder sein Inhalt ungültig,
  beginnt die Oberfläche ohne gespeicherte Tabs und funktioniert sonst
  unverändert.

#### 27.1.7 Tastatur und Zugänglichkeit

- In der Tab-Leiste: Pfeil rechts/links bewegen den Fokus zum
  nächsten/vorigen Tab (umlaufend), Pos1/Ende zum ersten/letzten; Leertaste
  und Enter aktivieren den fokussierten Tab; Entf schließt ihn. Nur der
  aktive Tab ist per Tabulatortaste erreichbar.
- Strg-/Umschalt-/Mittelklick auf `tab-titel` öffnet den Link wie ein
  Browser (bzw. schließt bei Mittelklick nach 27.1.5) und wechselt nicht den
  Tab.

### 27.2 Kontextmenü „Gehe zur Gegenbuchung“ (ergänzt 8.2 und 23.3)

| testid / Text | aktiv bei | Wirkung |
| --- | --- | --- |
| `km-gegenbuchung` „Gehe zur Gegenbuchung“, bei mehreren Gegenseiten „Gehe zur Gegenbuchung…“ | genau eine gewählte Buchung mit mindestens einer Gegenseite | unten |

- Der Eintrag steht im Kontextmenü jeder Buchungszeile der Kontoansicht
  (Konto und Kategorie) direkt nach „Bearbeiten…“ (`km-mehrfach`);
  „Löschen…“ bleibt der letzte Eintrag. Bei mehreren gewählten Buchungen
  oder ohne Gegenseite ist er vorhanden, aber deaktiviert
  (`aria-disabled="true"`).
- **Gegenseiten** einer Buchung in der Ansicht von Konto K sind die Konten
  aller Splits mit `konto_id` ≠ K – Bestandskonten wie Kategorien – in der
  Reihenfolge der Splits, jedes Konto nur einmal.
- Bedienbar wie alle Kontextmenüs (8.1): Rechtsklick,
  Umschalt+F10/Kontextmenü-Taste, lange Berührung (mobil, 16.4).
- **Genau eine Gegenseite G:** Die Kontoansicht `/konten/<G>` wird nach
  27.1.1/27.1.3 angefordert (offener Tab wird aktiv, sonst neuer Tab). Dort
  ist danach genau diese Buchung ausgewählt (`aria-selected="true"` auf
  `buchung-<id>`, `auswahl-anzahl` 1), sie hat den Fokus und ist sichtbar.
- **Mehrere Gegenseiten:** An derselben Stelle öffnet ein Untermenü
  (`role="menu"`) mit je einem Eintrag `km-gegenbuchung-<konto_id>` je
  Gegenseite in der obigen Reihenfolge; der Text enthält den Namen des
  Kontos. Der erste Eintrag hat den Fokus; Pfeiltasten, Enter und Esc wie in
  jedem Kontextmenü. Die Wahl eines Eintrags wirkt wie bei genau einer
  Gegenseite mit diesem Konto.
- Ist die Buchung in der Zielansicht nicht unter den geladenen Zeilen,
  werden weitere Seiten geladen, bis sie da ist. Wird sie durch Filter des
  Ziel-Tabs ausgeblendet, werden alle Filter außer der Sortierung
  zurückgesetzt (`filter-anzahl` = 0, URL ohne Filter), und es erscheint
  eine Meldung (4.3) mit `data-art="hinweis"` und dem Text „Filter
  zurückgesetzt, damit die Buchung sichtbar ist.“
- Der Sprung ändert keine Daten: nur Lesezugriffe, kein Eintrag im
  Änderungsprotokoll, kein Eintrag auf dem Rückgängig-Stapel (11).

### 27.3 Fehlerfälle

- Gegenkonto inzwischen gelöscht: Die Zielansicht zeigt
  `seite-nicht-gefunden` in ihrem Tab.
- Buchung inzwischen gelöscht oder nicht mehr auf dem Gegenkonto: Meldung
  mit `data-art="fehler"` und dem Text „Die Buchung ist in dieser Ansicht
  nicht enthalten.“; die Zielansicht bleibt ohne Auswahl offen.

### 27.4 Abgrenzung

- Keine Begrenzung der Zahl offener Tabs in der laufenden Seite, kein „Alle
  schließen“, kein Ziehen von Tabs.
- Nicht Teil der Abnahme (E-201): Scrollstände und Inhalt der Panels beim
  Wechsel, das Verhalten offline (27.1.4 zweiter Punkt), Aussehen und
  Position des Untermenüs.

## 28. Meilenstein 18: Dokumente an Buchungen

Übernahme von Abschnitt 5 der Definition M18 (E-206). Verweise auf die
Abschnitte 1–4 meinen `dokumente.md`, Verweise auf 5.x diesen Abschnitt 28.x.
Prüfmerkmale: E-209.

Alle Änderungen laufen wie andere Operationen der Oberfläche (Rückgängig mit Strg+Z über
das Protokoll, Erfolgsmeldung, Neuladen mit dem Stand des Servers). Neue Moduldatei in
der Service-Worker-Liste (eigener Test der Hülle bleibt grün).

### 28.1 Marke je Zeile

- Zeilen von Buchungen mit `belege` haben einen Knopf `beleg-marke-<buchung_id>` mit Text
  „📎“ (bei mehr als einem Dokument „📎<n>“), `data-anzahl` = Anzahl, `title` =
  Dateinamen durch Zeilenumbruch getrennt, `aria-label` „<n> Dokument(e) ansehen“.
  Desktop: am Ende der Zelle Verwendungszweck; mobil (Spalte ausgeblendet): am Ende der
  Empfängerzelle. Ohne Dokumente keine Marke.
- Klick auf die Marke öffnet den Betrachter (5.4) mit dem ersten Dokument der Buchung;
  die Marke ist kein Ziehgriff.

### 28.2 Einzelheiten (`panel-details`, mobil Dialog)

Abschnitt `details-dokumente` (`data-anzahl`, `data-buchung-id`), Überschrift
„Dokumente“:

- je Dokument `details-dokument-<dokument_id>` mit Knopf `dokument-ansehen-<id>`
  (Symbol + Dateiname; öffnet den Betrachter bei diesem Dokument, Blättern über alle
  Dokumente der Buchung) und `dokument-loesen-<id>` („×“, löst von dieser Buchung;
  Meldung „„<name>“ von der Buchung gelöst.“ bzw. bei der letzten Verknüpfung
  „„<name>“ entfernt.“);
- ohne Dokumente der Text „Keine Dokumente. Datei hierher ziehen oder anhängen.“;
- Knöpfe `dokument-anhaengen` „Datei anhängen…“ (Dateiauswahl, mehrere Dateien,
  `accept` mit PDF, `.eml`, JPEG, PNG, WebP), nur mobil `dokument-foto` „📷 Foto
  aufnehmen“ (Dateiauswahl `accept="image/*"` mit `capture="environment"`), `dokument-mail`
  „E-Mail…“ (5.3).
- Die Dateiauswahl ist ein verstecktes `<input type="file">`
  (`dokument-datei-eingabe` bzw. `dokument-kamera-eingabe`), das sofort geöffnet wird
  (Playwright: `expect_file_chooser`). Je gewählter Datei ein Upload und **eine eigene
  Änderung** (einzeln rückgängig); Quelle `upload` bzw. `kamera`. Fehler (Typ unbekannt,
  zu groß) erscheinen als Fehlermeldung; die übrigen Dateien werden trotzdem hochgeladen.
- Kamera: Fotos werden vor dem Hochladen im Browser auf höchstens 2400 px Kantenlänge als
  JPEG verkleinert (ein JPEG ≤ 2400 px und unter 2 MiB bleibt unverändert).

### 28.3 E-Mail anhängen (`mail-auswahl-dialog`)

- Dialog (`role="dialog"`) mit Suchfeld `mail-auswahl-suche`, Liste `mail-auswahl-liste`
  (`role="listbox"`), Einträge `mail-auswahl-<nachricht_id>` (`role="option"`, Betreff
  oder „(ohne Betreff)“, Absender, Empfangszeit), neueste zuerst, höchstens 200 sichtbar;
  Suche filtert Absender und Betreff (ohne Groß-/Kleinschreibung).
  `mail-auswahl-abbrechen`, `mail-auswahl-schliessen`.
- Ohne gespiegelte Mails: „Keine abgerufenen E-Mails. Postfächer richtest du unter
  Einstellungen ein.“; keine Treffer: „Keine passende E-Mail.“
- Klick oder Enter/Leertaste auf einen Eintrag hängt die Mail an (2.2) an alle Ziel-
  Buchungen und schließt den Dialog; Fehler im Dialog (`dialog-fehler`).

### 28.4 Betrachter (`dokument-betrachter`)

- Dialog mit Titel = Dateiname, `data-typ` = `mime_typ`, `data-dokument-id`;
  Leiste: `betrachter-voriges` / `betrachter-naechstes` (Blättern zyklisch, auch mit
  Pfeil links/rechts außerhalb von Eingabefeldern) und `betrachter-zaehler` („i / n“) –
  nur sichtbar bei mindestens zwei Dokumenten; `betrachter-herunterladen` (Link auf
  `…/inhalt?herunterladen=true` mit `download`); `betrachter-schliessen`. (Hat der
  PDF-Rahmen den Fokus, erreicht Esc die Seite nicht; Tests schließen mit dem Knopf.)
- **PDF:** Rahmen `betrachter-pdf` mit `src="/api/dokumente/<id>/inhalt"`; mobil
  zusätzlich Link `betrachter-oeffnen` „PDF öffnen“ (`target="_blank"`).
- **Bild:** `betrachter-bild` (`<img src=…/inhalt>`, `alt` = Dateiname); Klick schaltet
  die vergrößerte Ansicht (Klasse `gross`) um.
- **E-Mail:** Bereich `betrachter-mail` mit Kopf `mail-kopf` (`mail-von`, An/Cc/Datum,
  `mail-betreff`); bei HTML zunächst der Rahmen `mail-html` (`src=…/mail/html`, Attribut
  `sandbox="allow-popups allow-popups-to-escape-sandbox"`, `referrerpolicy="no-referrer"`)
  und Umschalter `mail-ansicht-umschalten` („Als Text zeigen“ ↔ „Formatiert zeigen“), sonst
  bzw. umgeschaltet `mail-text` (`<pre>` mit `text`); Liste `mail-anhaenge` der Anhänge mit
  `inline = false`: `mail-anhang-<nr>`, bei PDF/JPEG/PNG/WebP/GIF ein Knopf
  `mail-anhang-ansehen-<nr>` (zeigt den Anhang im Betrachter; `betrachter-zur-mail` führt
  zurück, Blättern ist dabei ausgeblendet), immer `mail-anhang-laden-<nr>` „Herunterladen“.
- **Hängt an:** unter jedem Dokument (nicht unter Mail-Anhängen) der Abschnitt
  `betrachter-buchungen` (`data-anzahl`), „Hängt an 1 Buchung“ / „Hängt an <n>
  Buchungen“, je Buchung `betrachter-buchung-<id>` mit `betrachter-zur-buchung-<id>`
  (Datum · Empfänger · Betrag; schließt den Betrachter und springt zur Buchung in der
  Kontoansicht des ersten Bestandskontos ihrer Splits, sonst ihres ersten Kontos – wie
  „Gehe zur Gegenbuchung“, `oberflaeche.md` 27.2) und `betrachter-loesen-<id>` (löst; war
  es die letzte Buchung, schließt der Betrachter), dazu `betrachter-verknuepfen` „Mit
  weiteren Buchungen verknüpfen…“.
- **Verknüpfen (`verknuepfen-dialog`):** Suchfeld `verknuepfen-suche` (Suche wie
  `suche` der Buchungsliste über alle Konten, neueste zuerst, höchstens 50 Treffer,
  verzögert ca. 250 ms), Liste `verknuepfen-liste` mit Kästchen
  `verknuepfen-buchung-<id>` (schon verknüpfte angehakt und gesperrt, Zusatz „(schon
  verknüpft)“), `verknuepfen-ok` (gesperrt ohne neue Auswahl; Text „Verknüpfen“ bzw. „Mit
  <n> Buchungen verknüpfen“), `verknuepfen-abbrechen`, `verknuepfen-schliessen`. OK →
  2.6, Dialog schließt, der Abschnitt „Hängt an“ zeigt die neue Anzahl.

### 28.5 Kontextmenü der Buchungsliste (ergänzt 8.2, 23.3)

Nach „Gehe zur Gegenbuchung“ und vor „Auf anderes Konto verschieben…“:

- `km-dokument-anhaengen` „Dokument anhängen…“ – Dateiauswahl, an **alle gewählten**
  Buchungen (ein Dokument, mehrere Verknüpfungen);
- nur mobil `km-dokument-foto` „Foto aufnehmen…“ – Kamera, an alle gewählten;
- `km-dokument-mail` „E-Mail anhängen…“ – 5.3, an alle gewählten;
- `km-dokumente-ansehen` „Dokumente ansehen“ – Betrachter mit den Dokumenten der
  Buchung; **aktiv nur bei genau einer gewählten Buchung mit Dokumenten**, sonst
  `aria-disabled="true"`. *(Abweichung von D-123, das „für alle gewählten Buchungen“
  nannte.)*
- Mobil über das lange Drücken (16.4) dieselben Einträge.

### 28.6 Dateien auf eine Zeile ziehen (Desktop)

- Dateien aus dem Betriebssystem (Drag-Daten mit Typ `Files`) über einer Zeile: die Zeile
  trägt `data-ablage="ja"`, solange sie Ziel ist. Ablegen lädt jede Datei hoch (5.2) an
  diese Buchung; ist die Zeile gewählt und sind mehrere Buchungen gewählt, an **alle
  gewählten**.
- Ziehen ohne Dateien (bestehendes Drag and Drop von Buchungen, M8) ist unverändert.
  Ablage ohne Datei-Inhalt → Hinweis „Hier lassen sich nur Dateien ablegen.“
- Test: `drop`-Ereignis mit einem `DataTransfer`, das eine `File` enthält, auf die Zeile
  auslösen (`dragover` vorher).


## 29. Meilenstein 19: ALF-BanCo-Import und Kategorien zusammenführen

Übernahme von Abschnitt 7 der Definition M19 (E-211). Verweise auf die
Abschnitte 1–6 meinen `alfbanco.md`, Verweise auf 7.x diesen Abschnitt 29.x.
Prüfmerkmale: E-214.

### 29.1 Import-Seite (ergänzt `oberflaeche.md` 13.7)

- `import-format` hat zusätzlich die Option `alfbanco` („ALF-BanCo (QIF-Export, eine
  Datei je Konto)“).
- Nur bei `alfbanco` sichtbar: Auswahl `import-konto` (erste Option leer „– Konto wählen
  –“, dann alle Bestandskonten in Baumfolge mit Kontopfad als Text, `value` = Konto-ID)
  und Hinweis `import-hinweis-alfbanco`. Bei anderen Formaten sind beide verborgen.
- `import-starten` sendet `POST /api/import/alfbanco` mit `datei` und `konto_id`. Ohne
  Datei oder ohne gewähltes Konto erscheint eine Fehlermeldung (Meldung 4.3,
  `data-art="fehler"`), keine Anfrage.
- Ergebnis wie 13.7 (`import-ergebnis` mit `data-erfolgreich`, `import-zahl-<feld>`,
  `import-meldung`); bei 422 `import-ergebnis` mit `data-erfolgreich="nein"` und einer
  `import-meldung`, die den Code enthält. Rückgängig mit Strg+Z wie jede Änderung.

### 29.2 Mehrfachauswahl im Kategorienbaum (ergänzt `oberflaeche.md` 13.1)

- `kategorienbaum` trägt `aria-multiselectable="true"`; jeder Eintrag `kategorie-<id>`
  trägt `aria-selected` = `true`/`false` (anfangs alle `false`).
- Klick auf den Namen markiert genau diesen Eintrag; Strg/⌘-Klick schaltet ihn um;
  Umschalt-Klick markiert den Bereich der sichtbaren Einträge vom zuletzt angeklickten bis
  zu diesem (ohne Strg ersetzt er die Markierung, mit Strg ergänzt er sie); Leertaste
  schaltet den fokussierten Eintrag um; Esc hebt alle Markierungen auf. Klick auf den
  Auf-/Zuklappschalter markiert nicht.
- Die Markierung bleibt beim Neuzeichnen des Baums erhalten (z. B. nach Änderungen).

### 29.3 Kontextmenü (ergänzt `oberflaeche.md` 8.2)

- Für Kategorien (Art `aufwand`/`ertrag`) steht im Kontomenü an **erster** Stelle
  `km-kategorie-zusammenfuehren`: Text „Zusammenführen in…“; im Kategorienbaum, wenn der
  angeklickte Eintrag markiert ist und mehrere markiert sind, „<n> Kategorien
  zusammenführen in…“ mit allen markierten als Quellen, sonst nur der angeklickte. Für
  Bestandskonten gibt es den Eintrag nicht. Die übrigen Einträge (`km-konto-…`) bleiben.

### 29.4 Dialog `zusammenfuehren-dialog`

- Titel „„<Name>“ zusammenführen“ bzw. „<n> Kategorien zusammenführen“.
- `zusammenfuehren-quellen`: Kontopfade der Quellen (Teile mit „ › “), durch „, “ getrennt.
- `zusammenfuehren-suche` (`type="search"`, anfangs fokussiert) filtert die Liste
  `zusammenfuehren-ziele` (`role="listbox"`) ohne Groß-/Kleinschreibung nach Teiltext des
  Kontopfads (nicht passende Optionen `hidden`).
- Optionen `zusammenfuehren-ziel-<id>` (`role="option"`, `aria-selected`) für alle
  Kategorien außer den Quellen (Unterkategorien der Quellen sind erlaubt) in Baumfolge;
  Text = Kontopfad, bei Einnahmen mit Zusatz „ (Einnahme)“. Klick wählt; Pfeil auf/ab in
  der Liste wählt die nächste/vorige sichtbare Option.
- `zusammenfuehren-loeschen` (Kontrollkästchen, anfangs gesetzt) = `quellen_loeschen`.
- Nach jeder Wahl des Ziels und jedem Umschalten von `zusammenfuehren-loeschen` ein
  Probelauf (`trocken = true`); `zusammenfuehren-vorschau` zeigt danach „<n> Buchungen
  werden auf „<Zielpfad>“ umgebucht“ (ggf. mit „, <m> Unterkategorien wandern mit“, „, <k>
  Regeln werden umgestellt“) und trägt `data-anzahl` = Anzahl `buchungen_umgebucht`.
- Meldet der Probelauf gesperrte Buchungen, erscheint das Kontrollkästchen
  `zusammenfuehren-gesperrte-bestaetigen`; sonst ist es verborgen.
- `zusammenfuehren-ausfuehren` ist deaktiviert, bis ein Ziel gewählt und der Probelauf
  erfolgreich ist und – bei gesperrten Buchungen – die Bestätigung gesetzt ist. Klick
  sendet den echten Lauf (mit `gesperrte_einbeziehen = true`, falls gesperrte Buchungen
  gemeldet wurden), schließt den Dialog, meldet „Zusammengeführt in „<Name>“.“ und lädt
  neu; der Baum zeigt die gelöschten Quellen nicht mehr. Fehler erscheinen im Dialog
  (`dialog-fehler`). Rückgängig mit Strg+Z.
- `zusammenfuehren-abbrechen` und Esc schließen ohne Änderung.

## 30. Meilenstein 20: Was kommt noch? (erwartete Zahlungen)

Übernahme von Abschnitt 8 der Definition M20 (E-216). Verweise auf die
Abschnitte 1–7 meinen `erwartungen.md`. Prüfmerkmale: E-219.

- Route `/erwartet` (Seite `seite-erwartet`, Titel „Was kommt noch?“), in `SPA_ROUTEN`.
  Navigationslink `navlink-erwartet` (nicht `nav-…`; die feste Liste aus M8 bleibt
  unverändert), mobil ausgeblendet. Befehlspalette: `befehl-gehe-erwartet` „Gehe zu: Was
  kommt noch? (erwartete Zahlungen)“, nach den festen „Gehe zu“-Einträgen bis „Gehe zu:
  Synchronisation“ und vor „Gehe zu: Benachrichtigungen“.
- Seitenattribut `data-aktiv` = `ja`/`nein` (= `aktiv`); ausgeschaltet zusätzlich ein
  Hinweis im Infotext `erwartet-summe` („Der Mail-Abgleich ist ausgeschaltet …“).
- Werkzeuge: `erwartet-abgleichen` „Jetzt abgleichen“ (`POST …/abgleich`, Meldung
  „Abgeglichen: n neu erkannt, m zugeordnet.“; Fehler als Meldung), `erwartet-neu`
  „Erwartete Zahlung anlegen…“.
- Schnellfilter `erwartet-filter` als Chips (`aria-pressed`):
  `erwartet-grund-<grund>` (alle vier Gründe, mehrfach), `erwartet-zustand-offen`,
  `-ueberfaellig`, `-erfuellt`, `-geschlossen` (= `guthaben`+`storniert`+`erledigt`;
  mehrfach; Vorgabe „Offen“; das Abwählen des letzten Chips setzt wieder „Offen“),
  `erwartet-faellig-alle`/`-0`/`-7`/`-30` (Fällig bis heute + n Tage), Suchfeld
  `erwartet-suche` (verzögert). Zustand im Abfrageteil der Adresse (`grund`, `zustand`
  außer der Vorgabe, `faellig`, `suche`, je Tab, M17); direkter Aufruf setzt die Chips.
- `erwartet-summe`: „n Eintrag/Einträge“, „· k überfällig“, „noch offen:“ mit Betrag
  (`data-betrag` = `summe_offen`).
- Tabelle `erwartet-tabelle` (Spalten Fällig, Grund, Händler mit Beschreibung, Kennung bzw.
  Referenz, Betrag (`vorzeichen_betrag`), Zustand, Aktionen) mit Zeilen `erwartung-<id>`
  (`data-zustand` = `ueberfaellig` oder `zustand`, `data-grund`), Reihenfolge wie die API;
  leer: `erwartet-leer`. Zustandstext „überfällig“ bzw. „offen (Rest …)“ bei Teilzahlung.
- Aktionen je Zeile: Knopf `erwartung-menue-<id>`, Rechtsklick, Umschalt+F10/Kontextmenü-
  Taste → Menü mit `km-erwartung-details`, `km-erwartung-bearbeiten`; nur offen:
  `km-erwartung-erledigt`, `km-erwartung-guthaben`, `km-erwartung-storniert`; nur
  geschlossen: `km-erwartung-oeffnen`; nur manuell: `km-erwartung-loeschen` (mit
  Bestätigung). Doppelklick oder Enter öffnet die Details.
- Dialog `erwartung-dialog` (Anlegen/Bearbeiten): `erwartung-richtung` (beim Bearbeiten
  gesperrt), `erwartung-haendler`, `erwartung-betrag` (Euro mit Komma),
  `erwartung-datum`, `erwartung-frist`, `erwartung-beschreibung`, `erwartung-ok`;
  ungültiger Betrag → Fehler im Dialog.
- Dialog `erwartung-details`: Angaben (`erwartung-zustand`), Mails `erwartung-mails`,
  Zuordnungen `erwartung-buchungen` mit „Zeigen“ (Sprung `/konten/<konto_id>?buchung=<id>`)
  und `erwartung-loesen-<buchung_id>`, Knopf `erwartung-belege` (öffnet den Betrachter aus
  M18), bei `offen` Kandidaten `erwartung-kandidaten` mit Einträgen `kandidat-<id>` und
  `kandidat-zuordnen-<id>`; Schließen `erwartung-details-schliessen`. `/erwartet?id=<id>`
  öffnet die Details dieser Erwartung (Link der Benachrichtigung).
- Jede Wirkung läuft über das Protokoll (Rückgängig wie M8).
- Mobil: dieselbe Seite (Aufruf über Befehlspalette/Adresse); Tests nur Desktop als Pflicht.

## 31. Meilenstein 21: Berichte (Einzelbuchungen, Zoom, Tooltip) und Sprungziel mittig

Übernahme der freigegebenen Definition M21 vom 2026-11-13 (E-221). Reine
Oberfläche: keine neuen Endpunkte, `openapi.yaml` unverändert, kein
fachlicher Zustand, kein Protokolleintrag. 31.4 ersetzt in 26.4 „in den
sichtbaren Bereich gerollt“ durch „in die vertikale Mitte“. Verweise auf
1–5 meinen die Unterabschnitte 31.1–31.5. Prüfmerkmale: E-222.

### 31.1 Einzelbuchungen in den Berichtstabellen (ergänzt `oberflaeche.md` 13.6, 25.7)

Betrifft die Tabelle `bericht-tabelle` (Kontostandsverlauf, eine Zeile je Stichtag)
und die Tabelle der Einnahmen/Ausgaben (eine Zeile je Zeitraum) auf `/berichte`.

- Jede Datenzeile (`tbody tr`) erhält in ihrer **ersten Zelle vorn** einen Knopf
  (`<button type="button">`):
  - Kontostand: `bericht-aufklappen-<i>`; Einnahmen/Ausgaben: `bericht-ea-aufklappen-<i>`
    (`i` = Index der Zeile ab 0 in der Reihenfolge der Tabelle).
  - `aria-expanded` = `false`/`true`; `aria-label` „Einzelbuchungen zeigen“ bzw.
    „Einzelbuchungen ausblenden“. Der Knopf hat **keinen Textinhalt** (Symbol nur über
    CSS), d. h. der `textContent` der ersten Zelle bleibt gegenüber vorher unverändert.
  - Die Datenzeile trägt nach dem ersten Klick `data-offen` = `ja`/`nein`.
- **Die Detailzeile entsteht erst beim ersten Aufklappen** (vorher gibt es sie nicht im
  Dokument; die Anzahl der Zeilen der Tabelle bleibt bis dahin unverändert). Sie folgt
  unmittelbar auf die Datenzeile: `<tr>` mit `bericht-details-<i>` bzw.
  `bericht-ea-details-<i>`, eine Zelle über alle Spalten (`colspan`). Zuklappen blendet sie
  aus (`hidden`), erneutes Aufklappen zeigt sie wieder (ohne neue Zeile).
- **Zeitraum der Detailzeile:**
  - Kontostand, Zeile i > 0: Buchungsdatum **nach** dem Stichtag der Zeile i−1 bis
    **einschließlich** Stichtag i; Zeile 0: nur Buchungen am ersten Stichtag.
  - Einnahmen/Ausgaben: `von` bis `bis` des Zeitraums der Zeile (wie in
    `GET /api/berichte/einnahmen-ausgaben`), **ohne Umbuchungen** (`ist_umbuchung`).
- **Quelle:** `GET /api/buchungen` mit `von`, `bis`, `sortierung=datum`, `pro_seite=500`
  je im Bericht gewähltem Konto (`konto_id`); ohne Kontoauswahl eine Abfrage ohne
  `konto_id`. Ergebnisse werden über die Buchungs-ID vereinigt und nach Datum, dann ID
  aufsteigend sortiert. Liefert eine Abfrage `gesamt` > Anzahl der Einträge, steht unter
  der Tabelle der Hinweis „Nur die ersten 500 Buchungen je Konto.“
- **Inhalt:** Tabelle mit den Spalten Datum, Empfänger („–“ ohne Empfänger),
  Verwendungszweck, Betrag, „Im Konto zeigen“; eine Zeile je Buchung
  `bericht-buchung-<id>` bzw. `bericht-ea-buchung-<id>` mit `data-id` = Buchungs-ID.
  Ohne Buchungen der Text „Keine Buchungen in diesem Zeitraum.“ (Klasse `leer`). Bei einem
  Fehler der Abfrage eine Meldung mit `role="alert"` in der Detailzeile.
- **Betrag** (Zelle mit `data-betrag` in Cent): Summe der Splits der Buchung auf den
  gewählten Konten; ohne Kontoauswahl Summe der Splits auf Bestandskonten
  (Kontoarten Aktiv/Passiv wie `datenmodell.md`).
- **Knöpfe je Konto:** Für jedes an der Buchung beteiligte Konto (verschiedene
  `konto_id` der Splits) ein Link `bericht-buchung-<id>-konto-<konto_id>` (bzw. mit
  `bericht-ea-`), Text = Kontoname, `href` = `/konten/<konto_id>?buchung=<id>`; gewählte
  Konten stehen zuerst. Ein normaler Linksklick springt innerhalb der Oberfläche wie
  „Gehe zur Gegenbuchung“ (`oberflaeche.md` 27.2: vorhandener Tab des Kontos wird
  verwendet, die Buchung ist danach gewählt und fokussiert, verdeckende Filter werden
  mit Hinweis zurückgesetzt). Mit Strg/⌘/Umschalt/Alt oder Mittelklick bleibt es ein
  gewöhnlicher Link (neuer Browser-Tab, nicht getestet).

### 31.2 Tabelle folgt dem Zoom des Diagramms

- Wird die x-Achse des Diagramms (Plotly) auf einen Bereich gezoomt oder verschoben,
  zeigt die Tabelle darunter nur die Zeilen, deren x-Wert (Stichtag bzw. `von` des
  Zeitraums) im sichtbaren Bereich liegt; die übrigen Datenzeilen bleiben im Dokument,
  sind aber `hidden` (ihre Detailzeilen ebenfalls). Kein neuer Abruf.
- Über der Tabelle steht dann der Hinweis `bericht-zoom-hinweis` bzw.
  `bericht-ea-zoom-hinweis` mit dem Text „Tabelle zeigt den Ausschnitt TT.MM.JJJJ –
  TT.MM.JJJJ (n von m Zeilen). Doppelklick ins Diagramm zeigt wieder alles.“; ohne Zoom
  ist er `hidden`.
- Autorange (Doppelklick ins Diagramm) zeigt wieder alle Zeilen und verbirgt den Hinweis.
- Ist Plotly nicht verfügbar (Ersatzgrafik als SVG), entfällt das Verhalten.
- Test: Zoom kann über das Diagrammelement mit der öffentlichen Plotly-Funktion
  `Plotly.relayout(<Diagrammelement>, {"xaxis.range": [a, b]})` bzw.
  `{"xaxis.autorange": true}` ausgelöst werden (Plotly ist eine öffentliche Bibliothek der
  Seite, `window.Plotly`); das Diagrammelement ist das Element `bericht-diagramm` bzw.
  `bericht-ea-diagramm` selbst (mit Plotly gezeichnet: Klasse `js-plotly-plot`).
- „Letzte Buchung im Kontoblatt zeigen“ ist `km-serie-springen` (M16); beide Namen
  meinen denselben Eintrag.

### 31.3 Tooltip im Thema

- Die Tooltips (Hover-Beschriftung) der Plotly-Diagramme verwenden die Farben des
  aktuellen Themas (Hintergrund, Rand, Text wie die Seite), auch im dunklen Thema.
- Der Reihenname steht im Text des Tooltips selbst („<Reihe>: <Betrag>“, bei
  Einnahmen/Ausgaben „Einnahmen <Zeitraum>: <Betrag>“ usw.), nicht in einem
  getrennten Namensfeld. Optisch; nicht automatisiert getestet (höchstens: Diagramm
  zeichnet ohne Konsolenfehler in beiden Themen).

### 31.4 Sprungziel immer mittig (ersetzt in `oberflaeche.md` 26.4 „in den sichtbaren Bereich gerollt“)

- Alle Sprünge zu einer Buchung in der Kontoansicht – Abfrageteil `?buchung=<id>`,
  „Gehe zur Gegenbuchung“ (`km-gegenbuchung`), Knöpfe der Einzelbuchungen (1),
  „Letzte Buchung im Kontoblatt zeigen“ und `km-serie-springen` (M16) – wählen die
  Buchung (`aria-selected="true"`, einzige Auswahl), fokussieren sie, rollen sie in die
  **vertikale Mitte** des Listenbereichs und heben sie kurz hervor (ca. 2 s).
- Prüfbar: nach dem Sprung zu einer Buchung weit unten in einer langen Liste liegt die
  Mitte der Zeile höchstens eine Zeilenhöhe von der Mitte des sichtbaren
  Scrollbereichs der Liste entfernt (sofern die Liste so weit rollen kann). Die
  waagerechte Scrollposition der Liste bleibt beim Sprung unverändert.
- Mobil (`data-layout="mobil"`) gilt dasselbe; die Zeile liegt danach nicht unter der
  unten fest stehenden Mehrfachleiste.

### 31.5 Abgrenzung

- `openapi.yaml` unverändert; keine Änderung an Berichtsendpunkten.
- Tests in `tests/app/m21/` (Marker `m21`), nur Browsertests.
- Abhängigkeiten: M5 (Berichte), M8, M15 (25.7 Berichtsgrafiken), M16 (Sprungziel), M17
  (Tabs, Gegenbuchung).

## 32. Meilenstein 22: Spaltenbreiten und Markierung der Buchungsliste

Übernahme der freigegebenen Definition M22 vom 2026-11-13 (E-223). Reine
Oberfläche: keine neuen Endpunkte, `openapi.yaml`, Datenmodell und Protokoll
unverändert. 32.3.2 setzt M20 (`erwartungen.md`) voraus. Verweise auf 1–4
meinen die Unterabschnitte 32.1–32.4. Prüfmerkmale: E-224.

Betrifft die Buchungsliste `buchungsliste` der Kontoansicht eines Bestandskontos und einer
Kategorie (`oberflaeche.md` 7.2, 22.2).

### 32.1 Spaltenbreiten (nur Desktop-Liste)

- **Spalten** der Liste, in dieser Reihenfolge (Feldnamen):
  Bestandskonto `datum`, `empfaenger`, `verwendungszweck`, `kategorie`, `tags`, `status`,
  `betrag`; Kategorie-Ansicht zusätzlich `konto` nach `kategorie`. Jede Kopfzelle
  (`role="columnheader"`) trägt am rechten Rand einen Trenner
  `spalte-trenner-<feld>` mit `role="separator"`, `aria-orientation="vertical"` und
  `aria-label` „Breite der Spalte <Spaltentitel>“. In der mobilen Liste
  (`data-layout="mobil"`, kompakte Darstellung) gibt es keine Trenner.
- **Klick** auf einen Trenner sortiert nicht (die Sortierung der Spalte bleibt; `aria-sort`
  unverändert, keine neue Abfrage).
- **Ziehen** eines Trenners mit der linken Maustaste ändert die Breite seiner Spalte um die
  waagerechte Mausbewegung, begrenzt auf **40–1200 px** (ganze Pixel). Beim ersten Ziehen
  (oder Anpassen) werden alle Spalten auf ihre aktuell gezeichnete Breite festgelegt, so
  dass sich die Breiten der übrigen Spalten dabei nicht ändern (Abweichung ≤ 1 px).
  Kopfzelle und die Zellen derselben Spalte aller Zeilen haben danach dieselbe Breite.
- **Doppelklick** auf einen Trenner setzt die Spalte auf die Breite ihres breitesten
  Inhalts aus Kopfzelle und allen geladenen Zeilen (ohne Abschneiden gemessen, plus
  höchstens wenige Pixel), wieder begrenzt auf 40–1200 px. Folge: Kein Text der Spalte ist
  danach abgeschnitten (für jede Zelle der Spalte gilt `scrollWidth` ≤ `clientWidth` + 1
  des Textinhalts bzw. der Zelle). Ein Doppelklick sortiert nicht.
- Ist die Summe der Breiten größer als die Breite der Liste, wird die Liste waagerecht
  geblättert (horizontaler Scrollbereich); Kopf und Zeilen bleiben bündig.
- **Kontextmenü des Listenkopfs** (Rechtsklick auf die Kopfzeile, nur Desktop):
  - `km-spalten-anpassen` „Alle Spalten an den Inhalt anpassen“: wie Doppelklick für alle
    Spalten.
  - `km-spalten-zuruecksetzen` „Spaltenbreiten zurücksetzen“: verwirft alle eigenen
    Breiten dieser Listenart, die Liste zeigt wieder das Vorgaberaster (gleiche Breiten
    wie ohne jede Änderung). Deaktiviert (`aria-disabled="true"` wie andere inaktive
    Menüeinträge), solange keine eigene Breite gesetzt ist.
  - Das Kontextmenü des Kopfs ist nicht das Kontextmenü einer Buchung (kein `km-…` einer
    Zeile, die Auswahl bleibt unverändert).
- **Speicherung im Browser:** Eigene Breiten werden im Browser-Speicher (`localStorage`,
  Schlüssel `kontor.spalten`) gemerkt, getrennt nach Listenart `konto` (alle
  Bestandskonten gemeinsam) und `kategorie` (alle Kategorien gemeinsam). Nach Neuladen der
  Seite und in einer anderen Kontoansicht derselben Listenart gelten dieselben Breiten;
  die andere Listenart bleibt unberührt. Ungültige oder fremde Inhalte unter dem
  Schlüssel werden ignoriert (Vorgaberaster, kein Fehler); ohne Browser-Speicher (Zugriff
  wirft) funktioniert alles, nur ohne Merken (M17 1.6).
- Die Breiten sind kein fachlicher Zustand: keine REST-Anfrage, kein Protokolleintrag.

### 32.2 Markierung des Bearbeitungsstands

(Fassung nach D-254; die frühere Rangfolge mit `kategorisiert` entfällt.)

Jede Zeile der Buchungsliste (Desktop und mobil) trägt das Attribut `data-markierung`
nach dem Status der Buchung:

1. `abgeglichen`: Status der Buchung ist `abgeglichen` **oder** die Buchung ist
   abgestimmt (`abgestimmt` wahr, Kontenabstimmung M3).
2. sonst der Status selbst: `importiert`, `vorlaeufig` oder `bestaetigt`.

Darstellung: `bestaetigt` und `abgeglichen` stehen auf dem kontrastreichen Grund (helles
Thema weiß, dunkles Thema schwarz), ohne Streifen. `importiert` ist rot, `vorlaeufig` gelb
hinterlegt (schmaler farbiger Streifen am linken Rand und Tönung der Zeile), im hellen und
dunklen Thema. Ob die Buchung kategorisiert ist, ändert die Farbe nicht. Hover und Auswahl
überdecken die Tönung, der Streifen bleibt. Die Markierung folgt Änderungen (nach
Statuswechsel oder Rückgängig zeigt die neu geladene Liste den neuen Wert). Farben werden
nicht getestet, nur dass `importiert`, `vorlaeufig` und `bestaetigt` optisch unterscheidbar
sind (verschiedene berechnete `background-image` bzw. `background-color` der Zeile).

Die Auswahl überdeckt die Tönung nicht (D-269, ersetzt D-259): Ausgewählte Zeilen behalten Ton und Streifen ihres
Status, sind eine Stufe abgedunkelt (dunkles Thema: aufgehellt) und oben und unten mit einer Linie in der
Akzentfarbe gerahmt. Die genauen Farbwerte sind nicht Teil des Vertrags.

### 32.3 Zusatzmarken vor dem Empfänger

#### 32.3.1 Wiederkehrend

- Zeilen, deren Buchung in `buchung_ids` einer Serie von `GET /api/wiederkehrend` steht
  (alle Serien, auch `ausbleibend` und `beendet`), tragen `data-wiederkehrend="ja"`;
  andere Zeilen haben das Attribut nicht.
- Vor dem Empfänger erscheint „↻“ nur über CSS (Pseudo-Element); der `textContent` der
  Empfängerzelle bleibt unverändert. Der Titel (`title`) der Empfängerzelle lautet
  „<Empfänger> – wiederkehrende Buchung“ (ohne Empfänger: nur die Hinweise, siehe 3.3).
- Schlägt `GET /api/wiederkehrend` fehl, fehlt die Marke; die Liste funktioniert.

#### 32.3.2 Durch Mail bestätigt (setzt M20 voraus)

- Zeilen, deren Buchung in `buchung_ids` einer Erwartung aus `GET /api/erwartungen` mit
  Grund `bestellung`, `paypal` oder `rueckerstattung` steht – in **beliebigem** Zustand
  (`offen`, `erfuellt`, `guthaben`, `storniert`, `erledigt`) –, tragen `data-mail="ja"`.
  Manuelle Erwartungen (Grund `manuell`) setzen die Marke nicht.
- Vor dem Empfänger erscheint „✉“ (nur CSS; Text der Zelle unverändert); bei beiden Marken
  „↻ ✉“.
- Der Titel der Empfängerzelle enthält „durch Mail bestätigt: <Grundtext> <Händler>
  <Kennung>“ (Grundtext „Bestellung“, „PayPal-Zahlung“, „Rückerstattung“; leere Teile
  entfallen). Gehört die Buchung zu mehreren solchen Erwartungen, nennt der Titel die
  erste in der Reihenfolge der Antwort.
- Ist der Mail-Abgleich ausgeschaltet oder schlägt die Abfrage fehl, fehlt die Marke.

#### 32.3.3 Titel bei mehreren Hinweisen

Der Titel der Empfängerzelle setzt sich aus Empfängername (falls vorhanden) und den
Hinweisen in der Reihenfolge „wiederkehrende Buchung“, „durch Mail bestätigt: …“ zusammen,
getrennt durch „ – “. Ohne Hinweise bleibt der Titel wie bisher.

### 32.4 Abgrenzung

- `openapi.yaml` unverändert. Tests in `tests/app/m22/` (Marker `m22`), nur Browsertests.
- Abhängigkeiten: M3 (Abstimmung), M5/M16 (wiederkehrend), M8, M11 (Kategorie-Ansicht),
  M17 (Browser-Speicher), M20 (Erwartungen, nur 3.2).

## 33. Meilenstein 23: Schutz der Geheimnisse, gemerkte PIN, App-Passwort

Übernahme von Abschnitt 8 der Definition M23 (E-228). Verweise auf die Abschnitte
2–6 meinen `geheimnisschutz.md`. Browsertests, keine `kern`; Prüfmerkmale: E-231.

- **Sperrleiste:** Ist die Instanz gesperrt, steht über der Tab-Leiste `sperr-leiste` (`role="status"`) mit dem
  Text „Kontor ist gesperrt …“ und dem Knopf `sperr-entsperren`. Ohne Schutz oder entsperrt gibt es sie nicht bzw.
  sie ist `hidden`. Geprüft beim Laden, alle 60 s und nach Aktionen in den Einstellungen.
- **Entsperren-Dialog** `entsperren-dialog`: Passwortfeld `entsperren-passwort` (`type=password`), Knopf
  `entsperren-ok` (auch Enter). Leer → Fehler im Dialog; falsches Passwort → Fehlermeldung im Dialog, Dialog bleibt
  offen; richtig → Dialog schließt, Meldung „Entsperrt.“, Sperrleiste verschwindet. Das Feld wird nach jedem
  Versuch geleert.
- **Einstellungen** (`/einstellungen`, nach dem PIN-Abschnitt) Abschnitt „Schutz der Geheimnisse“:
  `schutz-status` mit `data-aktiv` (`ja`/`nein`) und `data-gesperrt` (`ja`/`nein`), Passwortfeld
  `schutz-passwort`; Knöpfe je Zustand: aus → `schutz-einschalten`; ein und entsperrt → `schutz-sperren`,
  `schutz-ausschalten`, bei gemerkter PIN `schutz-pin-vergessen`; ein und gesperrt → `schutz-entsperren`,
  `schutz-ausschalten`. Aktionen rufen 2.2/2.3 bzw. `DELETE /api/sync/pin/gemerkt` und laden die Seite neu.
- **PIN-Dialog** (`pin-dialog`, `oberflaeche.md`): Kontrollkästchen `pin-merken`, sichtbar genau bei Schutz ein
  und entsperrt; angehakt sendet der Dialog `PUT /api/sync/pin/gemerkt`, sonst wie bisher `PUT /api/sync/pin`.
- **Postfachseite** (`/mail/postfaecher/<id>`) Abschnitt „Zugang mit App-Passwort (empfohlen für Gmail)“ vor dem
  OAuth2-Abschnitt: Anleitung, Feld `postfach-ordner` (vorbelegt mit `ordner`), Passwortfeld
  `postfach-app-passwort`, Knopf `postfach-app-speichern` (ändert ggf. zuerst den Ordner per
  `PATCH /api/mail/postfaecher/{id}`, dann 6.1; Erfolg: Meldung mit Zahl der Nachrichten, Seite neu geladen,
  `postfach-status` `data-anmeldung="angemeldet"`; Fehler: Text in `postfach-app-ergebnis` mit `role="status"`),
  Knopf `postfach-app-entfernen` (6.2). Das Passwortfeld wird nach dem Absenden geleert.

## 34. Meilenstein 24: Kachel „Was kommt noch?“ und Serien auf `/erwartet`

Übernahme der Abschnitte 2 und 4 der Definition M24 (E-233); ergänzt 30. Verweise
auf „1.1“ usw. meinen `erwartungen.md` 13.1.1 usw. Browsertests, keine `kern`;
Prüfmerkmale: E-236.

### 34.1 Kachel „Was kommt noch?“ auf der Finanzübersicht [browser]

- Auf `/` (Finanzübersicht, Desktop und mobil) erscheint am Ende der Seite ein Link `kachel-erwartet`
  (`<a href="/erwartet">`), **nur** wenn der Mail-Abgleich eingeschaltet ist (`aktiv = true`); sonst fehlt er.
  Schlägt die Abfrage fehl, fehlt die Kachel, die Seite funktioniert.
- Zahlen = `GET /api/erwartungen?grund=bestellung&grund=paypal&grund=rueckerstattung&grund=manuell` (Zustand
  `offen` einschließlich überfälliger, **ohne Serien**):
  Text „Was kommt noch?“, dann „<anzahl> offen“, bei `ueberfaellig` > 0 zusätzlich „· <k> überfällig“
  (hervorgehoben), dann „· “ und der Betrag `summe_offen` (Element mit `data-betrag` = `summe_offen` in Cent).
  Bei 0 Einträgen „0 offen“ und Betrag 0 (die Kachel wird trotzdem gezeigt).
- Ein Klick öffnet `/erwartet` in der Oberfläche (Tab nach M17).

### 34.2 Seite `/erwartet` mit Serien [browser] (ergänzt `oberflaeche.md` 30)

- Schnellfilter: zusätzlicher Chip `erwartet-grund-serie` „Serie“ (fünf Grund-Chips). Ist **kein** Grund-Chip
  gewählt, fragt die Seite mit `serien=ja` ab (Serien sichtbar); mit gewählten Gründen nur diese (Serien nur mit
  dem Chip „Serie“).
- Abfrageteil der Adresse: ohne gewählten Grund steht dort zusätzlich `serien=ja` (siehe 6, offener Punkt);
  Tests prüfen die übrigen Parameter wie in M20 (Teilmenge).
- Zeile eines Serieneintrags: `erwartung-<id>` mit allen Zeichen außer `a–z`, `A–Z`, `0–9`, `-` durch `-`
  ersetzt, z. B. `erwartung-serie-1-1-ausgabe`; `data-grund="serie"`, `data-zustand` `offen` bzw.
  `ueberfaellig`; Grund-Marke „Serie“; Händler mit Beschreibung; Betrag `vorzeichen_betrag`.
- Doppelklick oder Enter auf die Zeile öffnet `/wiederkehrend` (kein Detaildialog).
- Menüknopf `erwartung-menue-<id>` mit der **unveränderten** ID (z. B. `erwartung-menue-serie:1:1:ausgabe`),
  Rechtsklick, Umschalt+F10/Kontextmenü-Taste: Menü nur mit `km-erwartung-serie` „Serie ansehen“
  (→ `/wiederkehrend`) und `km-erwartung-konto` „Konto öffnen“ (→ `/konten/<konto_id>`); keine Einträge zum
  Bearbeiten, Schließen oder Löschen.
- Summenzeile `erwartet-summe` zählt Serien mit (wie `anzahl`/`summe_offen` der Abfrage).

## 35. Meilenstein 25: Betragsfilter wiederkehrender Buchungen

Übernahme von Abschnitt 7 der Definition M25 (E-238); Verweise auf „3.x“ meinen
`wiederkehrend.md` 9.3.x. Browsertests, keine `kern`; Prüfmerkmale: E-241.

- **Einstellungen**, Abschnitt „Wiederkehrende Buchungen“:
  - Vorgabe: Auswahl `wk-vorgabe-modus` (`toleranz`, `aus`), Zahlenfeld `wk-vorgabe-toleranz` (nur bei Toleranz
    sichtbar) und Knopf `wk-vorgabe-speichern`. Speichern schreibt die Vorgabe, ohne Rückgängig-Eintrag, und lädt neu.
  - Tabelle `wk-filter-liste` mit einer Zeile `wk-filter-<empfaenger_id>` (`data-modus`) je eigener Einstellung:
    Name, Kurztext („Toleranz ±n %“, „nur Beträge ab x €“, „aus (jeder Betrag zählt)“), Knopf „Ändern …“ (öffnet den
    Dialog) und `wk-filter-entfernen-<id>` (DELETE, mit Rückgängig).
  - Ohne eigene Einstellungen statt der Tabelle der Hinweis „Alle Empfänger verwenden die Vorgabe.“
  - Knopf `wk-filter-neu` öffnet den Dialog mit Empfängerauswahl.
- **Dialog `wk-filter-dialog`:**
  - `wk-filter-empfaenger` erscheint nur ohne vorgegebenen Empfänger.
  - `wk-filter-modus` mit den Werten `vorgabe` („wie Vorgabe“), `toleranz`, `mindestschwelle` und `aus`.
  - `wk-filter-toleranz` (Prozent) und `wk-filter-betrag` (Euro, Vorzeichen egal) sind je nach Modus sichtbar.
  - `wk-filter-speichern`: bei `vorgabe` DELETE, falls eine eigene Einstellung bestand, sonst schließt der Dialog
    ohne Anfrage; sonst PUT. Speichern läuft mit Rückgängig, und Fehler erscheinen im Dialog.
- **Begründungsdialog** (M16): Hinweis `wk-betragsfilter` mit `data-modus` und `data-quelle`, Text =
  `betragsfilter_text` des Eintrags. Bei Buchungen mit Empfänger der Knopf `wk-filter-oeffnen` (`aria-label`
  „Betragsfilter für <Name>“): schließt den Begründungsdialog und öffnet `wk-filter-dialog` für diesen Empfänger.
- Rolle `anderer_betrag` erscheint in der Rollenliste als „anderer Betrag“.

## 36. Meilenstein 26: Bedienung auf dem Handy

Übernahme der Definition M26 (Feature `UXMobile`, E-246). Reine Oberfläche plus ein Antwortkopf (36.8):
keine neuen Endpunkte, kein fachlicher Zustand, kein Protokoll, nichts in der Sicherung; `openapi.yaml`
unverändert. Browsertests mit den Geräten aus 21 (`desktop`, `handy`), keine `kern` außer 36.8 (REST ohne
Browser). Prüfmerkmale: E-247. **Ab M28 (37) entfallen** die Seite `/wiederkehrend` und damit 36.6.2.

### 36.1 Geltungsbereich

1. Alles Folgende gilt nur im mobilen Layout (`app` mit `data-layout="mobil"`, 16.1).
2. Im Desktop-Layout ändert sich nichts (auch auf einem Desktop-Fenster mit Touch bleibt lange Berührung =
   Kontextmenü). Die neuen Elemente `suche-knopf`, `tabs-knopf`, `tabs-zahl`, `auswahl-kopf` (mit Inhalt) und
   `mehrfach-mehr` sind im Desktop-Layout vorhanden, aber nicht sichtbar.
3. In keiner Ansicht entsteht im mobilen Layout waagerechtes Scrollen der Seite (16.2; auch Karten aus 36.6 und
   die Tab-Liste aus 36.2.3).

### 36.2 Kopfzeile (`app-kopf`)

1. **Eine** Zeile mit, in dieser Reihenfolge: `menue-knopf`, `suche-knopf`, Synchronisation, Rückgängig,
   Wiederholen, Befehlspalette, Benachrichtigungen, `tabs-knopf` (ab M28 danach `person-knopf`, 37.1). Unter
   403 CSS-Pixel Breite fehlt „Wiederholen“ (weiter über die Befehlspalette), unter 359 auch der Knopf der
   Befehlspalette; zwischen den Knöpfen ist kein Abstand (D-279, vorher: Grenze 390 – mit dem Personenknopf
   brach die Zeile um). Alle Knöpfe mindestens 44 × 44 px.
2. **Suche:** `suche-feld` ist anfangs nicht sichtbar. `suche-knopf` (`aria-controls`, `aria-expanded`
   `false`/`true`, `aria-label` „Suche einblenden“/„Suche ausblenden“) blendet es als zweite Zeile ein und setzt
   den Fokus hinein; erneutes Betätigen blendet es aus. Verliert das **leere** Feld den Fokus (nicht an
   `suche-knopf`), wird es ausgeblendet; mit Inhalt bleibt es sichtbar. Absenden wie bisher (13.8).
3. **Tabs** (ersetzt mobil 27.1.2 „sichtbar … auf Desktop und mobil“):
   - `tab-leiste` ist mobil **nicht sichtbar**, solange sie nicht aufgeklappt ist; sie bleibt mit allen Rollen und
     Attributen aus 27.1 im Dokument.
   - `tabs-knopf` (`aria-controls="tab-leiste"`, `aria-expanded`) zeigt in `tabs-zahl` die Zahl offener Tabs;
     `aria-label` „Geöffnete Ansichten (n)“.
   - Betätigen klappt `tab-leiste` als **senkrechte Liste** über dem Inhalt auf (`aria-expanded="true"`); der
     aktive Tab liegt vollständig innerhalb der Liste und erhält den Fokus.
   - Wahl eines Tabs (Titel) wechselt dorthin und klappt die Liste zu; Schließen (×) lässt sie offen. Esc,
     erneutes Betätigen von `tabs-knopf` und Tippen außerhalb von Liste und Knopf klappen sie zu. Ohne offene Tabs
     ist sie zu.
   - Wechselt das Layout zu Desktop, ist die Liste zu und die Leiste wieder dauerhaft sichtbar (27.1.2).
   - Alles Übrige aus 27 gilt unverändert.
4. Der Mock-Hinweis ist einzeilig gekürzt; Tippen zeigt den ganzen Text, erneutes Tippen kürzt wieder. Er bleibt
   oben sichtbar.

### 36.3 Kontoansicht: Tippen, lange Berührung, Auswahlmodus (ersetzt für Buchungszeilen 16.4 „lange Berührung“)

**Seit D-278 gilt für Tippen, lange Berührung und Wischen Abschnitt 43; die Nummern 1 und 2 und 36.4.1 sind
dadurch abgelöst.** Der Auswahlmodus selbst (3, 4, 6) gilt unverändert.

1. **Ohne Auswahl:** Tippen auf eine Buchungszeile öffnet die Einzelheiten (16.3).
2. **Lange Berührung** (≥ 500 ms ohne Bewegung über 10 px) auf eine Buchungszeile öffnet **kein** Kontextmenü,
   sondern wählt die Zeile aus (`aria-selected="true"`) und beginnt den Auswahlmodus; im Auswahlmodus nimmt sie
   die Zeile hinzu (ausgewählte bleiben ausgewählt). Danach öffnen sich keine Einzelheiten (`panel-details`
   bleibt verborgen) und kein Menü. Ein vom Browser ausgelöstes `contextmenu` öffnet in der Buchungsliste
   ebenfalls kein Menü.
3. **Auswahlmodus** besteht genau dann, wenn mindestens eine Buchung ausgewählt ist:
   - `buchungsliste` trägt `data-auswahlmodus="ja"` (sonst fehlt es oder ist `nein`); jede Zeile zeigt links
     eine Marke, ausgewählte ein Häkchen (maßgeblich bleibt `aria-selected`).
   - Tippen auf eine Zeile schaltet deren Auswahl um; Einzelheiten öffnen sich nicht.
   - `auswahl-kopf` (`role="toolbar"`, `aria-label` „Auswahlmodus“) ist sichtbar, seine Oberkante ≥ Unterkante
     von `app-kopf` − 1 px (Rückgängig bleibt bedienbar); er enthält `auswahl-beenden` (`aria-label` „Auswahl
     beenden“), `auswahl-kopf-anzahl` („1 ausgewählt“ bzw. „n ausgewählt“, `aria-live="polite"`) und
     `auswahl-alle` (wählt alle geladenen Buchungen der Liste).
   - `mehrfach-leiste` ist sichtbar und zeigt **nur** Kategorie, Tags, Löschen und `mehrfach-mehr` („Mehr“,
     `aria-haspopup="menu"`); die übrigen Knöpfe bleiben im Dokument, unsichtbar. `mehrfach-mehr` öffnet das
     Kontextmenü der Auswahl mit denselben Einträgen wie ein Rechtsklick auf eine ausgewählte Zeile (8.2,
     inkl. `km-status`, `km-splitten` bei genau einer, `km-gegenbuchung`); Wirkung unverändert.
   - `buchung-erfassen` ist nicht sichtbar.
4. **Beenden:** `auswahl-beenden`, das Abwählen der letzten Zeile oder die Zurück-Navigation des Browsers heben
   die Auswahl auf (`data-auswahlmodus` nicht `ja`, `auswahl-kopf` verborgen). Die Zurück-Navigation verlässt
   die Ansicht nicht (Pfad und Abfrageteil gleich, kein Tab-Wechsel). Endet der Auswahlmodus anders, führt eine
   spätere Zurück-Navigation normal zur vorigen Ansicht (kein „leerer“ Schritt).
5. Unverändert: Rechtsklick und Tastaturwege zum Kontextmenü auf Buchungszeilen; lange Berührung in anderen
   Ansichten (Kontenbaum, Kategorien, Tabs) öffnet weiter das jeweilige Kontextmenü (16.4).
6. `buchung-erfassen` ist mobil nicht sichtbar (D-283; vorher außerhalb des Auswahlmodus ein schwebender Knopf
   unten rechts); `filter-umschalten`, Konto-Einstellungen und Verschieben stehen mit dem Kontonamen in einer Zeile.

### 36.4 Wischgesten (ergänzt 16.4)

1. Wirkung unverändert: nach rechts schaltet die Auswahl um, nach links öffnet die Kategorieauswahl.
2. Ausgelöst bei ≥ 80 CSS-Pixel waagerecht und ≤ 40 senkrecht; im mobilen Layout **ohne Dauergrenze** (im
   Desktop-Layout mit Touch gilt ≤ 1 000 ms weiter).
3. Während des Wischens folgt die Zeile dem Finger (höchstens 160 px); dahinter erscheint ein Element der Klasse
   `wisch-hinweis` (`aria-hidden="true"`, `data-richtung` `rechts`/`links`, `data-bereit` `ja` ab 80 CSS-Pixel,
   sonst `nein`; Text rechts „✓ Auswählen“ bzw. „✕ Abwählen“, links „Kategorie …“). Wird der senkrechte Weg
   größer als 40 px, verschwindet der Hinweis. Nach Loslassen oder Abbruch ist er verborgen und die Zeile ohne
   Verschiebung. Senkrechtes Scrollen bleibt möglich.

### 36.5 Menüs und Dialoge als Blatt vom unteren Rand

1. **Kontextmenüs** (alle) erscheinen unten über die ganze Breite (links 0, rechts = Breite, Unterkante =
   Unterkante des sichtbaren Bereichs, je ±2 px); Einträge mindestens 48 px hoch. Einträge mit
   `aria-disabled="true"` sind mobil nicht sichtbar (bleiben im Dokument). Bedienung unverändert.
2. **Dialoge** (`role="dialog"`) erscheinen unten über die ganze Breite (Unterkante unten, höchstens 92 % der
   Höhe, Inhalt scrollbar); die Befehlspalette oben über die ganze Breite. Tippen auf den abgedunkelten Bereich
   wirkt wie Esc.
3. Beim Öffnen eines Dialogs liegt der Fokus **nicht** in einem Textfeld (Texteingabe, `textarea`), sondern im
   Dialog. Ausdrücklich festgelegter Startfokus (Befehlspalette, TAN-Eingabe, Entsperren) bleibt.
4. `<meta name="viewport">` enthält `interactive-widget=resizes-content`.

### 36.6 Tabellen als Karten

1. Mobil ohne sichtbare Kopfzeile (`thead` nicht sichtbar), je Zeile eine Karte: Bezeichnung und Betrag in der
   ersten Zeile der Karte (gleiche Höhe ±8 px, Betrag am rechten Rand), übrige Angaben darunter: Finanzübersicht
   (`uebersicht-tabelle`, auch Kategorientabellen), Konten (`kontenbaum`), `wiederkehrend-tabelle` (bis M28),
   Tilgungsplan, Berichte (`bericht-tabelle`, Einnahmen/Ausgaben, Einzelbuchungen), `wk-filter-liste` (bis M28),
   Empfänger. `data-testid`, Rollen, Zustandsattribute und Inhalte bleiben; Links und Knöpfe bedienbar. Desktop:
   unverändert Tabellen (Zeilen `display: table-row`, Kopfzeile sichtbar).
2. *(Bis M28.)* Wiederkehrende Buchungen als Karten, Tippen auf die Karte öffnet das Menü der Serie (26.3).
3. **Suchtreffer** (`/suche`): Buchungstreffer kompakt (Empfänger und Betrag oben, Datum und Kategorie
   darunter); Tippen öffnet die Kontoansicht des Kontos mit der Buchung ausgewählt und fokussiert (wie `?buchung=`).
4. **Filterleiste** der Kontoansicht: Felder zweispaltig, kein Feld breiter als die Liste.
5. **Diagramme:** Werkzeugleiste von Plotly mobil ausgeblendet; Diagramme passen in die Breite.

### 36.7 Kein klebender Hover

Mobil auf Geräten ohne Hover zeigt eine Zeile nach dem Tippen keine Hervorhebung, die wie eine Auswahl aussieht.
Nicht automatisiert getestet.

### 36.8 Auslieferung statischer Dateien [kern, REST ohne Browser]

1. Antworten unter `/oeffentlich/` (und `/static/`, falls vorhanden) mit Status 200 tragen `Cache-Control:
   no-cache` (sofern die Datei keine eigene Angabe hat) und einen `ETag`. Eine bedingte Anfrage mit passendem
   `If-None-Match` ergibt 304 ohne Körper (`sicherheit.md` 6).
2. `/sw.js` (18), die Hülle (`no-store`) und `/api/` (`no-store`) bleiben wie festgelegt.
3. Nach einem Update zeigt die Oberfläche spätestens nach zweimaligem Neuladen den neuen Stand, auch mit aktivem
   Service Worker. Nicht automatisiert getestet; der Offline-Fall aus 18 bleibt.

### 36.9 Abgelöste Festlegungen

Mobil abgelöst: 16.4 „lange Berührung“ für Buchungszeilen (durch 36.3), die Dauergrenze der Wischgesten (durch
36.4.2), 27.1.2 Sichtbarkeit der Tab-Leiste (durch 36.2.3). Die sechs Browsertests, die das alte Verhalten
prüften, sind nach Definition 9 angepasst (E-248).

## 37. Meilenstein 28: Oberfläche aus `feature/sammel`

Übernahme der Definition M28 (Auftraggeber, 2026-11-16, kontor-app D-145 bis D-168, Oberflächenteil; E-252).
Die REST-Teile stehen in `sammel.md` und `mail.md` 6.6 (M27). Bei Widersprüchen zwischen M27 und M28 gilt
M28; insbesondere entfällt die Route `/wiederkehrend` (37.3). Verweise auf „M27“ meinen `sammel.md`, auf
„Abschnitt n“ diesen Abschnitt 37.n. Neue Tests sind Browsertests ohne `kern`; geänderte frühere Tests:
E-253, E-254; Prüfmerkmale: E-255. Ersetzt bzw. ergänzt: 3 (Navigation, Routen), 7.6/23.2
(Doppelklick-Bearbeiten), 8.2 (Kontextmenü), 12.1/12.3 (Alt+8, Palette), 13.5/26/35 und 34.2
(wiederkehrende Buchungen in der Oberfläche), 25.3 (Verschieben), 27 (Tab-Kontextmenü), 32.3 (Marke ↻).

### 37.1 Person (wer gerade da ist)

- Der Haushalt hat **ein** Passwort (M7) und genau zwei Personen mit festen Namen **„Torsten“** und
  **„Tina“** (nicht konfigurierbar).
- Die gewählte Person wird im Browser gemerkt (`localStorage`, Schlüssel `kontor.person`, Wert genau
  `Torsten` oder `Tina`; jeder andere Wert gilt als „keine Person“). Abmelden (M7) vergisst sie.
- **Pflichtdialog:** Ist beim Start der Oberfläche (jede Seite der Hülle, nach `data-bereit="ja"` am
  Element `app`) keine Person gemerkt, öffnet sich sofort der modale Dialog `person-dialog` mit dem
  Titel „Wer bist du?“, einem erklärenden Satz und den Knöpfen `person-torsten` und `person-tina`. Er
  hat **keinen** „Abbrechen“-Knopf und lässt sich mit Esc nicht schließen; er verdeckt die Seite, bis eine
  Person gewählt ist. Danach schließt er sich, die Person ist gemerkt, die aktuelle Seite lädt neu.
  Im Dialog erscheint nirgends der Text „null“.
- **Personenknopf** `person-knopf` in der Kopfleiste (rechts, nach den übrigen Kopfknöpfen):
  - Text = Name der Person, ohne Person „Wer?“; `data-person` = Name (leer ohne Person);
    `data-kurz` = erster Buchstabe (ohne Person „?“).
  - `aria-label` „Angemeldet als <Name>. Benutzer wechseln.“ bzw. „Wer bist du?“.
  - Klick öffnet `person-dialog` mit Titel „Benutzer wechseln“, den beiden Personen (die aktuelle
    hervorgehoben) und `person-abbrechen`; Abbrechen und Esc ändern nichts.
  - Mobil (`data-layout="mobil"`) zeigt der Knopf sichtbar nur den Anfangsbuchstaben in einem Kreis;
    die Kopfleiste ist dabei nicht breiter als das Gerät (kein waagerechtes Scrollen der Seite,
    `document.documentElement.scrollWidth <= innerWidth`).
- **Ohne Browser-Speicher** (Zugriff wirft, M17 1.6) gilt die im Dialog gewählte Person für die Dauer der
  geladenen Seite (37.14 C1); der Pflichtdialog erscheint dann bei jedem Neuladen erneut.
- Für **alle Browsertests** (auch früherer Meilensteine): Vor dem ersten Laden die Person setzen
  (`localStorage["kontor.person"] = "Torsten"` über ein Init-Skript des Browserkontexts) oder den
  Pflichtdialog über `person-torsten` beantworten.

### 37.2 Navigation in Themengruppen (ersetzt `oberflaeche.md` 3, Liste der Einträge)

Die Navigation besteht aus fünf Gruppen, je ein Abschnitt mit Überschrift (`h2`, `data-testid`
`nav-gruppe-<g>`, als `aria-labelledby` des Abschnitts) und Links in dieser Reihenfolge:

| Gruppe (`nav-gruppe-…`) | Überschrift | Links (`data-testid` → Ziel) |
| --- | --- | --- |
| `buchhaltung` | Buchhaltung | `nav-uebersicht` → `/`, `nav-konten` → `/konten`, `nav-kategorien` → `/kategorien`, `nav-empfaenger` → `/empfaenger`, `nav-kredite` → `/kredite` |
| `zahlungen` | Zahlungen | `navlink-erwartet` → `/erwartet`, `navlink-mail` → `/mail` |
| `auswertung` | Auswertung | `nav-berichte` → `/berichte`, `navlink-statistik` → `/statistik` |
| `regeln` | Regeln | `nav-regeln` → `/regeln`, `nav-vorlagen` → `/vorlagen`, `nav-dubletten` → `/dubletten` |
| `betrieb` | Betrieb | `nav-import` → `/import`, `nav-sync` → `/sync`, `nav-protokoll` → `/protokoll`, `nav-einstellungen` → `/einstellungen` |

- `nav-wiederkehrend` entfällt. Der Versionsknopf (M13) bleibt das letzte Element der Navigation.
- Die Links in Dokumentreihenfolge (alle `a[data-testid]` der Navigation) sind genau die 16 obigen in
  dieser Reihenfolge; `aria-current="page"` wie bisher am Link der aktuellen Seite.
- Jede Gruppe hat einen eigenen Farbton (nicht getestet; seit 70 an den Symbolen, nicht als Fläche).
- **Alt+1 … Alt+7**: Finanzübersicht, Konten, Kategorien, Kredite, Berichte, Import, Einstellungen.
  **Alt+8 hat keine Wirkung mehr** (bisher wiederkehrende Buchungen).
- Befehlspalette: „Gehe zu“-Einträge in dieser Reihenfolge: `befehl-gehe-uebersicht`, `-konten`,
  `-kategorien`, `-kredite`, `-berichte`, `-import`, `-einstellungen`, `-protokoll`, `-empfaenger`,
  `-regeln`, `-vorlagen`, `-dubletten`, `-sync`, `-erwartet`, `-mail`, `-statistik`,
  `-benachrichtigungen`; danach `befehl-rueckgaengig`, `befehl-wiederholen` und die übrigen wie bisher.
  `befehl-gehe-wiederkehrend` und `befehl-wiederkehrend-warum` entfallen.

### 37.3 Routen

- Neu: `/mail` (Mail-Blatt, `seite-mail`), `/statistik` (Statistische Analyse, `seite-statistik`).
  Beide liefern bei direktem Aufruf die Hülle (HTTP 200) und zeigen die Seite.
- **Entfallen:** `/wiederkehrend`. Ein direkter Aufruf liefert HTTP **404** (keine Hülle); innerhalb der
  Oberfläche zeigt eine Navigation dorthin `seite-nicht-gefunden`. Die REST-Endpunkte der Erkennung
  wiederkehrender Buchungen (`/api/wiederkehrend…`, M5/M16/M25) bleiben unverändert erreichbar.
- Adresse `/mail`: Abfrageteil `postfach=<id>`, `filter=zugeordnet|erwartet|keine`, `seite=<n>` (ab 2),
  `id=<nachricht>`; Vorgaben werden nicht geschrieben.
- Adresse Kontoblatt: zusätzlich `gruppierung=datum` (6); Filter aus 9 als `zweck_gleich`,
  `zweck_aehnlich`, `zweck_leer=true`, `empfaenger_aehnlich` (Parameter wie M27).
- Adresse `/statistik`: `konto=<id>`.

### 37.4 Wiederkehrende Buchungen aus der Bedienung entfernt (D-146)

Entfallen in der Oberfläche (die REST-Endpunkte bleiben):
- Seite `/wiederkehrend` samt `wiederkehrend-tabelle`, Menüs je Serie (`wk-menue-…`, `km-serie-…`).
- Kontextmenüeintrag „Warum wiederkehrend?“ (`km-wiederkehrend`, M16, auch mit Alt) und Begründungsdialog.
- Abschnitt Betragsfilter in den Einstellungen (`wk-vorgabe-…`, `wk-filter-…`, M25).
- Marke „↻“ der Buchungsliste: Zeilen tragen kein `data-wiederkehrend` mehr (M22 3.1).
- Auf `/erwartet`: Chip `erwartet-grund-serie`, Serienzeilen und `km-erwartung-serie`/`km-erwartung-konto`
  (M24); die Seite fragt keine Serien mehr ab und zeigt nur Erwartungen aus Mails und manuelle.

### 37.5 Tabs: Kontextmenü (ergänzt `oberflaeche.md` 27)

- Rechtsklick auf einen Tab (`role="tab"` in `tab-leiste`) und Umschalt+F10/Kontextmenütaste auf einem
  fokussierten Tab öffnen `kontextmenue` (`aria-label` „Tab „<Titel>““) mit
  `km-tab-schliessen` „Schließen“, `km-tab-andere` „Andere Tabs schließen“ (bei nur einem Tab
  `aria-disabled="true"`), `km-tab-alle` „Alle Tabs schließen“.
- Schließen wirkt wie ×. „Andere“ behält den angeklickten Tab; war er nicht aktiv, wird er aktiv und
  gezeigt. „Alle“ leert die Leiste; danach zeigt die Oberfläche die Finanzübersicht (wie nach dem
  Schließen des letzten Tabs, M17). Der gespeicherte Tab-Zustand (M17) folgt.
- Mobil öffnet eine lange Berührung auf einem Tab dasselbe Menü.

### 37.6 Kontoblatt: Gruppierung nach Datum (D-150 bis D-152)

- Über der Liste die Gruppe „Buchungen gruppieren“ (`role="group"`) mit den Knöpfen
  `gruppierung-keine` „Keine“ und `gruppierung-datum` „nach Datum“ (`aria-pressed`), daneben
  `gruppierung-zu` „Alles zusammenklappen“ und `gruppierung-auf` „Alles aufklappen“.
- „nach Datum“ setzt `?gruppierung=datum` (kein Parameter von `GET /api/buchungen`), „Keine“ entfernt
  ihn. Direkter Aufruf mit dem Parameter gruppiert sofort; andere Werte gelten als „Keine“.
- Gruppiert lädt das Blatt **alle** Buchungen des aktuellen Filters (Seiten zu 500, M27/M1-Filter
  unverändert); „Weitere laden“ entfällt dann.
- Darstellung: Jahre, darin Monate, darin Tage, darin die Buchungen. Reihenfolge der Knoten folgt der
  Datumsrichtung der Sortierung (Sortierung `datum` aufsteigend, sonst absteigend); Buchungen eines Tages
  in der Reihenfolge der Liste.
- Jeder Knoten ist ein Balken (`role="row"`, `data-periode` = Schlüssel, `data-ebene` = `jahr`|`monat`|`tag`)
  mit Knopf `periode-<Schlüssel>` (`aria-expanded`), Text „JJJJ“, „<Monatsname> JJJJ“ bzw. „TT.MM.JJJJ“, und
  den Zahlen `periode-eingang-<S>` (Summe der positiven Beträge), `periode-ausgang-<S>` (Summe der
  negativen), `periode-summe-<S>` (beides zusammen) – jeweils mit `data-betrag` in Cent – und
  `periode-anzahl-<S>` (`data-anzahl`, Text „1 Buchung“/„n Buchungen“). Schlüssel: `JJJJ`, `JJJJ-MM`,
  `JJJJ-MM-TT`. Betrag je Buchung = Feld `betrag` der Buchungsliste.
- Anfangs ist alles aufgeklappt. Klick auf Balken oder Knopf klappt um; ein zugeklappter Knoten verbirgt
  alle Ebenen darunter (Balken und Buchungen sind dann nicht im Dokument). Auf einem fokussierten
  Periodenknopf: Pfeil links klappt zu, Pfeil rechts klappt auf.
- `gruppierung-zu` klappt alle Jahre, Monate und Tage zu, `gruppierung-auf` alle auf. Beide sind
  deaktiviert ohne Gruppierung, `gruppierung-zu` wenn schon alles zu, `gruppierung-auf` wenn alles auf.
- Auswahl, Tastatur (Pfeile über sichtbare Buchungen), Kontextmenü und Einzelheiten wirken wie ohne
  Gruppierung auf die sichtbaren Buchungen.

### 37.7 Kontoblatt: Ausschnitt bei langen Listen (D-151)

- Hat die Liste mehr als **100** Einträge (Buchungszeilen plus Periodenbalken), sind nur die Einträge im
  sichtbaren Bereich samt kleinem Puffer im Dokument; die Liste behält die volle Scrollhöhe. Rollen zeigt
  die übrigen Einträge.
- Prüfbarkeit (37.14 C3): Die Liste trägt dann `aria-rowcount` = Anzahl aller Einträge
  (einschließlich Kopfzeile), jeder gezeichnete Eintrag `aria-rowindex` (Kopf = 1). Tests ermitteln die
  vollständige Reihenfolge durch Rollen und Sammeln nach `aria-rowindex`.
- Sprungziele (M16/M17/M21: `?buchung=`, Gegenbuchung, Mail-Blatt) zeichnen die Zielbuchung, wählen,
  fokussieren und rollen sie wie bisher in die Mitte.
- Rollen ist ruhig (D-353): Beim Rollen bewegt sich jeder sichtbare Eintrag genau so weit wie die Ansicht (höchstens
  1 px Abweichung je Bild), auch mit Gruppierung und wenn Balken oder Zeilen am Rand des Ausschnitts hinzukommen
  oder wegfallen.

### 37.8 Kontoblatt: Bearbeiten über Stifte in den Einzelheiten (D-161, ersetzt Inline-Bearbeitung aus
`oberflaeche.md` 8.3 und M12 23.1 per Doppelklick)

- **Doppelklick** auf eine Zelle der Buchungsliste öffnet **keinen** Editor mehr (weder Empfänger, Status,
  Betrag noch Verwendungszweck); er tut nichts außer der Auswahl.
- F2 und `km-bearbeiten` („Verwendungszweck bearbeiten“) öffnen weiterhin den Editor `inline-editor`
  für den Verwendungszweck in der Zeile (wie bisher).
- Im Panel Einzelheiten hat jeder Bestandteil einen Stift (`button`, `data-testid` `stift-<feld>`,
  `aria-label` „<Name> bearbeiten“): `stift-datum`, `stift-empfaenger`, `stift-verwendungszweck`,
  `stift-splits` (öffnet den Split-Dialog), `stift-tags` (Tag-Auswahl), `stift-status`.
  - Datum, Empfänger, Verwendungszweck, Status: Der Editor (`inline-editor`, `data-feld`) erscheint in der
    Zeile der Einzelheiten (Datumfeld, Empfängerauswahl, Textfeld, Statusauswahl). Enter oder Verlassen
    übernimmt, Esc bricht ohne Anfrage ab; Auswahllisten übernehmen bei Änderung. Wirkung wie bisher
    (PATCH bzw. Statusänderung mit Rückfrage bei `abgeglichen`, M12), ein Rückgängig-Schritt.
  - Bei abgestimmten oder abgeglichenen Buchungen sind alle Stifte außer `stift-status` und `stift-tags`
    deaktiviert.
- Der Betrag wird über den Split-Dialog bearbeitet (kein eigener Stift).

### 37.9 Kontoblatt: Kontextmenü (ergänzt `oberflaeche.md` 9, M12, M15, M17, M18)

Reihenfolge der Einträge einer Buchungsauswahl (Desktop, ohne Alt):
`km-kategorie`, `km-tags`, `km-splitten`, `km-dublette`, `km-vorschlag-annehmen`,
`km-vorschlag-ablehnen`, `km-bearbeiten`, `km-status`, `km-bestaetigen` (nur mit Person),
`km-filter`, `km-mehrfach`, `km-gegenbuchung`, `km-dokument-anhaengen`, `km-dokument-mail`,
`km-dokumente-ansehen`, `km-loeschen`. Mobil zusätzlich `km-dokument-foto` nach
`km-dokument-anhaengen`.

- **Kürzel-Anzeige:** Einträge mit Kürzel (Abschnitt 11) zeigen es rechts nur als Darstellung; der
  Text des Eintrags (`textContent`) bleibt unverändert (z. B. genau „Gehe zur Gegenbuchung“). Mobil keine
  Kürzel.
- **Verschieben (D-160):** `km-verschieben` „Auf anderes Konto verschieben…“ erscheint nur, wenn das Menü
  mit gehaltener **Alt**-Taste geöffnet wird (Alt+Rechtsklick, Alt+Umschalt+F10, Alt+Kontextmenütaste),
  dann vor `km-loeschen`; mobil immer; in der Kategorie-Ansicht nie. Der Knopf `konto-verschieben` in der
  Titelzeile entfällt. `mehrfach-verschieben` in der Auswahlleiste nur mobil.
- **Filter (D-158):** `km-filter` „Filter“ (aktiv bei genau einer Buchung) öffnet das Untermenü
  `untermenue` (Pfeil rechts, Klick, Mauszeiger) mit
  - `km-filter-empfaenger` „gleicher Empfänger“ (deaktiviert ohne Empfänger): setzt den Filter Empfänger
    auf deren Empfänger;
  - `km-filter-zweck` „Gleicher Verwendungszweck“: Filter `zweck_gleich` = Verwendungszweck (leerer
    Zweck: `zweck_leer=true`);
  - `km-filter-zweck-aehnlich` „ähnlicher Verwendungszweck“: `zweck_aehnlich` (leer: wie oben);
  - `km-filter-empfaenger-aehnlich` „ähnlicher Empfänger“ (deaktiviert ohne Empfänger):
    `empfaenger_aehnlich` = Empfängername;
  - ab D-292 `km-filter-betrag` „gleicher Betrag“ und `km-filter-betrag-absolut` „gleicher Betrag (ohne
    Vorzeichen)“ (46.4).
  Wirkung: die übrigen Werte dieser Gruppe werden ersetzt, Auswahl geleert, Filterleiste geöffnet und zeigt
  den gesetzten Wert (zurücksetzbar über `filter-zuruecksetzen` und das jeweilige Feld), Adresse und Liste
  wie bei jedem Filter. Bedeutung der Filter: M27.
- **Als Dublette markieren (D-165):** `km-dublette` ist aktiv bei genau einer Buchung mit offenem Verdacht
  (wie bisher) **oder** bei genau zwei gewählten Buchungen. Für zwei Buchungen öffnet sich der bisherige
  Dublettendialog (`dublette-erklaerung`, je Buchung `dublette-zusammenfuehren-<id>` „Diese behalten“,
  „Keine Dublette“, `dublette-abbrechen`). Abbrechen speichert nichts (keine Anfrage). „Diese behalten“
  bzw. „Keine Dublette“ legt den Verdacht an und löst ihn in einem Rückgängig-Schritt auf (REST M27);
  jede der beiden kann behalten werden. Bei drei und mehr Buchungen deaktiviert.

### 37.10 Bestätigen durch eine Person, Label „Verdächtig“ (D-155 bis D-159)

- **Bestätigen einer Buchung:** `km-bestaetigen` (nur mit gewählter Person), Kürzel `b`, und in den
  Einzelheiten der Absatz `buchung-bestaetigung` („Bestätigt von A und B.“ bzw. „Noch von niemandem
  bestätigt.“) mit Knopf `buchung-bestaetigen` (ohne Person statt des Knopfs „Oben rechts wählen, wer du
  bist.“).
  - Text: „Als <Person> bestätigen“; tragen alle Ziele schon den Namen der Person: „Bestätigung von
    <Person> zurücknehmen“.
  - Bestätigen setzt an alle Ziele den Tag mit dem Namen der Person (wird bei Bedarf angelegt) und setzt
    Buchungen im Status `importiert` oder `vorlaeufig` auf `bestaetigt` (D-257); andere Status bleiben.
    Ist unter den Zielen eine importierte Buchung, bei der ein Split auf „Unkategorisiert“ liegt, öffnet sich
    vorher die Kategorieauswahl (`kategorie-auswahl`, mit Bestandskonten für die Umbuchung); die Wahl gilt für
    alle diese Buchungen. Ohne Wahl wird nichts bestätigt (Hinweis). Zuordnen und Bestätigen sind zwei
    Änderungen (D-260). Trägt die Buchung einen offenen Vorschlag, wird ohne Nachfrage dessen Kategorie
    übernommen (D-261).
  - **Zuordnung von Hand (D-272):** Kategorie oder Konto setzen, Splits speichern und Vorschlag annehmen setzen bei
    Buchungen im Status `importiert` oder `vorlaeufig` in derselben Aktion auch das Tag der gewählten Person
    (ohne gewählte Person nur den Status).
    Zurücknehmen entfernt nur den eigenen Namen, der Status bleibt. Beide Personen können dieselbe Buchung
    bestätigen. Ein Strg+Z nimmt Tag und Status zusammen zurück.
  - Darstellung: Personen-Tags in der Spalte Tags mit `data-person` = Name; die Zeile trägt
    `data-bestaetigt` = Namen durch Leerzeichen getrennt.
- **Label „Verdächtig“:** Trägt eine Buchung laut REST ein Feld `verdacht` (M27), zeigt die Spalte Tags
  zusätzlich `data-testid="verdacht"` mit Text „Verdächtig“, `data-grund` = `verdacht.grund`, `title` und
  `aria-label` = `verdacht.text`; die Zeile trägt `data-verdacht` = Grund; die Einzelheiten zeigen
  `verdacht-erklaerung` mit `verdacht.text`. Ohne Feld nichts davon. Nach Bestätigen (Status `bestaetigt`)
  verschwindet das Label mit dem Neuladen.
- **Empfänger bestätigen (D-156):** Seite `/empfaenger`, Spalte „Bestätigt“ mit Personen-Tags
  (`data-person`), Zeile mit `data-bestaetigt`. Je Zeile Knopf `empfaenger-bestaetigen-<id>` „Als <Person>
  bestätigen“ / „Bestätigung von <Person> zurücknehmen“ (ohne Person deaktiviert); Kopfknopf
  `empfaenger-bestaetigen` für die Auswahl („Auswahl als <Person> bestätigen“, deaktiviert ohne Person oder
  Auswahl); Kontextmenü `em-bestaetigen`. Wirkung: Tag der Person an den Empfängern setzen/entfernen
  (REST M27, `tag_ids`), je Aktion ein Rückgängig-Schritt. Zusammenführen behält die Bestätigungen am Ziel.

### 37.11 Kontoblatt: Tastaturkürzel (D-167)

> Ab D-292 ersetzt durch Abschnitt 46 (Belegung, Tastaturhilfe). Gültig bleiben die Regeln zu Fokus, Ziel der
> Aktionen, Hinweis nach einer Vortaste und Befehlspalette.

Einzelne Tasten ohne Strg/Alt/⌘; wirksam nur, wenn der Fokus im Kontoblatt außerhalb von Textfeldern,
Auswahllisten, Dialogen, Menüs und dem Kategorienbaum liegt. Ziel der Aktionen: die markierten Buchungen,
ohne Markierung die fokussierte.

| Taste | Wirkung |
| --- | --- |
| `k` | Kategorie setzen (wie `km-kategorie`) |
| `t` | Tags (wie `km-tags`) |
| `s` | Status setzen (wie `km-status`) |
| `b` | als Person bestätigen bzw. zurücknehmen (wie `km-bestaetigen`); ohne Person Hinweis |
| `a` / `A` | Vorschlag annehmen / ablehnen |
| `e` | Bearbeiten… (`km-mehrfach`) |
| `x` | Splitten… (nur genau eine) |
| `d` | Als Dublette markieren… (Bedingung wie 9; sonst Hinweis) |
| `g` | Gehe zur Gegenbuchung (genau eine; ohne Gegenbuchung Hinweis) |
| `m` / `M` | Dokument anhängen… / E-Mail anhängen… |
| `n` | Neue Buchung erfassen |

Vortaste **`f` (Filter):** `f` Filterleiste ein/aus; `v` Von; `b` Bis; `z` Verwendungszweck; `e` Empfänger;
`k` Kategorie (in einer Kategorie: Konto); `t` Tag; `s` Status; `r` Betrag ab; jeweils Fokus ins Feld (Leiste
wird geöffnet); `u` mit Unterkonten umschalten; `U` mit Unterkategorien umschalten (in Kategorien Hinweis);
`.` gleicher Empfänger, `,` gleicher Verwendungszweck, `;` ähnlicher Verwendungszweck wie die markierte
Buchung (wie 9); `m`/`l`/`j` Zeitraum dieser Monat / letzter Monat / dieses Jahr (nach Browserdatum, setzt
Von/Bis); `0` alle Filter zurücksetzen. Esc in einem Filterfeld setzt den Fokus zurück in die Liste.

Vortaste **`v` (Ansicht):** `g` Gruppierung Keine ↔ nach Datum; `+`/`-` alles auf-/zuklappen; `o`
Sortierspalte wechseln; `r` Sortierrichtung umkehren; `d`/`k` Panel Einzelheiten/Kategorien ein-/ausklappen;
`a` Spaltenbreiten an den Inhalt; `0` Spaltenbreiten zurücksetzen; `,` Konto-Einstellungen.

- Nach einer Vortaste erscheint `kuerzel-hinweis` (`role="status"`, `data-vortaste` = `f`|`v`) mit den
  möglichen zweiten Tasten. Esc bricht ab (Hinweis verschwindet), Umschalt allein bricht nicht ab, eine
  unbelegte zweite Taste wird gemeldet (Meldung) und bricht ab.
- `?` (Tastaturhilfe `tastatur-hilfe`) zeigt im Kontoblatt zusätzlich die Tabellen
  `tastatur-hilfe-aktionen`, `tastatur-hilfe-filter`, `tastatur-hilfe-ansicht`.
- Befehlspalette im Kontoblatt: zusätzlich je Kürzel ein Eintrag „Kontoblatt (<Gruppe>): <Text> [<Taste>]“
  hinter den übrigen Befehlen; Auswahl führt die Wirkung aus. Außerhalb des Kontoblatts keine solchen
  Einträge.
- Bild↑/Bild↓ in der Liste bewegen die Auswahl seitenweise.

### 37.12 Weitere Seiten

#### 37.12.1 Mail-Blatt `/mail` (D-147, D-153 bis D-155)

- Kopf „Mail-Blatt“ mit `mail-abrufen` („Mails abrufen“; während des Abrufs deaktiviert, Text „Abruf
  läuft…“; danach `mail-abruf-ergebnis` je Postfach „<Adresse>: n neu, m schon da“ bzw. Fehlermeldung).
- `mail-stand`: je Postfach `mail-postfach-<id>` („<Name>: n Mails, zuletzt erfolgreich …“, „noch nie
  abgerufen“, „inaktiv“, „letzter Abruf fehlgeschlagen (…)“); ohne Postfach „Kein Postfach eingerichtet.“
- `mail-filter`: Auswahl `mail-konto` („Alle Konten“ und je Postfach Bezeichnung oder Adresse) und die Chips
  `mail-filter-alle`, `-zugeordnet` („Buchung zugeordnet“), `-erwartet` („Nur erwartet“), `-keine`
  („Nicht erkannt“) mit `aria-pressed` und der Anzahl in Klammern aus `stand` (M27); Zahlen und Liste
  gelten für das gewählte Postfach.
- `mail-blaetter`: `mail-neuer` „Neuere“, `mail-block` („a–b von n (neueste|älter)“ bzw. „Keine Mails in
  dieser Auswahl“), `mail-aelter` „Ältere“; 100 Mails je Seite, neueste zuerst.
- `mail-liste`: Tabelle `mail-tabelle` (Empfangen, Absender mit Postfach, Betreff bzw. „(ohne Betreff)“,
  Zuordnung kurz) mit Zeilen `mail-<id>` (`aria-selected`, `data-zuordnung` = `zugeordnet`|`erwartet`|
  `keine`); leer `mail-leer` mit erklärendem Text; während des Ladens `mail-laden`.
- Auswahl: Klick wählt; anfangs die erste Mail der Seite (bzw. `?id=`). Pfeil ↓/↑ (Fokus nicht in Feld,
  Knopf oder Link) wählt die nächste/vorige; am Seitenende bzw. -anfang wird die nächste/vorige Seite
  geladen und deren erste/letzte Mail gewählt. Enter auf einer Zeile setzt den Fokus in den Inhalt.
- Inhalt `mail-lesen`: Betreff, Von, Postfach, Empfangen, Stand; `mail-zuordnungen` mit je Erwartung
  `mail-erwartung-<id>` (`data-zustand`, Link nach `/erwartet?id=<id>`, Kennung, Betrag, Zustand) und deren
  Buchungen: Knopf `mail-buchung-<bid>` („TT.MM.JJJJ <Empfänger|Konto>“) springt ins Kontoblatt des Kontos
  zur Buchung (wie Gegenbuchung, M17); `mail-warum-<bid>` nennt den Grund der Zuordnung (M27); ohne
  Zuordnung `mail-ohne-zuordnung`. `mail-text` = Text der Mail.
- Desktop: Liste und Inhalt nebeneinander mit getrennten Rollbereichen (Rollen der Liste bewegt den Inhalt
  nicht). Mobil Inhalt unter der Liste.

#### 37.12.2 Statistische Analyse `/statistik` (D-145, experimentell)

- Kopf „Statistische Analyse“ mit `statistik-konto` (offene Bestandskonten; Vorgabe erstes bzw. `?konto=`;
  Wechsel ändert die Adresse und lädt). Hinweistext beginnt mit „Experimentell.“
- Abschnitte `statistik-fixkosten`, `statistik-reihen`, `statistik-ungewoehnlich`, `statistik-rauschen`,
  `statistik-ausgeschlossen` aus `GET /api/statistik` (M27). Ohne Bestandskonto „Kein Bestandskonto
  vorhanden.“ Inhaltliche Werte werden nicht in der Oberfläche getestet (experimentell); geprüft werden
  Erreichbarkeit, Abschnitte, Kontowechsel und keine Konsolenfehler.

#### 37.12.3 Empfänger markieren (D-166, ergänzt `oberflaeche.md` 22.3)

- Tabelle `empfaenger-liste` (`aria-multiselectable="true"`), Zeilen `empfaenger-<id>` mit
  `aria-selected`; Kästchen `empfaenger-auswahl-<id>` bleiben und spiegeln die Auswahl;
  `empfaenger-auswahl-anzahl` (`data-anzahl`, Text „n ausgewählt“/„keine Auswahl“).
- Maus: Klick wählt genau einen, Strg/⌘-Klick schaltet um, Umschalt-Klick Bereich ab Anker,
  Strg+Umschalt-Klick fügt Bereich hinzu; Doppelklick öffnet `empfaenger-dialog`.
- Tastatur auf einer Zeile: Pfeile, Pos1/Ende (wählen), Umschalt+Pfeil (Bereich), Strg+Pfeil (nur Fokus),
  Leertaste (umschalten), Strg+A (alle), Esc (Auswahl aufheben), Enter/F2 (Dialog), Umschalt+F10 /
  Kontextmenütaste (Menü).
- Rechtsklick auf eine nicht markierte Zeile markiert nur sie. Menü: `em-zusammenfuehren`
  „n Empfänger zusammenführen…“ (ab zwei; derselbe Dialog wie `empfaenger-zusammenfuehren`),
  `em-bestaetigen` (mit Person), `em-bearbeiten` (genau einer). Mobil: Tippen schaltet um, lange Berührung
  öffnet das Menü.

#### 37.12.4 Split-Dialog und Split-Vorlagen (D-162 bis D-164)

- Split-Dialog: je Zeile `split-ausgleichen-<i>` „Split Ausgleichen“: setzt den Betrag dieser Zeile auf die
  negative Summe der übrigen Zeilen (ganze Cent; leere/ungültige zählen 0; Rest 0 → 0), ohne zu speichern.
- Darunter `split-vorlage-name` (Vorgabe: Empfängername, sonst Verwendungszweck) und `split-vorlage`
  „Diesen Split zur Vorlage machen“: legt eine Split-Vorlage an (Teile = Kategorie-Teile mit Betrag und
  Memo, Bedingung Empfänger gleich), Meldung, ein Rückgängig-Schritt; der Dialog bleibt offen.
- Seite `/vorlagen`: je Vorlage `vorlage-<id>` mit `vorlage-regel-<id>` („Empfänger <x> · Splitbetrag
  <Betrag>“, `vorlage-empfaenger-<id>`, `vorlage-splitbetrag-<id>` mit `data-betrag` = Gesamtbetrag), Felder
  `vorlage-empfaenger-feld-<id>`, `vorlage-splitbetrag-feld-<id>`, `vorlage-regel-speichern-<id>`,
  `vorlage-loeschen-<id>` (mit Rückfrage). Speichern setzt die Bedingung Empfänger gleich und verteilt eine
  geänderte Summe in ganzen Cent auf einen Teil (kein Teil wird 0, Summe nicht 0; sonst Fehlermeldung).
- **Vorlage übernehmen (D-267):** `split-vorlage-wahl` (`<select>`, erster Eintrag leer, danach je Split-Vorlage
  Name und Gesamtbetrag; ohne Vorlagen gesperrt) ersetzt die Zeilen außer denen auf Bestandskonten durch die
  Teile der gewählten Vorlage. Ist die Summe danach nicht 0, zeigt `split-vorlage-hinweis` den offenen Rest;
  `split-speichern` bleibt gesperrt, bis die Summe 0 ist.

#### 37.12.5 Dubletten (D-165)

- Seite `/dubletten`: Hinweis `dubletten-regel` zur Vorschlagsregel; Vorschläge (REST M27) erscheinen
  wie offene Verdachte und lassen sich mit „Diese behalten“ / „Keine Dublette“ auflösen.

#### 37.12.6 Darstellung leerer Werte (D-154)

- Fehlende Werte erscheinen in keiner Seite als die Wörter „null“, „None“ oder „undefined“. Texte aus dem
  Buchbestand werden unverändert gezeigt (37.14 C2).

#### 37.12.7 Listenbreite (D-168)

- Die Buchungsliste wächst ohne eigene Spaltenbreiten nicht nach dem längsten Inhalt: Bei einem
  Verwendungszweck von 300 Zeichen ist die Liste im Desktop (1280 px, Panels offen) nicht breiter als ihr
  Bereich und liegt nicht unter dem Panel Einzelheiten. Eigene Breiten (M22) wie bisher.

### 37.13 Abgelöste Festlegungen und frühere Tests

Abschnitt 13 der Definition ordnet die Abweichungen der früheren Browsertests zu (A: Person in allen
Browsertests, B: Navigation/Routen/Palette, C: wiederkehrende Buchungen, D: kein Doppelklick-Bearbeiten,
E: Verschieben nur mit Alt, F: Ausschnitt langer Listen, G: Meldung über langem Menü, H: M26, I: REST M27,
J: Speicher gesperrt). Umsetzung: E-253 (A, J) und E-254 (B–G, I).

### 37.14 Bekannte Abweichungen der Anwendung (Codefehler der Definition)

- C1: Ohne Browser-Speicher wird die gewählte Person nicht im Arbeitsspeicher gehalten (verlangt: volle
  Funktion ohne Speicher, 27.1/M17 1.6).
- C2: Wörter „null“, „None“, „undefined“ werden auch aus Texten des Buchbestands entfernt (verlangt:
  unverändert, 37.12.6).
- C3: Im Ausschnitt fehlen `aria-rowcount`/`aria-rowindex` (verlangt: 37.7).
- C4: Die Tastaturhilfe nennt Alt+1 … Alt+8 (verlangt: Alt+1 … Alt+7).

## 38. Meilenstein 29: Bankzugang in den Einstellungen

Übernahme von Abschnitt 7 der Definition „Bankabruf über FinTS/camt und
Bankzugang in der Oberfläche“ (E-258). REST: `bankzugang.md` 4. Browsertests,
keine `kern`; Prüfmerkmale: E-265.

Die Seite „Einstellungen“ (`/einstellungen`) zeigt einen Abschnitt
`bankzugang` mit den Attributen `data-aenderbar` und `data-vollstaendig`
(`ja`/`nein`, aus `GET /api/bank/zugang`).

Ist der Zugang nicht änderbar (Mock-Modus), enthält der Abschnitt nur den
Hinweis `bankzugang-hinweis` (keines der Elemente der folgenden Tabelle).

Sonst:

| `data-testid` | Element |
| --- | --- |
| `bankzugang-url`, `-blz`, `-benutzer`, `-kunden_id`, `-produkt_id` | Eingabefelder, vorbelegt mit den wirksamen Werten |
| `bankzugang-tan-verfahren` | Auswahl (`<select>`); erster Eintrag „automatisch“ (leerer Wert), dazu der gespeicherte Wert und nach dem Abruf die Verfahren der Bank (Wert = dreistellige Nummer) |
| `bankzugang-speichern` | speichert die Felder (`PUT /api/bank/zugang`) |
| `bankzugang-pin`, `bankzugang-pin-senden` | Kennwortfeld (`type="password"`) und Knopf; übergibt die PIN an den Arbeitsspeicher des Servers (`PUT /api/sync/pin`), das Feld ist danach leer |
| `bankzugang-pin-status` | `data-vorhanden` `ja`/`nein` |
| `bankzugang-verfahren-abrufen` | füllt die Auswahl der TAN-Verfahren (`POST /api/bank/zugang/tan-verfahren`) |
| `bankzugang-konten-abrufen` | ruft die Konten ab (`POST /api/bank/zugang/konten/abrufen`) |
| `bankzugang-meldung` | Statuszeile, `data-art` `hinweis` oder `fehler`; verborgen ohne Text |
| `bankzugang-tan` | Bereich der TAN-Anforderung, sonst verborgen: `bankzugang-tan-challenge`, `bankzugang-tan-bild` (nur mit Grafik), `bankzugang-tan-eingabe`, `bankzugang-tan-senden` |
| `bankzugang-konten` | Liste der Konten; je Konto ein Ankreuzfeld `bankzugang-konto` mit `data-iban` (dieses `data-testid` kommt je Konto einmal vor, Ausnahme von 1); dazu `bankzugang-konten-speichern` (`PUT /api/bank/zugang/konten`) |
| `bankzugang-diagnose` | Ankreuzfeld `bankzugang-diagnose-aktiv`, Knöpfe `bankzugang-diagnose-laden` und `bankzugang-diagnose-kopieren`, Ausgabe `bankzugang-diagnose-zeilen` mit `data-zeilen` (Anzahl) |

Verhalten:

- „TAN-Verfahren abrufen“ und „Konten abrufen“ speichern zuerst geänderte
  Felder; scheitert das Speichern, wird die Bank nicht angesprochen.
- Validierungsfehler erscheinen in der Statuszeile mit Feldname und Meldung
  (`data-art="fehler"`).
- Verlangt der Kontenabruf eine TAN, erscheint der TAN-Bereich. Nach einer
  falschen TAN bleibt er offen und das Eingabefeld ist leer; nach Erfolg oder
  einem anderen Fehler verschwindet er.
- Nach dem Abruf zeigt die Statuszeile die Anzahl der Konten; bei null Konten
  eine Fehlermeldung.
- Ohne abgerufene Konten nennt die Liste, dass dann alle Konten der Bank
  synchronisiert werden.
- Stammen alle Angaben aus der Vorbelegung, steht ein Hinweis darauf unter
  dem Abschnitt.
- Der Abschnitt lädt keine Ressourcen von außen und nutzt keinen
  Browser-Speicher. PIN und TAN stehen nie in der Adresse, nie im
  Browser-Speicher und nach dem Absenden nicht mehr im Dokument.

## 39. Meilenstein 30: Ausdrucksfeld, Filter im Kontoblatt, Regeleditor, Anwenden-Fenster, Tag-Dialog

Übernahme der Abschnitte 7 bis 10 der Definition „Kontor-Ausdrücke …“ und
ihres Nachtrags 1 (`spec/definitionen/definition-2-…`, E-268). Ändert 7.1,
12.2, 16.3, 22.2, 23.1, 27, 36.3, 36.6 und 37.9/37.11 (39.7). Geprüft wird
nur, was hier genannt ist (E-274); Texte nur, wo sie wörtlich dastehen.

### 39.1 Ausdrucksfeld

Ein Ausdrucksfeld mit der Kennung `<k>` besteht aus dem Textfeld `<k>`, der
Marke `<k>-status` (`data-status`: `leer`, `pruefe`, `ok`, `fehler`) und der
Zeile `<k>-fehler`.

- Die Eingabe wird nach kurzer Tipppause geprüft (`POST
  /api/ausdruck/pruefen`). Bei einem Fehler trägt das Textfeld
  `aria-invalid="true"`, die Fehlerzeile nennt Spalte und Meldung, und die
  Fehlerstelle ist hervorgehoben.
- Felder, Kurzformen, Schlüsselwörter und Datumswörter werden zur
  Vervollständigung angeboten.
- Das Feld wächst mit dem Inhalt. Statt eines Code-Editors gibt es ein
  Textfeld mit Hervorhebung.

### 39.2 Filter im Kontoblatt (ersetzt 7.1 und 23.1)

| `data-testid` | Element |
| --- | --- |
| `filter-ausdruck` | Ausdrucksfeld (Kontext `filter`) über der Liste, immer sichtbar |
| `filter-zusammenfassung` | Teile des Filters in Worten und Zahl der Buchungen |
| `filter-schnell-<wert>` | Zeitraum: `heute`, `-7d`, `-30d`, `dieser_monat`, `letzter_monat`, `dieses_jahr`, `letztes_jahr` |
| `filter-ausdruck-leeren` | leert den Filter |
| `filter-ausdruck-menue` | „Jahr festschreiben“, „Als Regel speichern…“ |
| `filter-baukasten-umschalten` | klappt den Baukasten ein und aus (`aria-expanded`), trägt `filter-anzahl` mit `data-anzahl` |
| `filter-leiste`, `filter-baukasten` | Baukasten; Zeilen `bk-<n>-feld`, `bk-<n>-op`, `bk-<n>-wert`, `bk-<n>-weg` |
| `filter-baukasten-hinweis` | erscheint, wenn der Ausdruck nicht in den Baukasten passt |
| `filter-zuruecksetzen` | setzt alle Filter zurück |
| `filter-alt-<name>` | Filter ohne Entsprechung im Ausdruck; `<name>` ist der Name des Adressparameters |

- Gefiltert wird nach kurzer Tipppause oder Enter, aber nur mit gültigem
  Ausdruck. Bei einem Fehler bleibt die letzte gültige Liste stehen.
- Der Filter steht in der Adresse als `filter=…`.
- Treffer in Empfänger und Verwendungszweck sind hervorgehoben.
- Ein Zeitraum-Knopf ersetzt einen vorhandenen `datum`-Teil auf oberster
  Ebene oder hängt ihn mit `and` an.
- Der Baukasten ist beim Öffnen einer Kontoansicht eingeklappt (`filter-leiste`
  nicht sichtbar, `filter-baukasten-umschalten` mit `aria-expanded="false"`).
  Baukasten und Ausdrucksfeld sind gekoppelt: Eine Änderung im einen
  schreibt das andere.
- Der Baukasten ersetzt die bisherigen Einzelfelder (Von, Bis, Betrag,
  Empfänger, Verwendungszweck, Freitext, Kategorie, Tag, Status:
  `filter-von`, `filter-bis`, `filter-betrag-min`, `filter-betrag-max`,
  `filter-empfaenger`, `filter-verwendungszweck`, `filter-freitext`,
  `filter-kategorie`, `filter-unterkategorien`, `filter-tag`,
  `filter-status-<status>`). Den Knopf `filter-umschalten` gibt es nicht
  mehr. `filter-unterkonten` und `filter-konto` (22.2) nennt die Definition
  nicht; sie bleiben in `filter-leiste` (E-274).
- `filter-anzahl` trägt `data-anzahl` = 0 ohne Filter, sonst eine Zahl ≥ 1.
- Alte Adressen: `von`, `bis`, `empfaenger_id`, `ohne_empfaenger`,
  `verwendungszweck`, `zweck_gleich`, `zweck_leer`, `suche`, `kategorie_id`
  ohne Unterkategorien, `tag_id` und `status` werden beim Öffnen in den
  Ausdruck übernommen; die Liste zeigt dieselben Buchungen wie zuvor.
- Ohne Entsprechung im Ausdruck bleiben `betrag_min`, `betrag_max`,
  `zweck_aehnlich`, `empfaenger_aehnlich` und `kategorie_id` mit
  Unterkategorien; sie erscheinen als `filter-alt-<name>` mit
  Entfernen-Knopf.
- „Als Regel speichern…“ nennt die Teile, die nicht übernommen werden, und
  öffnet nach Bestätigung den Regeleditor mit dem Regel-Ausdruck
  (`POST /api/ausdruck/als-regel`).
- Tastenkürzel (ersetzen die Kürzel der Einzelfelder aus 37.11): `f a`
  Ausdrucksfeld, `f f` Baukasten, `f h`/`w`/`d`/`m`/`l`/`j`/`J` Zeiträume,
  `f x` Zeitraum entfernen. Ab D-292 gelten die Zeiträume aus 46.4.
- Die Einträge des Untermenüs `km-filter` (37.9) setzen weiter einen Filter
  mit derselben Trefferliste; ob er im Ausdruck oder als `filter-alt-<name>`
  erscheint, folgt den beiden Punkten über alte Adressen.

### 39.3 Regelliste (Seite `/regeln`)

Je Regel `regel-<id>` mit Griff `regel-griff-<id>`, Schalter
`regel-aktiv-<id>`, Name, Ziel `regel-ziel-<id>` und Ausdruck
`regel-ausdruck-<id>`; Knöpfe Bearbeiten, Duplizieren, Löschen.

- Das Ziel zeigt die Kategorie und je vergebenem Tag „+ Name“. Ohne
  Kategorie und ohne Tags steht „(keine Aktion)“.
- Reihenfolge per Ziehen oder Alt+↑/↓ am Griff; jede Änderung ist ein
  Rückgängig-Schritt (`regeln_reihenfolge`).
- `regel-anlegen` öffnet den Editor, `regeln-anwenden` bleibt.
- **Zwei Abschnitte (D-295, `kategorisierung.md` 8.10):**
  - `regeln-eigene` mit Überschrift „Eigene Regeln (<Anzahl>)“ und der
    Liste `regel-liste`: nur eigene Regeln, mit Griff und Nummer; Ziehen und
    Alt+↑/↓ ordnen nur innerhalb dieses Abschnitts. Ohne eigene Regeln steht
    „Noch keine eigenen Regeln.“
  - `regeln-automatisch` (aufklappbar, Kopf `regeln-automatisch-kopf`,
    Vorgabe eingeklappt) mit Überschrift „Automatisch angelegt (<Anzahl>)“
    und der Liste `regel-liste-automatisch`; fehlt ohne automatische
    Regeln. Zeilen ohne Griff und Nummer, mit Marke `regel-automatisch-<id>`
    und Knopf `regel-als-eigene-<id>` „Als eigene übernehmen“
    (`POST /api/regeln/{id}/uebernehmen`).
  - Sortierung `regeln-automatisch-sortierung`: Name (Vorgabe), Kategorie,
    Zuletzt angelegt. Suche `regeln-automatisch-suche` über Name, Ausdruck
    und Kategorie; bei aktiver Suche nennt `regeln-automatisch-anzahl`
    „<Treffer> von <Anzahl>“. Aufgeklappt-Zustand und Sortierung merkt sich
    der Browser.
- **Prüfung und deaktivierte Regeln (D-308, `lernmodell.md` 9.4–9.5):**
  - Beim Öffnen holt die Seite `GET /api/regeln/pruefung`. Automatisch
    angelegte Regeln mit Befund stehen in `regel-liste-automatisch` vor allen
    anderen (die Sortierung gilt danach; die Suche filtert wie bisher),
    mit `data-inkonsistent` und dem Hinweis `regel-hinweis-<id>` (Text aus
    `hinweis`) samt Rat „Bearbeiten oder löschen“. Die Überschrift lautet
    dann „Automatisch angelegt (<Anzahl>, <n> mit Hinweis)“. Scheitert die
    Prüfung, erscheint die Liste ohne Hinweise.
  - Deaktivierte Regeln (eigene wie automatisch angelegte) stehen nicht in
    den beiden Abschnitten, sondern im aufklappbaren Bereich
    `regeln-deaktiviert` (Kopf `regeln-deaktiviert-kopf`) ganz unten mit der
    Überschrift „Deaktiviert (<Anzahl>)“ und der Liste
    `regel-liste-deaktiviert`; Vorgabe eingeklappt, der Browser merkt sich
    den Zustand; fehlt ohne deaktivierte Regeln. Zeilen ohne Griff und
    Nummer; automatisch angelegte tragen weiter `regel-automatisch-<id>`.
    Die Nummern der eigenen Regeln zählen nur die aktiven.
  - Wird eine automatisch angelegte Regel deaktiviert (Schalter oder
    Editor), lautet die Meldung „Regel deaktiviert. Solange diese Regel
    deaktiviert ist, legt Kontor für diesen Empfänger keine neue an.“ Die
    Rückfrage vor dem Löschen einer automatisch angelegten Regel sagt, dass
    Kontor sie später wieder anlegen kann, und rät zum Deaktivieren.

### 39.4 Regeleditor (`regel-dialog`)

| `data-testid` | Element |
| --- | --- |
| `regel-name`, `regel-aktiv` | Name und Aktiv-Schalter |
| `regel-modus-baukasten`, `regel-modus-ausdruck` | Reiter; Vorgabe Ausdruck, die letzte Wahl wird gemerkt |
| `regel-ausdruck` | Ausdrucksfeld (Kontext `regel`) |
| `bk-<n>-feld`, `-op`, `-wert`, `-weg`, `bk-plus`, `bk-gruppe-plus` | Baukasten |
| `regel-baukasten-ausdruck`, `regel-ausdruck-kopieren` | erzeugter Ausdruck und Kopieren |
| `regel-baukasten-hinweis` | erklärt, warum der Baukasten nicht geht |
| `regel-uebernehmen` | Bedingung und Kategorie einer anderen Regel übernehmen |
| `regel-kategorie` | Kategorie; erster Eintrag „– keine Kategorie –“ mit leerem Wert |
| `regel-tag-eingabe`, `regel-tag-hinzufuegen` | Tag wählen oder neuen Namen eingeben |
| `regel-tags` | Tags der Regel; je Tag `regel-tag-entfernen-<name>` |
| `regel-prioritaet` | unter „Weitere Einstellungen“; leer = ans Ende |
| `regel-speichern`, `regel-speichern-anwenden` | Speichern |

- Passt ein Ausdruck nicht in den Baukasten, ist der Reiter gesperrt; es
  gehen keine Teile verloren.
- Die bisherige Zeilenform („empfaenger enthaelt Bäckerei“) wird weiter
  angenommen.
- Kategorie: Bei einer neuen Regel ist die erste Kategorie vorgewählt.
  „keine Kategorie“ ist vorgewählt bei einer Regel, die nur Tags vergibt.
- Tags: Enter, Komma oder „Hinzufügen“ übernimmt die Eingabe. Ein
  vorhandener Tag wird unabhängig von der Schreibung erkannt; ein Name kommt
  nur einmal vor. Ein unbekannter Name ist als „(neu)“ gekennzeichnet.
- Neue Tags entstehen erst beim Speichern, zusammen mit der Regel in einem
  Rückgängig-Schritt. Abbrechen legt nichts an.
- Speichern ohne Kategorie und ohne Tags meldet „Die Regel braucht eine
  Kategorie oder mindestens einen Tag.“ und markiert das Kategorie-Feld.
- Leerer Name: Der Name wird vorgeschlagen aus dem ersten Text der Bedingung
  und der Kategorie, ohne Kategorie den Tags mit `#` (z. B. „AMAZON →
  Amazon“, „Einkauf → #Urlaub“). Der Vorschlag steht als Platzhalter im Feld
  und wird beim Speichern übernommen.

### 39.5 Testbereich (`regel-test`) und Fenster „Regel anwenden“

| `data-testid` | Element |
| --- | --- |
| `regel-test-konto` | Quellkonto, Vorgabe alle Konten |
| `test-zeitraum-12m`, `-jahr`, `-vorjahr`, `-alle` | Zeitraum der getesteten Buchungen (`aria-pressed`), Vorgabe 12 Monate |
| `test-zahlen` | Zählzeile mit `data-anzahl` (Treffer) und `data-tags` (Treffer, die Tags erhielten) |
| `test-status` | Zustand der Aktualisierung |
| `test-wirkung-<wirkung>`, `test-wirkung-alle` | Einschränkung auf eine Wirkung, mit `data-anzahl` |
| `test-liste` | Treffer; je Buchung `test-treffer-<id>` mit Kopfzeile `test-zeile-<id>` |
| `test-uebernehmen-<id>`, `test-warum-<id>` | „→ Bedingung“ und „Warum?“ in den Einzelheiten |
| `test-leer`, `test-alle` | Hinweis ohne Buchungen im Zeitraum und „Alle Buchungen testen“ |
| `test-nicht-erfasst` | Buchungen mit der Kategorie, die nicht treffen |
| `regel-test-anwenden` | Anwenden |

- Ein eigenes Filterfeld für die Testmenge gibt es nicht. Die Bedingung der
  Regel filtert; eingrenzen lassen sich nur Zeitraum und Quellkonto.
- Der Test läuft nach jeder erfolgreichen Prüfung der Bedingung und nach
  jeder Änderung von Kategorie, Tags, Zeitraum oder Quellkonto. `regel-test`
  trägt `data-geladen` (`ja`/`nein`) und `data-veraltet` (`ja`/`nein`).
- Die Zählzeile lautet „n Treffer in m Buchungen (Zeitraum)“.
- Ohne Bedingung zeigt der Testbereich die Buchungen des Zeitraums.
  „→ Bedingung“ übernimmt `empf == "<Empfänger>" and dir == "<Richtung>"`,
  ohne Empfänger ein Wort aus dem Verwendungszweck.
- Ist die Bedingung ungültig, bleibt das letzte gültige Ergebnis als
  veraltet gekennzeichnet stehen. Scheitert der Test aus einem anderen
  Grund, verschwindet das alte Ergebnis und die Zählzeile nennt den Grund.
- Ohne gewählte Kategorie läuft der Test und zeigt die Treffer.
- Ein Klick auf eine Trefferzeile klappt die Einzelheiten auf:
  Verwendungszweck, Kategorie vorher → nachher, die Tags, die dazukämen,
  „→ Bedingung“ und „Warum?“.
- Anwenden-Knopf: ohne Tags „Auf n Buchung(en) anwenden…“; mit Kategorie und
  Tags „Anwenden: n × Kategorie, m × Tags…“; nur mit Tags „Tags an m
  Buchung(en) vergeben…“. Er ist gesperrt, wenn sich nichts ändern würde.

**Fenster „Regel anwenden“** (Nachtrag 1): Anwenden speichert eine neue oder
geänderte Regel zuerst und öffnet dann `regel-anwenden-dialog`.

| `data-testid` | Element |
| --- | --- |
| `regel-anwenden-umfang` | „Zeitraum: …“ mit dem gewählten Zeitraum in Worten (12 Monate, dieses Jahr, Vorjahr, alle), dazu das Quellkonto, wenn eines gewählt ist |
| `regel-anwenden-kategorie` | Zahl der unkategorisierten Buchungen und Name der Kategorie; fehlt bei Regeln ohne Kategorie und wenn es keine solche Buchung gibt |
| `regel-anwenden-abweichende` | Ankreuzfeld „auch n Buchung(en) mit anderer Kategorie überschreiben“; nur wenn es solche Buchungen gibt |
| `regel-anwenden-tags` | Zahl der Buchungen, die Tags erhalten, und die Tags; nur bei Regeln mit Tags |
| `regel-anwenden-nichts` | Hinweis, dass die Regel im gewählten Umfang nichts ändert |
| `regel-anwenden-ok` | führt aus (`POST /api/regeln/{id}/anwenden`); verborgen, wenn sich nichts ändern würde |

- Das Fenster zeigt nie den Ausdruck des Zeitraums und nie leere Platzhalter
  wie „null“.
- Nach dem Anwenden meldet die Oberfläche die Zahl der geänderten Buchungen
  oder „Keine Buchung geändert.“

### 39.6 Fehlermeldungen, Ressourcen

- Lehnt der Server eine Eingabe mit `validierung` ab, zeigen Dialoge und
  Meldungen zusätzlich zu „Die Anfrage ist ungültig.“ je betroffenem Feld
  den Feldnamen und die Regel, z. B. „Name: 1–200 Zeichen (ohne
  Rand-Leerraum).“. Übergebene Werte erscheinen nie.
- Die Oberfläche lädt für Ausdrucksfeld und Editor keine Ressourcen von
  außen.

### 39.7 Tag-Dialog im Kontoblatt (ergänzt 9.2, Nachtrag 1)

Der Dialog `tag-auswahl` öffnet sich wie bisher für eine oder mehrere
Buchungen (Kontextmenü, Taste `t`, Stift in den Einzelheiten,
`mehrfach-tags`).

- Neu ist `tag-auswahl-vorhanden` (`data-geladen` `ja`/`nein`): die Tags der
  gewählten Buchungen, nach Namen sortiert. Bei mehreren Buchungen steht je
  Tag „(alle)“ oder „(n von m)“. Ohne Tags steht „Noch keine Tags.“
- Je Tag gibt es den Knopf `tag-auswahl-weg-<tag-id>`. Er entfernt den Tag
  von allen gewählten Buchungen. Das ist eine Änderung `mehrfach_tags` und
  ein Rückgängig-Schritt. Der Dialog bleibt danach offen und zeigt den neuen
  Stand.
- `tag-auswahl-name`, `tag-auswahl-hinzufuegen` und `tag-auswahl-entfernen`
  verhalten sich unverändert: Hinzufügen legt einen unbekannten Tag zuerst
  an; Entfernen eines unbekannten Namens ist ein Fehler im Dialog ohne
  Anfrage; beide schließen den Dialog nach Erfolg.
- Sind mehr als 50 der gewählten Buchungen in der Liste noch nicht geladen,
  zeigt der Dialog die Tags der übrigen nicht und sagt das. Hinzufügen und
  Entfernen wirken trotzdem auf alle gewählten Buchungen.

### 39.8 Abgelöste Festlegungen und frühere Tests

- 7.1 (Tabelle der Einzelfelder, `filter-umschalten`), 23.1
  (`filter-umschalten`; der Anfangszustand „eingeklappt“ gilt jetzt für den
  Baukasten und `filter-baukasten-umschalten`), 12.2/37.11 (Kürzel der
  Einzelfelder), 36.3 Punkt zur Zeile mit `filter-umschalten` und 36.6.4
  (zweispaltige Filterleiste) gelten nicht mehr.
- Die Seite `/regeln` (13.10) hat zusätzlich die Elemente aus 39.3 bis 39.5.
- Angepasste und entfernte frühere Tests: E-271.

## 40. Meilenstein 31: Einzelheiten, Lernmodell, Einstellungen in Bereichen, Mail-Datum, Gruppierung, Berichtswahl

Übernahme der Abschnitte 1, 3, 6, 7, 8 und 9 der Definition 3 (E-277).
Browsertests, keine `kern`; Prüfmerkmale E-286 bis E-288. Nur, was hier
genannt ist, ist Vertrag.

### 40.1 Einzelheiten und Schreibweise von Namen (D-175 bis D-177)

- Kopf der Einzelheiten mit `details-betrag` (Summe der Splits auf dem
  angezeigten Konto, `data-betrag` in Cent), Datum, Status als Marke;
  Stifte und Editoren wie 37.8. Der Verwendungszweck wird nur in der Anzeige
  gegliedert (Buchungsarten, SEPA- und ausgeschriebene Schlüssel, PayPal,
  Amazon-Bestellnummern, Referenzen aufklappbar); gespeichert, gesucht und
  gefiltert wird der Originaltext.
- **Namen in normaler Schreibweise (nur Anzeige):** Ganz groß oder ganz klein
  geschriebene Empfängernamen erscheinen in der Buchungsliste der
  Kontoansicht, im Kopf der Einzelheiten, in Suchergebnissen und in den
  Einzelbuchungen der Berichte mit großem Anfangsbuchstaben je Wort (auch
  nach `-` und `/`), kleinen Wörtern mitten im Namen klein („CAFE AM MARKT“ →
  „Cafe am Markt“), bekannte Abkürzungen und Rechtsformen in üblicher Form.
  Gemischt geschriebene Namen bleiben unverändert. REST, Auswahllisten und
  Empfängerverwaltung zeigen den Namen wie erfasst.

### 40.2 Lernmodell (D-182, D-183)

- `lernmodell-anwenden` (Seite Regeln) heißt „Vorschläge für unkategorisierte
  Buchungen“ und ruft weiter `POST /api/lernmodell/anwenden`.
- Einzelheiten einer unkategorisierten Buchung ohne Vorschlag:
  `details-einschaetzung` mit `details-einschaetzung-grund` und
  `details-einschaetzung-kandidaten`; je Kandidat des Lernmodells ab 1 %
  (`POST /api/lernmodell/vorhersage`, `sicherheit ≥ 10`) ein Eintrag
  `details-kandidat-<kategorie_id>` mit „Übernehmen“.
- Erklärung `lern-warum` (aufklappbar) bei Vorschlägen des Lernmodells und
  bei Buchungen ohne Vorschlag (`GET /api/buchungen/{id}/lernmodell`).
- Neue Route `/lernmodell` (Seite „Lernmodell“), erreichbar von der Seite
  Regeln und aus der Erklärung; **kein** Eintrag in der Navigation (37.2
  bleibt bei 16 Links).

### 40.3 Einstellungen in Bereichen (D-207, ersetzt die Gliederung von 13.2)

- Sechs Bereiche, Kennung `<name>` (E-286): `allgemein` (Design, Layout,
  Angaben zur Instanz), `bank` (Bankzugang, PIN), `mail` (Postfächer, Abruf,
  OAuth-Client-Secret), `benachrichtigungen` (Zustellung, Test, ntfy-Token),
  `sicherheit` (Anmeldung, Abmelden, Passwort, Schutz der Geheimnisse),
  `daten` (Datensicherung und Sicherungspunkte; die Tags stehen seit D-307 nur noch auf `/tags`). Der Abschnitt „Geheimnisse“ entfällt; jedes
  Geheimnis steht bei seiner Aufgabe.
- Adresse `/einstellungen?bereich=<name>`; unbekannter Wert wie ohne Angabe.
  Gezeigt wird genau ein Bereich (die übrigen sind im Dokument, aber
  `hidden`); ohne Angabe am Desktop `allgemein`, am Handy nur die Liste der
  Bereiche (Rückweg „Alle Einstellungen“). Die Einstellungen bleiben ein Tab.
- Navigation der Bereiche mit `einstellungen-status-<name>` je Bereich,
  `data-zustand` ∈ {`ok`, `offen`, `fehler`, `neutral`}.
- Suche `einstellungen-suche` über den Bereichen (Verzeichnis mit Synonymen;
  Einträge, die es in der Instanz nicht gibt, erscheinen nicht).
- „Erweitert“ (`<details>`, eingeklappt): Kunden-ID und Produkt-ID,
  Diagnoseprotokoll, OAuth-Client-Secret; offen von Anfang an, wenn darin
  etwas fehlt oder läuft (Produkt-ID leer, Diagnose eingeschaltet).
- Bankzugang in vier Schritten; Stand der PIN (`pin-status`) und
  `pin-verwerfen` im Bereich `bank` (im Mock-Modus als eigene Karte).
- Alle bisherigen `data-testid` bleiben; neu: `einstellungen-…`,
  `passwort-alt`, `passwort-neu`, `passwort-aendern`, `postfach-neu-adresse`,
  `postfach-neu-anlegen`, `mail-abrufen`. Keine Einträge je Bereich in der
  Befehlspalette.
- Zuordnung der bisherigen Elemente (E-286): `allgemein`: `einstellung-thema`,
  `layout-zuruecksetzen`, `status-modus`; `bank`: `bankzugang`, `pin-status`,
  `pin-verwerfen`; `mail`: `postfaecher`, `postfach-neu-adresse`,
  `mail-abrufen`, `geheimnis-oauth_client_secret`; `benachrichtigungen`:
  `zustellung-status`, `benachrichtigung-test`, `geheimnis-ntfy_token`;
  `sicherheit`: `abmelden`, `schutz-status`; `daten`:
  `sicherung-herunterladen`, `sicherung-datei`.

### 40.4 Datum angehängter E-Mails (D-210)

Im Abschnitt Dokumente der Einzelheiten steht bei jeder angehängten E-Mail
`dokument-datum-<id>` (Tag.Monat.Jahr in Ortszeit, `data-zeitpunkt` = voller
Zeitpunkt aus `GET /api/dokumente/{id}/mail` → `datum`); andere Dokumente und
Mails ohne lesbares Datum haben keines.

### 40.5 Gruppierung: Abschnitte und Tiefe (D-211, D-212; ergänzt 37.6)

- Ebenen Jahr → Monat → **Abschnitt** → Tag. Abschnitte je Monat fest:
  1.–7., 8.–14., 15.–21., 22. bis Monatsende; Schlüssel `JJJJ-MM-a1` …
  `JJJJ-MM-a4`, `data-ebene="abschnitt"`, Text nur der Datumsbereich mit dem
  tatsächlichen Monatsende (`08.–14.11.`, `22.–29.02.`, Halbgeviertstrich).
  Abschnitte ohne Buchung erscheinen nicht. Balken, Zahlen, Klappen, Pfeile,
  `gruppierung-zu`/`-auf` wie bei den übrigen Ebenen.
- Leiste „Keine | Jahr | Monat | Abschnitt | Tag“: `gruppierung-keine`,
  `gruppierung-jahr`, `gruppierung-monat`, `gruppierung-abschnitt`,
  `gruppierung-datum` („Tag“, volle Tiefe); genau einer `aria-pressed="true"`.
- Adresse `?gruppierung=datum&tiefe=jahr|monat|abschnitt`; ohne `tiefe` oder
  bei unbekanntem Wert volle Tiefe („Tag“, nicht in die Adresse geschrieben).
  Die gewählte Ebene ist die tiefste; die Buchungen stehen direkt darunter.
- `v g` schaltet keine → Jahr → Monat → Abschnitt → Tag → keine.
  Zugeklappte Perioden bleiben beim Wechsel der Tiefe zugeklappt.

### 40.6 Berichtswahl (D-217)

Alle Berichte unter `/berichte?art=<name>` in einem Tab (`uebersicht`,
`monat`, `vertraege`, `jahr`, `vorschau`, `vermoegen`, `kategorien`,
`empfaenger`, `geldfluss`, `qualitaet`, `tags`). Ohne `art` und mit
`art=uebersicht` die bisherige Seite (31) unverändert. `/berichte/monat`
führt zu `/berichte?art=monat`. Kein neuer Eintrag in Navigation oder
Palette.

## 41. Meilenstein 32: Oberfläche aus dem Sammelbranch `feature/sammel3`

Übernahme der Oberflächenteile der Definition 4 (E-293; fachlich
`sammel3.md`). Browsertests, keine `kern`; Lesarten E-306. Nur, was hier
genannt ist, ist Vertrag; Texte, Farben und Anordnung darüber hinaus nicht.

### 41.1 Navigation, Palette, Routen (ändert 37.2, 37.3)

- Gruppe `buchhaltung`: `navlink-tags` → `/tags` direkt nach `nav-kategorien`.
- Gruppe `auswertung`: nur noch `nav-berichte`; `navlink-statistik` entfällt.
- Gruppe `betrieb`: zusätzlich `navlink-konfiguration` → `/konfiguration`;
  die Stelle in der Gruppe ist nicht festgelegt (E-306). Auf dem Handy ist er
  nicht sichtbar (fehlt oder verborgen).
- Die übrigen Links bleiben in der Reihenfolge von 37.2 (Hilfe
  `m8.NAV_LINKS`, ohne `navlink-konfiguration`).
- Befehlspalette: `befehl-gehe-statistik` entfällt; neu `befehl-gehe-tags`
  („Gehe zu: Tags“) und `befehl-gehe-konfiguration` („Gehe zu:
  Konfiguration“), Stelle unter den „Gehe zu“-Einträgen nicht festgelegt; die
  übrigen in der Reihenfolge von 37.2.
- Routen `/tags` (`seite-tags`) und `/konfiguration` (`seite-konfiguration`)
  liefern bei direktem Aufruf die Hülle; `/statistik` → HTTP 404.

### 41.2 Empfänger (D-219, D-220, D-236/10)

- Keine Spalte und kein Feld „Standardkategorie“ mehr.
- Kontextmenü: `em-regel` („Regel erstellen…“) öffnet den Regeleditor
  (`regel-editor`, 39.3) mit dem Namen des Empfängers als Regelname und dem
  Ausdruck `empf == "<Name>"` (je Alias `or empf == "<Alias>"`).
  `em-im-konto` („Anzeigen im Konto …“): mit Buchungen auf genau einem
  Bestandskonto öffnet er `/konten/<konto-id>?empfaenger_id=<id>`; auf mehreren
  ein Untermenü mit `em-im-konto-<konto-id>` (Reihenfolge wie
  `GET /api/empfaenger/{id}/konten`); ohne Buchungen `aria-disabled="true"`.
- `empfaenger-suche` filtert die Liste über Name und Aliase,
  `empfaenger-treffer` nennt die Zahl (`data-anzahl`, Festlegung E-306).
- Je Zeile `empfaenger-menue-<id>` („⋯“) öffnet dasselbe Menü wie der
  Rechtsklick; `empfaenger-bestaetigen-<id>` bleibt.

### 41.3 Dubletten (D-222, D-236/11)

Jede Buchung eines Verdachts oder Vorschlags zeigt ihren Verwendungszweck und
je Bestandskonto `dublette-buchung-<id>-konto-<konto-id>`; er öffnet das
Kontoblatt des Kontos mit der Buchung markiert (Sprungziel `?buchung=<id>`,
26). Abweichende Angaben tragen `data-abweichung`. Knopftext „Diese behalten“
unverändert.

### 41.4 Bestätigen (D-223, ändert 37.10)

„Als <Person> bestätigen“ setzt das Tag „<Person>-Bestätigt“ (z. B. „Torsten-Bestätigt“; D-262, vorher
„B-<Person>“); `data-bestaetigt` und `data-person` nennen weiter den Namen der Person. In der Spalte Tags des
Kontoblatts stehen Bestätigungs-Tags immer hinter allen anderen Tags.

### 41.5 Kontoblatt: Spalten (D-224)

Kontextmenü der Kopfzeile: `km-spalten-wahl` mit je Spalte `km-spalte-<feld>`
(`aria-checked` = sichtbar, Festlegung E-306). Mindestens eine Spalte bleibt
sichtbar. Gemerkt im Browser je Listenart (Schlüssel `kontor.spalten.aus`);
die Zellen bleiben im Dokument, die Liste trägt `data-spalten-aus` mit den
ausgeblendeten Feldern (durch Leerzeichen oder Komma getrennt, E-306). Auf
dem Handy ohne Wirkung.

### 41.6 Kontoblatt: Summen der Auswahl, Bereichsauswahl (D-231, D-233, D-236/6)

- Sind Buchungen markiert, zeigt `auswahl-summen` `auswahl-ausgaben`,
  `auswahl-einnahmen` und `auswahl-summe`, je mit `data-betrag` (Cent, Sicht
  des Blatts, aus den geladenen Zeilen); ohne Markierung ist `auswahl-summen`
  verborgen. Einnahmen = Summe der positiven Beträge, Summe = Summe aller;
  Ausgaben = Summe der negativen Beträge (Vorzeichen frei, E-306). Handy: im
  Auswahlkopf `auswahl-kopf-summen`.
- Umschalt+Klick und Umschalt+Pfeil markieren in der **angezeigten**
  Reihenfolge (bei Gruppierung je Zeitraum); Buchungen zugeklappter Zeiträume
  gehören nicht zum Bereich.
- `gruppierung-zu`/`-auf` heißen sichtbar „Alle zu“/„Alle auf“; „Alles
  zusammenklappen“/„Alles aufklappen“ stehen als `aria-label`.

### 41.7 Tags (D-225, D-236/7–8)

Seite `/tags`: je Tag die Zahl der Buchungen, Anlegen, `tag-umbenennen-<id>`,
`tag-loeschen-<id>`. Ein Klick auf ein Tag schreibt `?tag=<id>` in die
Adresse und zeigt darunter seine Buchungen (höchstens 500, neueste zuerst)
mit Summe und „Im Konto zeigen“; es öffnet sich kein Kontoblatt. Die
Tag-Verwaltung der Einstellungen bleibt.

### 41.8 Änderungsprotokoll: Einzelheiten (D-237)

Je Zeile `aenderung-einzelheiten-<id>` öffnet `aenderung-dialog` mit
Zeitpunkt, Quelle, Aktion, Umfang, Stand und je Objekt einem Abschnitt
`ae-eintrag-<objekt>-<objekt_id>` (bei „geändert“ nur die abweichenden
Angaben mit Vorher und Nachher). Große Änderungen: zuerst 50 Abschnitte,
„Weitere anzeigen“ in Schritten von 50. Nur lesend, kein Rückgängig im Fenster.

### 41.9 Erfolgsmeldung mit „Rückgängig“ (D-234, ändert 4.3)

Die Erfolgsmeldung mit `meldung-rueckgaengig` nach eigenen Änderungen
erscheint nur, wenn unter Einstellungen → Allgemein
`einstellung-erfolgsmeldung` eingeschaltet ist (Schalter, gemerkt im Browser
unter `kontor.meldung.erfolg`). Vorgabe aus. Rückgängig über Kopfzeile,
Strg+Z und Palette bleibt; Fehlermeldungen, Hinweise und die Meldung nach
einem Rückgängig bleiben. Tests, die die Meldung erwarten, schalten sie vorher
über die Einstellung ein (Hilfe `m32.erfolgsmeldung_einschalten`, E-306).

### 41.10 Mail-Blatt und Mail-Ansicht (D-226 bis D-229, D-236/1, 5, 9)

- `mail-suche` (Adresse `suche=<text>`, Festlegung E-306) filtert über
  `GET /api/mail/nachrichten?suche=`.
- `mail-zuordnen` („Buchung zuordnen…“) öffnet den Auswahldialog;
  das Zuordnen ruft `POST /api/mail/nachrichten/{id}/buchung`.
- Das Mail-Blatt fordert immer gruppiert an; Zeilen einer Gruppe tragen
  `data-gruppe` (ID der ersten Mail) und `data-gruppe-rolle` ∈ {`kopf`,
  `folge`, `ende`}.
- Handy: keine Mail vorgewählt, die Liste steht zuerst; Antippen öffnet den
  Lesebereich, `mail-lesen-schliessen` schließt ihn. Desktop: erste Mail
  vorgewählt (37).
- Mail-Ansicht: bei Bildern fremder Server `mail-bilder-leiste` mit
  `mail-bilder-laden` und `mail-bilder-immer` (gemerkt unter
  `kontor.mail.bilder`); ohne solche Bilder keine Leiste. Leere Teile zeigen
  nie „null“.

### 41.11 Handy-Kontoblatt (D-236/4, ändert 36 und 39.2 am Handy)

Am Handy sind Filterfeld (`filter-ausdruck`), Zeitraum-Knöpfe
(`filter-schnell-<wert>`) und Gruppierung (`gruppierung-*`) eingeklappt;
`ansicht-umschalten` („Filter und Gruppierung“, `aria-expanded`) klappt sie
auf. Der Baukasten-Umschalter (`filter-baukasten-umschalten`) bleibt
sichtbar. Am Desktop ändert sich nichts. Tests am Handy klappen über
`m8.ansicht_aufklappen` auf (E-307).

### 41.12 Tabs (D-236/14)

Ab sechs offenen Tabs steht am Ende der Tab-Leiste `tab-andere-schliessen`
(„Andere schließen“): schließt alle außer dem aktiven. Bei weniger Tabs fehlt
er (oder ist verborgen).

### 41.13 Konfiguration (D-235)

Seite `/konfiguration` (`seite-konfiguration`), nur lesend, aus
`GET /api/konfiguration`; Werte mit `verborgen` erscheinen nie im Dokument.

### 41.14 Übrige Punkte des UX-Durchgangs

D-236/2, 3, 12, 13 (klebende Betragsspalte, Gruppenbalken, rote Frist,
Kachel) sind Darstellung und werden nicht geprüft.

## 43. Gesten im mobilen Kontoblatt (D-278)

Arbeitsanweisung vom 2026-11-25. Gilt nur im mobilen Layout (`data-layout="mobil"`) für Buchungszeilen; im
Desktop-Layout (auch mit Touch) ändert sich nichts. Löst 36.3.1, 36.3.2 und 36.4.1 ab.

| Geste | Wirkung |
| --- | --- |
| kurz tippen | Markiert genau diese Zeile: sie trägt `data-markiert` (sichtbar hervorgehoben), jede andere verliert es. `aria-selected` bleibt `false`, es öffnet sich nichts, `data-auswahlmodus` wird nicht `ja`. |
| Doppeltipp | Zweiter Tipp auf dieselbe Zeile innerhalb von 400 ms: öffnet die Einzelheiten (`panel-details`, 16.3). Der erste Tipp markiert sofort. Seit D-281 zählt ein Tipp dafür nur, wenn in den 500 ms davor nichts gerollt wurde, und beide Tipps liegen höchstens 24 px auseinander – schnelles Rollen mit wiederholtem Ansetzen öffnet nichts. |
| lang tippen (≥ 500 ms) | Kontextmenü als Blatt (36.5) für genau diese Zeile; es entsteht keine Auswahl. Einträge: `km-details` („Einzelheiten“), `km-auswahl` („Mehrfachauswahl“), danach die Einträge des Desktop-Kontextmenüs (8.2) in gleicher Reihenfolge. `km-auswahl` beginnt den Auswahlmodus (36.3.3) mit dieser Zeile. Seit D-282 nur, wenn in den 500 ms vor der Berührung und während ihr nichts gerollt wurde – wer die rollende Liste mit dem Finger anhält, öffnet kein Menü. |
| nach rechts wischen | Bestätigt die Buchung als die gewählte Person (wie `km-bestaetigen`), ohne Nachfrage. |
| nach links wischen | Kategorie-Auswahl (9.1) mit Suche und „Neue Kategorie“ (unverändert). |

1. **Nach dem Bestätigen** liegt drei Sekunden lang `wisch-rueckgaengig` („✓ Bestätigt … Rückgängig“) über der
   Zeile; ein Tipp darauf nimmt genau diese Bestätigung zurück, sofern seither nichts anderes geändert wurde.
   Danach bleibt `rueckgaengig-knopf`.
2. **Schon bestätigt** (Tag der Person vorhanden, Status weder `importiert` noch `vorlaeufig`): der Wisch nach
   rechts ändert nichts; `wisch-hinweis` zeigt „Schon bestätigt“ und wird nicht `data-bereit="ja"`.
3. Ohne gewählte Person erscheint der Hinweis, oben rechts die Person zu wählen. Eine importierte Buchung ohne
   Zuordnung verlangt auch hier zuerst Kategorie oder Konto (D-260).
4. **Im Auswahlmodus:** Tippen schaltet die Auswahl der Zeile um (36.3.3); lang tippen nimmt die Zeile in die
   Auswahl und öffnet das Kontextmenü der Auswahl (ohne `km-auswahl`); Wischen auf einer ausgewählten Zeile wirkt
   auf die ganze Auswahl.
5. **Aussehen der markierten Zeile (D-309):** Die Markierung färbt die Zeile nicht um. Grundton und farbiger
   Streifen des Status bleiben wie bei nicht markierten Zeilen (importiert rot, vorläufig gelb, bestätigt und
   abgeglichen ohne Tönung); die Markierung legt einen farbneutralen Schleier und einen 3 px breiten Rahmen in der
   Akzentfarbe darüber, wie die Auswahl am Desktop (D-269/D-270). Der Streifen liegt innerhalb des Rahmens.
5. `wisch-hinweis` (36.4.3): Text rechts „✓ Bestätigen“ bzw. „Schon bestätigt“, links „Kategorie …“. Seit D-283
   liegt er als Overlay **über** der gewischten Zeile (gleiche Lage und Höhe, ±1 px), auch in langen Listen mit
   gezeichnetem Ausschnitt; ebenso `wisch-rueckgaengig`. Nach dem Bestätigen (und nach „Rückgängig“ in der Zeile)
   steht die Zeile an derselben Stelle des Bildschirms wie davor.
6. Der Browser zoomt beim Doppeltipp nicht und zeigt bei langer Berührung weder Textauswahl noch eigenes Menü
   (`touch-action: pan-y`, `user-select: none` an der Zeile); senkrechtes Rollen bleibt (D-275).
7. **Auswahlmodus nur ausdrücklich (D-281):** Mobil beginnt er allein über `km-auswahl`. Sprünge zu einer Buchung
   (Gegenbuchung, Berichte, Suche, 27.2, 21) und das Abschließen des Filterausdrucks markieren das Ziel
   (`data-markiert`, Fokus), wählen es aber nicht aus (`aria-selected="false"`, kein `data-auswahlmodus="ja"`).

## 44. Ausgleichsbuchungen zusammenführen (D-280)

- Nach dem Laden der Anwendung, nach einer in der Oberfläche gestarteten Synchronisation und danach minütlich
  fragt die Oberfläche `GET /api/saldoausgleich/paare` ab (`kontostand.md` 5.3). Ist kein anderer Dialog offen,
  erscheint je Paar ein modaler Dialog `ausgleich-dialog` (Titel „Ausgleichsbuchungen zusammenführen?“) mit dem
  Kontonamen, beiden Buchungen (`ausgleich-buchung-<id>`: Datum und Betrag) und der Summe (`ausgleich-summe`,
  `data-betrag`).
- `ausgleich-zusammenfuehren` führt zusammen (über `aktion()`, mit Rückgängig); `ausgleich-getrennt` merkt die
  Entscheidung auf dem Server; `ausgleich-spaeter`, Esc oder das Schließen lassen alles stehen – dann fragt die
  Oberfläche erst nach dem nächsten Laden der Anwendung wieder. Der Fokus liegt anfangs auf `ausgleich-spaeter`.

## 45. Kontoblatt: Änderungen wirken sofort (D-289, D-290)

Im Kontoblatt zeigt die Liste die Wirkung der folgenden Aktionen, noch bevor der Server geantwortet hat:

| Aktion | sofort sichtbar |
| --- | --- |
| Vorschlag annehmen (Zeile, `a`, Kontextmenü, Einzelheiten, Mehrfachleiste) | `data-vorschlag="nein"`, Status Bestätigt (aus Importiert/Vorläufig), Tag der gewählten Person |
| Vorschlag ablehnen | `data-vorschlag="nein"`, vorherige Kategorie, Vorläufig wird Importiert |
| Kategorie setzen (`k`, Zelle, Kontextmenü, Mehrfachleiste, Einzelheiten, Ziehen, Wischen) | Kategorie, Vorschlag weg, Status Bestätigt, Tag der Person – nur bei einer Kategorie als Ziel und Buchungen mit genau einer Gegenseite |
| Status setzen (`s`, Mehrfachleiste) | Status; Bestätigt und Abgeglichen entfernen den Vorschlag |
| Als Person bestätigen / zurücknehmen (`b`, Kontextmenü, Einzelheiten, Wischen) | Tag der Person, Status Bestätigt |
| Tag hinzufügen / entfernen im Fenster `tag-auswahl` aus dem Kontoblatt | Tag in der Zeile; das Fenster schließt beim Hinzufügen und Entfernen über die Knöpfe sofort |

- Die Anfragen laufen im Hintergrund nacheinander in der Reihenfolge der Aktionen; jede bleibt ein eigener
  Rückgängig-Schritt. Neu geladen wird nach der letzten eingereihten Aktion.
- Die Seite `seite-konto` trägt `data-ausstehend`: Zahl der Aktionen, deren Anfrage samt Neuladen noch nicht
  abgeschlossen ist (`0` = das Blatt zeigt den Stand des Servers).
- Entspricht der Stand des Servers nach dem Neuladen genau dem gezeigten, werden die Zeilen nicht neu gezeichnet.
  Weicht er ab (z. B. weil ein Verdacht an anderen Buchungen entfällt), wird neu gezeichnet.
- Lehnt der Server ab, erscheint die Fehlermeldung als Meldung, und das Blatt zeigt wieder den Stand des Servers.
- Ein vorweg gezeigter neuer Tag trägt bis zur Antwort `data-tag-id="0"`.
- Nicht vorweggenommen: Umbuchung auf ein Bestandskonto, gesplittete Buchungen, Löschen, Splitten,
  Inline-Bearbeitung, „Bearbeiten…“ mit mehreren Feldern, Summen im Kopf des Blatts, die Erfolgsmeldung.

## 46. Tastenbelegung (D-292)

Ersetzt die Belegung aus 12.1 (`/`, `?`), 37.11 und den Kürzel-Absatz in 39; ergänzt 12.1a. Einzelne Tasten und
Vortasten wirken nicht in Texteingaben, Auswahlfeldern, Dialogen und Menüs. Groß- und Kleinschreibung zählt. Kein
Kürzel enthält ein Satzzeichen. Alte Folgen entfallen ohne Übergang; sie werden wie jede unbelegte Taste gemeldet.

**Regeln:** Einzelne Buchstaben sind Tätigkeiten an den markierten Zeilen, dazu überall `h` und `u`/`d`. Vortasten
führen zu Zielen: `w` wohin, `f` Filter, `v` Ansicht. Klein ist die Grundform, groß das Gegenstück oder die
Variante; bei Zeiträumen ist groß immer „letzter“. `0` setzt zurück, `x` entfernt oder schließt.

### 46.1 Überall

| Taste | Wirkung |
| --- | --- |
| Strg+K, ⌘+K, Strg+Umschalt+P | Befehlspalette |
| `h` | Tastaturhilfe `tastatur-hilfe` des angezeigten Blatts (46.7) |
| Strg+Z, ⌘+Z · Strg+Umschalt+Z, Strg+Y | Rückgängig · Wiederholen |
| Alt+1 … Alt+7 | Navigationsziele wie bisher |
| F6 / Umschalt+F6 | nächster / vorheriger Bereich |
| Esc | wie bisher |

`/` und `?` haben keine Wirkung mehr; die Suche erreicht man mit `w s`.

### 46.2 Vortaste `w` je Blatt

Die allgemeinen Ziele aus 12.1a bleiben (`n`, `t`, `s`, `←`, `→`, `z`, `x`, `1`–`9`). Dazu meldet jedes Blatt eigene
Ziele; angeboten werden nur Ziele, deren Element sichtbar ist (Hinweis, Hilfe, Befehlspalette, F6):

| Blatt | Ziele |
| --- | --- |
| Kontoblatt | `f` Filter, `a` Aktionen (`konto-kopf`), `b` Buchungsblatt, `e` Einzelheiten |
| Finanzübersicht | `b` Kontentabelle, `k` Kategorientabellen, `o` offene Zahlungen |
| Konten | `a` Aktionen, `b` Kontentabelle |
| Kategorien | `a` Aktionen, `b` Kategorienbaum |
| Tags | `a` Aktionen, `b` Tag-Liste, `e` Buchungen des Tags |
| Empfänger | `a` Aktionen, `b` Empfängerliste, `f` Suche |
| Mail | `a` Aktionen, `b` Mail-Liste, `f` Suche und Filter, `e` Lesebereich, `o` Zuordnungen der Mail |
| Was kommt noch? | `a` Aktionen, `b` Liste, `f` Suche und Filter |
| Berichte | `a` Aktionen, `b` Tabelle des Berichts |
| Regeln | `a` Aktionen, `b` Regelliste |
| Einstellungen | `b` Liste der Bereiche, `f` Einstellung suchen, `e` Inhalt des Bereichs |
| Kredit, Kredite, Protokoll, Dubletten | `a` Aktionen (falls vorhanden), `b` Liste bzw. Tilgungsplan |

`w a` setzt den Fokus auf das erste Bedienelement im Kopf der Seite; ohne Bedienelement fehlt das Ziel. `w b`
setzt ihn auf die markierte Zeile, sonst die erste Zeile, sonst das erste Bedienelement. F6 im Kontoblatt:
Navigation → Tab-Leiste → Filter → Aktionen → Buchungsblatt → Einzelheiten.

### 46.3 Markierung bewegen

| Taste | Wirkung |
| --- | --- |
| `u` / `d` | wie Pfeil auf / ab |
| `U` / `D` | wie Umschalt+Pfeil auf / ab (Bereich markieren, wo es ihn gibt) |

- Gilt in jeder Liste mit Pfeiltasten: Kontoblatt, Empfänger, Kategorienbaum, Mail-Liste, Navigation sowie
  Tabellen mit fokussierbaren Zeilen oder Links (Finanzübersicht, Konten, Tags, Was kommt noch?, Berichte).
- In diesen Tabellen bewegen auch die Pfeiltasten selbst den Fokus zur Nachbarzeile.
- Liegt der Fokus nicht im Blatt der Seite, setzt der erste Druck ihn dorthin (wie `w b`), ohne zu bewegen.
- Bei offener Vortaste `f` oder `v` gehört die Taste zur Vortaste (`f u`, `f U`).

### 46.4 Kontoblatt

Einzelne Tasten (markierte Buchungen, ohne Markierung die fokussierte): `k` Kategorie, `t` Tags, `s` Status,
`b` bestätigen, `a`/`A` Vorschlag annehmen/ablehnen, `e` Bearbeiten, `x` Splitten (genau eine), `X` als Dublette
markieren (Bedingung wie bisher), `g` Gegenbuchung (genau eine), `m`/`M` Dokument/E-Mail anhängen, `n` neue
Buchung, `p` als Sonderposten markieren bzw. zurücknehmen (D-300), `c` Kommentar (D-354, 64), `y`/`Y` verketten/aus
der Kette lösen und `f k` ohne Partner (D-377, 79). `d` ist nicht mehr die Dublette.

Vortaste `f`:

| Folge | Wirkung |
| --- | --- |
| `f a`, `f f`, `f 0` | Filterausdruck, Baukasten, alle Filter zurücksetzen |
| `f u` / `f U` | mit Unterkonten (in Kategorien: mit Unterkategorien, 53) / mit Unterkategorien (nur Bestandskonten) |
| `f t` / `f T` | `datum == heute` / `datum == gestern` |
| `f w` / `f W` | `datum in diese_woche` / `letzte_woche` |
| `f m` / `f M` | `datum in dieser_monat` / `letzter_monat` |
| `f q` / `f Q` | `datum in dieses_quartal` / `letztes_quartal` |
| `f y` / `f Y` | `datum in dieses_jahr` / `letztes_jahr` |
| `f x` | Zeitraum entfernen |
| `f o` | offen: nur Buchungen, bei denen die Bestätigung fehlt (rot und gelb), ein/aus (D-297, Abschnitt 47) |
| `f e` / `f E` | gleicher / ähnlicher Empfänger wie die markierte Buchung (genau eine) |
| `f z` / `f Z` | gleicher / ähnlicher Verwendungszweck |
| `f b` | gleicher Betrag mit Vorzeichen: `bet == <Betrag> and dir == "<Richtung>"` |
| `f B` | gleicher Betrag ohne Vorzeichen: `bet == <Betrag>` |

Ein Zeitraum ersetzt einen vorhandenen einfachen Datumsteil auf oberster Ebene; ein Betragsfilter ersetzt
vorhandene `bet`- und `dir`-Vergleiche auf oberster Ebene. Die Richtung ist `"umbuchung"`, wenn alle Splits auf
Bestandskonten liegen, sonst nach dem Vorzeichen im angezeigten Konto `"ausgabe"` bzw. `"einnahme"`. Die gleitenden
Zeiträume (letzte 7 bzw. 30 Tage) gibt es nur als Knöpfe `filter-schnell-*`.

Vortaste `v`: `v g` Gruppierung, `v k`/`v K` alle Gruppen auf-/zuklappen, `v o` Sortierspalte, `v r` Richtung,
`v s` Spaltenbreiten an den Inhalt, `v 0` Spaltenbreiten zurücksetzen, `v e` Konto-Einstellungen, `v p` Nachweis
der markierten Buchungen als PDF (nur Bestandskonten, D-303, `berichte.md` 8). Das Panel
Einzelheiten hat kein Kürzel mehr; `w e` klappt es auf.

### 46.5 Kontextmenü

Das Untermenü `km-filter` hat zusätzlich `km-filter-betrag` „gleicher Betrag“ und `km-filter-betrag-absolut`
„gleicher Betrag (ohne Vorzeichen)“, Wirkung wie `f b` / `f B`. Die Einträge zeigen ihr Kürzel; `km-dublette`
zeigt `⇧X`.

### 46.6 Unverändert

Listentasten der Buchungsliste (12.2, 7.4), Tasten im Baum, in der Tab-Leiste, im Kontextmenü, in der
Befehlspalette, in der Einstellungssuche; Hinweis `kuerzel-hinweis` nach einer Vortaste; Einträge der
Befehlspalette (jetzt nur Kürzel, die es auf dem Blatt gibt).

### 46.7 Tastaturhilfe

`tastatur-hilfe` zeigt nur, was auf dem angezeigten Blatt wirkt:

| Kennung | Inhalt |
| --- | --- |
| `tastatur-hilfe-blatt` | „Für: <Blatt>“, `data-blatt` = Name der Seite |
| `tastatur-hilfe-ueberall` | 46.1 |
| `tastatur-hilfe-bereiche` | Ziele von `w` auf diesem Blatt |
| `tastatur-hilfe-liste` | Tasten der Liste des Blatts; fehlt auf Blättern ohne Liste |
| `tastatur-hilfe-aktionen`, `-filter`, `-ansicht` | nur im Kontoblatt: die Kürzel aus 46.4 |
| `tastatur-hilfe-alle` | Ankreuzfeld „alle Blätter zeigen“; blendet `tastatur-hilfe-weitere` mit den übrigen Blättern ein |

- In einer Kategorie fehlt `f U` (`f u` gilt seit D-313 auch dort, 53).
- Kürzel, die gerade nicht wirken, sind als Zeile mit Klasse `inaktiv` und `aria-disabled="true"` grau und nennen
  den Grund: „braucht genau eine markierte Buchung“ (`x`, `g`, `f e`/`E`/`z`/`Z`/`b`/`B`), „erst oben rechts
  wählen, wer du bist“ (`b`).


## 47. Spaltenbreite und Umbruch in Tabellen (D-293)

- Text in Tabellenzellen und Karten bricht nur zwischen Wörtern (und an Bindestrichen) um, nie mitten im Wort. Eine
  Spalte ist mindestens so breit wie ihr längstes Wort. Ausgenommen sind technische Zeichenketten ohne Leerzeichen
  (Code, Adressen, Pfade, Mail-Links): sie dürfen überall umbrechen.
- Reicht der Platz für alle Spalten nicht, rollt die Tabelle waagerecht in einem eigenen Rahmen
  (`.tabelle-rahmen`); die Seite selbst rollt nicht waagerecht.
- Im mobilen Layout steht die Überschrift einer Tabelle als Karten (`caption`, z. B. „Ausgaben“ in der
  Finanzübersicht) über die ganze Breite.
- Die Tabelle der Kategorien im Lernmodell (`lern-kategorien`) erscheint im mobilen Layout als Karten.
- In Desktop-Fenstern bis 1100 px stehen die Knöpfe einer Regel unter ihrem Inhalt, und das Jahresraster der
  Berichte hat vier statt sechs Spalten.

## 48. Änderungsprotokoll neu gestaltet (D-294, ergänzt 13.9, 25.1, 41.8)

- **Kopf:** Überschrift, darunter `protokoll-stand` mit der Zahl der Änderungen (`gesamt` der Antwort), bei
  Filter mit „ · <Filtername>“. Darunter die Filter `protokoll-filter-<name>` als Schalter (`aria-pressed`):
  `alle`, `hand` (Quelle `manuell`), `bank` (`sync`, `umbuchung`), `automatik` (`regeln`, `lernmodell`,
  `vorlage`, `kredit`, `mail`), `daten` (`import`, `sicherung`), `rueckgaengig`. Ein Filter lädt die Liste neu
  mit den Quellen als wiederholtem Parameter `quelle`; Vorgabe `alle`.
- **Liste:** `protokoll-liste` gliedert die geladenen Änderungen nach Kalendertagen (Ortszeit des Browsers):
  Abschnitt `.pr-tag` mit `data-tag` = JJJJ-MM-TT, Überschrift „Heute“, „Gestern“ oder Wochentag und Datum
  (mit Jahr, wenn nicht das laufende) und der Zahl der Änderungen des Tages. Innerhalb eines Tags eine
  geordnete Liste; nur die Einträge `aenderung-<id>` sind Listenpunkte (`li`).
- **Eintrag** `aenderung-<id>` (Attribute wie bisher): Uhrzeit (`time` mit `datetime`, voller Zeitpunkt im
  Titel), Marke der Quelle (`.pr-quelle`, Farbton nach Gruppe), Beschreibung ohne den Zähler „(n Objekte)“
  als Knopf `aenderung-einzelheiten-<id>` (öffnet 41.8), darunter bei genau einem Objekt dessen Art und
  Bezeichnung, sonst der Umfang („3 Buchungen geändert, …“). Zurückgenommene Änderungen: Beschreibung
  durchgestrichen, Hinweis „zurückgenommen durch #<id>“; Änderungen der Quelle `rueckgaengig`: „nimmt Änderung
  #<id> zurück“. Rechts `aenderung-rueckgaengig-<id>` („Rückgängig“) und `aenderung-bis-<id>` („Bis hierher“,
  Bedeutung und Bestätigung wie 25.1); auf dem Desktop gedämpft, bis Zeiger oder Fokus in der Zeile sind.
- **Mit Filter gibt es kein `aenderung-bis-<id>`**: „Bis hierher“ nimmt alle neueren Änderungen zurück, auch
  ausgeblendete.
- Leere Liste: „Noch keine Änderungen.“ bzw. „Keine Änderungen in „<Filtername>“.“ `protokoll-mehr` lautet
  „Ältere laden (<n> von <gesamt> angezeigt)“.
- **Handy:** Filter in einer Zeile zum Wischen; je Eintrag oben Uhrzeit, Quelle und die beiden Knöpfe, darunter
  Beschreibung und Umfang; kein seitliches Rollen.
- **Einzelheiten (41.8):** Titel ist die Beschreibung ohne Zähler. Kopf als Kacheln Zeitpunkt, Quelle (Marke),
  Umfang (`ae-umfang`), Stand (`ae-stand`), ggf. „Macht rückgängig“, Änderung (`#<id>` und `ae-aktion`). Je Objekt
  eine Karte mit Art (farbig), Objektart, Bezeichnung (erwartete Zahlung: Händler und Beschreibung; Abstimmung:
  Konto und Stichtag) und `#<objekt_id>`. Beträge auch in `gesamt`, `guthaben`, `restschuld`; gespeicherte
  Kurzwerte lesbar („jährlich“, „vorläufig“, „Ausgabe“ …).

## 47. Kontoblatt: Filter „Bestätigung fehlt“ (D-297)

- In der Zeile mit Zeitraum und Gruppierung steht der Schalter `filter-unbestaetigt` („Bestätigung fehlt“,
  `aria-pressed`). Eingeschaltet zeigt das Blatt nur die rot und gelb getönten Buchungen: Status Importiert oder
  Vorläufig und nicht abgestimmt. Kürzel `f o`.
- Der Schalter setzt bzw. entfernt den Teil `unbestätigt` im Filterausdruck; die übrigen Teile (Zeitraum, Empfänger
  …) bleiben. Enthält der Ausdruck „oder“ oder Klammern, wird er zu `(…) and unbestätigt`; in dieser Form nimmt
  der Schalter den Teil auch wieder heraus.
- `aria-pressed="true"`, solange der angewandte Filter den Teil `unbestätigt` (auch `unbestaetigt`,
  `unbestätigt == True`) auf oberster Ebene enthält – auch wenn er von Hand eingegeben wurde.
- `unbestätigt` ist ein Wahrheitsfeld des Filterausdrucks (`ausdruecke.md`; nur im Filter, nicht in Regeln) und
  steht damit in Vervollständigung und Baukasten. Nur Rot: `status == "importiert"`, nur Gelb:
  `status == "vorlaeufig"`.


## 49. Sicherungspunkte (D-302, `sicherungspunkte.md`)

- Route `/sicherung`, Seitenname `seite-sicherung`, Titel „Sicherungspunkte“, ein Tab; erreichbar über
  Einstellungen › Daten und Sicherung (`sicherungspunkte-link`), die Befehlspalette („Gehe zu: Sicherungspunkte“),
  die Meldung „Es gibt nichts rückgängig zu machen.“ (`meldung-sicherung`) und das Ende des Änderungsprotokolls
  (`protokoll-aelter`, sichtbar, wenn alle Änderungen geladen sind).
- Kopf: `sicherung-anlegen` (Fenster `punkt-anlegen-dialog` mit `punkt-anlegen-name`, `punkt-anlegen-ok`),
  `sicherung-datei-einspielen` (Fenster `einspielen-dialog`: Datei wählen prüft im Probelauf, `sp-einspielen` nach
  Rückfrage). Kacheln `sicherung-stand` (`data-zustand` `ok`, `offen`, `fehler`; `fehler`, wenn die letzte Prüfung
  mehr als zwei Stunden vor der Serveruhr liegt) und `sicherung-speicher` (`sicherung-gesamt` mit `data-bytes`,
  Balken und Legende je Stufe, Hinweis „nur auf diesem Server“).
- Zeitleiste `sicherung-liste`: Tage der letzten 30 Tage (nach der Uhr des Servers), ältere Monate eingeklappt
  (`details`). Je Punkt `punkt-<kennung>` mit Uhrzeit, Marken (`data-marke`; „Stündlich“ nur ohne weitere Marke),
  Name bzw. Zusammenfassung der Änderungen (`punkt-oeffnen-<kennung>`), Größe (`punkt-groesse-<kennung>`),
  „geprüft“, „angeheftet“, „entspricht dem aktuellen Stand“, „vorwärts“, „verlassener Verlauf“ und dem Link
  `punkt-laden-<kennung>`. Zwischen Punkten eines Tages mit mehr als einer Stunde Abstand „HH:MM–HH:MM unverändert“.
  Pfeiltasten wechseln zwischen den Punkten. D-307: Prüfungen ohne Änderung erscheinen als Zeile `.sp-pruefung`
  („HH:MM geprüft – keine Änderung“, aufeinanderfolgende zusammengefasst mit Anzahl, `data-anzahl`); sie ersetzen die
  frühere Lückenangabe. Die Kachel `sicherung-stand` nennt „Zuletzt geprüft … – keine Änderung“. Der Stand des
  Einstellungsbereichs `daten` nennt die letzte Sicherung bzw. „Stündliche Sicherung läuft nicht“ (`fehler`, älter als
  zwei Stunden) oder „noch nicht gelaufen“ (`offen`).
- Fenster `punkt-dialog`: `punkt-wirkung` (Unterschied zum aktuellen Stand, `data-gleich`), `punkt-angaben`,
  `punkt-chronik`, `punkt-name` mit `punkt-benennen`, `punkt-wechseln` (inaktiv bei gleichem Stand; Rückfrage
  `bestaetigen-dialog`, dann über `aktion()`), `punkt-herunterladen`, `punkt-anheften`.
- D-314: Das Fenster öffnet sofort mit den Angaben aus der Liste. `punkt-wirkung` trägt `data-geladen="nein"` und
  „Unterschied zum aktuellen Stand wird ermittelt …“ (beim aktuellen Punkt gleich „Entspricht dem aktuellen Stand.“),
  bis der Vergleich vorliegt; dann `data-geladen="ja"` und `data-gleich`. `punkt-wechseln` bleibt bis dahin inaktiv.
  `punkt-chronik` trägt ebenso `data-geladen`.

## 50. Buchung teilen (Feature `buchung-teilen`, D-304)

- Das Kontextmenü jeder Buchungszeile der Kontoansicht (Konto und Kategorie, Desktop und mobil) hat direkt vor
  „Löschen…“ (`km-loeschen`) den Eintrag `km-teilen` „Teilen…“, aktiv bei genau einer gewählten Buchung. Keine Taste.
- Kurztext (D-306, ersetzt die frühere Form aus D-304), gesetzt mit der Auszeichnung von WhatsApp, Zeilen getrennt
  durch Zeilenumbruch:
  1. `*<Empfänger>*` (ohne Empfänger `*Buchung*`),
  2. `*<Betrag>* · <Art>`: Betrag wie in der Liste mit Vorzeichen „−“ (U+2212) oder „+“ und geschütztem Leerzeichen
     vor „€“; Art „Ausgabe“, „Einnahme“ oder „Umbuchung“ (Buchung ohne Kategorie und ohne Gegensplit auf eine
     Kategorie),
  3. Leerzeile, dann je eine Zeile mit Symbol und Beschriftung (D-310) „📅 Datum: <Wochentag>, TT.MM.JJJJ“
     (Wochentag zweibuchstabig), „🏦 Konto: <Konto>“, „🏷️ Kategorie: <Text der Spalte Kategorie>“ (mehrere
     Gegensplits: „Gesplittet (n)“; fehlt ohne Text) und „🔖 Tags: <Tags>“
     (durch Komma getrennt; fehlt ohne Tags),
  4. Leerzeile und „> <Verwendungszweck>“: nur der lesbare Teil wie in den Einzelheiten (D-175, ohne SEPA-Kennungen,
     Referenzen, Karte), Teile durch „ · “ getrennt, Leerraum zusammengefasst, über 140 Zeichen gekürzt mit „…“; fehlt,
     wenn er leer ist oder nur den Empfänger wiederholt (ohne Rücksicht auf Groß-/Kleinschreibung),
  5. Leerzeile und allein in der letzten Zeile der Link `<Ursprung>/konten/<id der angezeigten Ansicht>?buchung=<id>`
     (Sprungziel D-118: öffnet die Ansicht mit markierter Buchung).
- Konto und Betrag: in der Ansicht eines Bestandskontos dessen Name und der Betrag der Liste; in einer
  Kategorieansicht die Bestandskonten der Buchung (Pfade, durch Komma getrennt) und die Summe ihrer Splits. Ohne
  Bestandskonto gilt die angezeigte Ansicht.
- Texte aus dem Buchbestand lösen keine Auszeichnung aus: „*“, „_“, „~“ und „`“ darin werden durch „∗“ (U+2217),
  „ˍ“ (U+02CD), „∼“ (U+223C) und „ˋ“ (U+02CB) ersetzt. Kein Bild; der Link bleibt klickbar.
- Weitergabe: `navigator.share({text})` (Teilen-Auswahl des Geräts, z. B. WhatsApp); Abbrechen dort ohne Meldung.
  Ohne diese Funktion oder bei einem anderen Fehler `navigator.clipboard.writeText` mit der Meldung „Kurztext und
  Link in die Zwischenablage kopiert.“; geht auch das nicht, zeigt `teilen-dialog` den Text in `teilen-text`
  (markiert) mit `teilen-schliessen`.

## 51. Kategorienseite neu gestaltet (Feature `kategorien-uebersicht`, D-311, ergänzt 13.1)

Der Kategorienbaum der Seite `/kategorien` zeigt je Kategorie Beträge; Verwaltung und Bedienung aus 13.1, 10, 8.2, 29.2
und 29.3 bleiben (Rollen, `kategorie-<id>`, Mehrfachauswahl, Ziehen, Kontextmenü, F2, Enter/Doppelklick öffnet das
Kontoblatt). Im Seitenbereich der Kontoansicht (`panel-kategorien`) bleibt der Baum unverändert.

- **Kopf:** `kategorie-anlegen` (Hauptknopf).
- **Leiste** `kategorien-leiste`: Suchfeld `kategorien-suche`; Zeitraum `kategorien-zeitraum` (`role="radiogroup"`,
  Knöpfe `kategorien-zeitraum-<wert>` mit `role="radio"`/`aria-checked`; Werte `monat`, `vormonat`, `30tage` (D-315),
  `12monate` (Vorgabe), `jahr`, `vorjahr`, `gesamt`, in dieser Reihenfolge, beschriftet „Dieser Monat“, „Letzter
  Monat“, „30 Tage“, „12 Monate“, „Dieses Jahr“, „Letztes Jahr“, „Gesamt“; Pfeiltasten wechseln). Der Zeitraum steht in der Adresse als `?zeitraum=<wert>` (ohne bei
  der Vorgabe). Sortierung `kategorien-sortierung` (`-name` „A–Z“, Vorgabe; `-betrag` absteigend nach Summe, je
  Geschwisterebene; im Browser-Speicher). `kategorien-aufklappen`/`kategorien-zuklappen` klappen alle Einträge.
- **Kennzahlen** `kategorien-kennzahlen`: Kacheln `kategorien-kachel-ausgaben`, `-einnahmen` (Summe im Zeitraum),
  `-saldo` („Überschuss“ = Einnahmen − Ausgaben) und den Link `kategorien-unkategorisiert` auf das Kontoblatt
  „Unkategorisiert“ mit der Zahl der Buchungen ohne Kategorie im Zeitraum (hervorgehoben, wenn es welche gibt).
- **Baum** (Klasse `baum-uebersicht`): Ausgaben und Einnahmen als zwei Karten nebeneinander (schmal untereinander).
  Gruppenkopf `kategorien-gruppe-<art>` mit Zahl der Kategorien und Summe `kategorien-summe-<art>` (`data-betrag`).
  Je Eintrag: Farbpunkt (ein Ton je Wurzelkategorie, Unterkategorien erben ihn), Name, Zahl der Buchungen, Verlauf (kleine
  Linie, D-320: Summe kumuliert über den gewählten Zeitraum, beginnt bei 0, endet mit der Summe; Tooltip mit dem Stand
  je Abschnitt, wo er sich ändert), Balken (größte Wurzelkategorie der Gruppe = voll), Summe `kategorie-summe-<id>`
  (`data-betrag`, einschließlich Unterkategorien, Ausgaben und Einnahmen positiv; ohne Buchungen blass) und die Knöpfe
  `kategorie-oeffnen-<id>` (Kontoblatt) und `kategorie-menue-<id>` (Kontextmenü wie 8.2/29.3). Die Knöpfe sind am
  Desktop beim Überfahren, im Fokus und bei markierten Einträgen sichtbar, am Handy immer; sie haben `tabindex="-1"`
  (der Baum behält seinen einen Tab-Halt). Der Titel einer Zeile nennt Zahl der Buchungen, Anteil an der Gruppe und
  den Tag der letzten Buchung.
- **Suche:** zeigt Einträge, deren Name den Text enthält (ohne Groß-/Kleinschreibung), mit ihren Vorfahren und
  Unterkategorien, alles aufgeklappt; der Treffer ist mit `<mark>` hervorgehoben. ↓ springt in den Baum, Enter öffnet
  den ersten Treffer, Esc leert das Feld. Ohne Treffer: `kategorien-keine-treffer` mit `kategorien-treffer-anlegen`
  (Dialog `konto-dialog`, Name vorbelegt).
- **Leer:** Ohne Kategorien `kategorien-leer` mit Erklärung und `kategorien-leer-anlegen`.
- **Handy:** eine Spalte, ohne Verlauf, Balken und Zahl der Buchungen; Zeilen 44 px; kein waagrechtes Scrollen.
- Bereich `w f` springt in die Suche (D-292); `w b` in den Baum.

### 51.1 Nachweis im Kontoblatt einer Kategorie (ergänzt `berichte.md` 8, 46)

Im Kontoblatt einer Kategorie (Art `aufwand`/`ertrag`, nicht „Unkategorisiert“) gibt es `v p` und `km-nachweis` wie
im Kontoblatt eines Bankkontos. Seit D-316 ohne Dialog: die Datei wird direkt heruntergeladen.
## 52. Kontotyp, Kontoinhaber und Vorzeichen bei Kreditkonten (Feature `konto-typ-inhaber`, D-312)

- **Kontoeinstellungen** (`konto-einstellungen`, Kontextmenü „Einstellungen…“ und `konto-einstellungen-oeffnen` im
  Kontoblatt): bei Bestandskonten zusätzlich die Auswahl `einstellungen-art` „Kontotyp“ (Girokonto, Sparkonto,
  Kreditkonto) mit Hinweis zum Vorzeichen und die Gruppe `einstellungen-inhaber` „Kontoinhaber (optional)“ mit
  `einstellungen-inhaber-vorname` und `einstellungen-inhaber-nachname`. Gespeichert wird nur, was sich geändert hat;
  beide Felder leer entfernen den Inhaber. Der Dialog zeigt immer den aktuellen Stand des Kontos.
- **Kontoblatt eines Kreditkontos:** Beträge der Liste (`data-feld="betrag"`, auch `data-betrag`), Summe
  (`buchungsliste-summe`), Eingang/Ausgang/Summe der Perioden, Summen der Auswahl und der Betrag im Kopf der
  Einzelheiten erscheinen mit umgedrehtem Vorzeichen; eine Abbuchung ist positiv. Die Sortierung nach Betrag folgt der
  Anzeige. Wer den Betrag an Ort und Stelle bearbeitet, gibt ihn wie angezeigt ein; gespeichert wird umgedreht.
  Filter „gleicher Betrag“ und Teilen bestimmen die Richtung (Ausgabe/Einnahme) nach dem gespeicherten Vorzeichen.
  Der Dialog der Buchungssätze (`split-dialog`) zeigt die Splits wie gespeichert.
- **Zwei Betragsspalten** (seit D-318): In der breiten Liste eines Kreditkontos ist die Spalte Betrag wie bei GnuCash
  in „Tilgung“ (angezeigter Betrag negativ, mindert die Schulden; seit D-319, vorher „Zahlung“) und „Belastung“
  (positiv, erhöht sie) geteilt, beide ohne Vorzeichen, mit Tooltip am Kopf (`[data-teil="tilgung"]`, `[data-teil="belastung"]` in der Zelle `data-feld="betrag"`, die andere
  leer). `data-betrag` bleibt der angezeigte Betrag; die Liste trägt `data-zwei-betraege="ja|nein"`. Der Spaltenkopf
  `spalte-betrag` zeigt beide Wörter und sortiert nach Betrag. Breite, Ausblenden und Bearbeiten an Ort und Stelle
  gelten für die Spalte als Ganzes (Spaltenbreiten der Kreditkonten getrennt gemerkt, Liste `kredit`). Die mobile
  Liste bleibt bei einem Betrag mit Vorzeichen.
- **Kontenliste** (`/konten`, `kontenbaum`): neue Spalte „Inhaber“ (`data-feld="inhaber"`, „Vorname Nachname“) vor
  „Saldo“; der Saldo eines Kreditkontos erscheint umgedreht (Schulden positiv), `data-betrag` bleibt der gespeicherte
  Wert. Die Abstimmung (`abstimmung-dialog`) erwartet und zeigt den Saldo eines Kreditkontos ebenso umgedreht.
- **Finanzübersicht** (seit D-332, ersetzt D-317): der Saldo eines Kreditkontos erscheint wie gespeichert und so,
  wie er in die Summe der Bestandskonten (`uebersicht-summe`) eingeht, also Schulden negativ. Kontenliste,
  Kontoblatt und Abstimmung zeigen ihn weiter umgedreht (Schulden positiv).
- **Änderungsprotokoll:** Feld `inhaber` heißt „Kontoinhaber“ und erscheint als „Vorname Nachname“.

## 53. Unterkonten im Konto- und Kategorieblatt einblenden (Feature `unterkonten-einblenden`, D-313, ergänzt 22.2)

1. Im Kopf des Kontoblatts steht vor „Buchung erfassen“ der Umschaltknopf `unterkonten-schalter` mit
   `aria-pressed`. Beschriftung „mit Unterkonten“ im Blatt eines Bestandskontos, „mit Unterkategorien“ im Blatt
   einer Kategorie (ebenso das Kontrollkästchen `filter-unterkonten`). Sichtbar, wenn das Konto Unterkonten hat
   oder der Filter `unterkonten=true` gesetzt ist.
2. Der Knopf, das Kontrollkästchen `filter-unterkonten` und das Kürzel `f u` setzen denselben Filter
   `unterkonten=true` (`datenmodell.md` 16.1) und zeigen denselben Zustand; er steht in der Adresse. Die Seite trägt
   `data-unterkonten="ja|nein"`. Ohne Unterkonten meldet `f u` einen Hinweis und ändert nichts.
3. Mit gesetztem Filter trägt jede Zeile, deren Buchung einen Split auf einem (auch indirekten) Unterkonto des
   Kontos der Ansicht hat, im Empfänger vor dem Namen die Marke `herkunft`: Text = Pfad des Unterkontos ab dem Konto
   der Ansicht (ohne dieses, Trenner „ › “), bei mehreren Unterkonten alle durch „, “ getrennt; `data-konto-ids` =
   deren IDs durch Leerzeichen; Tooltip „aus <voller Pfad>“. Buchungen nur auf dem Konto selbst tragen keine Marke.
   Ohne Filter gibt es keine Marke. Gilt auch im mobilen Layout.

## 54. Spalte „Summe“ im Kontoblatt (Feature `laufende-summe`, D-322, ergänzt 7.2)

1. Jedes Kontoblatt (Bestandskonto und Kategorie) hat nach „Betrag“ die Spalte „Summe“ (`data-feld="saldo"`, Kopf
   mit `spalte-trenner-saldo`, nicht sortierbar, nicht bearbeitbar): der Stand nach dieser Buchung, also die Summe
   aller Buchungen des Kontos bis einschließlich dieser (`salden` aus `GET /api/buchungen`, `berichte`/openapi
   `Buchungsseite`). `data-betrag` trägt den angezeigten Wert.
2. Unabhängig von allen Filtern, Seite, Gruppierung und Sortierung; nur „mit Unterkonten“ ändert die Kontenmenge.
   In der nach Datum sortierten Liste springt die Summe von Zeile zu Zeile genau um den Betrag.
3. Kreditkonto: umgedreht wie der Betrag (D-312). Spaltenbreite, Ausblenden und „an den Inhalt anpassen“ wie bei den
   übrigen Spalten. Am rechten Rand kleben „Betrag“ und „Summe“ (in dieser Reihenfolge).
4. Mobil (kompakte Liste) ist die Spalte ausgeblendet.

## 55. Personen aus der Konfiguration (Feature `benutzer`, D-324, ersetzt 37.1 und ergänzt 37.10, 41.4)

1. Die Personen des Haushalts sind nicht mehr fest „Torsten“ und „Tina“, sondern stehen in `KONTOR_BENUTZER`
   (`python-api.md` 24). Die Oberfläche liest sie beim Start über `GET /api/benutzer`, vor der ersten Seite.
2. **Gemerkte Person:** `localStorage["kontor.person"]` gilt nur, wenn der Wert genau einer der Namen ist (Groß- und
   Kleinschreibung zählen); jeder andere Wert gilt als „keine Person“.
3. **Mehrere Personen:** wie 37.1. `person-dialog` zeigt je Person einen Knopf in der Reihenfolge der Konfiguration,
   `data-testid` `person-<name in Kleinbuchstaben>`; Pflichtdialog ohne Abbrechen, Wechseln über `person-knopf` mit
   `person-abbrechen`.
4. **Genau eine Person:** Sie gilt ohne Rückfrage (kein Pflichtdialog, unabhängig vom Browser-Speicher).
   `person-knopf` zeigt ihren Namen, ist deaktiviert (kein Wechseln), `aria-label` „Angemeldet als <Name>.“.
5. **Keine Personen** (Variable leer oder fehlend): kein `person-knopf`, kein `person-dialog`. Bestätigen mit Namen
   entfällt: kein `km-bestaetigen`, `em-bestaetigen`; das Kürzel `b` fehlt in Hilfe und Palette und meldet beim
   Drücken „Bestätigen mit Namen ist nicht eingerichtet …“; die Detailansicht zeigt keine Zeile
   `buchung-bestaetigung`; auf `/empfaenger` sind `empfaenger-bestaetigen`, `empfaenger-bestaetigen-<id>` und die
   Spalte „Bestätigt“ ausgeblendet (`empfaenger-liste` mit `data-personen="keine"`).
6. **Bestätigungs-Tags** heißen weiter „<Name>-Bestätigt“ (41.4). Als Bestätigung (Sortierung hinter den übrigen Tags,
   `data-person`, `data-bestaetigt`) gelten nur Tags der konfigurierten Namen; Tags früherer Personen bleiben als
   gewöhnliche Tags stehen.
7. **Farben:** Personen-Tags und `person-knopf` tragen `data-farbe` = Platz der Person in der Liste modulo 8
   (`0` … `7`); jede der acht Farben hat eine Fassung für hell und dunkel.

## 56. Mehrere Buchungen splitten, Vorzeichen umkehren (Feature `split-mehrfach`, D-329, D-330, ergänzt 9.3, 11)

### 56.1 Splitten mehrerer Buchungen

- `km-splitten`, die Taste `x` und neu `mehrfach-splitten` in der Auswahlleiste („Splitten…“) wirken auf alle
  markierten Buchungen. Bei genau einer bleibt alles wie in 9.3. Bei mehreren ist `km-splitten` nur aktiv, wenn
  jede genau einen Split im Konto der Ansicht hat (mit „Unterkonten“ samt Nachfahren; Bestandskonto oder Kategorie,
  D-333), alle diesen mit gleichem Betrag und keine gesperrt ist;
  sonst öffnet Taste bzw. Knopf keinen Dialog, sondern einen Hinweis mit dem Grund.
- Der `split-dialog` heißt dann „n Buchungen splitten“, zeigt `split-mehrfach` (Anzahl und gemeinsamer Betrag)
  und ist mit den Splits der fokussierten Buchung (sonst der ersten markierten) vorbelegt. Sind die Buchungen
  bisher unterschiedlich aufgeteilt, erscheint `split-mehrfach-hinweis`.
- Die Zeile des Kontos der Ansicht ist fest: `split-konto-<i>` zeigt dessen Pfad (mit Unterkonten „Konto der
  jeweiligen Buchung“), Konto, Betrag und
  Memo sind gesperrt, `split-ausgleichen-<i>` und `split-entfernen-<i>` fehlen. Alle übrigen Zeilen, „Split
  hinzufügen“, „Split Ausgleichen“ und „Split-Vorlage“ wie in 9.3.
- „Diesen Split zur Vorlage machen“ erscheint nur, wenn alle markierten Buchungen denselben Empfänger haben.
- `split-speichern` sendet `POST /api/buchungen/mehrfach/splits` mit den markierten Buchungen, den nicht festen
  Zeilen als `teile` sowie `konto_id` und `unterkonten` der Ansicht. Danach werden importierte und vorläufige Buchungen wie in D-272 für die Person bestätigt
  (nicht, wenn ein Teil auf „Unkategorisiert“ bleibt). Ein Strg+Z nimmt den Split zurück.

### 56.2 Vorzeichen umkehren

- `km-vorzeichen` „Vorzeichen umkehren“ steht im Kontextmenü wie `km-verschieben` nur mit gehaltener Alt-Taste
  (Alt+Rechtsklick, Alt+Umschalt+F10, Alt+Kontextmenütaste), mobil immer; anders als `km-verschieben` auch in der
  Kategorie-Ansicht. Er wirkt auf alle markierten Buchungen, ohne Rückfrage, sofort im Blatt (D-289) und sendet
  `POST /api/buchungen/mehrfach/vorzeichen`. Erfolgsmeldung „Vorzeichen umgekehrt.“ bzw. „Vorzeichen von n
  Buchungen umgekehrt.“

## 57. Split-Dialog: Kategorien filtern, Konten getrennt (D-334, ergänzt 9.3)

- `split-konto-<i>` gliedert die Auswahl in die Gruppen (`<optgroup label>`) „Kategorien“ (Ausgaben, Einnahmen),
  „Konten“ (Giro-, Spar-, Kreditkonten) und „Sonstige“ (übrige Konten), jeweils in Baumfolge; leere Gruppen fehlen.
- Über jeder nicht festen Auswahl steht das Filterfeld `split-filter-<i>`. Es zeigt nur Konten, deren Pfad alle
  eingegebenen Wörter enthält (ohne Groß-/Kleinschreibung und Umlaute, wie die Kategorieauswahl 9.4). Ist die
  bisherige Wahl herausgefiltert, wird der erste Treffer gewählt; ohne Treffer bleibt sie, mit „– keine Treffer –“.
- Im Filterfeld wählen ↑/↓ unter den Treffern (umlaufend), Enter springt zu `split-betrag-<i>`.

## 58. Betrag ändern, Rechnungen als Eingabe (D-335, ergänzt 5, 9.3, 37.8)

### 58.1 Rechnungen statt Zahlen

Jedes Eingabefeld für einen Betrag in Euro (Split-Dialog, Betrag in den Einzelheiten, Erfassen, Filter- und
Mehrfachdialoge) nimmt außer einer Zahl auch eine Rechnung:
- Zahlen mit Dezimalkomma und Tausenderpunkten wie bisher (`1.234,56`); neu auch Dezimalpunkt (`12.5`), wenn er keine
  Tausendergruppe bildet (`1.234` bleibt 1 234 €).
- `+ - * /` (auch `× ÷ : −`), Klammern, Vorzeichen, Punkt vor Strich, Leerzeichen.
- Exakt gerechnet, das Ergebnis auf ganze Cent gerundet (halbe Cent vom Nullpunkt weg). Syntaxfehler und Division
  durch 0 sind ungültig (`aria-invalid="true"`, keine Anfrage).
- Im Split-Dialog ersetzt beim Verlassen des Feldes das Ergebnis die Rechnung.

### 58.2 Betrag in den Einzelheiten

- Neben `details-betrag` steht `stift-betrag` „Betrag bearbeiten“. Er ist deaktiviert bei gesperrten Buchungen und
  wenn die Buchung keinen oder mehrere Splits im Konto der Ansicht hat (mit Unterkonten samt Nachfahren).
- Der Stift ersetzt den Betrag durch den Editor `inline-editor` (`data-feld="betrag"`, angezeigter Betrag, Text
  markiert). Enter übernimmt, Esc und Verlassen brechen ab; unveränderter Wert → keine Anfrage.
- **Zwei Splits:** `PUT /api/buchungen/{id}/splits`; der Split im Konto der Ansicht bekommt den neuen Betrag, der andere
  das Gegenstück (beim Kreditkonto zurückgerechnet, D-312). Erfolgsmeldung „Betrag geändert.“
- **Mehr Splits:** Der Split-Dialog öffnet mit dem neuen Betrag im Split des Kontos der Ansicht und dem Hinweis
  `split-betrag-hinweis`; die übrigen Teile passt man dort an, gespeichert wird erst mit `split-speichern`.

## 59. Split-Dialog: ein Kontofeld je Zeile (D-336, ersetzt 57)

- Über den Zeilen stehen die Spaltenköpfe „Kategorie / Konto“, „Betrag €“, „Notiz“ (im schmalen Dialog ausgeblendet).
- `split-konto-<i>` ist ein Eingabefeld (`role="combobox"`). Es zeigt den Pfad des gewählten Kontos; die ID steht in
  `data-konto-id` (leer ohne Wahl). Platzhalter „Kategorie oder Konto…“.
- Klick, Tippen oder ↓ öffnen darunter die Liste `split-konto-liste-<i>` (`role="listbox"`) mit den Gruppen
  „Kategorien“ (Ausgaben, Einnahmen), „Konten“ (Giro-, Spar-, Kreditkonten) und „Sonstige“, je in Baumfolge; leere
  Gruppen fehlen. Fokus allein öffnet sie nicht. Einträge `split-option-<id>`.
- Tippen filtert (alle Wörter im Pfad, ohne Groß-/Kleinschreibung und Umlaute wie 9.4); markiert ist der erste
  Treffer, ohne Treffer „Keine Treffer“. ↑/↓ markieren umlaufend, Enter oder Klick wählen; Enter springt danach zu
  `split-betrag-<i>`. Esc schließt nur die Liste und stellt die bisherige Wahl wieder her; Verlassen ebenso.
- Feste Zeilen (D-329) zeigen ein gesperrtes Feld mit dem Kontonamen.
- `split-ausgleichen-<i>` heißt „Ausgleichen“, `split-entfernen-<i>` ist „✕“ (Beschriftung für Vorleser unverändert).
- Schmaler Dialog (unter 36rem, auch am Handy): Kontofeld über die ganze Breite, darunter Betrag, Notiz und Knöpfe;
  die Liste erscheint direkt unter dem Kontofeld.

## 60. Berichte „Einnahmen und Ausgaben“ und „Kontostand“ (D-338, ersetzt 13.6, ändert 25.7 und 31)

Die frühere Seite `/berichte` ohne `art` (Kontostandsverlauf, Einnahmen/Ausgaben auf Knopfdruck, Export) entfällt.
`/berichte` und `/berichte?art=uebersicht` zeigen den Bericht „Einnahmen und Ausgaben“; der Kontostandsverlauf ist die
eigene Berichtsart `kontostand` (Leiste `bericht-art-kontostand` zwischen Geldfluss und Vorschau). Beide nutzen das
Gerüst der übrigen Berichte (`mb-stand`, `mb-kacheln`, Konten über `mb-konten`, Zustand in der Adresse, Laden bei jeder
Änderung, kein Berechnen-Knopf). Die Überschrift `h1` ist der Name des Berichts („Einnahmen und Ausgaben“, „Kontostand“);
der Fenstertitel auf `/berichte` ohne `art` bleibt „Berichte“. Entfallen: `bericht-konten`, `bericht-ea-aufklappen-<i>`, `bericht-ea-details-<i>`,
`bericht-ea-buchung-…`, `bericht-ea-zoom-hinweis`.

### 60.1 Zeitraum (beide Berichte)

- Adresse: `zeitraum=<vorgabe>` (`berichte.md` 3a; Vorgabe `12monate`, dann ohne Parameter) oder `von`/`bis` (eigener
  Zeitraum); dazu `intervall` (`woche`, `monat`, `jahr`, `tag`; ohne = `auto`) und `konto` (mehrfach).
- `bericht-zeitraum` (`<select>`): die sieben Vorgaben und `eigen` („Eigener Zeitraum …“); bei `eigen` die Datumsfelder
  `bericht-von`/`bericht-bis` (wirken bei `change`, nur mit `von ≤ bis`).
- `bericht-zurueck`/`bericht-vor`: gleich langer Zeitraum davor/danach (ganze Monate nach Monaten, sonst Tage), danach
  eigener Zeitraum; bei `gesamt` beide gesperrt, `bericht-vor` auch, wenn der Zeitraum heute oder später endet.
- `bericht-intervall` (Knopfgruppe, `bericht-intervall-auto|woche|monat|jahr`, `aria-pressed`) in der Karte „Verlauf“.

### 60.2 Einnahmen und Ausgaben (`art=uebersicht`)

- Anfrage `GET /api/berichte/einnahmen-ausgaben` mit `vergleich=ja`, `intervall=auto` ohne eigene Wahl, Sonderposten
  wie D-300. Ohne Kontenwahl alle Buchungen („Alle Konten“).
- Kacheln mit `data-betrag`: `ea-kachel-einnahmen`, `ea-kachel-ausgaben` (positiv), `ea-kachel-saldo`; dazu
  `ea-delta-einnahmen`/`ea-delta-ausgaben` („▲ n % mehr als im Vorzeitraum“, „▼ … weniger …“, „● wie im
  Vorzeitraum“; Prozent ganzzahlig gerundet bei positiver Basis, sonst Betrag; Klasse `mb-mehr` bei mehr Ausgaben bzw.
  weniger Einnahmen, sonst `mb-weniger`). `ea-kachel-offen` nur, wenn im Zeitraum oder Vorzeitraum etwas nicht
  kategorisiert ist, mit `ea-offen-link` zum Konto „Unkategorisiert“.
- Karte `ea-verlauf`: `bericht-ea-diagramm` (`role="img"`, `data-perioden`) bei mehr als einer Periode, sonst
  `ea-verlauf-leer`; Einnahmen als Balken nach oben, Ausgaben nach unten, Linie „Übrig“. Klick auf eine Periode setzt
  deren `von`/`bis` (Intervall wieder automatisch).
- Karten `ea-ausgaben` und `ea-einnahmen` mit `ea-ausgaben-tabelle`/`ea-einnahmen-tabelle`: je Kategorie eine Zeile
  `<tabelle>-<id>` (`data-betrag` positiv, Oberkategorie einschließlich Unterkategorien gleicher Art), je Ebene nach
  Betrag absteigend; Spalten Betrag, Anteil an der Summe der Hauptkategorien, Veränderung zum Vorzeitraum. Unterkategorien
  zunächst ausgeblendet, `<tabelle>-auf-<id>` (`aria-expanded`) blendet die direkten ein; bei höchstens zwei
  Hauptkategorien sind sie aufgeklappt. Klick oder Enter auf eine Zeile öffnet `mb-buchungen-dialog` mit den Buchungen
  der Kategorie samt Unterkategorien im Zeitraum, gefiltert wie der Bericht; `mb-dialog-summe` = Zeilenbetrag.
- `ea-zahlen` (`<details>`, zu): Tabelle `bericht-ea-tabelle`, Zeilen `bericht-ea-zeile-<i>` mit `data-betrag` für
  Einnahmen, −Ausgaben, Übrig und Fußzeile „Zusammen“; Klick öffnet die Periode wie im Diagramm.
- `bericht-export` (Menü im Kopf): `export-csv`/`export-pdf` mit `von`/`bis` des Berichts und `konto_id`, wenn genau
  ein Konto gewählt ist.

### 60.3 Kontostand (`art=kontostand`)

- Anfrage `GET /api/berichte/kontostand`; ohne Kontenwahl die Bestandskonten außer Kreditkonten (gibt es nur
  Kreditkonten, alle). `mb-konten` hakt die Konten der Antwort an.
- Kacheln `ks-kachel-ende`, `ks-kachel-veraenderung`, `ks-kachel-hoch`, `ks-kachel-tief` über die Summe der Konten.
- `bericht-diagramm` (`data-reihen`), Tabelle `bericht-tabelle` mit `bericht-zeile-<stichtag>` wie bisher, bei mehr als
  einem Konto zusätzlich die Spalte „Summe“; Einzelbuchungen (`bericht-aufklappen-<i>`, `bericht-details-<i>`,
  `bericht-buchung-…`) und Zoom (`bericht-zoom-hinweis`) wie 31.

## 61. Berichte mit statistischen Verfahren (D-340, ergänzt 31 und 40)

Vier weitere Berichtsarten in der Berichtswahl, nach „Vorschau“: `prognose` („Prognose“), `trends` („Trends“), `muster`
(„Muster“), `preise` („Preise und Laufzeiten“). Gerüst wie die übrigen Berichte (`mb-kacheln`, `mb-stand`, Kontenwahl).

- **Trends und Brüche** (`/berichte?art=trends`, Adresse `monate`, `konto`, `kategorie`): Zeitraum `mb-zeitraum-<n>`;
  Kacheln Trend aller Ausgaben, gesichert steigend/fallend, jüngster Bruch, auffällige Monate; Karte `mb-trend-detail`
  mit Satz `mb-trend-satz`, Diagramm `mb-trend-verlauf` (Balken je Monat, rot auffällig, orange am Rand, Band, Sen-Linie,
  Niveau je Abschnitt), Liste `mb-trend-brueche`, Saison `mb-trend-saison` (ab 36 Monaten); Tabelle `mb-trends-tabelle`
  mit Zeilen `mb-trend-<id>` – Klick zeigt die Kategorie (nochmals Klick oder `mb-trend-alle`: alle Ausgaben).
- **Prognose** (`art=prognose`, Adresse `tage`, `schwelle` in Cent, `konto`): `mb-tage-<n>`, Feld `mb-schwelle` in Euro
  (Eingabe oder Rechnung, Enter oder Verlassen); Kacheln `mb-kachel-risiko`, `mb-kachel-vor-eingang`, `mb-kachel-tief`,
  `mb-kachel-ende`; Fächer `mb-prognose-faecher` mit Schwellenlinie; Hochrechnung mit Kacheln, `mb-prognose-jahr`
  (Ist und Prognose mit 80-%-Fehlerbalken) und Tabelle `mb-jahr-prognose`.
- **Muster im Verhalten** (`art=muster`, Adresse `monate`, `konto`): Karten `mb-konsum` (Satz, Streudiagramm
  `mb-muster-konsum`), `mb-sparquote` (`mb-muster-sparquote`), `mb-zahltag` (`mb-muster-zahltag`, erste Woche orange),
  `mb-wochenraster` (`mb-muster-raster`, Wärmestufen wie der Kalender), `mb-konzentration` (Lorenzkurve
  `mb-muster-lorenz`, Empfängerliste), `mb-quellen`.
- **Preise und Laufzeiten** (`art=preise`, Adresse `konto`): Index `mb-preise-index`, Kaplan-Meier `mb-preise-laufzeit`,
  Tabellen `mb-preise-tabelle` und `mb-laufzeit-tabelle`.
- Aussagen ohne Sicherheit tragen die Marke „nicht gesichert“, zu kurze Zeiträume „zu wenig Daten“. Auf dem Handy kein
  waagerechtes Rollen; Wochentage im Raster gekürzt.
## 62. Share auf der Seite Sicherungspunkte (Feature `sicherung-smb`, D-341, ergänzt 49)

- Dritte Kachel `sicherung-share` (`data-zustand` `ok`/`offen`/`fehler`): ohne Einrichtung Hinweis und Knopf
  `share-einrichten` („Share einrichten …“); sonst Ziel (`share-ziel`), Stand (`share-stand`, bei Fehler mit
  `role="alert"`) und die Knöpfe `share-spiegeln` („Jetzt übertragen“), `share-wiederherstellen`, `share-einrichten`
  („Einstellungen …“). Die Speicherkachel nennt den Share, wenn er eingerichtet ist.
- Zeile eines Punkts: Hinweis `punkt-share-<kennung>` („auf dem Share“), wenn `auf_share`. Marke `aus_share` („Aus
  Share“).
- Fenster `share-dialog`: Art (`share-art-smb`, `share-art-verzeichnis`), Felder `share-server`, `share-port`,
  `share-freigabe`, `share-pfad`, `share-benutzer`, `share-passwort` (Typ password, nie vorbelegt; Platzhalter
  nennt ein gespeichertes Passwort), unter „Erweitert“ `share-domaene` und `share-verschluesseln`; bzw.
  `share-verzeichnis`. Knöpfe `share-speichern` (speichert und spiegelt), `share-pruefen` (Ergebnis in
  `share-pruefung` mit `data-ok`), `share-entfernen` (mit Rückfrage).
- Fenster `share-wiederherstellen-dialog`: Ablagen (`share-ablagen` mit `data-geladen`; je Ablage ein Knopf
  `share-ablage-<ablage>`, „Diese Installation“ bzw. „Frühere Installation auf …“), Punkte der gewählten Ablage
  (`share-punkt-<kennung>` mit `share-einspielen-<kennung>` und Herunterladen). Einspielen macht erst einen Probelauf
  (Ergebnis in `share-wirkung`), dann die Rückfrage, dann Ablauf 5.1.
- Einstellungen › Daten und Sicherung: Eintrag `share` (Suche: smb, nas, netzlaufwerk, freigabe …) mit Verweis auf
  die Seite; der Stand des Bereichs nennt einen Fehler des Shares.

## 63. SQLite-Datei einspielen, Hinweis auf `kontor-herstellen.py` (Feature `herstellen-skript`, D-343, ergänzt 49)

- Die Dateiauswahl in „Sicherung einspielen“ (`sp-datei`, `sicherung-datei`) nimmt `.zip` und `.sqlite`; der Hinweis
  am Feld nennt beide.
- Die Speicherkachel nennt `kontor-herstellen.py` (`sp-herstellen-hinweis`).

## 64. Kommentare an Buchungen (Feature `kommentare`, D-354)

- **Marke:** Eine Buchung mit Kommentaren zeigt im Kontoblatt links vor dem Verwendungszweck den Knopf
  `kommentar-marke-<id>` („💬“, ab zwei Kommentaren mit Anzahl; `data-anzahl`). Beim Zeigen nennt der Hinweis
  (`title`) alle Kommentare mit Person, Zeit und Text; ein Klick öffnet das Fenster `kommentar-dialog`. Auf dem Handy
  (ohne Spalte Verwendungszweck) steht die Marke vor dem Empfänger und macht die Zeile nicht höher.
- **Ein Kommentar (D-356):** Hat eine Buchung genau einen Kommentar, zeigt die Marke nach „💬“ dessen Text
  (`kommentar-vorschau-<id>`, erste Zeile, kursiv und gedämpft, mit „…“ gekürzt). Auf dem Desktop steht die Marke dann
  als zweite, kleinere Zeile unter dem Verwendungszweck über die ganze Zellenbreite (die Zeile wird höher); auf dem
  Handy vor dem Empfänger, höchstens 45 % der Zelle breit, der Empfänger folgt direkt dahinter. Ab zwei Kommentaren
  steht wie bisher nur „💬“ mit Anzahl links vor dem Verwendungszweck bzw. Empfänger.
- **Fenster `kommentar-dialog`:** bei einer Buchung Titel „Kommentare“, Liste `kommentar-liste` mit `kommentar-<id>`
  (Person als farbiges Kennzeichen wie die Bestätigung, Zeit, „· bearbeitet“, Text mit Zeilenumbrüchen), je Eintrag
  `kommentar-bearbeiten-<id>` (Feld `kommentar-aendern-text-<id>`, `kommentar-aendern-speichern-<id>`) und
  `kommentar-loeschen-<id>` (ohne Rückfrage, Rückgängig über das Protokoll). Darunter `kommentar-text` (Fokus) und
  `kommentar-speichern` („Hinzufügen“ bzw. „Speichern“; Strg+Enter); `kommentar-abbrechen` schließt. Bei mehreren
  Buchungen Titel „Kommentar an n Buchungen“, nur das Eingabefeld. Ohne gewählte Person (bei eingerichteten
  Personen) steht der Hinweis `kommentar-ohne-person`, Speichern bleibt gesperrt.
- **Aufruf:** Taste `c` (markierte Buchungen, `46`), Kontextmenü `km-kommentar` („Kommentare…“ bzw. „Kommentar…“,
  nach „Tags…“), Mehrfachleiste `mehrfach-kommentar`, Marke, Stift im Abschnitt `dk-kommentare` der Einzelheiten
  („Kommentare“ mit allen Kommentaren, sonst „keine“).
- Anlegen, Ändern und Löschen wirken sofort im Blatt (D-289).

## 65. Dokumente in Paperless (Feature `paperless`, D-357, ergänzt 28)

- **Einzelheiten, Kontextmenü:** „Aus Paperless…“ (`dokument-paperless`, `km-dokument-paperless` nach „E-Mail anhängen…“) öffnet
  `paperless-auswahl-dialog` mit Suche (`paperless-suche`, vorbelegt mit dem Empfänger; ohne Treffer die neuesten) und Liste
  (`paperless-dokument-<id>`). Dokumente im Ausgang tragen „noch in Kontor“ (`dokument-ausgang-<id>`).
- **Betrachter:** Verweise haben „In Paperless öffnen“ (`betrachter-paperless`). Lässt sich der Inhalt nicht laden, steht der
  Grund im Betrachter (`betrachter-fehler`).
- **Einstellungen, „Daten und Sicherung“:** Abschnitt `paperless` mit `data-zustand` (`ok`, `offen`, `fehler`), Stand
  (`paperless-stand`), abgelehnten Dokumenten, „Jetzt übertragen“ (`paperless-abgleich`) und Fenster `paperless-dialog`. Liegen beim
  ersten Einrichten schon Dokumente in Kontor, fragt „Speichern“ nach, bevor sie übertragen werden.
- **Seite `/paperless/<id>`** (`seite-paperless`): Ziel des Links in Paperless (`paperless.md` 4).

## 66. Kredite bearbeiten, Raten zuordnen (Feature `kredit-bearbeiten`, D-358, ergänzt 13.4)

- **Liste:** `kredit-<id>` zeigt die gebuchte Restschuld (`data-feld="restschuld"`, `kredite.md` 2.4) und trägt
  `data-aktiv` (`ja`/`nein`); inaktive Kredite sind mit „inaktiv“ gekennzeichnet.
- **Fenster `kredit-dialog`** zum Anlegen (`kredit-anlegen`) und Bearbeiten (`kredit-bearbeiten`): `kredit-name`,
  `kredit-konto` (beim Bearbeiten gesperrt), `kredit-zahlungskonto`, `kredit-zinskonto`, `kredit-restschuld`,
  `kredit-stand`, `kredit-sollzins`, `kredit-zinsmethode` (Vorgabe `30/360`), `kredit-rate`, `kredit-erste`,
  `kredit-bedingungen` (Zeilen Feld, Vergleich, Text; `kredit-bedingungen-neu`), `kredit-sondertilgungen` (Zeilen
  Datum, Betrag; `kredit-sondertilgungen-neu`), `kredit-aktiv`, `kredit-speichern`. Fehlende Angaben nennt
  `dialog-fehler`, ohne etwas zu senden.
- **Seite eines Kredits:** `kredit-restschuld-heute` (gebucht) neben der Restschuld zu Beginn. Hinweise:
  `kredit-inaktiv`; `kredit-abweichung`, wenn die gebuchte Restschuld am `stand_datum` nicht der des Kredits
  entspricht, mit Link ins Kreditkonto.
- **`kredit-zuordnen`** macht einen Probelauf (`kredite.md` 4.3) und öffnet `kredit-zuordnen-dialog`: Liste
  `kredit-zuordnen-liste` mit `kredit-zuordnen-<buchung-id>`, `kredit-zuordnen-ok` ordnet genau diese Buchungen zu; ohne
  Treffer der Grund in `kredit-zuordnen-leer`.
- **`kredit-loeschen`** mit Rückfrage; danach `/kredite`. Rückgängig über das Protokoll.

## 67. Erstattungen (Feature `erstattungen`, D-359, ergänzt 30)

- Kontoblatt: Kontextmenü `km-erstattung` „Erstattung erwarten…“ nach `km-sonderposten`, aktiv, wenn alle gewählten Buchungen
  Ausgaben genau eines Bankkontos sind. Öffnet `erwartung-dialog` mit `erwartung-auslagen-info`, der Summe als Betrag, heute + 30
  Tagen als Frist und ohne Richtung und Wiederholung.
- `erwartung-kategorie` (nur bei Eingängen sichtbar): „nicht festlegen“ oder eine Kategorie. Haben alle Ausgaben dieselbe
  Kategorie, ist deren Unterkategorie „Erstattung“ vorgewählt; fehlt sie noch, steht sie mit „(neu)“ zur Wahl (`unter-<id>`).
- Marke `erstattung-marke-<buchung_id>` („↩“, erstattet „↩✓“) an den Ausgaben, `data-stand` = `offen`, `ueberfaellig` oder
  `erstattet`; bei mehreren Erstattungen zählt die dringendste. Zeigen nennt Name, Betrag und Frist, ein Klick öffnet
  `/erwartet?id=<id>`. Stornierte haben keine Marke. In den Einzelheiten Abschnitt `dk-erstattungen`.
- `erwartung-details`: `erwartung-kategorie-text`, Ausgaben in `erwartung-auslagen` mit „Zeigen“ und
  `erwartung-auslage-entfernen-<id>`.
- Ohne Mail-Abgleich ist `erwartet-abgleichen` ausgeblendet; `kachel-erwartet` erscheint auch ohne ihn, sobald etwas offen ist.
  `navlink-erwartet` steht auch auf dem Handy im Menü (ersetzt „mobil ausgeblendet“ in 30).

## 68. Unterlagen geplanter Zahlungen (Feature `erstattung-antrag`, D-360, ergänzt 30 und 67)

- `erwartung-dialog` beim Anlegen: `erwartung-unterlagen-datei` (mehrere Dateien) und `erwartung-aus-paperless` (Auswahl wie 65,
  gemerkt in `erwartung-aus-paperless-liste`); angehängt wird nach dem Anlegen der Zahlung.
- `erwartung-details` von Hand geplanter Zahlungen: Abschnitt `erwartung-unterlagen` (`data-anzahl`) mit
  `erwartung-dokument-ansehen-<id>`, `erwartung-dokument-entfernen-<id>` und den Knöpfen `erwartung-dokument-anhaengen`, `-foto` (nur
  Handy), `-mail`, `-paperless`. Bei Zahlungen aus Mails bleibt `erwartung-belege`.
- Liste: „📎“ (`erwartung-unterlagen-<id>`) an Zahlungen mit Dokumenten. Betrachter: Link zur geplanten Zahlung
  (`betrachter-zur-erwartung-<id>`). Seite `/paperless/<id>`: `paperless-zur-erwartung-<id>`.

## 69. Darstellung und Barrierefreiheit (`befund-korrekturen`, D-361, ersetzt die Rollen in 27.1.2)

- `tab-leiste` hat `role="list"`, jeder `tab` `role="listitem"` und `data-aktiv="ja|nein"` (statt `role="tab"` und
  `aria-selected`); `tab-titel` des aktiven Tabs trägt `aria-current="page"`. Auch `tab-andere-schliessen` steht in einem Listeneintrag.
- `empfaenger-liste` hat `role="grid"`; `uebersicht-tabelle`, `uebersicht-gruppe-<art>` und `kontenbaum` haben `role="treegrid"`.
- `kredit-<id>` ist ein Verweis auf `/kredite/<id>`.
- Spaltenköpfe über Zahlen stehen rechtsbündig wie die Werte; Spalten ohne sichtbare Überschrift nennen sie für Vorleser.
- Geldfluss: Beschriftungen überlagern sich nicht; ist eine verschoben, führt eine Linie zu ihrem Posten. Am Handy entfällt
  `mb-fluss-karte` ganz, die Tabellen zeigen dieselben Beträge.
- Empfänger am Handy: Lange Namen brechen vor den Knöpfen um. Benachrichtigungen: Zeitpunkt mit Abstand neben dem Titel.
- Alle Seiten bestehen die axe-Prüfung nach WCAG 2.2 AA mit den in D-361 genannten Ausnahmen.

## 70. Gestaltung und Startseite (`optik`, D-362, ergänzt 6 und 32.2)

- **Startseite `/`**, zusätzlich zu 6 und 22.1; `kachel-erwartet` bleibt das letzte Element der Seite:
  - `start-vermoegen`: `start-netto` (`data-betrag` = `summe_bestand`), Veränderung seit zwölf Monaten, Guthaben, Schulden und der
    Verlauf (`role="img"`, `aria-label` mit Zeitraum) aus `GET /api/berichte/vermoegen`. Zeigen nennt Monat und Stand. Verweis zum Bericht.
  - `start-monat`: `start-einnahmen`, `start-ausgaben` des laufenden Monats aus `GET /api/kategorien/uebersicht`, Marke = ganzer
    Vormonat; `start-uebrig` ist der Betrag des Unterschieds, die Beschriftung nennt die Richtung („Übrig“, „Mehr ausgegeben“).
  - `start-naechste`: höchstens fünf Ereignisse aus `GET /api/berichte/vorschau`; Hinweis bei `erster_tag_negativ`. Ohne Ereignisse
    entfällt die Karte.
  - `start-offen`: Verweis auf „Unkategorisiert“ mit der Zahl der Buchungen; nur, wenn es welche gibt.
  - Die ersten drei tragen `data-geladen="ja"`, sobald sie gefüllt sind; sie verzögern `data-geladen` der Seite nicht. Schlägt eine
    Abfrage fehl, entfällt nur die Karte. Ohne Bestandskonten steht stattdessen `start-leer` mit Verweisen auf Konten und Import.
- **Symbole** (`.sym`, `aria-hidden="true"`) statt Emojis; der Name steht im Knopf (`aria-label`) oder daneben. Betroffene Texte:
  `beleg-marke-<id>` enthält nur noch die Anzahl (ab zwei), `erwartung-wiederholung-<id>` nur den Rhythmus.
- Schriftgrößen und Eckenradien nur aus den Variablen `--t-…` und `--radius…`.

## 71. Vermögen am Handy (`vermoegen-handy`, D-363, ergänzt 70)

- Im Layout `mobil` zeigt `start-vermoegen` statt des Verlaufs `start-schritte`: je Monat eine Schaltfläche mit `data-betrag` =
  Veränderung von `netto` gegenüber dem Vormonat, höchstens die letzten zwölf, `aria-label` mit Monat und Betrag. Genau eine trägt
  `aria-pressed="true"`, zuerst der jüngste Monat.
- `start-schritt-monat` und `start-schritt-betrag` (`data-betrag`) nennen den gewählten Monat; der laufende trägt den Zusatz „bisher“.
- Mit weniger als zwei Monaten entfallen Verlauf und Schritte. Im Layout `desktop` bleibt der Verlauf aus 70.
- Karten mit Verweis im Kopf: am Handy steht statt des Textes ein Pfeil, die ganze Kopfzeile ist antippbar.

## 72. Verlauf ohne Sonderposten (`verlauf-ohne-sonderposten`, D-364, ergänzt 70 und 71)

- Verlauf und `start-schritte` der Karte `start-vermoegen` lassen Sonderposten aus: `data-betrag` je Monat = Veränderung von
  `netto` minus `sonderposten[].betrag`. Die Linie endet beim echten Stand; frühere Werte rechnen spätere Sonderposten heraus.
- Gibt es welche im gezeigten Zeitraum, steht darunter `start-ohne-sonderposten`: „Ohne 1 Sonderposten (−24.990,00 €)“.
- `start-netto`, Veränderung seit zwölf Monaten, Guthaben und Schulden sowie der Vermögensbericht zählen Sonderposten mit.

## 73. Vom Monat ins Kontoblatt (`monat-kontoblatt`, D-366, ergänzt 70 bis 72)

- Langes Drücken (500 ms), rechte Maustaste oder Menütaste auf einem Monat von `start-schritte` wählt ihn und öffnet
  `kontextmenue`; am Desktop die rechte Maustaste auf dem Verlauf, für den Monat an der Stelle des Zeigers.
- Zuerst `start-monat-bericht` („Monatsbericht Mai 2026 öffnen“) nach `/berichte?art=monat&monat=2026-05`.
- Danach je Bestandskonto, dessen Stand sich in dem Monat geändert hat, ein Eintrag `start-monat-konto-<id>` („Girokonto, Mai 2026
  öffnen“), größte Veränderung zuerst. Er öffnet `/konten/<id>?filter=datum in 2026-05`, im laufenden Monat `datum in 2026-12-01 .. heute`. Hat der Monat
  Sonderposten, kommt `and "Sonderposten" not in tags` dazu. Die Buchungen aller angebotenen Konten ergeben den Balken.
- Antippen wählt den Monat wie bisher nur aus.

## 74. Paperless näher an Kontor (`paperless-eng`, D-368, ergänzt 65)

- `betrachter-fehler`: Meldung, `betrachter-fehler-nummer` mit `betrachter-fehler-kopieren`, `betrachter-fehler-link` (volle Adresse,
  neuer Tab), `betrachter-erneut`. Ebenso bei E-Mails. `betrachter-paperless` nennt die Nummer.
- `paperless-auswahl-dialog`: `paperless-suche` nimmt Text, Nummer oder Adresse. Bei genau einer Buchung stehen in
  `paperless-vorschlaege` passende Dokumente mit Grund, solange nichts gesucht wird. Je Eintrag Vorschaubild, Schaltfläche zum
  Verknüpfen (`paperless-dokument-<id>`, in den Vorschlägen `paperless-vorschlag-dokument-<id>`) und Verweis
  `paperless-ansehen-<id>`. `paperless-dort-suchen` öffnet Paperless mit derselben Suche.
- Einstellungen: `paperless-stand` nennt den Stand der Links und führt sich nach, `paperless-links-fehler` die betroffenen
  Dokumente, `paperless-oeffnen` öffnet Paperless. Der Knopf `paperless-abgleich` heißt „Jetzt abgleichen“.
- `paperless-umzug` mit `paperless-umstellen` erscheint, wenn Kontor unter einer anderen Adresse geöffnet ist, als die Links nennen
  (nie unter `localhost` oder 127.x).

## 75. Mail nur mit Postfach (`mail-ausblenden`, D-369)

- Ohne Postfach fehlen `navlink-mail`, das Ziel `gehe-mail` der Befehlspalette, `dokument-mail`, `erwartung-dokument-mail` und
  `km-dokument-mail`; Hilfe und Palette nennen `⇧M` nicht, die Taste meldet „Kein Postfach eingerichtet.“.
- Anlegen, Löschen und Rückgängig eines Postfachs wirken sofort, ohne die Seite neu zu laden.
- `/mail` bleibt erreichbar; `mail-leer` sagt „Kein Postfach eingerichtet.“ mit Verweis auf `/einstellungen?bereich=mail`.
- Der Bereich „E-Mail“ der Einstellungen, bereits angehängte E-Mails und alle Endpunkte bleiben.

## 76. Jeder Befehl mit der Tastatur (`tastatur-vollstaendig`, D-370, ergänzt 46)

Kontoblatt, zusätzlich zu 46.4 (alle Einträge des Kontextmenüs zeigen ihr Kürzel):

| Taste | Wirkung |
| --- | --- |
| `l` | Aus Paperless wählen (`km-dokument-paperless`) |
| `L` | Mit Paperless abgleichen (`km-paperless-abgleich`, D-380) |
| `i` | Dokumente ansehen (genau eine Buchung) |
| `r` | Erstattung erwarten |
| `z` | Teilen (genau eine Buchung) |
| `K` | auf anderes Konto verschieben (nur Bestandskonten) |
| `V` | Vorzeichen umkehren |
| `o` / `O` | Kontextmenü / erweitertes Kontextmenü (mit Verschieben und Vorzeichen) |
| `f p` / `f r` | Zeitraum festschreiben / Filter als Regel speichern; ohne gültigen Filter ein Hinweis |
| `v a` | Spalten ein- und ausblenden |
| `v b` | Spaltenbreite: Fokus auf `spalte-trenner-*`; `←` `→` Breite, `↑` `↓` Spalte, Eingabe an den Inhalt, Esc zurück in die Liste |

- `o` öffnet auch in allen anderen Listen das Kontextmenü der Zeile mit dem Fokus (wie Umschalt+F10); liegt der Fokus außerhalb,
  führt die Taste zuerst ins Blatt. Auf der Seite Konten wirken Umschalt+F10 und Menütaste auch auf dem Link der Zeile.
- Verlauf der Finanzübersicht: `.start-regler` mit `role="slider"`, erreichbar über `w v`. Pfeile, Pos1 und Ende wählen den Monat,
  Eingabe, Menütaste oder `o` öffnen dessen Menü (73).
- Auswahl aus Paperless, E-Mail anhängen, Mail zuordnen: `↓` und Eingabe führen vom Suchfeld zum ersten Treffer, `↑` `↓` durch die
  Treffer, `↑` am ersten zurück ins Suchfeld. Eingabe im Suchfeld wartet auf die Suche und wählt noch nichts aus.
- `betrachter-bild` ist ein Schalter für die volle Größe (Eingabe, Leertaste).
- Befehlspalette zusätzlich: `befehl-hilfe`, `befehl-person`, `befehl-datenschutz`, `befehl-ueber`, `befehl-gehe-lernmodell`, je Bericht
  `befehl-bericht-<art>` und die Knöpfe im Kopf der Seite als `befehl-seite-<n>` („Auf dieser Seite: …“).
- Was mit der Maus anklickbar ist, kann den Fokus bekommen oder hat einen gleichwertigen Weg. Klicks in Diagrammen haben ihn
  in der Tabelle, im Kalender oder in der Liste desselben Berichts.
- Das Suchfeld nennt `w s` statt der entfallenen Taste `/`.

## 77. PDF am Handy (`pdf-handy`, D-371, ersetzt den PDF-Teil von 28.4 für mobil)

- Hat der Browser keine eingebaute PDF-Anzeige (`navigator.pdfViewerEnabled` ist `false`) oder gilt das mobile Layout, zeichnet Kontor
  die Seiten selbst; sonst bleibt der Rahmen `betrachter-pdf`.
- `pdf-seiten` (`data-seiten`) enthält je Seite `pdf-seite-<n>` mit `data-bereit` (`ja`, sobald gezeichnet; weit entfernte Seiten geben
  ihren Speicher wieder frei). Leiste: `pdf-zaehler` („Seite 1 von 3“), `pdf-kleiner`, `pdf-groesser`, `betrachter-oeffnen` („PDF öffnen“,
  neuer Tab). Zwei Finger vergrößern das Dokument, nicht die ganze Seite (1- bis 5-fach).
- Lässt sich die PDF nicht lesen, steht in `pdf-fehler` der Hinweis auf „PDF öffnen“. Ist der Inhalt keine PDF (Vorschau aus
  Paperless), zeigt ihn der Rahmen.
- **Kopfleiste mobil:** Sie ist nie breiter als das Gerät, auch mit `datenschutz-knopf` und zweistelliger Zahl an der Glocke. Mit
  diesem Knopf entfällt „Wiederholen“ unter 448 px, der Knopf der Befehlspalette unter 403 px und „Synchronisieren“ unter 359 px.

## 78. PayPal-Auszüge (`paypal-konto`, D-372, `paypal.md`)

- Seite `/paypal` (`seite-paypal`, Navigation „Import“). Einstiege: `import-paypal` auf der Importseite, `paypal-oeffnen` im Kopf des
  PayPal-Kontos, `befehl-gehe-paypal`.
- `paypal-anleitung` (`details`): offen, solange es kein PayPal-Konto gibt.
- `paypal-auszuege` (`data-geladen`): je CSV `paypal-auszug-<id>` mit `data-stand` und `paypal-wahl-<id>`; neue und teilweise eingelesene
  sind gewählt, nicht lesbare gesperrt mit Grund. `paypal-suchen` sucht erneut. Ohne Paperless steht dort der Weg zu den Einstellungen.
- `paypal-adressen`: je gewählter neuer Adresse `paypal-konto-<n>` (neues oder vorhandenes PayPal-Konto) und `paypal-name-<n>`.
- `paypal-vorschau` zeigt `paypal-ergebnis` (`data-trocken="ja"`) mit `paypal-zahl-*`, `paypal-kontostand` je Konto (`data-gleich`) und der Tabelle
  `paypal-offen` (`data-grund` je Zeile; Betrag aus Sicht des Bankkontos) sowie `paypal-uebrig` mit Links zu den Bankbuchungen (D-375). Erst `paypal-einlesen` ändert etwas; danach dieselbe
  Karte mit `data-trocken="nein"` und `paypal-zum-konto-<id>` je Konto. Eine andere Auswahl verwirft die Vorschau.

## 79. Ketten zusammengehöriger Buchungen (Feature `verkettung`, D-377, `datenmodell.md` 25)

- **Klammer:** Stehen Buchungen einer Kette direkt untereinander, verbindet sie am linken Rand eine Klammer (`kette-klammer`). Nach Datum sortiert
  und ohne Gruppierung stehen sie immer beieinander (`ketten=ja`), auch wenn Tage dazwischenliegen.
- **Marke** `kette-marke-<id>` (Desktop im Verwendungszweck, Handy neben dem Empfänger): Stehen alle Partner beieinander, nennt die erste Zeile den
  Rest („✓ ausgeglichen“, „12,00 € offen“ bzw. „übrig“, im PayPal-Konto statt „offen“ „aus Guthaben“; in schmalen Spalten nur Haken bzw. Betrag);
  ein Klick wählt die ganze Kette. Fehlt ein Partner
  daneben (andere Sortierung, Gruppierung, Filter, anderes Konto), steht dort ein Kettensymbol mit `data-fehlen` (Anzahl); ein Klick springt zum
  nächsten Partner, bei Bedarf in dessen Kontoblatt.
- **Auswahl:** Partner der gewählten Buchungen tragen `data-kette-partner` und sind getönt.
- **Verketten und lösen:** `y`/`Y`, Kontextmenü `km-verketten`/`km-kette-loesen`, Mehrfachleiste `mehrfach-verketten` (Desktop; am Handy unter „Mehr“), `dk-kette-loesen`. Lösen nimmt
  die markierten Buchungen heraus; bei zwei Buchungen ist die Kette damit aufgelöst. Beides wirkt sofort (D-289) und ist rücknehmbar.
- **Einzelheiten** `dk-kette`: Partner mit Datum, Empfänger und Betrag (`kette-partner-<id>`, Klick springt hin) und `dk-kette-rest`.
- **Filter „Ohne Partner“** (`filter-ohne-partner`, `f k`): `not verkettet`. Sichtbar im PayPal-Konto und in Blättern, die Ketten zeigen.

## 80. Mit Paperless abgleichen (Feature `belegregeln`, D-380, `paperless.md` 9)

- **Aufruf** für eine oder mehrere Buchungen: `L`, Kontextmenü `km-paperless-abgleich` (am Handy auch unter „Mehr“).
- **Zuordnungsliste** `abgleich-dialog`: sucht in Gruppen zu zehn Buchungen und zeigt den Fortschritt (`abgleich-stand`, `abgleich-liste` mit `data-geladen`). Je Buchung
  `abgleich-buchung-<id>` mit Regel, Suchtext und gegebenenfalls `abgleich-grund-<id>`; je Dokument `abgleich-wahl-<buchung>-<paperless>` und der Link
  `abgleich-ansehen-…` nach Paperless. Vorgewählt ist, was die Regel auswählt; übrige Funde lassen sich ankreuzen.
- **Andere Anhänge** (D-382) fallen weg, für Buchungen, zu denen etwas gewählt ist: `abgleich-weg-<buchung>` nennt sie vorher, auch schon angehängte Funde ohne Haken. Mit
  `abgleich-behalten` (anfangs aus) bleiben sie, und schon angehängte Funde sind gesperrt. Ohne Wahl bleibt die Buchung, wie sie ist. `abgleich-anhaengen` nennt beide Zahlen
  und erledigt alles in einer Änderung.
- **Filter** `abgleich-filter` über Titel, Tags, Korrespondent, Dokumenttyp und Datum (alle Wörter müssen vorkommen); `abgleich-alle` und `abgleich-keine` wirken auf die angezeigten
  Dokumente. Ausgefilterte behalten ihre Wahl; `abgleich-filter-stand` nennt, wie viele gewählte gerade nicht zu sehen sind.
- **Regelwerk** `regelwerk-dialog`, erreichbar aus der Liste (`abgleich-regelwerk`, danach wird neu gesucht) und von der Seite „Regeln“: je Regel eine
  aufklappbare Karte `regelwerk-regel`, Ausdrucksfelder mit Hervorhebung und Prüfung wie bei Regeln, `regelwerk-hoch`/`-runter`/`-loeschen`, `regelwerk-neu`,
  `regelwerk-speichern`, `regelwerk-vorgabe`. Ein Fehler klappt die Regel auf und setzt den Cursor ins Feld.
- **Seite „Regeln“** (D-383): Abschnitt `regeln-paperless` nach den eigenen Regeln, nur mit eingerichtetem Paperless, auch ohne Buchungsregeln. Je Regel
  `regeln-paperless-regel-<n>` (ab 1) mit Bedingung, Suchtext und Auswahl; „Bearbeiten…“ öffnet `regelwerk-dialog` mit dieser Regel aufgeklappt,
  `regeln-paperless-bearbeiten` das ganze Regelwerk. Der Verweis `paperless-regelwerk` in den Einstellungen führt auf diese Seite.

## 81. Kontoumsätze einlesen (Feature `kontoumsaetze-csv`, D-381, `kontoumsaetze.md`)

- Seite `/kontoumsaetze` (`seite-kontoumsaetze`), erreichbar über Import (`import-kontoumsaetze`), die Befehlspalette und im Konto über `kontoumsaetze-oeffnen`, sobald geladene
  Buchungen aus einem Auszug stammen.
- Aufbau und Bedienung wie die PayPal-Seite (78), beide aus `app/auszuege.js`; `data-testid` mit der Vorsilbe `kontoumsaetze-` statt `paypal-`. Ein Auszug für ein Konto mit Bankabruf lässt
  sich nicht ankreuzen.
- Ergebnis: Zahlen, Anfangsbestand (`kontoumsaetze-anfang`), Saldolücken (`-luecken`), Vergleich des Kontostands (`-kontostand`, `data-gleich`) und die möglichen
  Umbuchungen (`-pruefen`) mit Grund und Link zur Gegenbuchung.

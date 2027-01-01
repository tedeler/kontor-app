# Datenschutzmodus (Feature `datenschutz-modus`, D-367)

Kontor lässt sich vorzeigen oder aus der Hand geben, ohne dass Kontostände und Einnahmen zu sehen sind. Der Server hält die
Werte zurück; verschwommen ist in der Oberfläche nur eine feste Attrappe. Ergänzt `geraetesperre.md`.

## 1. Zustand

- Hängt am Gerät (wie die Sperr-PIN), nicht am Tab. Voraussetzung ist eine Sperr-PIN: Sie führt zurück zur vollen Anzeige.
- **Hinein:** Knopf in der Kopfzeile (`POST /api/geraet/datenschutz`, ohne PIN) oder Datenschutz-PIN auf der Sperrseite.
- **Heraus:** nur mit der Sperr-PIN oder dem Haushaltspasswort (Anmeldung, „PIN vergessen“).
- Die Datenschutz-PIN ist freiwillig, vierstellig und verschieden von der Sperr-PIN. Entfernen der Sperr-PIN entfernt auch sie.
- Falsche PINs zählen gemeinsam (`geraetesperre.md` 3). Die Datenschutz-PIN setzt den Zähler nicht zurück, sonst ließe sich die
  Sperr-PIN mit ihr dazwischen beliebig oft raten.

## 2. REST

`GeraetStatus` nennt zusätzlich `datenschutz_pin_gesetzt` und `datenschutz` (Modus an).

| Endpunkt | Wirkung |
| --- | --- |
| `PUT /api/geraet/datenschutz-pin` `{pin}` | festlegen oder ändern; gleich der Sperr-PIN oder falsches Format 422, ohne Sperr-PIN 409 `keine_geraete_pin` |
| `DELETE /api/geraet/datenschutz-pin` | entfernen |
| `POST /api/geraet/datenschutz` | Modus einschalten; ohne Sperr-PIN 409 `keine_geraete_pin` |
| `POST /api/geraet/entsperren` `{pin}` | gesperrt: Sperr-PIN → volle Anzeige, Datenschutz-PIN → Modus. Im Modus ungesperrt: Sperr-PIN → volle Anzeige, Datenschutz-PIN → bleibt im Modus |

`PUT /api/geraet/pin` lehnt eine PIN ab, die gleich der Datenschutz-PIN ist (422).

## 3. Was der Server im Modus liefert

**Positivliste** (`datenschutz.FREIGABEN`): Jeder andere Endpunkt antwortet mit 403 `datenschutz_gesperrt`, auch ein künftiger,
bis er geprüft und eingetragen ist. Gesperrt sind damit unter anderem Kredite, Dokumentinhalte und Mails, Regeln, Vorlagen,
Einstellungen, Export, Import, Sicherung, Löschen, Erfassen und die Berichte außer Monat, Trends und Preise.

Statt eines geschützten Betrags steht der Text `verdeckt`. Geschützt sind:

- **Kontostände:** Salden der Bestands-, Ertrags- und Eigenkapitalkonten, Summen darüber, `summe` und `salden` der Buchungsliste,
  Salden des Saldoabgleichs, der Kontostand im Monatsbericht.
- **Eingänge:** alle Beträge einer Buchung, die das eigene Vermögen erhöht oder eine Ertrags- oder Eigenkapitalkategorie berührt
  (Gehalt, Erstattung, Anfangsbestand); erwartete Eingänge und die offene Summe; Einnahmen, Überschuss, Sparquote und Erstattungen in Berichten.
- **Geldbeträge in Texten** dieser Buchungen, in Benachrichtigungen, Kontonotizen und Fehlermeldungen (`•••`).
- Änderungen des Protokolls erscheinen ohne Einzelheiten (`eintraege: []`).

Lesbar bleiben Ausgaben, Umbuchungen, Namen, Daten und Kategorien.

**Kein Ausfragen:** `betrag_min`, `betrag_max`, Sortierung nach Betrag und Filterausdrücke mit `betrag` → 403.

## 4. Was im Modus erlaubt ist

Kategorie, Tags, Kommentare, Ketten (der Rest einer Kette ist verdeckt), Status, Vorschläge annehmen und ablehnen, Rücknahme von Änderungen, die seit dem Eintritt in den
Modus entstanden sind. Nicht erlaubt, weil es verdeckte Beträge verriete:

- eine verdeckte Buchung einer Ausgaben-Kategorie zuordnen oder aus einer herausnehmen (deren Summe ist lesbar);
- Umbuchungen (Ziel ist ein Bestandskonto).

## 5. Grenzen

- Erstattungen auf Ausgaben-Kategorien sind einzeln verdeckt, mindern aber die lesbare Summe der Kategorie. Wer alle Ausgaben
  zusammenzählt, kann sie berechnen.
- Namen, Tage und Anzahl der Eingänge bleiben sichtbar („Gehalt am 28.“).
- Benachrichtigungen, die Kontor an ntfy schickt, sind unverändert.

## 6. Oberfläche

- Knopf `datenschutz-knopf` (Auge) in der Kopfzeile, nur mit Anmeldung. Aus: schaltet ein; ohne Sperr-PIN führt er mit Hinweis zu
  den Einstellungen. An: hervorgehoben, fragt nach der Sperr-PIN. `html[data-datenschutz]` = `ja`/`nein`.
- Verdeckter Betrag: Klasse `geschuetzt`, `data-betrag="verdeckt"`. Die verschwommene Zahl kommt aus dem Stylesheet und ist
  überall gleich. Bereiche, die der Server sperrt: `geschuetzt-flaeche`.
- Antippen von beidem, eine gesperrte Aktion oder der Knopf öffnen die Seite `geraet-sperre` mit „Volle Anzeige“
  (`geraet-sperre-grund` nennt den Anlass, `geraet-sperre-zurueck` und Esc bleiben im Modus).
- Jeder Wechsel lädt die Seite neu, damit kein Tab Werte des anderen Zustands behält.
- Einstellungen, Bereich „Sicherheit“: `data-einstellung="datenschutz-pin"` mit `datenschutz-pin-status` (`data-gesetzt`),
  `-neu`, `-wiederholen`, `-festlegen`, `-entfernen`.

## 7. Speicherung

`geraet.datenschutz_hash` (scrypt) und `geraet.datenschutz_ab` (Nummer der letzten Änderung beim Eintritt, NULL = volle Anzeige).
Betriebszustand wie die Sperr-PIN: nie Protokoll, Sicherung oder Sicherungspunkte.

# Dokumente in Paperless-ngx (Feature `paperless`, D-357)

Belege liegen in Paperless-ngx. Kontor hält je Dokument nur einen **Verweis**; in Paperless steht am Dokument ein Link
zurück zu den Buchungen. Ergänzt `dokumente.md` (M18): Objekt, Verknüpfungen und Endpunkte bleiben, soweit hier nichts
anderes steht. Core-Tests: `tests/core/test_paperless.py`.

## 1. Verweis und Ausgang

- Ein Dokument ist entweder ein **Verweis** (`paperless_id`, `sha256 = null`, kein Inhalt in Kontor) oder es liegt im
  **Ausgang** (Inhalt und `sha256` in Kontor, ohne `paperless_id`) und wartet auf die Übertragung.
- `Dokument`, seine Protokollform und `Beleg` tragen `paperless_id` nur an Verweisen. Zu einer Nummer in Paperless gibt es
  höchstens einen Verweis; er kann an mehreren Buchungen hängen.
- `quelle` ist zusätzlich `paperless` (vorhandenes Dokument aus Paperless verknüpft). `mime_typ` ist dann frei,
  `dateiname` der Titel in Paperless, `groesse` 0, wenn Paperless keine nennt.
- Alles, was in Kontor angehängt wird (Datei, Foto, E-Mail, Mails über die Bestellnummer, erwartete Zahlungen), beginnt im
  Ausgang. Ohne eingerichtetes Paperless bleibt es dort. Das gilt ebenso für den Bestand früherer Versionen.

## 2. Einrichtung

Betriebszustand der Instanz: nie in Protokoll oder Sicherung, nie in der Kopie für die Testinstanz.

| Feld | Bedeutung |
| --- | --- |
| `url` | Adresse, unter der der Server von Kontor Paperless erreicht (http oder https, ohne Zugangsdaten und Abfrageteil) |
| `token` | API-Token; nur im Geheimnisspeicher, nie in Antworten, Logs oder Fehlermeldungen |
| `kontor_url` | Adresse von Kontor für die Links in Paperless; Vorgabe `KONTOR_OEFFENTLICHE_URL`, sonst Pflicht |
| `link_url` | Adresse von Paperless im Browser, wenn sie von `url` abweicht |
| `feld` | Name des benutzerdefinierten Felds (Typ URL) in Paperless, Vorgabe „Kontor“; Kontor legt es bei Bedarf an |

- Ohne `token` bleibt das gespeicherte, aber nur bei unveränderter `url` (sonst 422): Das Token geht nie an eine andere Adresse.
- `DELETE` entfernt nur die Verbindung; Verweise und Links in Paperless bleiben.
- Im Mock-Modus steht statt der Verbindung ein nachgebildetes Paperless in einer Datei neben der Mock-Datenbank (kein Netz).

## 3. Übertragung

Läuft im Hintergrund, sobald etwas ansteht, und mit `POST /api/paperless/abgleich` sofort. Je Dokument im Ausgang:

1. Liegt dieselbe Datei schon in Paperless (Prüfsumme), wird sie nicht erneut hochgeladen.
2. Sonst hochladen und die Verarbeitung abwarten (höchstens zehn Dateien gleichzeitig). Meldet Paperless eine Dublette, gilt
   das vorhandene Dokument.
3. Prüfsumme des Originals in Paperless vergleichen. Nur wenn sie stimmt, wird das Dokument zum Verweis: Änderung
   `dokument_archivieren`, Quelle `paperless`, eine je Lauf. Gibt es den Verweis schon, übernimmt er die Buchungen.

Der Inhalt bleibt in der Datenbank, bis das Protokoll gekürzt ist (`protokoll.md` 26); bis dahin geht Rückgängig, das
Dokument liegt danach wieder im Ausgang.

**Nichts geht verloren:** Ist Paperless nicht erreichbar, lehnt es die Datei ab oder weicht die Prüfsumme ab, bleibt der
Inhalt in Kontor und lesbar. Abgelehnte Dateien versucht Kontor nach 1, 10, 60 Minuten und dann alle 6 Stunden erneut.
E-Mails (`.eml`) nimmt Paperless nur mit Tika und Gotenberg an.

## 4. Link zur Buchung

- Jedes verknüpfte Dokument trägt in Paperless im Feld `feld` den Link `<kontor_url>/paperless/<paperless_id>`. Er bleibt
  gleich, wenn Buchungen dazukommen, wegfallen oder verschoben werden.
- Hängt ein Dokument an keiner Buchung mehr, entfernt Kontor nur diesen Eintrag. Übrige Felder bleiben immer unverändert;
  Kontor löscht in Paperless nie ein Dokument.
- Die Seite `/paperless/<id>` führt bei genau einer Buchung direkt ins Kontoblatt, sonst listet sie die Buchungen.

## 5. Endpunkte

| Endpunkt | Wirkung |
| --- | --- |
| `GET`/`PUT`/`DELETE /api/paperless` | Einstellungen und Stand (ohne Token) |
| `POST /api/paperless/pruefen` | Verbindung prüfen: `{ok, fehler}`; mit Körper wie `PUT` die übergebenen Werte |
| `POST /api/paperless/abgleich` | sofort übertragen, auch zuvor Abgelehntes; Antwort wie `GET` |
| `GET /api/paperless/dokumente?suche=&seite=` | Dokumente in Paperless (Titel und Inhalt), 25 je Seite, neueste zuerst |
| `GET /api/paperless/dokumente/{paperless_id}` | Verweis und Buchungen zu einer Nummer; ohne Buchung 404 |
| `POST /api/dokumente/aus-paperless` | `{paperless_id, buchung_ids}` → 201 `Dokument`; Änderung `dokument_aus_paperless` |
| `GET /api/dokumente/{id}/paperless` | 307 zum Dokument in Paperless; im Ausgang 409 `dokument_im_ausgang` |

Geändert: `GET …/inhalt` und `…/mail…` holen den Inhalt eines Verweises aus Paperless. Für die Typen aus `dokumente.md` 1.2 ist
das immer das Original, für andere die Vorschau (beim Herunterladen das Original). `PATCH /api/dokumente/{id}` an einem
Verweis → 409 `dokument_in_paperless`.

Fehlercodes: 409 `paperless_nicht_eingerichtet`, `geheimnisse_gesperrt`, `token_fehlt`; 404 `paperless_unbekannt`; 502
`paperless_nicht_erreichbar`, `paperless_anmeldung`, `paperless_rechte`, `paperless_adresse`, `paperless_antwort`, `paperless_feld`.
Nur je Dokument im Stand (`abgelehnt`): `paperless_typ`, `paperless_abgelehnt`, `paperless_verarbeitung`, `paperless_papierkorb`,
`paperless_abweichend`.

## 6. Sicherung

Schemaversion 14, Tabelle `dokument_paperless`. Gesichert sind Verweise und der Inhalt dessen, was noch im Ausgang liegt.
**Die Dokumente selbst sichert Paperless**, nicht Kontor.

## 7. Grenzen

- Unterstützt sind Paperless-ngx 2.14 bis 3.x; geprüft gegen eine Attrappe nach deren Quelltext und einmal von Hand gegen eine
  echte Instanz 3.6.3 (2026-12-30, D-368).
- Der Titel wird beim Verknüpfen übernommen und danach nicht nachgeführt.
- Betrag und Zahldatum schreibt Kontor nicht nach Paperless.
- Rechte an Dokumenten setzt Kontor nicht (8.4).

## 8. Enge Verbindung (`paperless-eng`, D-368)

### 8.1 Fehler nennen den Weg
Scheitert das Laden eines Inhalts, trägt der Fehler `details: {paperless_id, adresse}`; `adresse` ist null, wenn Paperless nicht
eingerichtet ist. Die Oberfläche zeigt Nummer (mit „Kopieren“), Adresse und „Erneut versuchen“.

### 8.2 Links pflegen
- `stand.links` zählt, wie viele Verweise in Paperless den aktuellen Link tragen, und nennt die, bei denen es scheiterte. Neuer
  Versuch nach 1, 10, 60 Minuten, dann alle 6 Stunden.
- Ändert sich `kontor_url` oder `feld`, stellt der Hintergrundlauf alle Links um. `POST /api/paperless/abgleich` prüft jeden Link
  in Paperless nach und setzt fehlende neu; nach 8 Sekunden übernimmt der Hintergrundlauf den Rest.

### 8.3 Suche und Vorschläge
- `suche` versteht auch die Adresse eines Dokuments in Paperless (dann nur dieses) und seine Nummer (`5`, `#5`; gibt es sie
  nicht, zählt der Text). Antwort und Treffer tragen die `adresse` in Paperless, Treffer die Zahl ihrer `buchungen`.
- `GET /api/paperless/vorschlaege?buchung_id=`: Dokumente mit dem Betrag im Text (200 Tage vor bis 60 nach der Buchung) oder dem
  ersten Wort des Empfängers ab vier Buchstaben (120 vor bis 45 nach). Beides vor Betrag vor Name, dann zeitliche Nähe;
  höchstens acht, ohne die schon an der Buchung hängenden.
- `GET /api/paperless/dokumente/{id}/bild`: Vorschaubild.

### 8.4 Rechte in Paperless
Besitzer und Rechte setzt ein Arbeitsablauf in Paperless, nicht Kontor. Der Benutzer, dessen Token Kontor verwendet, muss darin
Lese- und Schreibrechte behalten. Empfohlen: Auslöser „Dokument hinzugefügt“, Quelle „API-Upload“; Aktion „Zuweisung“ mit dem
Besitzer und den Benutzern oder der Gruppe für Ansicht und Bearbeiten, darunter Kontors Benutzer.

Fehlen ihm die Rechte an einem Dokument (`paperless_rechte_dokument`, bei `…/inhalt` 502), betrifft das nur dieses: Alle übrigen
laufen weiter, die Datei wird nicht noch einmal hochgeladen, und nach dem Ergänzen der Rechte geht es von selbst weiter.

## 9. Buchungen abgleichen (`belegregeln`, D-380)

Zu einer oder mehreren Buchungen sucht Kontor nach einem **Regelwerk** Dokumente in Paperless und zeigt sie als Liste. Angehängt wird erst, was der
Anwender dort bestätigt. Core-Tests: `tests/core/test_belegregeln.py`.

### 9.1 Regelwerk
Geordnete Liste von höchstens 50 Regeln. Ohne eigene gilt die mitgelieferte Vorgabe (`vorgabe: true`); `PUT` mit leerer Liste stellt sie wieder her.

| Feld | Bedeutung |
| --- | --- |
| `name`, `aktiv` | Bezeichnung; abgeschaltete Regeln werden übergangen |
| `wenn` | Ausdruck über die Buchung, wie bei Regeln (`ausdruecke.md`, Kontext `regel`); `True` = immer |
| `muster` | regulärer Ausdruck (RE2, ohne Groß/Klein) über Empfänger, Verwendungszweck und Notiz. Die erste Gruppe, sonst der ganze Fund ist `{treffer}`; höchstens fünf verschiedene. Ohne Fund wird der Text ohne Leerraum durchsucht (Banken brechen Nummern um) |
| `suche` | Suchtext mit `{treffer}`, `{empfänger}`, `{stichwort}` (erstes Wort des Empfängers ab vier Buchstaben) und `{betrag}` (`1234,56`) |
| `tage_vor`, `tage_nach` | Datum des Dokuments höchstens so viele Tage vor bzw. nach der Buchung; `null` = egal |
| `dokumente` | Ausdruck über das gefundene Dokument (9.2); leer = alle |
| `sonst` | passt keins: `alle` gefundenen oder `keine` |

Gesucht wird in Titel, Inhalt und Korrespondent, je Suchtext höchstens 50 Dokumente (sonst `gekuerzt`). Die Regeln gelten von oben nach unten: **Die erste, die
Dokumente auswählt, entscheidet.** Wählt keine etwas aus, steht das Ergebnis der Regel da, die am weitesten kam, mit `grund`.

Vorgabe: „Amazon-Bestellung“ (Bestellnummer; Dokumente mit dem Tag „Rechnung“, sonst alle), „Rechnungsnummer“ (Nummer hinter „Rechnung“, „Re-Nr.“; nur mit passendem
Betrag), „Händler und Betrag“ (erstes Wort des Empfängers, 90 Tage vor bis 30 nach; nur mit passendem Betrag).

### 9.2 Ausdrücke über Dokumente (Kontext `dokument`)
`and`, `or`, `not`, Klammern, `"x" in feld`, `==`, `!=`, `feld in ("A", "B")`, `.startswith()`, `.endswith()`, `.search(r"…")`; immer ohne Groß/Klein. Felder: `titel`, `inhalt`,
`dateiname`, `korrespondent`, `typ` (Dokumenttyp), `tags`, `betrag_passt` (der Betrag der Buchung steht als eigene Zahl im Inhalt). `"Rechnung" in tags` verlangt das Tag
mit genau diesem Namen, `tags.search(r"^rech")` irgendein passendes. `GET /api/ausdruck/sprache` und `POST /api/ausdruck/pruefen` kennen den Kontext ebenfalls.

### 9.3 Endpunkte
| Endpunkt | Wirkung |
| --- | --- |
| `GET`/`PUT /api/paperless/regelwerk` | lesen, ganz ersetzen; 422 `regelwerk_ungueltig` mit `details: {regel, feld, meldung, fehler}` (`regel` ab 0) |
| `POST /api/paperless/zuordnung` | bis 50 Buchungen; je Buchung Regel, Suchtexte, Dokumente mit `gewaehlt` (von der Regel) und `schon` (hängt schon daran), dazu alle `anhaenge`. Ändert nichts |
| `POST /api/paperless/zuordnen` | hängt `paperless_ids` an und löst die in `entfernen` genannten Dokumente von dieser Buchung (D-382; an anderen Buchungen und in Paperless bleiben sie); eine Änderung `paperless_abgleichen`, ganz oder gar nicht |

`grund`: `keine_regel`, `kein_begriff` (Regex ohne Fund oder Platzhalter leer), `nichts_gefunden`, `nichts_passt`, `schon_alle`, sonst `null`.
Darf der Benutzer in Paperless Tags, Korrespondenten oder Dokumenttypen nicht auflisten, bricht die Suche mit 502 `paperless_rechte_namen` ab: Sonst griffe
„sonst alle“, obwohl das Tag vorhanden ist. Ein einzelnes verborgenes Tag erscheint als `#<Nummer>`.

Das Regelwerk ist eine Einstellung: in der Sicherung enthalten (`sicherung.md` 21), nicht im Änderungsprotokoll.

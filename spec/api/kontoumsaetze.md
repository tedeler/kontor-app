# Kontoumsätze aus CSV (Feature `kontoumsaetze-csv`, D-381)

Das Verrechnungskonto eines Depots, gefüllt aus CSV-Dateien, die ein Browser-Plugin in Paperless ablegt. Gelesen wird nur auf Auftrag des
Anwenders, nie im Hintergrund. Core-Tests: `tests/core/test_kontoumsaetze.py`. Gemeinsames mit den PayPal-Auszügen (`paypal.md`): `auszug.py`.

## 1. Dateien

- Gefunden werden Dokumente, deren Originaldatei auf `.csv` endet und deren Titel „Kontoumsätze“ enthält (Groß/Klein und Schreibweise des Umlauts egal).
  Maßgeblich ist die Kopfzeile.
- Je Konto und Kalenderjahr eine Datei. Ein neuer Export ersetzt sie als neue Dateiversion desselben Dokuments; gelesen wird bei jedem Aufruf die neueste,
  ohne Zwischenspeicher.
- UTF-8 mit oder ohne BOM, Trennzeichen `;`, Spalten nach Namen, unbekannte werden übergangen. Zeilen aufsteigend nach `buchungstag`.

| Spalte | Wert nötig | Inhalt |
| --- | --- | --- |
| `umsatz_id` | ja | `<quelle>:<Ziffern>`, eindeutig und über alle Exporte gleich; `quelle` ist frei (Kleinbuchstaben, Ziffern, `+`, `-`, höchstens 40 Zeichen), außer `alf`, `bank`, `gnc`, `kmy`, `kontor`, `paypal`, `saldo` (D-384) |
| `iban` | ja | eigenes Konto, in allen Zeilen gleich |
| `buchungstag`, `valuta` | nur `buchungstag` | `JJJJ-MM-TT` |
| `betrag` | ja | `-1234,56`, ohne Tausenderpunkt |
| `waehrung` | ja | `EUR` |
| `art` | ja | freier Text |
| `gegenpartei_name`, `gegenpartei_iban` | nein | Gegenseite |
| `verwendungszweck` | ja | Texte, mit ` · ` verbunden |
| `isin`, `wkn`, `wertpapier` | nein | bei Wertpapierbuchungen |
| `saldo` | nein | Kontostand nach der Zeile; überall gefüllt oder überall leer |

**Ungültig** ist eine Datei ohne alle Spalten, ohne Umsätze, mit falscher Feldzahl, ungültiger Kennung, ungültigem Datum, Betrag oder ungültiger IBAN, leerem
Pflichtfeld, mehreren IBANs, anderer Währung, doppelter `umsatz_id`, falscher Reihenfolge oder teilweise gefülltem `saldo`. Meldungen nennen Zeile und Spalte, nie Werte.
Passt ein Saldo nicht zur vorigen Zeile oder zum Ende der Vorjahresdatei, ist das ein Hinweis (`luecken`), kein Fehler.

Der Stand (`neu`, `teilweise`, `eingelesen`, `ungueltig`) folgt bei jedem Abruf aus den Kennungen im Buchbestand.

## 2. Konto

- Das Bestandskonto mit der IBAN der Datei. Gibt es keins, nennt `konten` je IBAN ein neues Girokonto (`name`) oder ein offenes Bestandskonto ohne IBAN
  (`konto_id`), das sie bekommt; sonst 409 `kontoumsaetze_iban_unbekannt` bzw. `kontoumsaetze_konto_falsch`.
- Kennt der Bankabruf das Konto, 409 `kontoumsaetze_bankabruf`: Dieselben Umsätze kämen doppelt.

## 3. Buchungen

- Kennung = `umsatz_id`. Vorhandenes wird weder neu gebucht noch geändert.
- Datum = `buchungstag`, Empfänger = `gegenpartei_name`, sonst `wertpapier`; Gegen-IBAN = `gegenpartei_iban`; Text = Art · Wertpapier · Verwendungszweck · ISIN, jeder
  Teil einmal. Status „importiert“.
- Gegenkonto ist immer „Unkategorisiert“; Regeln, Vorlagen und Lernmodell laufen nicht. Käufe und Verkäufe sind nur Geldbewegungen.

### 3.1 Umbuchungen

Umsätze ohne ISIN und WKN, in dieser Reihenfolge:

1. Gibt es auf dem Konto schon eine Umbuchung ohne Umsatz auf dieser Seite (Betrag gleich, höchstens 5 Tage), bekommt sie nur die Kennung, auch wenn sie gesperrt ist.
2. Sonst wird die Gegenbuchung auf einem anderen Bestandskonto gesucht wie in `buchhaltungspflege.md` 4.2, mit 5 statt `umbuchung_fenster_tage` Tagen: Gegenbetrag, mindestens eine Seite nennt die
   IBAN der anderen, keine eine fremde, auf beiden Seiten genau eine Möglichkeit. Zusammengeführt wie dort (4.4). Eine automatisch vergebene Kategorie (offener
   Vorschlag oder „vorläufig“) hindert nicht und entfällt.
3. Alles andere ist normal gebucht. Was möglich wäre, steht in `pruefen` mit `grund`: `mehrere`, `gesperrt`, `iban` (keine Seite nennt die IBAN der anderen), `kategorie`
   (die Gegenbuchung ist von Hand zugeordnet). Gibt der Anwender der Gegenbuchung das Konto als Kategorie, führt Kontor beide zusammen (`buchhaltungspflege.md` 12).

Kommt die Gegenbuchung erst nach dem Einlesen, gilt die allgemeine Erkennung (`buchhaltungspflege.md` 4). Die Seite eines Umsatzes mit Kennung gilt als belegt: Eine Zuordnung von
Hand verschiebt sie nicht auf ein anderes Konto.

### 3.2 Anfangsbestand

`saldo − betrag` der ältesten Zeile, gebucht an deren Tag gegen „Anfangssalden“ mit der Kennung `<quelle>:anfang:<iban>` (Quelle der ältesten Zeile; je IBAN nur einer, gleich welcher Quelle). `anfang` im Ergebnis:

| Wert | Bedeutung |
| --- | --- |
| `gesetzt`, `ersetzt` | neu gebucht; durch den eines älteren Auszugs ersetzt |
| `unveraendert` | der Auszug beginnt nicht früher als das schon Gebuchte |
| `unnoetig` | Bestand davor ist 0 |
| `ohne_saldo` | die Datei nennt keinen Saldo |
| `andere` | das Konto hat schon andere Buchungen (`andere`), auch einen anderen Anfangssaldo |
| `gesperrt` | der vorhandene Anfangsbestand ist abgeglichen |

## 4. Endpunkte

| Endpunkt | Wirkung |
| --- | --- |
| `GET /api/kontoumsaetze` | Konten aus Auszügen, wählbare Konten ohne IBAN, ob Paperless eingerichtet ist |
| `GET /api/kontoumsaetze/auszuege` | gefundene Dateien mit Stand, Zeitraum, Zahl der Umsätze, davon neu |
| `POST /api/kontoumsaetze/einlesen` | `paperless_ids`, `konten`, `trocken`; eine Transaktion, eine Änderung `import_kontoumsaetze` (Quelle `import`) |

Ist eine gewählte Datei ungültig, ändert sich nichts (422 `kontoumsaetze_csv_ungueltig`, `details.paperless_id`). `trocken` führt alles aus und rollt es zurück; die Zahlen
sind dieselben. `kontostand` vergleicht den letzten Saldo mit dem Konto in Kontor am selben Tag; die Umsätze der gewählten Dateien zählen dabei immer mit, weil Umbuchungen das Datum
der anderen Buchung tragen. Umsätze aus anderen Dateien in den letzten fünf Tagen davor zählen nicht: Sie gehören ins Folgejahr.

## 5. Grenzen

- Wer einen eingelesenen Umsatz löscht und die Datei noch einmal einliest, bekommt ihn wieder.
- Wird für das Konto später der Bankabruf eingerichtet, entstehen Dubletten; das Einlesen ist dann gesperrt.
- Im Datenschutzmodus gesperrt.

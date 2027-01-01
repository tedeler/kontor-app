# PayPal-Konto (Feature `paypal-konto`, D-372, D-375)

Bestandskonten für PayPal, gefüllt aus dem Aktivitätenbericht von PayPal (CSV), der in Paperless liegt. Gelesen wird nur auf
Auftrag des Anwenders, nie im Hintergrund.

Grundsatz (D-375): Zahlungen belasten das PayPal-Konto, die Bankbuchungen gleichen sie aus; übrig bleibt der PayPal-Stand. Eine Ausgabe
zählt damit in den Berichten einmal, auch wenn sie aus Guthaben bezahlt wurde.

## 1. Auszüge

- Gefunden werden Dokumente in Paperless, deren Originaldatei auf `.csv` endet und bei denen Titel, Korrespondent oder ein Tag
  „PayPal“ enthält.
- Pflichtspalten: Datum, Name, Währung, Netto, Transaktionscode, Zugehöriger Transaktionscode, Guthaben, Transaktionsereigniscode,
  Auswirkung auf Guthaben, Absender E-Mail-Adresse, Empfänger E-Mail-Adresse. Genutzt, wenn vorhanden: Artikelbezeichnung, Betreff, Hinweis, Rechnungsnummer (die erste), Bankreferenz.
- Bewegungen sind Zeilen mit Auswirkung „Soll“ oder „Haben“, gleich welchen Status. Zeilen ohne Auswirkung (Warenkorbartikel, Memo)
  liefern nur Artikel zur Bewegung mit demselben Code. Die Zeilen stehen aufsteigend nach Zeit.
- Stand (`neu`, `teilweise`, `eingelesen`, `ungueltig`) wird bei jedem Abruf aus dem Buchbestand abgeleitet; nach Rückgängig ist ein
  Auszug wieder `neu`. Passt das Guthaben nicht zur vorigen Zeile, steht das in `hinweis`.

## 2. Was gebucht wird

| Ereignis | Buchung |
| --- | --- |
| `T03xx` Einzug vom Bankkonto, `T04xx` Abbuchung dorthin | Umbuchung mit der Bankbuchung (3) |
| `T15xx` Einbehaltung, `T1105` deren Ende | keine |
| `T1100`/`T1101` Rückbuchung einer Bankbewegung, die im selben Auszug steht und noch nicht gebucht ist | keine, auch die Bankbewegung nicht |
| Zeile in Fremdwährung | keine; die Umrechnung in Euro (`T02xx`) übernimmt Name, Artikel und Kategorie |
| alles andere | Zahlung: PayPal-Konto gegen „Unkategorisiert“, Empfänger = Name, Text = Artikel · Hinweis · Rechnungsnummer |

- Konto: das PayPal-Konto der eigenen Adresse (2.1).
- Kennung je Buchung `paypal:<Transaktionscode>`; Vorhandenes wird nicht noch einmal gebucht und nicht geändert.
- Guthaben vor der ältesten Zeile: Buchung `paypal:anfang:<adresse>` gegen „Anfangssalden“. Ein älterer Auszug ersetzt sie.
- Kategorien vergibt das Einlesen nie selbst, auch nicht über Regeln oder Lernmodell: Eine Zahlung hat die Kategorie ihrer Bankbuchung (4)
  oder steht auf „Unkategorisiert“.

### 2.1 Welches PayPal-Konto

- Die eigene Adresse steht bei Auswirkung „Soll“ als Absender, bei „Haben“ als Empfänger. Es gilt die Adresse, die dort bei mehr als der
  Hälfte der Bewegungen steht; gibt es keine, ist der Auszug `ungueltig`. Groß- und Kleinschreibung zählt nicht.
- Ein PayPal-Konto ist ein Girokonto mit `extern_id` `paypal:konto:<adresse>[ <adresse>…]`. Die Zuordnung ist damit Teil des Kontos
  (Protokoll, Rückgängig, Sicherung); umbenennen ist erlaubt.
- Eine Adresse ohne Konto ordnet der Anwender beim Einlesen einmal zu (`konten`): neues PayPal-Konto mit Namen oder ein vorhandenes,
  etwa nach einem Wechsel der Adresse. Ohne Zuordnung 409 `paypal_adresse_unbekannt`. Für bekannte Adressen gilt immer ihr Konto.

## 3. Bankbuchung finden

In Frage kommen Buchungen mit genau einem Bestandskonto (kein PayPal-Konto), deren Empfänger oder Text „PayPal“ oder „PP.1234.PP“ nennt, mit
dem Gegenbetrag, 3 Tage vor bis 10 Tage nach der Bewegung, ohne Kreditraten. Reihenfolge:

1. Bankreferenz steht im Text (± 30 Tage). Nennt der Text erkennbar eine andere (`<Ziffern>/PP.nnnn.PP`), gehört die Bankbuchung nie zu dieser
   Bewegung, auch nicht nach Betrag und Zeit (D-378). Das gilt ebenso für von Hand umgebuchte; früher anders gemerkte ordnet das nächste Einlesen neu zu.
   Liegt eine solche Umbuchung auf dem falschen von mehreren PayPal-Konten, kommt sie auf das richtige, sofern sie nicht gesperrt ist (D-379).
2. Händler der Zahlung steht in Teilen im Text (wie D-232), auf beiden Seiten genau eine Möglichkeit.
3. Betrag und Zeitfenster, auf beiden Seiten genau eine Möglichkeit. Bei mehreren PayPal-Konten nur für Bewegungen ohne Händler: Eine
   Bankbuchung, die den Händler nicht nennt, kann zum anderen Konto gehören (Grund `haendler`).
4. Gleich viele austauschbare Bewegungen und Bankbuchungen beim selben Händler und PayPal-Konto: der Reihe nach.
5. Was danach noch mehrere Möglichkeiten hat (erst über den Händler, dann über den Betrag): der Reihe nach, gezählt in `zu_pruefen`. Für den
   Kontostand ist gleich, welche Bankbuchung zu welcher Zahlung gehört. Ausnahme: Kommen zwei PayPal-Konten in Frage und gibt es zu wenige
   Bankbuchungen, bleibt es offen (`mehrere`).

Davor bekommt eine Bankbuchung, die schon von Hand auf das PayPal-Konto gebucht ist (D-242), nur die Kennung der Bewegung (Betrag gleich,
3 Tage vor bis 30 Tage nach).

Bewegungen aller PayPal-Konten eines Einlesens werden gemeinsam zugeordnet. Nach jeder Zuordnung beginnt die Suche von vorn. Der Rest steht in `offen`, ohne
Ersatzbuchung, mit Grund `keine`, `mehrere`, `haendler`, `gesperrt` (Bankbuchung abgeglichen oder abgestimmt) oder `angaben`. Um
diese Beträge weicht der Kontostand ab. Erneutes Einlesen versucht es wieder; von Hand genügt es, der Bankbuchung das PayPal-Konto als
Kategorie zu geben (D-242). Ersatzbuchungen aus Version 1.30 entfernt das nächste Einlesen des Auszugs.

`bank_uebrig` nennt Bankbuchungen mit PayPal im Zeitraum der Auszüge (die ersten 10 Tage ausgenommen), zu denen es keine Bewegung gibt. Sie
bleiben unverändert.

## 4. Umbuchen

- Die Bankbuchung behält ID, Datum, Text, Kennungen und ihren Split auf dem Bankkonto; ihre übrigen Splits ersetzt das PayPal-Konto.
- Auf die Zahlung gehen über: Kategorien (samt Aufteilung, Memos, Vorschlag und Status), Tags, Kommentare, Dokumente, erwartete
  Zahlungen. Bestätigungs-Tags der Personen tragen danach beide Buchungen.
- Kam nur ein Teil vom Bankkonto, gilt eine einzelne Kategorie für die ganze Zahlung; bei einer Aufteilung bleibt der Rest
  „Unkategorisiert“.
- Passten mehrere Bankbuchungen (3, Schritt 5), geht nur die Kategorie über, und die Zahlung ist „vorläufig“. Alles andere bleibt an der
  Bankbuchung. Die Summe je Kategorie ändert sich nicht.
- Ist die Zahlung schon bestätigt und kategorisiert, bleibt ihre Kategorie.
- Gibt es keinen Ort für Angaben der Bankbuchung, wird sie nicht umgebucht (`angaben`).

### Ketten (D-377)

Am Ende des Einlesens verkettet Kontor jede Zahlung mit den Bankbuchungen, die der Auszug ihr zuordnet, auch früher eingelesene (`datenmodell.md` 25).
Gehören Zahlung und Bankbuchung schon zu verschiedenen Ketten, bleibt das so. Eine von Hand gelöste Kette dieser Art entsteht beim nächsten
Einlesen desselben Auszugs wieder. Rückzahlungen verkettet der Anwender bei Bedarf selbst.

## 5. Änderung, Probelauf, Kontostand

- Ein Aufruf ist eine Transaktion und eine Änderung `import_paypal` (Quelle `import`). Ist ein gewählter Auszug nicht lesbar, ändert sich
  nichts (422 `paypal_csv_ungueltig`). Meldungen nennen nie Werte aus der Datei.
- `trocken` führt alles aus und rollt es zurück; die Zahlen sind dieselben.
- `kontostand` vergleicht das Guthaben nach der letzten Zeile (ohne offene Einbehaltungen) mit dem Konto in Kontor, je PayPal-Konto.

## 6. Grenzen

- Gleicher Händler, gleicher Betrag, gleiche Tage in zwei PayPal-Konten: bleibt offen, wenn beide Auszüge zusammen eingelesen werden und
  Bankbuchungen fehlen. Fehlt der zweite Auszug, kann die Lastschrift zum falschen Konto kommen.
- Geld zwischen zwei eigenen PayPal-Konten erscheint als je eine Zahlung; zusammengeführt wird es von Hand (D-242).
- Umbuchungen tragen das Datum der Bank. Der Stand des PayPal-Kontos weicht an den Tagen dazwischen vom Guthaben bei PayPal ab.
- Wer eine eingelesene Zahlung löscht und denselben Auszug noch einmal einliest, bekommt sie wieder.
- Im Datenschutzmodus gesperrt.

# Regeln für die Arbeit in kontor-app

Dieses Repository enthält **Kontor** (Python, FastAPI, SQLite, Single-Page-Weboberfläche) samt Spezifikation
und allen Tests. Alle Dokumente, Kommentare und Commit-Nachrichten sind auf Deutsch.

## Entwicklung und Tests (Aufbau in `tests/README.md`)

Das frühere Repository kontor-tests ist aufgegeben; die Trennung in Test- und Implementierungs-Threads gibt es
nicht mehr. Ein Thread schreibt Tests und Code.

- **Spezifikation:** `spec/` (`konzept.md`, `testkonzept.md`, `api/*`, `meilensteine.md`, `definitionen/`). Sie
  wird mit dem Feature fortgeschrieben; Entscheidungen in `ENTSCHEIDUNGEN.md` (fortlaufend `D-0xx`; bestehende
  Einträge nicht umschreiben, sondern durch neue ersetzen/ergänzen).
- **Ablauf eines Features (TDD):**
  1. Branch `feature/<kurzname>`.
  2. **Core-Tests zuerst:** `tests/core/test_<feature>.py`, als eigener Commit vor dem Feature-Code. Regeln in
     `tests/core/README.md`: Verhalten an der Schnittstelle, kein Browser, kein Netz, keine Wartezeiten; der ganze
     Ordner bleibt unter 30 Sekunden. Darüber warnt der Lauf nur, ab 45 Sekunden schlägt er fehl (D-373). Wer die Warnung
     sieht (auch am grünen CI-Lauf), bringt die Zeit gleich wieder unter 30 Sekunden.
  3. Entwickeln gegen `python -m pytest tests/core` (bei Bedarf zusätzlich einzelne Dateien aus `tests/`).
  4. **Core-Test in der Schleife geändert** (Test war falsch oder die Anforderung hat sich geändert): Eintrag in
     `tests/core/AENDERUNGEN.md`. Nie einen Test abschwächen, nur damit er grün wird.
  5. Was nicht in die Core-Tests passt (Browser, Zufallstests, große Daten), kommt nach `tests/`
     (`test_browser_<feature>.py` bekommt automatisch den Marker `browser`).
  6. Ändert das Feature bestehendes Verhalten, die betroffenen Tests in `tests/` und `gesamt-tests/` anpassen und
     in `gesamt-tests/AENDERUNGEN.md` vermerken – auch die abgewählten (`--alle`, D-328).
  7. Merge auf main (kein Force-Push). Die CI lässt dort die Gesamttests laufen und veröffentlicht nur bei Grün.
- **Gesamttests** laufen nur in der CI auf main, in sechs parallelen Jobs mit je unter 5 Minuten: eigene Tests
  (`tests/core`, `tests`), `gesamt-tests` ohne Browser in zwei Teilen, eigene Browsertests in zwei Teilen, `gesamt-tests` mit Browser. Lokal nur gezielt ausführen, nicht als Ganzes in der
  Entwicklungsschleife. Aufrufe in `tests/README.md`. Wird ein Job langsamer als 5 Minuten, Tests kürzen oder
  abwählen (`gesamt-tests/abgewaehlt.txt`), nicht das Budget anheben.
- Es gibt nur diese Tests: `tests/core`, `tests/` und `gesamt-tests/`. Die frühere Kopie von kontor-tests
  (`legacy-tests/`) ist seit D-328 entfernt; sie steht noch in der git-Geschichte.
- Keine Sonderfälle nur für Tests im Anwendungscode (kein Erkennen von Testumgebungen, keine auf Fixtures
  zugeschnittenen Ausnahmen).
- Im Wurzelverzeichnis keine Arbeits- oder Zwischenstände ablegen (D-327); Ergebnisse gehören in
  `ENTSCHEIDUNGEN.md`, die Spezifikation oder `tests/README.md`.

## Daten und Sicherheit

- Niemals echte Bank-, Mail- oder Kreditdaten, nur synthetische Testdaten
  (Test-IBANs mit Bankleitzahl 00000000, Adressen unter `example.invalid`).
- Banken, Broker und andere Institute, die der Anwender nutzt, nie beim Namen nennen: nicht in Code, Oberfläche, Tests, Dokumenten,
  Branchnamen oder Commits (D-384). Das Repository ist öffentlich.
- Keine Secrets anlegen oder erfragen. PIN und Tokens erscheinen nie in Logs,
  Datenbank oder Fehlermeldungen.
- Echte Plugins (FinTS, IMAP, ntfy) verbinden sich nur mit den konfigurierten
  Endpunkten; unkonfiguriert bauen sie keine Verbindung auf. Mock-Plugins nie
  mit Netzwerkzugriff. Eigene Prüfungen nur gegen Loopback-Attrappen, nie gegen
  echte Banken, Gmail/Google oder ntfy.sh.
- PIN, TAN und die interne TAN-Kennung des Plugins leben nur im Arbeitsspeicher
  (`SyncDienst`); nie in Datenbank, Logs, Antworten, Fehlermeldungen oder
  `repr()`. Validierungsfehler geben übergebene Werte nie wieder.
- Jede schreibende Operation auf dem Buchbestand (Konten, Empfänger, Tags,
  Buchungen, Regeln, Verdachte, Abstimmungen, gemerkte Kennungen) läuft in
  `protokoll.protokolliert(...)` bzw. über `aendern(...)` in `app.py` – genau
  eine Transaktion je Änderung (ab M4 auch Split-Vorlagen). Neue Tabellen des Buchbestands in
  `protokoll._TABELLEN` und in Protokollform/Wiederherstellung eintragen.
- Beträge sind immer ganze Cent (`int`), nie Gleitkomma – auch nicht im
  Datenbankschema oder in der Oberfläche (Umrechnung nur mit
  Ganzzahlarithmetik).

## Aufbau

| Pfad | Inhalt |
| --- | --- |
| `src/kontor/config.py`, `fehler.py` | Konfiguration und Fehlerklassen (python-api.md 2–3) |
| `src/kontor/app.py` | App-Fabrik, alle REST-Endpunkte, Fehlerformat, Header `X-Kontor-Modus` |
| `src/kontor/validierung.py` | strenge Prüfung von JSON-Körpern und Query-Parametern |
| `src/kontor/buch.py` | Fachlogik: Konten, Buchungen, Splits, Tags, Empfänger, Liste, Dubletten, Benachrichtigungen |
| `src/kontor/bankzugang.py` | Feature fints-camt: Bankzugang aus der Oberfläche (Speicherung, wirksame Konfiguration, TAN-Verfahren und Konten abrufen) |
| `src/kontor/sync.py` | M2: `SyncDienst` je App (Läufe, Übernahme, Abgleich, TAN, PIN, App-Uhr, Planer), `planer_takt` |
| `src/kontor/regeln.py` | M2: Regeln (Validierung, CRUD, Auswertung, Anwenden) und Vorschläge |
| `src/kontor/protokoll.py` | M3: Änderungsprotokoll (temporäre Trigger, Protokollform, Nettowirkung über eine lesende Zweitverbindung), Rückgängig mit Zustands- und Bezugsprüfung, Wirksamkeit |
| `src/kontor/lernmodell.py` | M4: Lernmodell (Merkmale, Naive Bayes mit `Fraction`, Trainingsmenge aus dem Buchbestand, Vorhersage, Anwenden) – keine Gleitkommazahlen, kein gespeicherter Zustand |
| `src/kontor/vorlagen.py` | M4: Split-Vorlagen (Validierung, CRUD, Erkennung, Aufteilen, Anwenden, Konto löschen) |
| `src/kontor/pflege.py` | M3: Empfängerverwaltung, Erfassungshilfe, Umbuchungen, Kontenabstimmung, Volltextsuche, Konto mit Buchungen löschen |
| `src/kontor/kredite.py` | M5: Kredite (Validierung, CRUD, Tilgungsplan mit Ganzzahlarithmetik, Ratenerkennung für Synchronisation und Zuordnen, Jahresabgleich, Bezüge, `verwaiste_entfernen`) |
| `src/kontor/wiederkehrend.py` | M5: Erkennung wiederkehrender Buchungen (ohne Zustand), Ereignisse und Benachrichtigungen |
| `src/kontor/monatsbericht.py` | Feature monatsbericht (D-206): Ausgaben eines Monats rein statistisch (`GET /api/berichte/monat`), nur lesend; Seite `app/monatsbericht.js`; enthält den gemeinsamen Lader `_laden` (Wirkung einer Buchung) |
| `src/kontor/auswertungen.py` | Feature berichte (D-217): Verträge, Jahr, Vorschau, Vermögen, Kategorien, Empfänger, Geldfluss, Datenqualität, Tags (`GET /api/berichte/<name>`, Tabelle `BERICHTE`), nur lesend; Oberfläche `app/berichte.js`, `berichte2.js`, `berichtsteile.js` unter `/berichte?art=<name>` (ein Tab) |
| `src/kontor/analysen.py` | Feature statistik (D-340): Berichte `trends`, `prognose`, `muster`, `preise` (Tabelle `BERICHTE`, in `app.py` zusammen mit `auswertungen.BERICHTE` registriert), nur lesend; Verfahren (Mann-Kendall, Sen, PELT, Kaplan-Meier, Gini, Holt-Winters) in `statistik.py`; Oberfläche `app/analysen.js` |
| `src/kontor/bestellmail.py` | Feature amazon-bestellnummer (D-208): Mails mit der Amazon-Bestellnummer einer Buchung als Dokumente anhängen (`mail_bestellnummer`), Tabelle `bestellmail` als Betriebszustand; Aufruf über `abgleich.nach_ereignis` |
| `src/kontor/berichte.py`, `export.py` | M5: Kontostandsverlauf, Einnahmen/Ausgaben; CSV- und PDF-Export (reportlab) der Buchungsliste |
| `src/kontor/sicherungspunkte.py` | D-302: Sicherungspunkte (Zeilendifferenzen, Anker, Prüfwert, Ausdünnen, Prüflauf, Herstellen als Sicherungsdatei, Einspielen nach `sicherungspunkte.md` 5.1); Seite `app/sicherung.js`; Kommandozeile `python -m kontor.sicherung stunde` |
| `src/kontor/sicherung_share.py` | D-341: Spiegel der Sicherungspunkte auf einem Share (`smb` über smbprotocol, `verzeichnis`), Einstellungen in `meta` (`share`), Passwort `share-passwort`; Spiegeln aus `Stundenlauf.einmal`, Liste und Einspielen aus dem Share; Oberfläche `app/sicherungshare.js` |
| `src/kontor/herstellen_skript.py`, `herstellen_vorlage.py` | D-343: `kontor-herstellen.py` für die Ordner der Sicherungspunkte (Vorlage nur mit Standardbibliothek, Schema beim Ablegen eingesetzt); abgelegt aus `Ablage.speichern` und vom Spiegel; SQLite-Datei als Wiederherstellungsdatei in `sicherung._sqlite_pruefen` |
| `src/kontor/nachweis.py` | Feature nachweis-pdf (D-303): Nachweis markierter Buchungen eines Bankkontos als PDF im Stil eines Kontoauszugs (`erstellen`, `angaben`, `hinweis` = Vergleich mit dem Bankumsatz), nur lesend; Download über `nachweisErstellen` in `app/konto.js` (ohne Dialog, D-316). `bankumsatz.py`: Umsätze, wie die Bank sie lieferte, je Kennung (Tabelle `bank_umsatz`, Betriebszustand, von `sync` gefüllt) |
| `src/kontor/kategorienuebersicht.py` | Feature kategorien-uebersicht (D-311): Beträge je Kategorie für die Kategorienseite (`GET /api/kategorien/uebersicht`), nur lesend; Seite `app/kategorien.js` (Kennzahlen, Suche, Zeitraum, Sortierung), Baum mit Werten in `kategorienBaum` (`baum.js`). Der Nachweis (`nachweis.py`) nimmt seit D-311 auch Kategorien |
| `src/kontor/kommentare.py` | Feature kommentare (D-354): Kommentare an Buchungen (Tabelle `buchung_kommentar`, Teil der Objektart `buchung`; Feld `kommentare` nur, wenn vorhanden); Oberfläche `kommentar…` in `app/konto.js` |
| `src/kontor/ketten.py` | Feature verkettung (D-377): Ketten zusammengehöriger Buchungen (Tabelle `buchung_kette`, Teil der Objektart `buchung`; Feld `kette` nur, wenn vorhanden), `ergaenzen` für das Einlesen der PayPal-Auszüge; Oberfläche `app/ketten.js`, Reihenfolge `buch._ketten_zusammen` |
| `src/kontor/paperless.py`, `plugins/paperless.py` | Feature paperless (D-357): Dokumente als Verweise auf Paperless-ngx; `PaperlessDienst` (Ausgang, Links, Hintergrundlauf), Zugriff über HTTP bzw. `MockPaperless`; Oberfläche `app/paperless.js` |
| `src/kontor/belegregeln.py` | Feature belegregeln (D-380): Buchungen nach einem Regelwerk mit Paperless abgleichen – Ausdrücke über Dokumente (`uebersetzen`, Kontext `dokument`), Regelwerk als Einstellung (`meta`, `paperless_regelwerk`), `vorschlagen` (nur Paperless), `zuordnen`; Oberfläche `app/belegregeln.js` |
| `src/kontor/paypal.py` | Feature paypal-konto (D-372): PayPal-Konten (`konto.extern_id` = `paypal:konto:<eigene Adressen>`) aus CSV-Auszügen in Paperless – `lesen`, `auszug_sicht`, `einlesen` (Zahlungen, Umbuchung der Lastschriften, Anfangsbestand); Seite `app/paypal.js` |
| `src/kontor/kontoumsaetze.py`, `auszug.py` | Feature kontoumsaetze-csv (D-381): Verrechnungskonto eines Depots aus CSV in Paperless – `lesen`, `auszuege_sicht`, `einlesen` (Umsätze, Umbuchungen, Anfangsbestand); Seite `app/kontoumsaetze.js`. `auszug.py` und `app/auszuege.js`: Gemeinsames mit PayPal (Probelauf, Stand, Anfangsbestand, Aufbau der Seite) |
| `src/kontor/sicherung.py` | M9: Datensicherung (eigenes Schema der Sicherungsdatei `SPALTEN`, Version `SCHEMAVERSION`), Prüfung nach sicherung.md 5.1, Inhaltsprüfung in einer App-Datenbank im Arbeitsspeicher, Probelauf, Einspielen |
| `src/kontor/anbieter/` | D-230: Anbieter-Beschreibungen für den Mail-Abgleich (`amazon.toml`, `paypal.toml`, Zusatzdateien aus `anbieter_verzeichnis`); `__init__.py` liest, prüft und wertet sie aus; Format in `ANBIETER.md`. Änderungen an den mitgelieferten Dateien gegen `tests/test_anbieter_eigen.py` prüfen (Vergleich mit `tests/referenz_mailerkennung.py`) |
| `src/kontor/kontonamen.py` | Sammelbranch sammel3 (D-218): Kontonamen je Ebene eindeutig – `pruefen` (409 `konto_existiert`, aufgerufen am Ende von `protokoll.protokolliert`), `bereinigen` (Altbestand, Importe, Sicherung), `freier_name` |
| `src/kontor/umbuchung.py` | Sammelbranch sammel4 (D-242): Zuordnung von Hand auf Kategorie oder Bestandskonto (`zuordnen`, `mehrfach`, `gegenbuchungen`) hinter `PUT /api/buchungen/{id}/kategorie`; beim Bestandskonto Umbuchung, passende Gegenseite des Zielkontos wird zusammengeführt |
| `src/kontor/ausgleich.py` | Feature ausgleich-aufraeumen (D-280, kontostand.md 5): Ausgleichsbuchungen des Saldoabgleichs, die sich innerhalb von sieben Tagen aufheben – `gegenstueck` (beim Abruf), `aufraeumen`/`altbestand_aufraeumen`, `paare`, `zusammenfuehren`, `getrennt_lassen` (Betriebszustand in `meta`); Fenster `ausgleichDialog` in `app/haupt.js` |
| `src/kontor/kompression.py` | D-255: zlib für Mail-Dokumente und Rohfassungen im Mail-Spiegel (`packen`, `entpacken`; Verfahren `zlib`, `''`, `NULL` = Altbestand) |
| `src/kontor/datenschutz.py` | Feature datenschutz-modus (D-367): Positivliste, Prüfung und Schwärzung im Datenschutzmodus, angewandt in `endpunkt` (`app.py`); Zustand in `geraetesperre.py` |
| `src/kontor/geraetesperre.py` | D-345: Sperr-PIN je Gerät, Zustand des Datenschutzmodus (D-367) |
| `src/kontor/dokumente.py` | Feature dokumente (D-123): Dokumente an Buchungen, Inhalte nach SHA-256; Verweise auf Paperless siehe `paperless.py` |
| `src/kontor/erwartung.py`, `erstattung.py`, `abgleich.py` | erwartete und geplante Zahlungen (D-128, D-238), Erstattungen (D-359) und ihre Zuordnung nach jedem Abruf; Seite `app/erwartet.js` |
| `src/kontor/lernregeln.py`, `lernerklaerung.py` | automatisch angelegte Regeln und ihre Prüfung (D-179, D-308); Begründung der Vorschläge (D-183) |
| `src/kontor/sonderposten.py`, `verdacht.py`, `verschieben.py` | Sonderposten in Berichten (D-300); Label „Verdächtig“ (D-157); Buchungen auf ein anderes Konto verschieben (D-110) |
| `src/kontor/aktualisierung.py` | Suche nach Releases, Update-Dienst und Rückfall (D-107, D-365) |
| `src/kontor/config_anzeige.py`, `text.py`, `mock_lerndaten.py` | Seite „Konfiguration“ (D-235); Textvergleiche und IBAN-Regeln; Lerndaten des Mock-Modus (D-181) |
| `src/kontor/db.py` | SQLite-Schema (Version `SCHEMA_VERSION`; `mails_packen` und `verkleinern` beim Start, D-255), WAL, Migration früherer Versionen ohne Datenverlust, Verbindungen, `checkpoint` |
| `src/kontor/geheimnisse.py` | M6: verschlüsselter Geheimnisspeicher (AES-256-GCM, Schlüssel aus systemd-creds oder Schlüsseldatei), `verwaiste_entfernen` |
| `src/kontor/mail.py` | M6: Postfächer (Buchbestand), Betriebszustand, OAuth2 mit PKCE, `zugang` (Token-Erneuerung, Ablauf, Widerruf), paralleler Abruf, Spiegel |
| `src/kontor/zustellung.py` | M6: Zustellung der Benachrichtigungen über das Benachrichtigungs-Plugin (erster Versuch, Wiederholung, Status) |
| `src/kontor/netz.py` | M6: ausgehende HTTP-Anfragen ohne Umleitungen/Proxy, TLS-Kontext mit `tls_ca_datei` |
| `src/kontor/importer/` | KMyMoney- und GnuCash-Import (`gnucash.py`: XML und SQLite, SQLite nur als Kopie im Arbeitsspeicher geöffnet) und `ImportErgebnis` |
| `src/kontor/plugins/` | Bank-/Mail-/Benachrichtigungs-Schnittstellen, Mock-Plugins, FinTS (python-fints, camt), IMAP (imaplib, XOAUTH2), ntfy |
| `src/kontor/anmeldung.py` | M7: Haushaltskonto (scrypt), Sitzungen (nur SHA-256 des Tokens gespeichert, CSRF-Token per HMAC abgeleitet), Bremse, Einrichtungscode, Kommandozeile `passwort-setzen` |
| `src/kontor/schutz.py` | M7: äußerste ASGI-Hülle: Netz → Sitzung → Herkunft → CSRF → Größe; Sicherheitsköpfe an jeder Antwort |
| `src/kontor/betrieb/` | M7: ausgelieferte systemd-Units, sysusers, `kontor.env`, Drop-in (Paketdaten) |
| `src/kontor/testinstanz.py`, `betrieb/kontor-test.*` | Feature testinstanz (D-205): zweite Instanz für einen Entwicklungsbranch (Mock-Modus, bereinigte Datenkopie); Kommandozeile `python -m kontor.testinstanz`; Bedienskript `betrieb/kontor-test.sh` und Anleitung `TESTINSTANZ.md` (D-213) |
| `src/kontor/demowelt.py`, `demodaten.py` | Feature demodaten (D-285): erfundener Haushalt für die Testinstanz – `demowelt` erzeugt Umsätze und Mails samt Wahrheit (rein, reproduzierbar) und die Mock-Datendatei; `demodaten.aufbauen` baut die Mock-Datenbank nur über die REST-Schnittstelle (ASGI im selben Prozess, simulierte Uhr); Kommandozeile `python -m kontor.demodaten`, aufgerufen von `python -m kontor.testinstanz demo` (`kontor-test demo`, ohne Anmeldung, Zusatz-Umgebungsdatei über ein Drop-in) |
| `src/kontor/betrieb/kontor-https.sh`, `HTTPS.md` | D-239: Betrieb nur über HTTPS mit Tailscale Serve – `kontor-https einrichten/status/zurueck` stellt Haupt- und Testinstanz um (drei Variablen der Umgebungsdateien, Sicherung `*.vor-https`); `kontor-test.sh` schaltet die Freigabe der Testinstanz ein und aus. Tests mit Attrappen: `tests/test_https_skript_eigen.py` |
| `src/kontor/__main__.py` | M7: Startmodul `python -m kontor` (ohne Argumente, Logging nach stderr, uvicorn) |
| `src/kontor/web/` | M8: Hülle `index.html`, Service Worker `sw.js`, Anmeldeseite `anmelden.html`; unter `oeffentlich/` Stile `app.css`, Symbole, Manifest und die ES-Module `app/` (`kern`, `ui`, `baum`, `konto`, `seiten`, `einstellungen`, `haupt`), ohne externe Ressourcen |
| `src/kontor/VERSION`, `version.py`, `release.py` | Versionsnummer `MAJOR.MINOR`, Build-Angaben aus `build.json`, Kommandozeile der Release-CI (D-105) |
| `.github/workflows/release.yml` | CI: bei jedem Push auf main Gesamttests in sechs Jobs, danach Release mit Minor + 1; Major nur von Hand (D-105) |
| `.github/workflows/alle-tests.yml` | D-328: wöchentlicher Volllauf aller Tests mit `--alle` (auch abgewählte), blockiert kein Release; rot = nachziehen |
| `tests/core/` | Core-Tests der Entwicklungsschleife (Marker `core`, zusammen unter 30 Sekunden) |
| `tests/` | eigene Tests je Feature; `test_browser*.py` mit Marker `browser` |
| `gesamt-tests/` | Gesamtsuite: gekürzte frühere Abnahmetests mit eigener `pytest.ini`, Fixtures und Generator |
| `spec/` | Spezifikation |
| `docs/screenshots/` | D-323: Bilder der README und `erzeugen.py` (Playwright, Demodaten, Mock-Modus); nach sichtbaren Änderungen an der Oberfläche neu erzeugen |

## Hinweise ab Meilenstein 4

- Stufenfolge neuer Bankumsätze in `sync._abgleichen_und_buchen`: Vorlage →
  Regel → Standardkategorie → Lernmodell (nur `lernmodell_automatisch`) →
  „Unkategorisiert“. Das Lernmodell wird je Bankkonto einmal zu Beginn
  trainiert; für Umsätze mit eigener Gegen-IBAN nie befragt.
- Gelöschte Bankkonten (synchronisation.md 16): `sync_konto_zustand` trägt
  die Entscheidung (Betriebszustand, nicht protokolliert); der Status wird
  immer abgeleitet. Wiederherstellende Kontozuordnungen werden in
  `sync_wiederherstellung` vermerkt, damit Rückgängig den Eintrag behält
  (protokoll.md 6.4). Nach M4-Datenmodelländerungen auch an Meilenstein 9
  (Datensicherung) denken.
## Hinweise ab Meilenstein 9 (Datensicherung)

- **Jeder neue fachliche Zustand gehört in die Sicherung** (sicherung.md 2.3):
  neue Tabelle des Buchbestands in `sicherung.SPALTEN`, `BUCH_TABELLEN`,
  `_LOESCHEN` und ggf. `ZAEHLER` eintragen, neue Objektart in
  `protokoll.OBJEKTE` (damit `anzahl` und Inhaltsprüfsumme sie erfassen) und
  `OBJEKTE_JE_VERSION`; `SCHEMAVERSION` der Sicherungsdatei erhöhen und für die
  alte Version eine Migration beim Einspielen vorsehen (3.4). Geheimnisse
  (PIN, Tokens) nie, auch nicht verschlüsselt.
- Das Einspielen ersetzt den Buchbestand in `protokoll.protokolliert` (eine
  Änderung `sicherung_einspielen`); der Zustand je Bankkonto wird vorher/nachher
  in `sicherung_zustand` vermerkt, damit Rückgängig/Wiederholen ihn herstellen
  (protokoll.md 10.2). Während des Einspielens hält `SyncDienst.ohne_lauf()`
  die Laufsperre.

## Hinweise ab Meilenstein 5

- Kredite: Tabellen `kredit`, `kredit_zuordnung`, `kredit_abgleich` (eine
  Objektart `kredit` in `protokoll._TABELLEN`). Zuordnungen haben bewusst
  keinen Fremdschlüssel auf Buchungen; `protokoll.protokolliert` ruft am Ende
  jeder Operation `kredite.verwaiste_entfernen` auf (Zuordnung gelöschter
  Buchungen entfällt in derselben Änderung). Konten mit Kreditbezug sind nicht
  löschbar (`kredite.konto_pruefen`).
- Stufenfolge neuer Bankumsätze: Kreditrate (Stufe 0) → Vorlage → Regel →
  Standardkategorie → Lernmodell → „Unkategorisiert“.
- Sicherungsdatei Schemaversion 2: Kredittabellen; `kredit` steht in `anzahl`
  und Inhaltsprüfsumme nur, wenn Kredite vorhanden sind
  (`sicherung.OBJEKTE_OPTIONAL`); Sicherungen der Version 1 werden ohne
  Kredittabellen gelesen (`TABELLEN_AB`). Künftige Objektarten genauso.
- Wiederkehrende Buchungen, Berichte und Export haben keinen Zustand; nur
  Benachrichtigungen werden gespeichert (je Schlüssel höchstens eine).
- Beträge im PDF/CSV nur über Ganzzahlarithmetik formatieren (`export.betrag_text`).

## Hinweise ab Meilenstein 6

- **Geheimnisse** (PIN, TAN, Tokens, Client-Secret, ntfy-Token, Schlüssel, `state`/`code_verifier`) nie in
  Datenbank (nur Chiffretext in `geheimnis`), Logs, Antworten, Fehlermeldungen, `details`, `repr()`, Sicherung
  oder Kommandozeile. Bibliotheks-Logger: `fints` ist stillgelegt (`plugins/fints.bibliothek_stilllegen`), das
  Zugriffsprotokoll von uvicorn ohne Abfrageteil (`app.protokolle_absichern`). Fremde Ausnahmetexte nie
  weitergeben (`raise … from None`).
- **Neue Benachrichtigungen** wie bisher in die Tabelle schreiben; die Zustellung erledigt `zustellung.py`
  (Trigger setzt `ausstehend`, erster Versuch am Ende jeder REST-Anfrage und jedes Planer-Takts). Antworten, die
  Benachrichtigungen enthalten, erst nach der Zustellung lesen.
- **Postfach-Betriebszustand** hängt an `adresse_cf`; alles ohne Postfach entfernt `geheimnisse.verwaiste_entfernen`
  am Ende von `protokoll.protokolliert`. Sicherungsdatei Schemaversion 3 (`postfach`, nur bei Vorhandensein in
  `anzahl`).
- Planer-Takt in der Reihenfolge von `synchronisation.md` 18.2 (`SyncDienst.takt`).

## Hinweise ab Meilenstein 7

- **Neue Endpunkte sind automatisch geschützt** (`schutz.py`); öffentlich sind nur die Pfade aus
  `sicherheit.md` 3.1 (`schutz.OEFFENTLICH`). Neue Upload-Endpunkte in `schutz.UPLOADS` eintragen.
- Anmeldedaten (`anmeldung_konto`, `sitzung`) sind Betriebszustand: nie in `protokoll._TABELLEN`, nie in
  `sicherung.SPALTEN`. Zeiten der Anmeldung immer nach `time.time()`, nie nach der Mock-Uhr.
- Weboberfläche: kein Inline-Skript, keine `on…`-Attribute, kein `eval`/`new Function` (CSP
  `script-src 'self'`); schreibende `fetch`-Aufrufe nur über `api()` in `app/kern.js` (sendet `X-Kontor-CSRF`).
  Browsertests nicht mit `page.wait_for_function("…")` (String-Auswertung), sondern `warte_js`.
- Lange Lesezugriffe: Filter als unkorrelierte Teilabfragen (`b.id IN (SELECT …)`), in korrelierten
  Teilabfragen mit `+s.konto_id` den falschen Index vermeiden. Leistung prüfen mit
  `python -m pytest -m leistung` (eigene Messung: `/home/claude/impl/werkzeug/messen.py`, nicht im Repo).
- Beenden: `SyncDienst.beenden` (Frist, `_schreib_sperre`/`_abbruch`), danach `db.checkpoint`.
- Die Leistungstests (Marker `leistung`) laufen nicht in der CI; nach Änderungen an langen Lesezugriffen von Hand:
  `cd gesamt-tests && python -m pytest --alle -m leistung`.

## Hinweise ab Meilenstein 8 (Oberfläche)

- Vertrag ist `oberflaeche.md`: `data-testid`, Rollen, Zustandsattribute (`data-geladen`, `data-bereit`,
  `data-layout`, `data-betrag` in Cent …). Texte aus dem Buchbestand nur über `h()`/`textContent`, nie HTML.
- Jede Operation mit Wirkung auf den Buchbestand in der Oberfläche läuft über `aktion()` (`kern.js`): legt den
  Rückgängig-Eintrag an und lädt danach mit dem Stand des Servers neu (`oberflaeche.neuLaden`). Dialoge mit
  `danach: () => d.schliessen(true)` vor dem Neuladen schließen; Fehler in Dialogen über `imDialog`.
- Neue REST-Endpunkte in `openapi.yaml` eintragen (`tests/core/test_schnittstelle_vollstaendig.py` vergleicht beide Seiten). Neue Seiten in
  `SEITEN` von `tests/test_browser_befund_korrekturen.py` (axe-Prüfung, D-361).
- Gestaltung (D-362): Symbole nur aus `symbole.css` (`sym("name")` in `kern.js`, `var(--sym-name)` in CSS), nie Emojis; Schriftgrößen
  und Radien nur über `--t-…`/`--radius…`. `tests/core/test_gestaltung.py` prüft das. Karten der Startseite: `app/start.js`.
- Neue Routen in `SPA_ROUTEN` (`app.py`) **und** in `ROUTEN` (`haupt.js`) eintragen; neue Moduldateien in
  `DATEIEN` von `sw.js` (eigener Test). Keine Sammelroute für GET (würde 405 der REST-Pfade verdecken).
- Browsertests: eigene `tests/test_browser*.py`, dazu `cd gesamt-tests && python -m pytest -m browser -n 2`.

## Hinweise zum Bankabruf über FinTS/camt (Feature `fints-camt`, D-197 bis D-201)

- Das AqBanking-Plugin (M10) ist entfallen; es gibt nur noch `mock` und `fints`. Umsätze kommen über `HKCAZ`
  (camt.052.001.02–.08, `plugins/fints.CAMT_FORMATE`); bietet die Bank camt an, nie auf MT940 ausweichen.
- Bankzugang aus der Oberfläche: `bankzugang.py` (Speicherung in `meta`, Schlüssel `bank_…`; Betriebszustand, nie
  Protokoll oder Sicherung, nie die PIN). `SyncDienst._plugin_holen` nimmt die wirksame Konfiguration; nach
  jeder Änderung `plugin_verwerfen()`. Aufrufe mit Bankverbindung nur unter der Laufsperre (`bankzugang._Gesperrt`).
- TAN beim Dialogbeginn: `konten(tan=…)`/`umsaetze(tan=…)` setzen denselben Dialog fort; die interne Kennung
  verlässt den Arbeitsspeicher nie (Oberfläche bekommt einen eigenen `vorgang`).
- Diagnoseprotokoll (D-203): `plugins/fints_diagnose.py` arbeitet mit einer Positivliste. Neue Angaben nur
  aufnehmen, wenn sie keine persönlichen Daten sind (nie Werte aus Kontoverbindungen, Kennungen, Referenzen,
  Freitexte ohne `bereinigen`); der Test `test_diagnose_enthaelt_keine_persoenlichen_daten` muss sie abdecken.
- Übergang alter Kennungen: `sync_kennung_alt` (einmal gefüllt, `meta.bank_uebergang`) und
  `SyncDienst._uebergang_abgleichen`.

## Hinweise ab Meilenstein 11 (Kontostand, Kategorien, Zusammenführen)

- `umsaetze()` aller Bank-Plugins liefert `plugins.bank.Umsatzliste` mit `saldo` (`BankSaldo` oder None); keine
  neue öffentliche Plugin-Methode. Saldoabgleich in `SyncDienst._saldo_abgleichen` (D-102), Ergebnis als JSON in
  `sync_lauf_konto.saldo_abgleich`.
- Buchungsliste: `unterkonten` bildet die Kontenmenge über `buch._listenkonten`; `buchungen_laden(konten=…)`.
- Oberfläche: Kontoansicht kennt `istKategorie` (Spalte `konto`, Filter `filter-konto`), URL ohne
  Vorgabesortierung (D-104).

## Hinweise zum Sammelbranch `feature/sammel3` (D-218 bis D-226)

- Neue Konten nie mit rohem `INSERT` und fremdem Namen anlegen, ohne `kontonamen.freier_name` oder die Prüfung zu
  bedenken: gleichnamige Geschwister lehnt `protokolliert` mit 409 ab.
- Die Standardkategorie je Empfänger ist entfallen (D-219); die Stufenfolge oben gilt ohne sie. Das Feld
  `standardkategorie_id` bleibt in der Empfängerform und ist immer `null`.
- Bestätigungs-Tags heißen „<Name>-Bestätigt“ (`personTag`/`personVonTag` in `app/kern.js`, D-262). Die Namen stehen
  in `KONTOR_BENUTZER` (`config.benutzer`, `GET /api/benutzer`, `PERSONEN` in `kern.js`, D-324); nie feste Namen im
  Code. Ohne Personen entfällt jedes Bestätigen mit Namen, bei genau einer gilt sie ohne Rückfrage.
- `/statistik` und `GET /api/statistik` gibt es nicht mehr (D-221); `/tags` ist neu (D-225).
- Geplante Zahlungen (D-238): Wiederholung in `erwartung_wiederholung` (Teil der Objektart `erwartung`,
  Sicherungsdatei Schemaversion 10); Fortsetzung und Rücknahme in `erwartung.folge_anlegen`/`folge_entfernen`, Vorschau über
  `erwartung.geplante`. Das Feld `wiederholung` erscheint nur, wenn eine besteht.
- Erstattungen (D-359): `erstattung.py`, Tabelle `erwartung_erstattung` (Teil der Objektart `erwartung`; Feld `erstattung` nur, wenn
  vorhanden). Geplante Zahlungen gleicht `abgleich._geplante` auch ohne `mail_abgleich` ab. Der Dialog `zahlungDialog`
  (`app/erwartet.js`) dient Seite und Kontoblatt.
- Dokumente bestehen ohne Buchung nur an von Hand geplanten Zahlungen (D-360, `dokumente._AN_GEPLANTEN`); wer „hängt an keiner
  Buchung“ prüft, bedenkt das. Ziel beim Anhängen in der Oberfläche über `dokumentZiel` (`kern.js`).
- Änderungsprotokoll: Seite `/protokoll` und Einzelheiten je Änderung liegen in `app/aenderung.js` (D-237, D-294;
  Quellen mit Bezeichnung und Farbton in `QUELLEN`, Filter in `FILTER`). Neue Felder der Protokollform
  bekommen dort einen Namen in `FELD_NAMEN` (sonst erscheint der Schlüssel) und ggf. eine Deutung in `wertText`.

## Hinweise zum Sammelbranch `feature/sammel4` (ab D-242)

- `kategorie_id` der Zuordnung von Hand kann ein Bestandskonto sein (D-242). Wer Buchungen nach „genau ein
  Gegensplit“ behandelt, muss Umbuchungen aus zwei Bestandssplits bedenken (`umbuchung.ziel_split`).
- Die Synchronisation hängt einen Umsatz an eine bestehende Umbuchung, deren Seite auf diesem Konto noch keinen
  Bankumsatz trägt (Betrag gleich, Datum im Fenster `umbuchung_fenster_tage`).
- Regeln, Vorlagen und Lernmodell kennen weiter nur Kategorien als Ziel.

## Hinweise zum Kopfabruf (Feature `kopfabruf`, D-243)

- Mit `mail_nur_koepfe` kann eine Zeile in `mail_nachricht` nur Kopfzeilen tragen (`inhalt = 0`, `text` leer,
  `roh` NULL). Wer Text oder Rohfassung einer Mail braucht, die nicht über die Vorauswahl kam, lädt vorher mit
  `MailDienst.inhalt_laden` nach (Netz, nie in einer offenen Transaktion).
- Jede Anbieter-Beschreibung braucht eine Vorauswahl (`absender` und/oder `betreff`); `Anbieter.gehoert` immer mit
  Absender **und** Betreff aufrufen.

## Hinweise zur Speicherung von Mails (Feature `mail-schlank`, D-255)

- `dokument_inhalt.inhalt` und `mail_nachricht.roh` nie direkt lesen: `dokumente.inhalt_bytes(con, sha)` bzw.
  `dokumente.spiegel_roh(con, zeile)` (Zeile mit `roh`, `roh_verfahren`, `roh_sha256`) liefern die Originalbytes.
  Schreiben nur über `dokumente.inhalt_speichern` bzw. `dokumente.spiegel_packen`.
- Wer eine gespiegelte Mail als Dokument anlegt, ruft danach `dokumente.spiegel_verweisen` auf (keine zweite Kopie).

## Hinweise zu Paperless (Feature `paperless`, D-357)

- Ein Dokument hat genau eins: `sha256` (im Ausgang) oder eine Zeile in `dokument_paperless` (Verweis). Wer Inhalte braucht,
  rechnet bei `dokumente.inhalt_lesen` mit `None` und holt sie über `paperless_ruf` (Netz, nie in einer offenen Transaktion).
- In Abfragen mit `NOT IN (SELECT sha256 FROM dokument)` die `NULL` ausschließen, sonst trifft die Bedingung nie.
- Neue Fehler nur als feste Codes in `PaperlessFehler.TEXTE`; `JE_DOKUMENT` trennt Ablehnungen einzelner Dateien von
  Verbindungsfehlern. In Paperless nie ein Dokument löschen.
- D-368: 403 an `documents/<id>/…` ist ein Fehler je Dokument, nie der Verbindung. Liegt eine Datei schon in Paperless, die Nummer im
  Ausgang merken (`IM_PAPERLESS`), sonst entstehen Doppel. Die Attrappe in `tests/test_paperless_eigen.py` verhält sich wie 3.6.3.
- Ohne Postfach (`mitMail()` in `kern.js`, D-369) zeigt die Oberfläche nichts, was von abgerufenen Mails lebt; neue Einstiege ebenso.

## Hinweise zum Regelwerk für Paperless (Feature `belegregeln`, D-380)

- Der Kontext `dokument` hat einen eigenen Übersetzer (`belegregeln.uebersetzen`): neue Felder in `FELDER` und `Dokument`, nicht in `ausdruck.py`.
- Neue Einstellung in `sicherung.EINSTELLUNGEN`: Ältere Sicherungsdateien kennen sie nicht. `einstellungen_setzen` lässt sie dann stehen, und
  `sicherungspunkte.nach_einspielen_pruefen` nimmt sie vom Sollwert aus; beides zusammen ergänzen.

- D-382: Der Abgleich löst die übrigen Anhänge der Buchung; die Oberfläche nennt sie dem Server einzeln (`entfernen`), nie pauschal.

## Hinweise zu den Kontoumsätzen (Feature `kontoumsaetze-csv`, D-381)

- Änderungen an `auszug.py` und `app/auszuege.js` treffen PayPal und Kontoumsätze; beide Testdateien laufen lassen.
- Kennungen `<quelle>:<Ziffern>` (`ist_umsatz`; die Quelle ist frei, D-384) nennen ihr Konto nicht; das Konto folgt aus dem Split (`kontoumsaetze.konten`). Neue Ausnahmen für Umbuchungen gehören in
  `_kandidaten`, nicht in die allgemeine Erkennung (`pflege.py`).

- Neue Vorsätze in `buchung_extern` in `kontoumsaetze.ANDERE` und `app/kontoumsaetze.js` eintragen, sonst gelten sie als Umsatz eines Auszugs.

## Hinweise zum PayPal-Konto (Feature `paypal-konto`, D-372)

- Mehrere PayPal-Konten: nie „das“ PayPal-Konto annehmen, sondern `paypal.konten(con)`; das Konto eines Auszugs folgt aus `Auszug.adresse`.
- Kein eigener Zustand: Was eingelesen ist, sagen die Kennungen `paypal:<Transaktionscode>`; was fehlt, die Bewegung
  ohne Kennung. Bankbuchungen gleichen die Zahlungen aus (D-375): nie Ersatzbuchungen, nie Kategorien beim Einlesen vergeben.
- Zuordnung zur Bank: Die Bankreferenz entscheidet (`_passt_referenz`, D-378); `False` schlägt Betrag, Zeit und Händler.
- Hängt ein Feature etwas Neues an Buchungen, zieht es beim Umbuchen mit um: `_Lauf._angaben_verschieben` ergänzen.
- Fehlertexte nennen nur Spalten und Zeilennummern, nie Werte der CSV. Testauszüge baut `tests/core/paypal_hilfen.py`.

## Hinweise zum PDF-Betrachter (Feature `pdf-handy`, D-371)

- `app/pdfansicht.js` zeichnet PDF mit PDF.js (`web/oeffentlich/vendor/pdfjs`), wo der Browser es nicht im Rahmen kann. Beim Aktualisieren
  die `legacy`-Fassung nehmen, `.mjs` in `.js` umbenennen und Worker, Schriften und `*_nowasm_fallback.js` aus derselben Version kopieren.
- Ein neuer Knopf in der Kopfleiste braucht am Handy Platz: `test_kopfleiste_passt_mit_allen_knoepfen` erweitern.

## Hinweise zu den Einstellungen (Feature `einstellungen`, D-207)

- `app/einstellungen.js`: Bereiche (`BEREICHE`), Adresse `/einstellungen?bereich=<name>` (ein Tab), Suche über
  `VERZEICHNIS`. Eine neue Einstellung bekommt `data-einstellung="<schlüssel>"` und einen Eintrag im Verzeichnis
  (Titel, Synonyme); Seltenes gehört in `erweitert(…)`. Stand des Bereichs in `staende()` nachführen.
- Bisherige `data-testid` der Einstellungen nicht umbenennen. Eigener Rauchtest: `tests/test_browser_einstellungen.py`.

## Hinweise zu den Demodaten (Feature `demodaten`, D-285)

- Der Aufbau benutzt nur REST. Ändert ein Feature Anfragen oder Antworten, die `demodaten.py` verwendet, schlägt
  `tests/core/test_demodaten.py` fehl; dann den Aufbau nachziehen. Neue Funktionen, die sich zeigen lassen
  sollen, bekommen Stoff in `demowelt.py` (Umsätze, Mails) und einen Schritt in `demodaten.py`.
- Nur erfundene Angaben (Test-IBANs, `example.invalid`); nie aus einer Datenbank oder Datei lesen.
- Die ausgelieferte `kontor-test.service` nicht für die Demo ändern (`betrieb.md` 9); Demo-Einstellungen gehören
  in `testinstanz.DEMO_ENV`.

## Hinweise zum Logo der Testinstanz (Feature `testinstanz-logo`, D-286)

- Im Mock-Modus liefert `app.py` unter den Adressen der Symbole die Dateien `web/oeffentlich/testinstanz-icon*`
  und ändert Namen und Farbe in Manifest, Hülle und Anmeldeseite (`TEST_NAME`, `TEST_FARBE`, `_als_testinstanz`).
  Ein neues Symbol im Manifest braucht deshalb auch eine Fassung für die Testinstanz und einen Eintrag in
  `TEST_SYMBOLE`.

## Hinweise zur Versionierung (D-105)

- Die Version nie von Hand in `VERSION` ändern; das macht nur die Release-CI beim Push auf main. Nach einem
  Merge daher `git pull` (die CI committet „Version x.yy veröffentlicht“ auf main).
- Neue Angaben im About-Fenster über `GET /api/version` (`app.py`) und `ueberOeffnen` (`haupt.js`).

## Hinweise zur automatischen Aktualisierung (Feature `update-automatisch`, D-365)

- Ein Merge auf main ist kurz danach überall installiert: Installationen suchen alle 5 Minuten und spielen Releases selbst ein.
- Das Update-Programm (`aktualisierung.ausfuehren`) läuft mit dem Code der alten Version, während es deren Dateien tauscht:
  nichts erst in Funktionen importieren. In Verzeichnisse von `kontor` nie als root schreiben (`_als_kontor`).
- Der Rückfall erkennt nur, dass Kontor nicht startet. Migrationen gehören deshalb in den Start (`db.schema_anlegen`), nie in
  einen späteren Hintergrundlauf.

## Hinweise ab Meilenstein 17 (Tabs, Gegenbuchung)

- Jede Ansicht ist ein Tab (`app/tabs.js`, Router `zeigen` in `haupt.js`): inaktive Tabs hängen nicht im Dokument,
  behalten aber DOM und Seitenobjekt. Seiten können `aktualisieren()` (Neuladen nach Änderung, auch für veraltete
  Tabs), `layoutGeaendert()`, `wiederAngefordert()` (Anfordern über Navigation) und `buchungZeigen(id)` anbieten.
- Filter der Kontoansicht über `urlSchreiben` melden sich mit `oberflaeche.urlGeaendert()` beim Tab.
- Browser-Speicher nur in `try` lesen/schreiben (M17 1.6).

## Hinweise zur Tastaturbedienung (Feature `tastatur`, D-287)

- Bereichswechsel mit der Vortaste `w` und F6 liegt in `app/haupt.js` (`BEREICH_ZIELE`, `bereichTaste`). Eine Seite
  mit eigenen Bereichen bietet `bereiche()` an: Liste aus `{ taste, text, tun, el }` in der Reihenfolge von F6
  (Vorbild `konto.js`). Hinweis, Hilfe und Befehlspalette lesen dieselbe Liste.
- `w` darf auf keiner Seite ein Kürzel ohne Vortaste werden.
- D-370: Jeder Eintrag im Menü einer Buchung hat ein `kuerzel` (Core-Test); `o` gehört überall dem Kontextmenü. Neues Anklickbares
  bekommt den Fokus oder einen gleichwertigen Weg; Trefferlisten unter Suchfeldern nutzen `trefferPfeile` (`ui.js`).
- Belegung nach D-292 (`oberflaeche.md` 46): keine Satzzeichen; `u`/`d`/`U`/`D` (bewegen) und `h` (Hilfe) sind
  global und dürfen im Kontoblatt nicht ohne Vortaste belegt werden. Neue Kürzel in `KUERZEL` (`konto.js`) mit
  Bedingung für die Hilfe (`eine`, `person`, `bestand`); Seiten ohne `bereiche()` melden ihre `w`-Ziele in
  `BLATT_ZIELE` und ihre Listentasten in `HILFE_LISTE` (`haupt.js`).

## Hinweise zur sofortigen Wirkung im Kontoblatt (D-289, D-290)

- Aktionen auf Buchungen im Kontoblatt laufen über `Kontoansicht.sofort(ids, patch, ausfuehren, optionen)` statt
  direkt über `aktion()`: `patch(b)` ändert die geladene Buchung so, wie es der Server tun wird (Regeln dort
  nachlesen und in `tests/core/test_aktionen_sofort.py` gegen die REST-Schnittstelle absichern), `ausfuehren()`
  schickt die Anfragen. Steht die Wirkung nicht fest, ein leerer `patch`.
- Werte für die Anfrage (z. B. „welche Buchungen sind noch unbestätigt“) vor dem Aufruf von `sofort` bestimmen;
  danach sind die geladenen Buchungen schon geändert.
- Neue Tags über `tagHolen` (`kern.js`) anlegen. Browsertests warten nach solchen Aktionen auf
  `data-ausstehend="0"` an `seite-konto`, bevor sie mit Zeilen weiterarbeiten.

## Hinweise zu den Sicherungspunkten (Feature `sicherung-stuendlich`, D-302)

- Neuer fachlicher Zustand gehört wie bisher in `sicherung.SPALTEN`; die Sicherungspunkte (`sicherungspunkte.py`)
  lesen genau diese Tabellen. Ein Feld, das sich ohne fachliche Änderung bewegt, gehört in `BEGLEIT` (sonst entsteht
  bei jedem Lauf ein Punkt).
- Das Änderungsprotokoll wird gekürzt (`protokoll.kuerzen`): Nichts darf ältere Protokolleinträge als dauerhafte
  Quelle voraussetzen. Herkunft angelegter Buchungen über `buchung_herkunft`.
- Sperrenfolge: erst `Ablage.gesperrt()` (Dateisperre), dann eine Schreibtransaktion der Datenbank, nie umgekehrt.

## Hinweise zum Share der Sicherungspunkte (Feature `sicherung-smb`, D-341)

- Auf dem Share nur im Ordner der eigenen Ablage schreiben oder löschen (`kontor-sicherung/<modus>/<ablage>/`).
- Fremde Ausnahmetexte der SMB-Bibliothek nie weitergeben; Fehler nur als feste Codes (`ShareFehler`). Das Passwort
  steht nie in Antworten, Logs oder `repr()`.
- Eine neue Marke eines Punkts in `sicherungspunkte.MARKEN`, `openapi.yaml` (Enum) und `MARKEN` in `app/sicherung.js`.
- `herstellen_vorlage.py` nur mit der Standardbibliothek (Python 3.8) schreiben; sie läuft ohne Kontor (D-343). Neue
  Felder im Punktformat dort nachziehen.
- REST-Endpunkte über `endpunkt` sind einfache Starlette-Routen (D-342): nur `request`, Rückgabe als Dict oder Response.
- Punkte sind Einträge in Monatsarchiven `punkte-JJJJ-MM.zip` (D-348): Bytes eines Punkts nur über `Ablage.rohdaten`,
  Archive nur über `archiv_lesen`/`archiv_schreiben`; Einträge erst nach `speichern` entfernen (`aufraeumen`). Tests
  beschädigen Punkte mit `punkt_ersetzen`, nicht durch Überschreiben einer Datei.

## Hinweise zu den Regelgruppen (Feature `regelgruppen`, D-295)

- Die Reihenfolge der Regeln ist „eigene vor automatisch angelegten“, je Gruppe `prioritaet`, `id`
  (`regeln._REIHENFOLGE`). Wer Regeln in Reihenfolge braucht, nimmt `regeln.regeln_liste`/`aktive_regeln`, nie ein
  eigenes `ORDER BY prioritaet`.

## Hinweise zur Prüfung automatischer Regeln (Feature `regelpruefung`, D-308)

- Die Anlagebedingungen automatischer Regeln stehen nur einmal in `lernregeln.verletzt`; Anlegen (`anlegen`) und
  Prüfen (`pruefen`, `GET /api/regeln/pruefung`) benutzen beide diese Funktion.
- `empfaenger_lernregel_sperre` ist seit D-308 ohne Wirkung (nur noch Altdaten). Eine neue automatische Regel
  verhindert nur eine bestehende Regel: die automatische des Empfängers (gleich welcher Zustand) oder eine Regel, die
  seine jüngste Buchung trifft (aktiv oder deaktiviert).

## Hinweise zu Kontotyp und Kontoinhaber (Feature `konto-typ-inhaber`, D-312)

- `art` eines Bestandskontos ist änderbar (nur innerhalb `bestand`). Wer Konten nach Art behandelt, darf sich nicht
  darauf verlassen, dass die Art seit dem Anlegen gleich ist.
- Kreditkonten speichern nach der Vorzeichenkonvention; umgedreht wird nur in der Anzeige des Kontos selbst
  (`vorzeichen(konto)` in `kern.js`, `Kontoansicht.vz`: die geladenen Buchungen tragen den angezeigten `betrag`).
  Was an den Server geht, mit `this.vz` zurückrechnen (Vorbild `betragSplits`).
- Inhaber in `konto_inhaber` (Objektart `konto`); `konto_dict(r, inhaber)` setzt `inhaber` nur, wenn vorhanden.

## Hinweise zum Entsperren über die Sitzung (Feature `entsperren-sitzung`, D-344)

- Jede gültige Sitzung trägt den Datenschlüssel des Geheimnisschutzes in `sitzung_schluessel` (verpackt mit einem
  Schlüssel aus dem Token, `Geheimnisspeicher.sitzung_beachten`, aufgerufen aus `Schutz` über `nach_sitzung`).
  Wer Sitzungen löscht, entfernt auch deren Zeilen (`anmeldung._sitzungsschluessel_loeschen`); wer den Schutz
  sperrt, ausschaltet oder die Hülle verwirft, löscht alle (`sitzungen_vergessen`). Betriebszustand: nie
  Protokoll, Sicherung oder Sicherungspunkte.

## Hinweise zur Sperr-PIN je Gerät (Feature `geraete-pin`, D-345)

- `geraetesperre.py`; die Hülle (`Schutz`, Parameter `geraet_gesperrt`) antwortet gesperrt mit 423 außer für
  `geraetesperre.FREI`. Ein neuer Endpunkt, der auch gesperrt erreichbar sein muss, gehört dorthin.
- Zeiten über `geraetesperre.jetzt()` (Systemuhr; Tests verstellen sie per monkeypatch). Tabellen `geraet` und
  `sitzung_geraet` sind Betriebszustand; die Bindung endet in `anmeldung._sitzungsschluessel_loeschen`.
- Oberfläche: Sperrseite und `visibilitychange` in `haupt.js` (`geraet…`), 423 meldet `api()` als Ereignis
  `kontor-geraet-gesperrt`.
- D-351 „im Zweifel verdeckt“: Aufdecken nur über `geraetAufdecken`/`geraetSperrseiteSchliessen` nach einer
  Bestätigung des Servers, nie im Fehlerzweig. `serverKontakt.zeit` (`kern.js`) zählt nur erfolgreiche Antworten außer
  `/api/geraet…`, und zwar ab dem Absenden (D-374, `bestaetigt`). Der Merker `kontor.geraet` (nur `pin`, `frist`) wird in `haupt.js` geschrieben und in `thema.js`
  gelesen; beide Stellen zusammen ändern.

## Hinweise zum Datenschutzmodus (Feature `datenschutz-modus`, D-367)

- `datenschutz.FREIGABEN` ist eine Positivliste: Ein neuer Endpunkt ist im Modus gesperrt, bis er dort mit Schwärzung (und bei
  Schreibzugriffen mit Prüfung) steht. Neue Felder mit Kontoständen oder Einnahmen in einer freigegebenen Antwort dort verdecken; der
  Vergleich in `tests/test_datenschutz_eigen.py` findet Lücken, soweit die Demodaten das Feld füllen.
- Oberfläche: Beträge nur über `betragEl`/`betragText` zeigen; wer damit rechnet oder zeichnet, prüft `istVerdeckt`. Einen gesperrten
  Bereich zeigt `geschuetzteFlaeche()`, `fehlerMelden` fragt bei `datenschutz_gesperrt` nach der Sperr-PIN.

## Codequalität vor jedem Meilenstein

- **Vor Beginn jedes neuen Meilensteins** die Codequalitätsanalyse nach
  `refactor.md` („Ablauf der Analyse“) wiederholen: Kennzahlentabelle um eine
  Zeile ergänzen, Bewertung und Maßnahmenliste (`R-xx`) fortschreiben, als
  eigenen Commit („Mx: Codequalitätsanalyse“) vor der ersten Änderung des
  Meilensteins.
- Verschlechtert sich eine Kennzahl gegenüber der Vorzeile (mehr mypy-Fehler,
  mehr Funktionen mit radon D/E/F, echte SQL-Funde), die Ursache benennen und
  eine Maßnahme anlegen. Echte SQL-Funde und neue unbegründete breite
  `except` vor dem Meilenstein beheben.
- Refactorings ändern kein Verhalten; Maßstab sind die Gesamttests.
  Neue Funktionen mit C901 ≤ 15, Überschreitungen begründen.

## Arbeitsablauf

1. `pip install --break-system-packages -e ".[test]"` im Wurzelverzeichnis.
2. Entwicklungsschleife: `python -m pytest tests/core` (siehe oben).
3. Gezielte Läufe aus `tests/` und `gesamt-tests/` nach Bedarf; Browsertests starten eigene Server auf freien
   lokalen Ports und beenden sie wieder.
4. Oberfläche prüfen: Server im Mock-Modus starten (siehe README), Seiten und Assets abrufen; gestartete
   Server-Prozesse danach beenden.
5. Nach dem Merge den CI-Lauf auf main ansehen (`gh run list --branch main`); ist ein Job rot oder über
   5 Minuten, sofort beheben.

## Git

- `user.name` „Kontor Impl-Thread“; E-Mail und Signierung nicht ändern.
- Auf dem Feature-Branch in kleinen Schritten committen und pushen; main nur per Merge. Keine Pull Requests,
  kein Force-Push. Nach einem Merge `git pull` (die CI committet „Version x.yy veröffentlicht“ auf main).
- Im Projektchat immer auf Deutsch.

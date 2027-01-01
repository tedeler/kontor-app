# Kontor

**Kontor** ist die selbst gehostete Finanz-App für den Haushalt. Umsätze kommen per FinTS direkt von der Bank, Regeln
und ein Lernmodell schlagen die Kategorie vor, Belege hängen an der passenden Buchung, und 16 Berichte zeigen, wohin
das Geld geht. Alles läuft auf deinem eigenen Server: ohne Cloud-Konto, ohne Werbung, ohne Datenweitergabe.

<picture>
  <source media="(prefers-color-scheme: light)" srcset="docs/screenshots/kontoansicht-hell.png">
  <img src="docs/screenshots/kontoansicht-dunkel.png" alt="Kontoansicht des Girokontos: Buchungsliste mit Datum,
  Empfänger, Verwendungszweck, Kategorie, Tags, Status, Betrag und laufender Summe; rechts die Einzelheiten einer
  Amazon-Buchung mit Bestellnummer, Buchungssätzen und Bestätigung.">
</picture>

<p align="center"><sub>Alle Bilder zeigen einen erfundenen Demo-Haushalt (<code>python -m kontor.demodaten</code>).</sub></p>

**Neugierig?** In fünf Minuten läuft Kontor bei dir mit genau diesem Demo-Haushalt, ganz ohne Bank und ohne echte
Daten: [Schnellstart im Mock-Modus](#schnellstart-im-mock-modus). Oder gleich richtig:
[Installation in einer VM](INSTALLATION-VM.md) bzw. [im LXC-Container](#installation-als-systemd-dienst-im-proxmox-lxc-container).

### Ein Blick hinein

| | |
| :---: | :---: |
| <img src="docs/screenshots/startseite-dunkel.png" width="420" alt="Finanzübersicht: Vermögen abzüglich Schulden mit Verlauf, Einnahmen und Ausgaben des laufenden Monats, die nächsten Zahlungen mit Hinweis auf einen drohenden Minusstand und die Konten mit Saldo."> | <img src="docs/screenshots/geldfluss-dunkel.png" width="420" alt="Bericht Geldfluss für ein Jahr: Flussbild vom Einkommen links zu Lebensmitteln, Freizeit, Wohnen, Zinsen, Mobilität, Einkäufen, Versicherungen, Tilgung und Sparkonten rechts."> |
| **Finanzübersicht** – Vermögen, laufender Monat und was als Nächstes abgeht | **Geldfluss** – woher das Geld kommt und wohin es geht |
| <img src="docs/screenshots/monatsbericht-dunkel.png" width="420" alt="Monatsbericht November: Kacheln für Ausgaben, Hochrechnung, Einnahmen, Übrig und Buchungen, darunter der Verlauf der Ausgaben im Vergleich zu den Vormonaten."> | <img src="docs/screenshots/regeleditor-dunkel.png" width="420" alt="Regeleditor für die Regel „Restaurant am Wochenende“ mit Ausdruck links und Testbereich rechts, der die getroffenen Buchungen der letzten zwölf Monate zeigt."> |
| **Monatsbericht** – wie der Monat läuft und wie er ausgeht | **Regeleditor** – jede Regel sofort an echten Buchungen testen |
| <img src="docs/screenshots/lernmodell-dunkel.png" width="420" alt="Einzelheiten einer Café-Buchung mit Vorschlag des Lernmodells und aufgeklapptem Abschnitt „Warum dieser Vorschlag?“, der die Gründe einzeln aufführt."> | <img src="docs/screenshots/einstellungen-dunkel.png" width="420" alt="Einstellungen, Bereich Daten und Sicherung: Paperless einrichten, stündliche Sicherungspunkte öffnen, Share einrichten."> |
| **Warum dieser Vorschlag?** – das Lernmodell erklärt sich | **Einstellungen** – übersichtlich, mit Suche |

| | | | |
| :---: | :---: | :---: | :---: |
| <img src="docs/screenshots/handy-start-dunkel.png" width="200" alt="Finanzübersicht auf dem Handy: Vermögen mit einem Balken je Monat, darunter die Konten mit Saldo."> | <img src="docs/screenshots/handy-konto-dunkel.png" width="200" alt="Kontoansicht auf dem Handy: Buchungen als Karten mit Empfänger, Datum, Kategorie und Betrag."> | <img src="docs/screenshots/handy-bericht-dunkel.png" width="200" alt="Monatsbericht auf dem Handy mit Kacheln für Ausgaben, Hochrechnung, Einnahmen und Buchungen."> | <img src="docs/screenshots/handy-teilen-dunkel.png" width="200" alt="Chat auf dem Handy: Eine geteilte Buchung erscheint als Nachricht mit Empfänger, Betrag, Datum, Konto, Kategorie, Verwendungszweck und Link; darunter die Frage „Weißt du, was das war?“ und die Antwort."> |
| **Immer dabei** – als App installierbar | **Ein Wisch bestätigt** – der nächste wählt die Kategorie | **Der Monat im Blick** – auch auf dem kleinen Bildschirm | **Kurz nachfragen** – Buchung per Messenger teilen |

## Was Kontor für dich erledigt

**Umsätze holen sich von selbst.** Kontor ruft deine Konten per FinTS ab (camt, mit TAN-Verfahren wie photoTAN), auf
Wunsch alle paar Stunden. Doppelte Umsätze erkennt es, Umbuchungen zwischen eigenen Konten führt es zusammen, und den
Kontostand gleicht es mit dem der Bank ab.

**Kategorien fast ohne Zutun.** Regeln schreibst du als Ausdruck oder im Baukasten und siehst sofort, welche Buchungen
sie treffen. Für den Rest schlägt ein Lernmodell eine Kategorie vor und sagt dir, warum. Es rechnet auf deinem Server
und lernt nur aus deinen Buchungen. Ist ein Muster eindeutig, legt Kontor auf Wunsch selbst eine Regel an. Vorschläge
bleiben als solche markiert, bis du sie bestätigst.

**Belege finden ihren Platz.** Dokumente hängst du als Datei, Foto oder E-Mail an eine Buchung. Mit
**[Paperless-ngx](#belege-in-paperless-ngx)** liegen sie dort, wo sie hingehören: Kontor verweist darauf, und am
Dokument in Paperless steht ein Link zurück zur Buchung. „Mit Paperless abgleichen“ sucht nach deinem Regelwerk die
passenden Rechnungen zu beliebig gewählten Buchungen. Aus Postfächern (Gmail über OAuth2, IMAP mit App-Passwort) hängt
Kontor Mails mit der Amazon-Bestellnummer von selbst an die Zahlung.

**PayPal wird durchschaubar.** Aus den CSV-Auszügen von PayPal entsteht ein eigenes Konto: Statt „PayPal“ siehst du
Händler und Artikel, und jede Zahlung ist mit ihrer Lastschrift verkettet. Auch das Verrechnungskonto eines Depots
lässt sich [aus CSV einlesen](#paypal-und-verrechnungskonto-aus-csv), jeweils erst als Probelauf.

**16 Berichte, vom Überblick bis zur Statistik.** Monat mit Hochrechnung, Jahresvergleich, Geldfluss, Verträge und Abos
mit Preisänderungen, Vermögen. Dazu die Prognose des Kontostands als Fächer mit Risiko, Trends und Brüche je Kategorie,
Muster im Verhalten und deine persönliche Teuerung. Einmaliges wie ein Autokauf lässt sich als Sonderposten ausnehmen.

**Nichts vergessen, was noch kommt.** „Was kommt noch?“ zeigt geplante und erwartete Zahlungen. Streckst du etwas vor,
merkst du dir mit „Erstattung erwarten“, was zurückkommen soll; Kontor ordnet den Eingang zu. Kredite rechnet es
centgenau: Tilgungsplan, Sondertilgungen, Aufteilung in Zins und Tilgung, Jahresabgleich. Zu ungewöhnlichen Buchungen
und offenen TANs kommt auf Wunsch eine Push-Nachricht ([ntfy](#ntfy)).

**Für den ganzen Haushalt.** Ein gemeinsamer Login, und wer eine Buchung bestätigt oder kommentiert, steht mit Namen
dabei. Rückfragen klären Kommentare an der Buchung oder „Teilen…“: ein Kurztext für WhatsApp oder Signal, dessen Link
genau diese Buchung öffnet.

**Schnell zu bedienen.** Am Rechner mit Tabs, Mehrfachauswahl, Befehlspalette und einem Tastenkürzel für jeden Befehl.
Unterwegs als App auf dem Handy, mit Wischgesten. Hell oder dunkel.

**Fehler sind nicht schlimm.** Was du gerade geändert hast, nimmst du mit Strg+Z zurück. Für alles Ältere legt Kontor
stündlich Sicherungspunkte an, auf Wunsch gleich auch auf dein NAS, und du kehrst zu jedem davon zurück. Neue Versionen
installieren sich selbst; startet eine nicht, kommt die vorige zurück.

**Umsteigen ist leicht.** Kontor übernimmt deine Daten aus **KMyMoney**, **GnuCash** und **ALF-BanCo** und gibt
Buchungslisten als CSV und PDF wieder heraus, auf Wunsch als Nachweis im Stil eines Kontoauszugs.

### Was Kontor nicht ist

Kontor überweist nichts und löst keine Bankaufträge aus. Budgets, Fremdwährungen und Wertpapierdepots gibt es nicht,
und TAN-Verfahren mit reiner Freigabe in einer App (ohne TAN-Eingabe) werden nicht unterstützt. Kontor ist für einen
Haushalt mit gemeinsamem Login gedacht, nicht für mehrere getrennte Benutzerkonten.

## So schützt Kontor deine Zugänge und Daten

- **Bank und Postfächer nur lesend.** Kontor sendet an die Bank ausschließlich lesende FinTS-Aufträge (Konten,
  Umsätze, Kontostand) – Überweisungen oder andere Aufträge kann es gar nicht auslösen. Postfächer öffnet es nur
  lesend (`EXAMINE`, `BODY.PEEK`): Es verschiebt, löscht und markiert keine Mail, nicht einmal als gelesen. In
  Paperless löscht es nie ein Dokument.
- **Die Bank-PIN liegt nie im Klartext auf der Platte.** Du hast die Wahl:
  - *verschlüsselt über systemd-creds:* Die PIN wird mit `systemd-creds encrypt` an den Rechner (oder sein TPM)
    gebunden abgelegt; systemd stellt sie nur dem laufenden Dienst bereit.
  - *oder Eingabe in der Oberfläche:* Die PIN lebt dann nur im Arbeitsspeicher und ist nach einem Neustart weg.
    Auf Wunsch merkt Kontor sie sich: Dann liegt sie verschlüsselt in der Datenbank und lässt sich nur mit dem
    Login-Passwort oder einer noch gültigen Anmeldung wieder entschlüsseln.
- **Gespeicherte Zugangsdaten sind verschlüsselt.** App-Passwörter und OAuth-Tokens der Postfächer, das
  OAuth-Client-Secret, das ntfy-Token, das Paperless-Token und das Passwort des Shares liegen nur verschlüsselt
  (AES-256-GCM) in der Datenbank. Der Schlüssel kommt aus systemd-creds bzw. einer eigenen Schlüsseldatei; auf Wunsch
  schützt zusätzlich das Login-Passwort.
- **Geheimnisse bleiben, wo sie hingehören.** PIN, TAN, Passwörter und Tokens erscheinen nie in Logs,
  Fehlermeldungen, Antworten der Schnittstelle oder Sicherungsdateien.
- **Zugang nur für deinen Haushalt.** Gemeinsamer Login (Passwort mit scrypt gespeichert, Sperre nach
  Fehlversuchen), Zugriff nur aus dem Heimnetz bzw. dem eigenen Tailnet, auf Wunsch nur über HTTPS.
- **Sperr-PIN je Gerät.** War das Handy länger als fünf Minuten gesperrt oder Kontor so lange im Hintergrund,
  verlangt es vier Ziffern. Der Server prüft sie; nach fünf Fehlversuchen hilft nur das Haushaltspasswort.
- **Datenschutzmodus zum Herzeigen.** Ein Klick auf das Auge, und Kontostände und Einnahmen sind verdeckt; Ausgaben
  ansehen und zuordnen geht weiter. Der Server gibt die Zahlen gar nicht erst heraus
  ([Einrichtung](#sperr-pin-und-datenschutzmodus)).

Die Einrichtung steht unter [Installation, Schritt 4](#installation-als-systemd-dienst-im-proxmox-lxc-container)
und [Bankzugang einrichten](#bankzugang-fints-einrichten).

## Schnellstart im Mock-Modus

Im Mock-Modus arbeitet Kontor mit einer eigenen Datenbank und erfundenen Daten. Es baut keine Verbindung zu Bank,
Mailserver oder Push-Dienst auf. Du kannst also alles anklicken, ohne etwas kaputtzumachen.

Du brauchst Python ab 3.11 und einen Checkout dieses Repositories.

```bash
# 1. Installieren (in einer virtuellen Umgebung …)
python -m venv .venv && . .venv/bin/activate
pip install -e .
#    … oder systemweit, z. B. in einem Container:
#    pip install --break-system-packages -e .

# 2. Demo-Haushalt bauen: drei Jahre erfundene Buchungen, Mails und Regeln
python -m kontor.demodaten daten/kontor-mock.sqlite3 daten/demo-mock.json

# 3. Konfiguration über Umgebungsvariablen (Kommandozeilenargumente gibt es nicht)
#    Echt-Datenbank (wird im Mock-Modus NICHT angelegt):
export KONTOR_DATENBANK="$PWD/daten/kontor.sqlite3"
#    Mock-Modus mit eigener Datenbank daten/kontor-mock.sqlite3:
export KONTOR_MOCK_MODUS=ja
#    Bank und Postfächer des Demo-Haushalts:
export KONTOR_MOCK_DATEN="$PWD/daten/demo-mock.json"
#    die beiden erfundenen Personen des Demo-Haushalts (wer bestätigt hat):
export KONTOR_BENUTZER=Anna,Ben
#    Die Anmeldung bleibt aus (Vorgabe), siehe „Anmeldung ausprobieren“.

# 4. Server starten (127.0.0.1:8000; ändern über KONTOR_HOST/KONTOR_PORT)
python -m kontor
```

Jetzt im Browser **http://127.0.0.1:8000/** öffnen. Der gelbe Hinweis „Mock-Modus“ oben zeigt, dass du in der
Spielwiese bist. Ein guter erster Rundgang:

1. **Finanzübersicht:** Vermögen, laufender Monat und die nächsten Zahlungen.
2. **Konten → Girokonto:** die Buchungsliste. Klick auf eine Buchung zeigt rechts die Einzelheiten.
3. **Konten abrufen** (Pfeile oben) und **Mail-Blatt → Mails abrufen:** Die letzten Tage sind noch unbearbeitet, es
   kommen neue Umsätze und Belege herein.
4. **Berichte → Monat** und **Geldfluss:** wie der laufende Monat dasteht und wohin das Geld fließt.
5. **Regeln:** eine Regel öffnen und im Testbereich sehen, welche Buchungen sie trifft.

Beenden mit Strg+C (bzw. `SIGTERM`): Kontor beendet einen laufenden Abruf geordnet und schreibt das WAL in die
Datenbankdatei zurück. Von vorn beginnen: Server beenden, `daten/kontor-mock.sqlite3` (samt `-wal`/`-shm`)
löschen und Schritt 2 wiederholen.

<details>
<summary>Statt des Demo-Haushalts: kleine Testdateien importieren, uvicorn, Prüfung des Modus</summary>

Ohne Schritt 2 und ohne `KONTOR_MOCK_DATEN` startet Kontor mit leerer Mock-Datenbank und eingebautem
Mock-Datensatz. Synthetische KMyMoney-Dateien lassen sich dann in einer zweiten Shell importieren:

```bash
curl -F datei=@gesamt-tests/fixtures/kmy/standard.kmy http://127.0.0.1:8000/api/import/kmymoney
```

Weitere Dateien: `gesamt-tests/fixtures/kmy/minimal.kmy`, `sonderfaelle.kmy`, `dubletten.kmy` usw. Eine
`.kmy`-Datei lässt sich auch in der Oberfläche unter **Import** hochladen (bei eingeschalteter Anmeldung nur so
oder mit Sitzungscookie und CSRF-Kopf). Ein zweiter Import derselben Datei ändert nichts; eine erweiterte Fassung
(z. B. erst `standard_bis_2023.kmy`, dann `standard.kmy`) fügt nur das Neue hinzu.

Statt `python -m kontor` geht auch uvicorn direkt (gleiche Umgebungsvariablen):

```bash
uvicorn --factory kontor.app:create_app --host 127.0.0.1 --port 8000
```

Im Mock-Modus meldet `GET /api/status` `"modus": "mock"`, und jede API-Antwort trägt den Header
`X-Kontor-Modus: mock`. Mock-Bank, Mock-Postfächer und Mock-Benachrichtigungen (Liste unter
`GET /api/mock/zustellungen`) bauen nie eine Verbindung auf; auf Wunsch stellt der Mock-Modus auch per ntfy zu
(Titel beginnt mit `[Mock]`).

</details>

## Wegweiser

**Ausprobieren**

[Schnellstart im Mock-Modus](#schnellstart-im-mock-modus) · [Synchronisation im Mock-Modus](#synchronisation-im-mock-modus-ausprobieren) · [Anmeldung ausprobieren](#anmeldung-ausprobieren)

**Installieren und betreiben**

| Thema | Wo |
| --- | --- |
| Installation in einer VM (Debian 13, mit Tailscale/HTTPS) | [INSTALLATION-VM.md](INSTALLATION-VM.md) |
| Installation im Proxmox-LXC-Container | [Installation als systemd-Dienst](#installation-als-systemd-dienst-im-proxmox-lxc-container) |
| Empfohlene Einstellungen für den Betrieb | [Empfohlene Konfiguration](#empfohlene-konfiguration-für-den-betrieb) |
| Login einrichten, Passwort vergessen | [Installation, Schritt 6](#installation-als-systemd-dienst-im-proxmox-lxc-container) · [Anmeldung ausprobieren](#anmeldung-ausprobieren) |
| Nur über HTTPS (Tailscale) | [HTTPS.md](HTTPS.md) · [Kurzfassung](#https) |
| Updates einspielen | [Updates](#updates) |
| Datensicherung und Wiederherstellung, auch auf ein NAS | [Datensicherung im Betrieb](#datensicherung-im-betrieb) |
| Sperr-PIN für das Handy, Datenschutzmodus | [Sperr-PIN und Datenschutzmodus](#sperr-pin-und-datenschutzmodus) |
| Testinstanz für einen Entwicklungsbranch | [TESTINSTANZ.md](TESTINSTANZ.md) · [Kurzfassung](#testinstanz-für-entwicklungsbranches) |

**Anbindungen**

| Thema | Wo |
| --- | --- |
| Bankzugang (FinTS/camt), TAN, Diagnose | [Bankzugang einrichten](#bankzugang-fints-einrichten) |
| Kontostand-Abgleich mit der Bank | [Kontostand bei der Synchronisation](#kontostand-bei-der-synchronisation) |
| Gmail-Postfächer (OAuth2) | [Gmail über ein eigenes Google-Cloud-Projekt](#gmail-über-ein-eigenes-google-cloud-projekt) |
| Anbieter für den Mail-Abgleich (Amazon, PayPal, eigene) | [ANBIETER.md](ANBIETER.md) |
| Belege in Paperless-ngx | [Belege in Paperless-ngx](#belege-in-paperless-ngx) |
| PayPal-Konto, Verrechnungskonto eines Depots | [PayPal und Verrechnungskonto aus CSV](#paypal-und-verrechnungskonto-aus-csv) |
| Push-Benachrichtigungen | [ntfy](#ntfy) |

**Konfiguration (alle Umgebungsvariablen)**

[Allgemein](#konfiguration) · [Sicherheit und Betrieb](#sicherheit-und-betrieb) · [Echte Anbindungen](#konfiguration-der-echten-anbindungen)

**Bedienung**

[Weboberfläche](#weboberfläche) · [Tastaturkürzel](#tastaturkürzel) · [Handy](#handy) · [Installation als App (PWA)](#design-und-installation-als-app-pwa)

**Mitentwickeln**

[Tests](#tests) · [Python-Schnittstelle](#python-schnittstelle-auszug) · [Dokumente im Repository](#dokumente-in-diesem-repository) · [Spezifikation](spec/konzept.md)

## Synchronisation im Mock-Modus ausprobieren

Die Mock-Bank liefert synthetische Umsätze bis zum simulierten „heute“; es wird nie eine echte Bank angesprochen.
Für die folgenden Schritte nimmst du am besten eine eigene, leere Mock-Datenbank; der Demo-Haushalt bleibt
daneben erhalten:

```bash
export KONTOR_DATENBANK="$PWD/daten/kontor.sqlite3"
export KONTOR_MOCK_MODUS=ja
export KONTOR_MOCK_DATENBANK="$PWD/daten/sync-mock.sqlite3"   # neu und leer
export KONTOR_MOCK_HEUTE=2024-06-30                # Startzeitpunkt der simulierten Uhr (12:00 UTC)
# optional: Datendatei der Gesamtsuite (3 Konten, Vormerkungen, Storno …)
export KONTOR_MOCK_DATEN=gesamt-tests/fixtures/mock/sync_daten.json
# optional: automatischer Abruf alle 60 Minuten (Planer-Thread im Server)
export KONTOR_SYNC_INTERVALL_MINUTEN=60
python -m kontor
```

1. **Regeln** → „Regel anlegen“, z. B. *"Frischekorb" in empfänger → Lebensmittel* (vorher unter **Kategorien**
   eine Aufwandskategorie anlegen). Sie greift im eingebauten Datensatz wie in `sync_daten.json`.
2. **Synchronisation** → „Jetzt synchronisieren“ (oder der Knopf mit den Pfeilen im Kopf). Fehlende Konten werden über die IBAN angelegt,
   neue Umsätze gebucht; Gegenkonto ist die Kategorie der ersten passenden Regel oder das technische Konto
   „Unkategorisiert“. Die Liste der Läufe zeigt je Konto, was neu, vorhanden, zusammengeführt oder zur Prüfung
   vorgelegt wurde. Ein zweiter Lauf erzeugt keine Dubletten.
3. **Kontoansicht** des Girokontos: Kategorien aus Regeln sind Vorschläge (Marke „Regel“). Annehmen oder ablehnen
   geht über die Leiste unten („Vorschläge annehmen“/„ablehnen“), das Kontextmenü oder die Tasten `a`/`A`.
4. **Mock-Uhr** (auf der Seite Synchronisation): Zeit vorstellen und erneut synchronisieren – neue Umsätze
   erscheinen, der Zeitraum überlappt den letzten Abruf um 14 Tage.
5. **TAN-Ablauf**: mit `KONTOR_MOCK_SZENARIO=tan_erforderlich` starten. Der Lauf pausiert, die Glocke oben zeigt
   eine Benachrichtigung, die TAN-Seite (`/tan/<id>`) zeigt Anweisung und QR-Bild mit „QR-Code speichern“ und
   „Teilen“. Richtige TAN: `123456` (bzw. `bank.tan` der Datendatei); nach 23:59:59 UTC des simulierten Tages läuft
   die Anforderung ab.
6. **PIN**: mit `KONTOR_MOCK_DATEN=gesamt-tests/fixtures/mock/sync_daten_pin.json` verlangt die Mock-Bank eine PIN
   (steht synthetisch in der Datei unter `bank.pin`). Ohne PIN scheitert der Lauf mit `bank_pin_fehlt`; die
   Oberfläche fragt dann im PIN-Dialog danach. Die PIN liegt nur im Arbeitsspeicher und ist nach einem
   Neustart oder einer Ablehnung durch die Bank weg.
7. **Fehlerfälle**: `KONTOR_MOCK_SZENARIO=bankfehler` bzw. `zeitueberschreitung` – der Lauf scheitert ohne
   Datenverlust, es entsteht genau eine Benachrichtigung je Fehlercode, solange sie ungelesen ist.

## Anmeldung ausprobieren

Im Mock-Modus:

```bash
export KONTOR_DATENBANK="$PWD/daten/kontor.sqlite3"
export KONTOR_MOCK_MODUS=ja
export KONTOR_ANMELDUNG=1
# Variante A: Passwort direkt setzen (liest eine Zeile von stdin; synthetisches Beispielpasswort)
echo 'Mein-Testhaushalt-2026' | python -m kontor.anmeldung passwort-setzen
python -m kontor
```

Variante B (wie im Betrieb): ohne Passwort starten. Kontor legt neben der aktiven Datenbank die Datei
`daten/kontor-mock.sqlite3.einrichtung` mit einem Einrichtungscode an (Rechte 0600, im Log steht nur der Pfad). Auf
**http://127.0.0.1:8000/anmelden** den Code (`cat daten/kontor-mock.sqlite3.einrichtung`) und das neue Passwort
(12–1024 Zeichen) eingeben. Unter **Einstellungen → Sicherheit** lässt sich das Passwort ändern (beendet alle
anderen Sitzungen) und abmelden (auch über die Befehlspalette).

Nach fünf falschen Passwörtern ist die Anmeldung 60 s gesperrt, jede weitere Fehleingabe verdoppelt die Sperre
(höchstens ein Tag); die Anmeldeseite zeigt die Restzeit. Passwort vergessen: auf dem Server
`python -m kontor.anmeldung passwort-setzen` (mit denselben `KONTOR_*`-Variablen bzw. `EnvironmentFile`)
ausführen.

## Installation und Betrieb

### Installation als systemd-Dienst im Proxmox-LXC-Container

> **Lieber eine eigene VM?** Die Schritt-für-Schritt-Anleitung für Debian 13 mit virtuellem TPM und Tailscale
> (HTTPS von Anfang an) steht in [INSTALLATION-VM.md](INSTALLATION-VM.md).

Kontor liefert alle Betriebsdateien im Paket `kontor.betrieb` aus (`kontor.service`, `kontor-sicherung.service`,
`kontor-sicherung.timer`, `kontor-update.path`, `kontor-update.service`, `kontor-test.service`, `kontor-test.env`,
`kontor-test.sh`, `kontor-https.sh`, `kontor.sysusers`, `kontor.env`, `pin-eingabe.conf`). Schritt für Schritt
(als root im Container, z. B. Debian 13 mit systemd):

1. **Container:** unprivilegierter LXC mit `nesting=1` (Vorgabe neuer Container; nötig für die Härtungsoptionen
   der Unit). Feste IP im Heimnetz, keine Portweiterleitung am Router.
2. **Pakete und Programm:**
   ```bash
   apt install python3 python3-venv git
   git clone https://github.com/tedeler/kontor-app /opt/kontor/src
   python3 -m venv /opt/kontor/venv
   /opt/kontor/venv/bin/pip install /opt/kontor/src
   B=$(/opt/kontor/venv/bin/python -c 'import importlib.resources as r; print(r.files("kontor.betrieb"))')
   ```
3. **Benutzer und Dateien:**
   ```bash
   install -m 0644 "$B/kontor.sysusers" /etc/sysusers.d/kontor.conf && systemd-sysusers
   install -d -m 0750 -o root -g kontor /etc/kontor
   install -m 0640 -o root -g kontor "$B/kontor.env" /etc/kontor/kontor.env
   install -m 0644 "$B/kontor.service" "$B/kontor-sicherung.service" "$B/kontor-sicherung.timer" \
     "$B/kontor-update.path" "$B/kontor-update.service" /etc/systemd/system/
   ```
   In `/etc/kontor/kontor.env` die ntfy- und Mail-Einstellungen eintragen (die Datei enthält **keine
   Geheimnisse**; Anmeldung, Heimnetz, `systemd-creds` und die Update-Suche sind voreingestellt). Den Bankzugang
   trägst du später in der Oberfläche ein.
4. **Geheimnisse verschlüsselt ablegen** (die PIN wird nie in eine Datei, Umgebungsvariable oder Kommandozeile
   geschrieben):
   ```bash
   systemd-ask-password -n "Banking-PIN:" | systemd-creds encrypt --with-key=host --name=kontor-bank-pin - /etc/kontor/kontor-bank-pin.cred
   openssl rand -base64 32 | systemd-creds encrypt --with-key=host --name=kontor-geheimnisschluessel - /etc/kontor/kontor-geheimnisschluessel.cred
   ```
   Mit TPM im Container `--with-key=tpm2` (oder ohne Angabe) statt `host`. Wer die PIN nur in der Oberfläche
   eingeben will: `install -D -m 0644 "$B/pin-eingabe.conf" /etc/systemd/system/kontor.service.d/pin-eingabe.conf`,
   nur den Geheimnisschlüssel anlegen und zusätzlich in `/etc/kontor/kontor.env` `KONTOR_BANK_PIN_QUELLE=eingabe`
   setzen (der Wert aus der Umgebungsdatei hat Vorrang vor dem im Drop-in).
5. **Starten:**
   ```bash
   systemctl daemon-reload
   systemctl enable --now kontor.service kontor-sicherung.timer kontor-update.path
   journalctl -u kontor -f          # Start-, Anmelde- und Fehlermeldungen
   curl -s http://127.0.0.1:8000/api/gesundheit
   ```
6. **Login einrichten:** Beim ersten Start legt Kontor `/var/lib/kontor/kontor.sqlite3.einrichtung` an (das
   Journal nennt den Pfad). `cat` dieser Datei liefert den Einrichtungscode; im Browser
   `http://<container-ip>:8000/anmelden` öffnen, Code und Haushaltspasswort eingeben. Alternativ direkt auf dem
   Server:
   `set -a; . /etc/kontor/kontor.env; set +a; sudo -u kontor -E /opt/kontor/venv/bin/python -m kontor.anmeldung passwort-setzen`.
7. **Daten übernehmen:** in der Oberfläche unter **Import** die KMyMoney-, GnuCash- oder ALF-BanCo-Datei hochladen.
8. **Bank verbinden:** [Bankzugang einrichten](#bankzugang-fints-einrichten).

Die Unit läuft als Benutzer `kontor` mit `ProtectSystem=strict`, leeren Capabilities,
`SystemCallFilter=@system-service`, nur IPv4/IPv6/Unix-Sockets und `UMask=0077`; Daten liegen in `/var/lib/kontor`
(`StateDirectory`, 0700). Ein Konfigurationsfehler beendet den Dienst mit Rückgabecode 2 ohne Neustartschleife
(`RestartPreventExitStatus=2`). Beim Stoppen hat ein laufender Abruf bis zu 20 s, danach schreibt Kontor das WAL
zurück – ein Snapshot oder eine Kopie von `kontor.sqlite3` ist dann vollständig.

### Bankzugang (FinTS) einrichten

Den Bankzugang trägst du in der Oberfläche unter **Einstellungen → Bank** ein. Er wird in der Datenbank gespeichert
(Betriebszustand: nicht im Änderungsprotokoll, nicht in der Datensicherung):

1. Server-Adresse, Bankleitzahl, Zugangsnummer und FinTS-Produkt-ID eintragen, „Bankzugang speichern“.
2. PIN eingeben und „PIN übergeben“. Die PIN liegt nur im Arbeitsspeicher des Servers; gespeichert wird sie
   allenfalls verschlüsselt über „PIN merken“ (Schutz der Geheimnisse mit dem Login-Passwort).
3. „TAN-Verfahren abrufen“, das gewünschte Verfahren wählen (z. B. photoTAN) und speichern.
4. „Konten abrufen“. Verlangt die Bank dabei eine TAN, erscheinen Grafik und Eingabefeld direkt darunter. Danach
   die Konten ankreuzen, die synchronisiert werden sollen.

Die Variablen `KONTOR_FINTS_*` sind nur eine Vorbelegung, solange in der Oberfläche nichts gespeichert ist. Umsätze
kommen als camt (`HKCAZ`); bietet die Bank camt an, weicht Kontor nie auf MT940 aus. Verlangt die Bank bei der
Synchronisation eine TAN (bei der Anmeldung oder für lange Zeiträume), wartet der Lauf auf der TAN-Seite.
Entkoppelte Freigaben in einer App (ohne TAN-Eingabe) werden nicht unterstützt.

**Diagnose:** Unter **Einstellungen → Bank** lässt sich ein Diagnoseprotokoll einschalten. Es zeigt, welche Segmente
und Rückmeldecodes mit der Bank ausgetauscht werden und wie Kontor entscheidet (Konten, camt-Format, TAN) – ohne
PIN, TAN, Zugangskennung, IBAN, Kontonummer, Namen, Beträge oder Umsätze. Es liegt im Arbeitsspeicher (Anzeige in
der Oberfläche) und im Log des Dienstes (`journalctl -u kontor | grep kontor.fints.diagnose`).

### Kontostand bei der Synchronisation

Jeder erfolgreiche Abruf eines Bankkontos bringt, wenn die Bank ihn meldet, den gebuchten Kontostand mit (FinTS:
`HKSAL` im selben Dialog; Mock nur mit `bank.anfangssalden` in der Datendatei). Weicht der Kontor-Saldo zum
Stichtag der Bank ab, entsteht eine Ausgleichsbuchung „Saldoausgleich Bank“ gegen „Korrekturen“ (Status
`importiert`, einzeln prüf- und löschbar) und eine Benachrichtigung. Die Seite `/sync` zeigt den letzten Abgleich
je Bankkonto. `KONTOR_SYNC_SALDO_ANGLEICHEN=0` schaltet den Abgleich ab.

Grenzen: Der erste Lauf holt nur 90 Tage – die erste Ausgleichsbuchung ist dann der fehlende Anfangsbestand. Wer
danach ältere Historie importiert, zählt sie doppelt und löscht die Ausgleichsbuchung. Eigene Buchungen, die die
Bank noch nicht gebucht hat, erzeugen einen Ausgleich, der beim späteren Zusammenführen mit dem Bankumsatz wieder
zurückgeglichen wird.

### Gmail über ein eigenes Google-Cloud-Projekt

1. In der Google Cloud Console ein eigenes Projekt anlegen, die **Gmail API** aktivieren und den
   OAuth-Zustimmungsbildschirm („Extern“, eigene Adressen als Testnutzer) einrichten. Scope:
   `https://mail.google.com/` (nur damit erlaubt Gmail IMAP; Kontor liest trotzdem nur – Ordner per `EXAMINE`,
   Inhalte per `BODY.PEEK[]`, nie `LOGIN`).
2. OAuth-Client vom Typ **Desktop-App** anlegen; Client-ID nach `KONTOR_OAUTH_CLIENT_ID`, das Client-Secret in der
   Oberfläche unter **Einstellungen → Mail → Erweitert** eintragen (wird verschlüsselt gespeichert, nie angezeigt).
3. Unter **Einstellungen → Mail** die Postfächer anlegen (Ordner und Absenderfilter über
   `PATCH /api/mail/postfaecher/{id}`) und auf der Seite des Postfachs je „Anmeldung starten“: Link öffnen,
   zustimmen; lädt die Umleitungsseite nicht (Browser nicht auf dem Server), die Adresse aus der Adresszeile
   kopieren und einfügen.
4. **Testmodus:** Refresh-Tokens laufen nach sieben Tagen ab. Kontor zeigt den Ablauf, warnt 24 Stunden vorher per
   ntfy und meldet Ablauf oder Widerruf einmal; das andere Postfach läuft weiter. Dauerhaft: das Projekt
   veröffentlichen („In production“, für den Eigengebrauch ohne Verifizierung möglich) und
   `KONTOR_OAUTH_REFRESH_GUELTIG_STUNDEN=0` setzen.

Welche Mails zu welchen Buchungen gehören, beschreiben die Anbieter-Dateien in [ANBIETER.md](ANBIETER.md).

### Belege in Paperless-ngx

Kontor arbeitet mit Paperless-ngx 2.14 bis 3.x zusammen. Unter **Einstellungen → Daten und Sicherung → Paperless
einrichten** trägst du Adresse und API-Token ein (das Token liegt im verschlüsselten Geheimnisspeicher).

- **Anhängen:** Was du in Kontor anhängst, überträgt es nach Paperless und behält danach nur den Verweis. Erst wenn die
  Prüfsumme des Originals dort stimmt, gibt Kontor seine Kopie auf. Ist Paperless nicht erreichbar, bleibt das Dokument
  in Kontor lesbar, und die Übertragung läuft später weiter.
- **Aus Paperless wählen** (`l`): vorhandene Dokumente verknüpfen; Kontor schlägt welche mit passendem Betrag oder
  Empfänger vor.
- **Mit Paperless abgleichen** (`L`): sucht zu einer oder mehreren Buchungen nach einem Regelwerk, etwa über die
  Amazon-Bestellnummer, eine Rechnungsnummer oder Händler und Betrag. Du bestätigst die Trefferliste. Die übrigen
  Anhänge der Buchung ersetzt der Abgleich dabei, außer du wählst das ab. Das Regelwerk steht auf der Seite **Regeln**.
- **Zurück zur Buchung:** In Paperless trägt jedes verknüpfte Dokument im Feld „Kontor“ einen Link zu seinen Buchungen.

Ohne Paperless bleiben die Dokumente in Kontor. Mit Paperless gilt: Die Dokumente selbst sichert Paperless, nicht die
Datensicherung von Kontor. E-Mails (`.eml`) nimmt Paperless nur mit Tika und Gotenberg an. Rechte an Dokumenten setzt
ein Arbeitsablauf in Paperless. Einzelheiten: [spec/api/paperless.md](spec/api/paperless.md).

### PayPal und Verrechnungskonto aus CSV

Beides liest CSV-Dateien, die in Paperless liegen, und nur, wenn du es anstößt. Ein Probelauf zeigt vorher, was
geschehen würde; das Einlesen ist eine einzige Änderung und lässt sich rückgängig machen.

- **PayPal** (**Import → PayPal-Auszüge einlesen**): Grundlage ist der Aktivitätenbericht von PayPal. Jede Zahlung wird
  eine Buchung auf deinem PayPal-Konto, die passende Lastschrift der Bank zur Umbuchung dorthin. So zählt jede Ausgabe
  genau einmal, und übrig bleibt dein PayPal-Guthaben. Mehrere PayPal-Konten sind möglich.
  Einzelheiten: [spec/api/paypal.md](spec/api/paypal.md).
- **Verrechnungskonto** (**Import → Kontoumsätze einlesen**): das Geldkonto eines Depots aus den CSV „Kontoumsätze“, mit
  Umbuchungen zu deinen anderen Konten. Wertpapiere führt Kontor nicht, nur die Geldbewegungen.
  Dateiformat: [spec/api/kontoumsaetze.md](spec/api/kontoumsaetze.md).

### ntfy

Eigener oder öffentlicher ntfy-Server; das Thema wirkt wie ein Passwort (schwer erratbar wählen) oder der Server
verlangt ein Zugriffstoken, das unter **Einstellungen → Benachrichtigungen** als „ntfy-Token“ eingetragen wird.
Jede Benachrichtigung erzeugt genau eine Push-Nachricht (TAN-Anforderungen und abgelaufene Mail-Anmeldungen mit
hoher Priorität, Links über `KONTOR_OEFFENTLICHE_URL`). „Test-Benachrichtigung senden“ prüft die Verbindung. Im
Mock-Modus kann ebenfalls per ntfy zugestellt werden (`KONTOR_BENACHRICHTIGUNG_PLUGIN=ntfy`), die Titel beginnen
dann mit `[Mock]`.

### Datensicherung im Betrieb

**Sicherungspunkte:** `kontor-sicherung.timer` ruft stündlich `python -m kontor.sicherung stunde` auf; zusätzlich
prüft der Dienst selbst jede Stunde (abschaltbar mit `KONTOR_SICHERUNG_IM_DIENST=0`). Ein neuer Punkt entsteht nur,
wenn sich etwas geändert hat. Kontor behält jeden Punkt der letzten 48 Stunden und danach je einen pro Tag (30 Tage),
Woche (26 Wochen) und Monat (24 Monate). Unter **Einstellungen → Daten und Sicherung → Sicherungspunkte öffnen**
wechselst du zu jedem Punkt zurück – und wieder vor. Vor jedem Wechsel und jedem Einspielen sichert Kontor den
aktuellen Stand als eigenen Punkt.

**Auf ein NAS spiegeln:** Auf der Seite **Sicherungspunkte** lässt sich ein Share einrichten (SMB oder ein eingehängtes
Verzeichnis). Kontor überträgt jeden neuen Punkt dorthin und prüft ihn nach dem Schreiben. Auch eine frisch installierte
Instanz kann von dort wiederherstellen.

**Ohne Kontor lesen:** Neben den Punkten liegt `kontor-herstellen.py`. Das Skript braucht nur Python (ab 3.8) und macht
aus einem Punkt eine SQLite-Datei, die du mit jedem SQLite-Werkzeug lesen und in Kontor einspielen kannst.

**Sicherungsdatei:** Den fachlichen Bestand gibt es auch als Datei (Einstellungen → Daten und Sicherung → „Sicherung
herunterladen“, `GET /api/sicherung`, Python `kontor.sicherung.erstelle_sicherung`): Konten, Buchungen mit Splits,
Kommentaren, Ketten und Verweisen auf Dokumente, Empfänger, Tags, Regeln, Dublettenverdachte, Abstimmungen,
Split-Vorlagen, Kredite, Postfächer (Adresse, Bezeichnung, Ordner, Filter), gemerkte Umsatzkennungen, Stand je
Bankkonto, ID-Zähler und Einstellungen – als ZIP mit `kontor.sqlite` und `manifest.json`. Nicht enthalten:
Änderungsprotokoll, PIN und andere Geheimnisse (Tokens, Client-Secret, ntfy-Token, Schlüssel), Bankzugang, abgerufene
Mails, Importvorgänge, Läufe, Benachrichtigungen und die Umgebungsvariablen. Von Hand bzw. in ein anderes Verzeichnis
(gleiche `KONTOR_*`-Variablen):

```bash
systemctl start kontor-sicherung.service      # sofort ein Sicherungspunkt (wenn sich etwas geändert hat)
python -m kontor.sicherung --verzeichnis /mnt/nas/kontor --behalten 30   # volle Sicherungsdatei als ZIP
```

Die Sicherungen liegen in `/var/lib/kontor/sicherungen` (Verzeichnisse 0700, Dateien 0600). Richte den Share ein oder
kopiere das Verzeichnis selbst an einen Ort außerhalb des Containers und ergänze Proxmox-Snapshots bzw. -Backups: Ein
Snapshot setzt die ganze Instanz samt Konfiguration schnell zurück, die Kontor-Sicherung ist klein, geprüft
(Prüfsummen) und lässt sich auf neuer Hardware einspielen. Eine Sicherung im laufenden Betrieb ist ein konsistenter
Schnappschuss; der Server muss dafür nicht angehalten werden.

Die Dateien enthalten sensible Finanzdaten: nur auf verschlüsselten bzw. zugriffsgeschützten Speichern ablegen.
Wiederherstellen unter **Einstellungen → Daten und Sicherung**: Datei wählen, „Prüfen“ zeigt den Unterschied je
Objektart (und betroffene abgestimmte Buchungen), danach „Einspielen …“ mit Bestätigung. Eine Mock-Sicherung lässt
sich nie in den Echtbetrieb einspielen und umgekehrt. Nach dem Einspielen holt die nächste Synchronisation Umsätze
nach, die seit der Sicherung gebucht wurden – jeden genau einmal. Die PIN wird bei Bedarf neu eingegeben.

### Sperr-PIN und Datenschutzmodus

Beides richtest du je Gerät unter **Einstellungen → Sicherheit** ein; Voraussetzung ist die Anmeldung
(`KONTOR_ANMELDUNG=1`).

- **Sperr-PIN:** vier Ziffern. Kontor fragt danach, wenn es fünf Minuten im Hintergrund war oder das Handy so lange
  gesperrt war. Ohne Verbindung zum Server bleibt der Inhalt verdeckt. Nach fünf falschen Eingaben endet die Sitzung,
  und das Haushaltspasswort öffnet wieder.
- **Datenschutzmodus:** Der Knopf mit dem Auge im Kopf schaltet ihn ein, zurück geht es mit der Sperr-PIN. Mit einer
  eigenen Datenschutz-PIN öffnet die Sperrseite Kontor gleich in diesem Modus. Kontostände und Einnahmen sind dann
  verdeckt; Kategorien, Tags, Status und Kommentare lassen sich weiter bearbeiten. Namen und Tage von Eingängen bleiben
  sichtbar. Einzelheiten: [spec/api/datenschutz.md](spec/api/datenschutz.md).

### Updates

Kontor fragt beim Start und alle 5 Minuten bei GitHub nach dem neuesten Release (`KONTOR_UPDATE_PRUEFEN=1` in der
Umgebungsdatei, voreingestellt; `0` schaltet das ab) und installiert es von selbst. Läuft gerade ein Bankabruf oder steht
eine TAN aus, wartet es damit. Offene Seiten bieten danach „Neu laden“ an.

**Rückfall:** Antwortet die neue Version nach dem Start nicht, stellt der Update-Dienst die vorige wieder her, und
zwar aus einer Kopie des venv. Hat die neue Version die Datenbank schon umgebaut, kommt auch deren Stand von
unmittelbar vor dem Update zurück. Eine zurückgenommene Version installiert Kontor nicht noch einmal von selbst, erst
die nächste.

Mit `KONTOR_UPDATE_AUTOMATISCH=0` installiert Kontor nichts von selbst: Gibt es eine neuere Version, trägt der
Versionsknopf unten in der Navigation einen Punkt. Im About-Dialog (Klick auf den Versionsknopf) startet
„Aktualisieren“ den Update-Dienst: `kontor-update.path` bemerkt den Auftrag, `kontor-update.service` (root) lädt das
Wheel des Releases, prüft dessen SHA-256 gegen GitHub, legt eine Sicherung an, installiert ins venv und startet Kontor
neu; die Datenbank wird beim Start ohne Datenverlust migriert. Ergebnis: About-Dialog bzw.
`journalctl -u kontor-update`. Von Hand geht es mit `git -C /opt/kontor/src pull`,
`/opt/kontor/venv/bin/pip install --upgrade /opt/kontor/src` und `systemctl restart kontor`.

### HTTPS

Kontor selbst spricht kein TLS. Für den Betrieb nur über HTTPS stellt `kontor-https einrichten` Tailscale Serve
davor (gültiges Zertifikat, Zugriff nur aus dem eigenen Tailnet) und stellt Haupt- und Testinstanz um; mit
`kontor-https zurueck` wieder zurück. Schritt-für-Schritt-Anleitung: [HTTPS.md](HTTPS.md). Mit einem anderen
Reverse-Proxy auf demselben Host: Kontor auf `127.0.0.1` binden, `KONTOR_SITZUNG_COOKIE_SECURE=1` und
`KONTOR_OEFFENTLICHE_URL=https://…` setzen (ohne die Adresse lehnt Kontor schreibende Anfragen mit 403 ab; es warnt
beim Start davor).

### PIN und Geheimnisschlüssel ohne systemd

Lehnt die Bank die PIN ab (oder sperrt den Zugang), verwendet Kontor die PIN bis zum nächsten Neustart des Dienstes
nicht mehr (Schutz vor Kontosperre). Ohne TPM: `--with-key=host` statt `tpm2`. Ohne systemd bleibt
`KONTOR_BANK_PIN_QUELLE=eingabe`; der Geheimnisschlüssel liegt dann als Datei mit Rechten 0600 neben der Datenbank
(wird beim ersten Speichern angelegt) – er gehört nicht in dieselbe Datensicherung wie die Datenbank.

### Testinstanz für Entwicklungsbranches

Einen Branch probierst du nicht über den Update-Dienst aus, sondern in einer zweiten, getrennten Instanz. Die
Hauptinstanz läuft dabei unverändert weiter. Schritt-für-Schritt-Anleitung und das Bedienskript `kontor-test` für
die wiederkehrenden Schritte: [TESTINSTANZ.md](TESTINSTANZ.md).

```bash
# als root; holt den Branch, installiert ihn nach /opt/kontor-test, kopiert die Daten und startet die Testinstanz
/opt/kontor/venv/bin/python -m kontor.testinstanz einrichten feature/<kurzname>
# danach im Browser: http://<container-ip>:8081  (Anmeldung mit dem Haushaltspasswort)
/opt/kontor/venv/bin/python -m kontor.testinstanz demo                # Demo-Haushalt zum Vorführen, ohne Anmeldung
/opt/kontor/venv/bin/python -m kontor.testinstanz stoppen             # Testinstanz anhalten
/opt/kontor/venv/bin/python -m kontor.testinstanz stoppen --loeschen  # … und die Datenkopie löschen
journalctl -u kontor-test -f
```

- Die Testinstanz (`kontor-test.service`, `/etc/kontor/kontor-test.env`) läuft im **Mock-Modus** auf Port 8081 mit
  einer Kopie der Datenbank in `/var/lib/kontor-test`. Sie verbindet sich weder mit Bank, Mailserver, ntfy noch
  GitHub; der Hinweisbalken „Mock-Modus“ und der Branchname unten in der Navigation zeigen, wo man ist.
- Die Kopie entsteht aus der laufenden Hauptinstanz (Online-Sicherung von SQLite, die Hauptdatenbank wird nur
  gelesen). Geheimnisse (gemerkte PIN, Tokens, verpackter Datenschlüssel), offene TAN-Anforderungen und der
  gespeicherte Bankzugang werden aus der Kopie entfernt. Die Unit bekommt keine Credentials und sieht
  `/var/lib/kontor` nicht.
- Jedes `einrichten` ersetzt Branch **und** Datenkopie; was in der Testinstanz geändert wurde, geht dabei verloren
  und kommt nie in die Hauptinstanz zurück. Migriert der Branch das Schema, betrifft das nur die Kopie.
- Die Testinstanz startet nicht von selbst beim Hochfahren, hat keine eigene Sicherung und wird vom Update-Dienst
  nicht angefasst. Der Port lässt sich in `/etc/kontor/kontor-test.env` ändern (die Datei bleibt bei erneutem
  Einrichten erhalten).
- Haupt- und Testinstanz teilen sich im Browser das Sitzungs-Cookie (gleicher Rechner, anderer Port): Wer
  angemeldet ist, ist es in beiden; eine neue Anmeldung in der einen meldet in diesem Browser die andere ab.
- Voraussetzung: `git` und Netzzugang zu GitHub und PyPI auf dem Server; das erste Einrichten legt eine eigene
  virtuelle Umgebung an und dauert länger.

## Konfiguration

Kontor liest seine Einstellungen ausschließlich aus Umgebungsvariablen (im Betrieb aus `/etc/kontor/kontor.env`).

| Variable | Bedeutung |
| --- | --- |
| `KONTOR_DATENBANK` | **Pflicht.** Pfad der SQLite-Datei für Echtdaten |
| `KONTOR_MOCK_MODUS` | `ja`/`1`/`true`/`on` = Mock-Modus; leer/`nein` = Echtbetrieb |
| `KONTOR_MOCK_DATENBANK` | Pfad der Mock-Datenbank; Vorgabe `<name>-mock<endung>` neben der Echt-Datenbank |
| `KONTOR_BANK_PLUGIN` | `mock` oder `fints` (Vorgabe: `mock` im Mock-Modus, sonst `fints`) |
| `KONTOR_MAIL_PLUGIN` | `mock` oder `imap` (Vorgabe entsprechend) |
| `KONTOR_MOCK_SZENARIO` | `normal`, `bankfehler`, `zeitueberschreitung`, `tan_erforderlich`, `token_ablauf`, `beitragsaenderung` (Umsätze mit `betrag_beitragsaenderung` in der Datendatei kommen mit diesem Betrag) |
| `KONTOR_MOCK_DATEN` | JSON-Datei im Format `kontor-mock-daten` (z. B. die von `python -m kontor.demodaten` geschriebene oder `gesamt-tests/fixtures/mock/mock_daten.json`); leer = eingebauter Datensatz |
| `KONTOR_MOCK_HEUTE` | simuliertes „heute“ (`YYYY-MM-DD`); im Mock-Modus startet die App-Uhr dann bei diesem Tag 12:00 UTC (stellbar über `PUT /api/mock/zeit` bzw. die Oberfläche) |
| `KONTOR_SYNC_INTERVALL_MINUTEN` | Abstand automatischer Läufe; `0` (Vorgabe) = kein automatischer Abruf |
| `KONTOR_SYNC_WIEDERHOLUNG_MINUTEN` | erneuter Versuch nach fehlgeschlagenem Lauf (Vorgabe 30) |
| `KONTOR_SYNC_ERSTABRUF_TAGE` | Zeitraum des ersten Abrufs eines Kontos (Vorgabe 90) |
| `KONTOR_SYNC_UEBERLAPPUNG_TAGE` | Überlappung folgender Abrufe (Vorgabe 14) |
| `KONTOR_SYNC_SALDO_ANGLEICHEN` | Kontostand mit der Bank abgleichen (Vorgabe an, `0` = aus) |
| `KONTOR_SYNC_KONTEN_ANLEGEN` | unbekannte Bankkonten selbst anlegen (Vorgabe an); `0` (so ausgeliefert) = in der Oberfläche einem Konto zuordnen |
| `KONTOR_PLANER_STARTEN` | Planer-Thread im Server starten (Vorgabe ja; nur wirksam mit Intervall > 0) |
| `KONTOR_UMBUCHUNG_AUTOMATISCH` | Umbuchungen bei jeder Synchronisation automatisch erkennen und zusammenführen (Vorgabe nein; für den Betrieb empfohlen: `1`) |
| `KONTOR_UMBUCHUNG_FENSTER_TAGE` | größter Datumsabstand der beiden Seiten einer Umbuchung (0–366, Vorgabe 3) |
| `KONTOR_LERNMODELL_AUTOMATISCH` | Lernmodell bei neuen Buchungen (Synchronisation, Erfassen) als Vorschlag befragen (Vorgabe nein; für den Betrieb empfohlen: `1`) |
| `KONTOR_REGELN_AUTOMATISCH` | aus dem Gelernten automatisch Regeln „Empfänger ist …“ anlegen: mindestens 5 gleiche Zuordnungen und mindestens 95 % der Buchungen des Empfängers in derselben Kategorie, insgesamt und in den letzten 12 Monaten (Vorgabe nein; für den Betrieb empfohlen: `1`) |
| `KONTOR_WIEDERKEHREND_AUTOMATISCH` | nach jedem Synchronisationslauf auf unerwartete Buchungen prüfen (neuer Empfänger, geänderter Betrag, ausbleibende Zahlung; Vorgabe nein; für den Betrieb empfohlen: `1`) |
| `KONTOR_SICHERUNG_VERZEICHNIS` | Ablage der Sicherungspunkte (Vorgabe `sicherungen` neben der Datenbank) |
| `KONTOR_SICHERUNG_STUNDEN`, `_TAGE`, `_WOCHEN`, `_MONATE` | Aufbewahrung der Sicherungspunkte (48, 30, 26, 24) |
| `KONTOR_SICHERUNG_IM_DIENST` | stündliche Sicherungspunkte auch aus dem Dienst selbst (Vorgabe an, `0` = nur über den Timer) |
| `KONTOR_PROTOKOLL_STUNDEN` | so lange bleiben Einträge im Änderungsprotokoll mindestens rückgängig zu machen (Vorgabe 1); ältere Stände über die Sicherungspunkte |
| `KONTOR_UPDATE_PRUEFEN` | nach neuen Releases suchen (ausgeliefert `1`) |
| `KONTOR_UPDATE_AUTOMATISCH` | gefundene Releases selbst installieren (Vorgabe an; `0` = nur anzeigen) |
| `KONTOR_UPDATE_INTERVALL_MINUTEN` | Abstand der Suche (5–43200, Vorgabe 5) |
| `KONTOR_UPDATE_VERZEICHNIS` | Austausch mit dem Update-Dienst (ausgeliefert `/var/lib/kontor/update`) |

### Sicherheit und Betrieb

| Variable | Bedeutung |
| --- | --- |
| `KONTOR_ANMELDUNG` | Haushalts-Login einschalten (Vorgabe aus; **im Betrieb `1`**, ausgelieferte `kontor.env`) |
| `KONTOR_SITZUNG_LEERLAUF_SEKUNDEN`, `KONTOR_SITZUNG_HOECHSTDAUER_SEKUNDEN` | Ablauf der Sitzung (1 Tag ohne Aktivität, höchstens 30 Tage) |
| `KONTOR_SITZUNG_COOKIE_SECURE` | `Secure`-Cookie erzwingen (`1`, hinter HTTPS-Proxy; dann auch `KONTOR_OEFFENTLICHE_URL` setzen, siehe [HTTPS.md](HTTPS.md)) oder verbieten; leer = nur bei HTTPS-Anfragen |
| `KONTOR_ANMELDUNG_FEHLVERSUCHE`, `KONTOR_ANMELDUNG_SPERRE_SEKUNDEN` | Bremse: nach 5 Fehlversuchen 60 s Sperre, danach verdoppelt |
| `KONTOR_ERLAUBTE_NETZE` | CIDR-Liste, z. B. `127.0.0.0/8,192.168.0.0/16`; andere Adressen → 403 (leer = alle) |
| `KONTOR_UPLOAD_MAX_MIB`, `KONTOR_ANFRAGE_MAX_KIB` | Größengrenzen für Importe/Sicherungen (200 MiB) und andere Körper (4 096 KiB) |
| `KONTOR_HOST`, `KONTOR_PORT` | Adresse und Port von `python -m kontor` (Vorgabe `127.0.0.1`, `8000`) |
| `KONTOR_BENUTZER` | Personen des Haushalts, durch Kommas getrennt (z. B. `Anna,Ben`); Reihenfolge der Auswahl „Wer bist du?“. Ohne Angabe keine Personen und kein Bestätigen mit Namen, bei genau einem Namen gilt er ohne Rückfrage |
| `KONTOR_LOG_STUFE` | `DEBUG`, `INFO` (Vorgabe), `WARNING`, `ERROR`; Ausgabe nach stderr `<STUFE> <logger>: <Meldung>` |
| `KONTOR_BEENDEN_FRIST_SEKUNDEN` | Frist für einen laufenden Abruf beim Beenden (Vorgabe 20) |
| `KONTOR_MOCK_VERZOEGERUNG_MS` | nur Mock-Modus: jeder Umsatzabruf der Mock-Bank wartet so lange (Testhilfe) |

`GET /api/gesundheit` antwortet ohne Anmeldung mit `{"status": "ok", "version": …}` (für Überwachung),
`GET /api/anmeldung` mit dem Anmeldestatus.

### Empfohlene Konfiguration für den Betrieb

Die Vorgaben sind bewusst zurückhaltend: Ohne weitere Einstellung ruft Kontor nichts von selbst ab und macht keine
Vorschläge aus dem Lernmodell. Im täglichen Betrieb empfiehlt sich:

```bash
export KONTOR_DATENBANK=/var/lib/kontor/kontor.sqlite3
export KONTOR_SYNC_INTERVALL_MINUTEN=240     # automatischer Abruf alle 4 Stunden
export KONTOR_UMBUCHUNG_AUTOMATISCH=1        # Umbuchungen zwischen eigenen Konten zusammenführen
export KONTOR_LERNMODELL_AUTOMATISCH=1       # Kategorien aus dem Lernmodell vorschlagen
export KONTOR_REGELN_AUTOMATISCH=1           # aus dem Gelernten automatisch Regeln anlegen
export KONTOR_WIEDERKEHREND_AUTOMATISCH=1    # Abos/Daueraufträge überwachen, Auffälligkeiten melden
```

Reihenfolge der Kategorisierung neuer Bankumsätze: Kreditrate (Aufteilung in Zins und Tilgung, Status „vorläufig“)
→ Split-Vorlage → Regel → Lernmodell → „Unkategorisiert“. Alles außer Vorlagen-Treffern bleibt als Vorschlag
markiert, bis es bestätigt ist.

Im Mock-Modus sind nur Mock-Plugins erlaubt, im Echtbetrieb keine; die Mock-Datenbank darf nicht die Echt-Datenbank
sein. Unkonfigurierte echte Plugins (FinTS, IMAP) bauen keine Verbindung auf und melden bei Abrufen
`PluginNichtVerfuegbar`; eine Synchronisation endet dann sauber als fehlgeschlagener Lauf. Die PIN steht nie in einer
Umgebungsvariable oder der Datenbank: Sie wird in der Weboberfläche eingegeben (nur Arbeitsspeicher) oder von systemd
verschlüsselt bereitgestellt (siehe [Installation, Schritt
4](#installation-als-systemd-dienst-im-proxmox-lxc-container)).

### Konfiguration der echten Anbindungen

| Variable | Bedeutung |
| --- | --- |
| `KONTOR_FINTS_URL`, `KONTOR_FINTS_BLZ`, `KONTOR_FINTS_BENUTZER` | Vorbelegung des Bankzugangs: FinTS-Endpunkt (https), Bankleitzahl (8 Ziffern), Anmeldename |
| `KONTOR_FINTS_KUNDEN_ID` | Kunden-ID, falls abweichend vom Anmeldenamen |
| `KONTOR_FINTS_PRODUKT_ID` | eigene Produktregistrierung bei der Deutschen Kreditwirtschaft (Pflicht für echte Banken) |
| `KONTOR_FINTS_TAN_VERFAHREN` | Sicherheitsfunktion (3 Ziffern); leer = erstes angebotenes Zwei-Schritt-Verfahren |
| `KONTOR_FINTS_TIMEOUT_SEKUNDEN` | Zeitgrenze je Anfrage (Vorgabe 30) |
| `KONTOR_BANK_PIN_QUELLE` | `eingabe` (Vorgabe, Oberfläche) oder `systemd-creds` |
| `CREDENTIALS_DIRECTORY` | setzt systemd; Datei `kontor-bank-pin` (PIN) und optional `kontor-geheimnisschluessel` |
| `KONTOR_IMAP_HOST`, `KONTOR_IMAP_PORT`, `KONTOR_IMAP_TLS` | Vorgabe `imap.gmail.com`, 993, TLS |
| `KONTOR_OAUTH_CLIENT_ID` | Client-ID des eigenen Google-Cloud-Projekts (das Secret kommt in den Geheimnisspeicher) |
| `KONTOR_OAUTH_REDIRECT_URI` | Umleitungsadresse (Vorgabe `http://127.0.0.1/oauth2/rueckruf`) |
| `KONTOR_OAUTH_REFRESH_GUELTIG_STUNDEN` | Gültigkeit des Refresh-Tokens ohne Angabe des Anbieters (Vorgabe 168 = Testmodus; `0` nach Veröffentlichung des Projekts) |
| `KONTOR_OAUTH_VORWARNUNG_STUNDEN` | Vorwarnung vor dem Ablauf (Vorgabe 24) |
| `KONTOR_MAIL_INTERVALL_MINUTEN` | Abstand des automatischen Mail-Abrufs; nicht gesetzt = wie `KONTOR_SYNC_INTERVALL_MINUTEN`, `0` = aus |
| `KONTOR_MAIL_ERSTABRUF_TAGE`, `KONTOR_MAIL_UEBERLAPPUNG_STUNDEN` | Zeitraum des ersten Abrufs (30 Tage) und Überlappung (24 h) |
| `KONTOR_MAIL_NUR_KOEPFE` | zuerst nur Absender und Betreff spiegeln, den Inhalt nur für Mails bekannter Anbieter (Vorauswahl in [ANBIETER.md](ANBIETER.md)) und sonst beim Lesen oder Anhängen nachladen (Vorgabe aus, ausgeliefert an) |
| `KONTOR_MAIL_BESTELLNUMMER` | Mails mit der Amazon-Bestellnummer einer Buchung an diese Buchung hängen (Vorgabe aus, ausgeliefert an) |
| `KONTOR_MAIL_ABGLEICH`, `KONTOR_MAIL_ABGLEICH_FRIST_TAGE` | aus Bestell- und Zahlungsmails (Amazon, PayPal, eigene) erwartete Zahlungen anlegen und zuordnen (Vorgabe aus); Frist, bis eine ausbleibende gemeldet wird (Vorgabe 5 Tage) |
| `KONTOR_BENACHRICHTIGUNG_PLUGIN` | `keins` (Vorgabe im Echtbetrieb), `mock` (Vorgabe im Mock-Modus), `ntfy` |
| `KONTOR_NTFY_URL`, `KONTOR_NTFY_TOPIC` | ntfy-Server (Vorgabe `https://ntfy.sh`) und Thema (Pflicht bei `ntfy`) |
| `KONTOR_ZUSTELLUNG_MAX_VERSUCHE`, `KONTOR_ZUSTELLUNG_WIEDERHOLUNG_MINUTEN` | Wiederholung nach Fehlschlag (10 Versuche, alle 5 Minuten) |
| `KONTOR_TAN_ERINNERUNG_MINUTEN`, `KONTOR_TAN_ERINNERUNG_ANZAHL` | Erinnerungen an offene TANs (alle 5 Minuten, höchstens 3; `0` = keine) |
| `KONTOR_OEFFENTLICHE_URL` | Adresse, unter der Kontor im Browser aufgerufen wird (z. B. `http://kontor.lan:8000` oder `https://kontor.<tailnet>.ts.net`): für Links in Push-Nachrichten und, hinter einem HTTPS-Proxy, für die Herkunftsprüfung |
| `KONTOR_GEHEIMNIS_SCHLUESSEL_DATEI` | Schlüsseldatei des Geheimnisspeichers (Vorgabe neben der Datenbank, `*.schluessel`) |
| `KONTOR_TLS_CA_DATEI` | eigene Vertrauensanker (PEM) für alle ausgehenden TLS-Verbindungen |
| `KONTOR_ANBIETER_VERZEICHNIS` | Verzeichnis mit eigenen Anbieter-Beschreibungen für den Mail-Abgleich ([ANBIETER.md](ANBIETER.md)) |

Unverschlüsseltes `http://` (und `KONTOR_IMAP_TLS=nein`) ist nur für `127.0.0.1`, `::1` und `localhost` erlaubt.
Kontor folgt keinen Umleitungen und verwendet keine Proxy-Variablen der Umgebung.

## Weboberfläche

Single-Page-App ohne Build-Schritt, Framework und externe Ressourcen (ES-Module unter
`src/kontor/web/oeffentlich/app/`, Stile `app.css`, Service Worker `src/kontor/web/sw.js`). Verbindlich ist
`spec/api/oberflaeche.md`; die Oberfläche nutzt ausschließlich die REST-Schnittstelle.

### Aufbau

- **Kopf:** Menü (nur Handy), Suche (Enter → `/suche?q=…`), Datenschutzmodus (nur mit Anmeldung), Synchronisieren (bei
  TAN mit Link zur TAN-Seite, bei fehlender/falscher PIN mit PIN-Dialog), Rückgängig, Wiederholen, Befehlspalette,
  Benachrichtigungen mit Zahl der ungelesenen, rechts die Person, mit der du bestätigst. Im Mock-Modus steht darüber
  immer der gelbe Mock-Hinweis.
- **Navigation links,** in Gruppen: Buchhaltung (Finanzübersicht, Konten, Kategorien, Tags, Empfänger, Kredite),
  Zahlungen (Was kommt noch?, mit eingerichtetem Postfach auch das Mail-Blatt), Auswertung (Berichte), Regeln (Regeln,
  Split-Vorlagen, Dubletten), Betrieb (Import, Synchronisation, Änderungsprotokoll, Einstellungen, Konfiguration).
  Jede Ansicht öffnet sich als Tab und hat eine eigene Adresse (Lesezeichen, Zurück/Vor, Neuladen), z. B.
  `/konten/5?von=2024-03-01&status=bestaetigt`.
- **Finanzübersicht:** Vermögen abzüglich Schulden mit Verlauf, der laufende Monat gegen den Vormonat, die nächsten
  Zahlungen mit Hinweis auf einen drohenden Minusstand, Buchungen ohne Kategorie, alle Konten. Rechtsklick (am Handy
  lange Berührung) auf einen Monat öffnet dessen Bericht oder die passenden Buchungen.
- **Kontoansicht** (`/konten/<id>`): Filterleiste (Zeitraum, Betrag, Empfänger, Verwendungszweck, Freitext bzw.
  Ausdruck oder Baukasten, Kategorie mit Unterkategorien, Tag, Status; in der Adresse gespeichert), sortierbare
  Spalten, Spalte „Summe“ mit dem laufenden Stand. Die Gruppierung nach Datum ist hierarchisch: Jahr, Monat,
  Monatsabschnitt (1.–7., 8.–14., 15.–21., 22.–Monatsende) und Tag; die Leiste „Keine | Jahr | Monat | Abschnitt |
  Tag“ wählt, bis zu welcher Ebene gruppiert wird (`?gruppierung=datum&tiefe=…`). Jede Ebene ist ein einklappbarer
  Balken mit Eingang, Ausgang, Summe und Anzahl; „Alle zu“ und „Alle auf“ gelten für alle Ebenen. Dafür lädt das
  Blatt die ganze Filtermenge und zeichnet bei vielen Zeilen nur den sichtbaren Ausschnitt. Das Panel
  **Einzelheiten** zeigt die fokussierte Buchung (Vorschlag mit Begründung, Verwendungszweck, alle Splits, Tags,
  Kommentare, Kette,
  Belege); es dockt rechts oder unten an, Rand ziehen oder Pfeiltasten ändert die Größe, ▾ klappt ein. Das Layout
  liegt im `localStorage` (`kontor.layout`), „Layout zurücksetzen“ unter Einstellungen → Allgemein.
- **Mehrfachauswahl:** Klick, Strg/⌘+Klick (umschalten), Umschalt+Klick (Bereich), Strg+Umschalt+Klick (Bereich
  hinzu); die Leiste unten setzt Kategorie, Tags, Status und Kommentar, splittet, verkettet, nimmt Vorschläge an
  oder lehnt sie ab oder löscht. Rechtsklick öffnet das Kontextmenü mit allen Befehlen und ihren Tasten; auf Konten
  und Kategorien: Öffnen, Umbenennen, Unterkonto, Verschieben nach…, Löschen.
- **Ketten:** Zusammengehörige Buchungen, etwa Ausgabe und Erstattung, verbindet `y`. Nach Datum sortiert stehen sie
  mit einer Klammer beieinander, samt offenem Rest.
- **Inline-Bearbeitung:** Doppelklick auf Datum, Verwendungszweck oder Kategorie (F2 = Verwendungszweck); Enter, Tab
  oder Verlassen übernimmt, Esc bricht ab.
- **Rückgängig:** Jede eigene Änderung (auch Import, Löschen, Drag and Drop, Jahresabgleich) ist ein Schritt auf dem
  Rückgängig-Stapel des Tabs; Strg+Z nimmt ihn über das Änderungsprotokoll zurück, Strg+Umschalt+Z/Strg+Y stellt ihn
  wieder her. Die Seite Änderungsprotokoll bietet Rückgängig je Änderung; sie reicht nur kurz zurück (Vorgabe eine
  Stunde, sobald ein geprüfter Sicherungspunkt den Stand enthält). Ältere Stände erreichst du über die
  [Sicherungspunkte](#datensicherung-im-betrieb).
- **Kategorien:** Baum mit Ausgaben/Einnahmen und den Beträgen je Kategorie; Kategorie auf eine andere ziehen =
  Unterkategorie, auf die Gruppenüberschrift = oberste Ebene.
- **Berichte** (`/berichte`, ein Tab): oben wählt man die Berichtsart, die Adresse merkt sie sich (`?art=…`).
  - *Einnahmen und Ausgaben:* Summen und Kategorien für einen freien Zeitraum, mit Vergleich zum Zeitraum davor; Export
    als CSV und PDF.
  - *Monat:* Ausgaben eines Monats ohne Kategorien – Verlauf gegen Vormonat und Schnitt mit Hochrechnung, fest und
    variabel, größte Buchungen, Empfänger, Größenklassen, Auffälligkeiten, Kalender, Kontostand.
  - *Jahr:* zwölf Monate mit Vorjahr, Jahresraster, aufgelaufene Ausgaben, größte Buchungen und Empfänger.
  - *Kategorien:* je Kategorie der Monat gegen den eigenen Schnitt, mit Verlauf über 13 Monate.
  - *Empfänger:* Rangliste; je Empfänger Monate, einzelne Beträge, Jahre, Kategorien, Buchungen.
  - *Tags:* Übersicht, Einzelauswertung und Vergleich von zwei bis vier Tags; Tags am Empfänger zählen mit.
  - *Verträge und Abos:* erkannte wiederkehrende Zahlungen mit Jahreskosten und Preisänderungen.
  - *Geldfluss:* Flussbild von den Einnahmequellen zu Ausgaben, Tilgung und Sparkonten, je Monat oder Jahr.
  - *Kontostand:* Verlauf der Kontostände für einen freien Zeitraum.
  - *Vorschau:* erwarteter Kontostand der nächsten 30, 60 oder 90 Tage.
  - *Prognose:* Kontostand als Fächer aus 500 Simulationen, mit dem Risiko, unter eine Schwelle zu fallen, und der
    Hochrechnung des Jahres.
  - *Trends:* Trends, Strukturbrüche und auffällige Monate je Kategorie.
  - *Muster:* Konsumquote, Sparquote, Zahltag-Effekt, Wochentage und Konzentration der Ausgaben.
  - *Preise und Laufzeiten:* persönliche Teuerung deiner Verträge und wie lange sie laufen.
  - *Vermögen:* Guthaben, Schulden, Nettovermögen und Sparquote über die Zeit.
  - *Datenqualität:* Anteil kategorisierter Buchungen, fehlende Empfänger, offene Verdachte, Abstimmungen.

  Mit `p` markierte Sonderposten lassen die Ausgabenberichte aus, außer du blendest sie ein. Zeilen, Balken, Tage und
  Monate öffnen die Einzelbuchungen oder den passenden Bericht.
- **Weitere Seiten:** Kredite mit Tilgungsplan, Sondertilgungen und Jahresabgleich (Prüfen, dann Buchen), Export der
  Buchungsliste als CSV/PDF, Import (KMyMoney, GnuCash, ALF-BanCo, PayPal, Verrechnungskonto), Sicherungspunkte,
  Einstellungen (Allgemein, Bank, Mail, Benachrichtigungen, Sicherheit, Daten und Sicherung; mit Suche), Empfänger,
  Regeln, Lernmodell, Split-Vorlagen, Dubletten, Synchronisation (Läufe, Bankkonten, Mock-Uhr), Benachrichtigungen,
  Suche, TAN-Seite (`/tan/<id>`: QR-Code, „QR-Code speichern“, „Teilen“ wo der Browser Dateien teilen kann,
  TAN-Eingabe), Postfach (`/mail/postfaecher/<id>`: Zugang und Ordner).

### Tastaturkürzel

`h` zeigt auf jeder Seite die Tasten, die dort gelten. Die wichtigsten:

| Kürzel | Wirkung |
| --- | --- |
| Strg+K, ⌘+K, Strg+Umschalt+P | Befehlspalette (Navigation, Rückgängig, Synchronisieren, Design, Konto öffnen …) |
| `h` | Tastaturhilfe des angezeigten Blatts |
| Strg+Z / Strg+Umschalt+Z, Strg+Y | Rückgängig / Wiederholen (in Textfeldern das Text-Rückgängig des Browsers) |
| Alt+1 … Alt+7 | Finanzübersicht … Einstellungen |
| `w` und ein Buchstabe, F6 / Umschalt+F6 | zu einem Bereich der Seite springen, z. B. `w s` in die Suche, `w e` zu den Einzelheiten |
| Esc | Menü/Dialog/Palette schließen, sonst Auswahl leeren |
| ↑ ↓ bzw. `u` `d`, mit Umschalt bzw. `U` `D` | Buchung wählen, Bereich markieren |
| Leertaste, Strg+A, Enter | Buchung zur Auswahl hinzu/weg, alle wählen, Einzelheiten |
| `k` `t` `s` `b` | Kategorie, Tags, Status, bestätigen (markierte Buchungen) |
| `c` / `y` / `p` | Kommentar, verketten, Sonderposten |
| `a` / `A` | Vorschlag annehmen / ablehnen |
| F2, Entf | Verwendungszweck bearbeiten, Auswahl löschen (Rückfrage) |
| `m` / `l` / `L` / `i` | Dokument anhängen, aus Paperless wählen, mit Paperless abgleichen, Dokumente ansehen |
| `r` / `z` | Erstattung erwarten, teilen |
| `o`, Umschalt+F10, Kontextmenü-Taste | Kontextmenü mit allen Befehlen und ihren Tasten |

Die vollständige Belegung steht in `spec/api/oberflaeche.md` (Abschnitte 46 und 76).

### Handy

Unter 768 px Breite: Navigation über den Menüknopf, kompakte Buchungsliste. Gesten auf einer Buchung:

| Geste | Wirkung |
| --- | --- |
| tippen | Zeile markieren |
| doppelt tippen | Einzelheiten |
| lange berühren | Kontextmenü, darin auch „Mehrfachauswahl“ |
| nach rechts wischen | bestätigen; die Zeile bietet kurz „Rückgängig“ an |
| nach links wischen | Kategorie wählen |

Kategorien verschiebst du über „Verschieben nach…“ im Menü der langen Berührung. Rückgängig geht über den Pfeil im Kopf.
Neue Buchungen von Hand erfasst du am Rechner.

### Design und Installation als App (PWA)

Hell/dunkel folgt der Systemeinstellung; fest einstellbar unter Einstellungen → Allgemein → Design oder in der
Befehlspalette (`localStorage` `kontor.thema`). Kontor ist installierbar: in Chrome/Edge über „App installieren“ in
der Adresszeile, auf Android über „Zum Startbildschirm hinzufügen“, auf iOS in Safari über „Teilen → Zum
Home-Bildschirm“. Voraussetzung ist ein sicherer Ursprung (HTTPS oder `http://127.0.0.1`/`localhost`; im Heimnetz
z. B. hinter Tailscale, siehe [HTTPS](#https)). Ohne Netz zeigt die installierte App die Hülle mit dem Hinweis
„offline“, aber keine Daten; Finanzdaten werden nie im Browser zwischengespeichert.

## Mitentwickeln

### Tests

```bash
pip install -e ".[test]"
python -m pytest tests/core     # Core-Tests der Entwicklungsschleife (unter 30 Sekunden)
```

Die Gesamttests (eigene Tests in `tests/`, Gesamtsuite in `gesamt-tests/`) laufen in der CI bei jedem Push auf main;
ist alles grün, veröffentlicht die CI ein neues Release. Aufbau, Aufrufe und Zeitbudgets:
[tests/README.md](tests/README.md). Die Spezifikation liegt in [spec/](spec/README.md). Die Bilder dieser Seite erzeugt
[`docs/screenshots/erzeugen.py`](docs/screenshots/erzeugen.py) neu.

### Python-Schnittstelle (Auszug)

```python
from kontor.config import KontorConfig
from kontor.app import create_app
from kontor.importer.kmymoney import importiere_kmy
from kontor.importer.gnucash import importiere_gnucash

config = KontorConfig(datenbank="daten/kontor.sqlite3", mock_modus=True)
ergebnis = importiere_kmy(config, "standard.kmy")
print(ergebnis.als_dict())
print(importiere_gnucash(config, "haushalt.gnucash").als_dict())   # XML oder SQLite, Datei bleibt unverändert
app = create_app(config)   # FastAPI-App, Schema ist danach angelegt

from kontor.sync import planer_takt
lauf = planer_takt(app)    # ein Planer-Takt, synchron (None, wenn nichts fällig ist)

from kontor.sicherung import erstelle_sicherung
zip_bytes = erstelle_sicherung(config)   # nur lesend; Einspielen nur über REST

from kontor.kredite import tilgungsplan   # reine Funktion, Beträge in Cent, Sollzins in Millionstel
plan = tilgungsplan({"restschuld": 1_000_000, "stand_datum": "2024-01-15", "sollzins": 36_000,
                     "rate": 50_000, "erste_faelligkeit": "2024-02-01", "zinsmethode": "30/360"})
```

### Dokumente in diesem Repository

| Datei | Inhalt |
| --- | --- |
| [INSTALLATION-VM.md](INSTALLATION-VM.md) | Installation in einer VM mit Debian 13 und Tailscale (HTTPS) |
| [HTTPS.md](HTTPS.md) | Betrieb nur über HTTPS mit Tailscale: Skript `kontor-https`, Testinstanz, Rücknahme, Fehlersuche |
| [TESTINSTANZ.md](TESTINSTANZ.md) | Testinstanz für Entwicklungsbranches: Skript `kontor-test`, Starten, Fehlersuche |
| [ANBIETER.md](ANBIETER.md) | Anbieter-Beschreibungen (TOML) für den Abgleich von Mails und Buchungen |
| [spec/](spec/konzept.md) | Spezifikation: Fachkonzept, Testkonzept, Schnittstellen (`spec/api/`), [Meilensteine](spec/meilensteine.md) |
| [ENTSCHEIDUNGEN.md](ENTSCHEIDUNGEN.md) | Entscheidungen der Implementierung (fortlaufend `D-…`) |
| [tests/README.md](tests/README.md) | Aufbau der Tests, Zeitbudgets, Auswahl der Gesamtsuite; geänderte Tests in [gesamt-tests/AENDERUNGEN.md](gesamt-tests/AENDERUNGEN.md) |
| [CLAUDE.md](CLAUDE.md) | Regeln für die Arbeit im Repository (Ablauf, Tests, Git) |
| [refactor.md](refactor.md) | Codequalität: Kennzahlen und Maßnahmen |

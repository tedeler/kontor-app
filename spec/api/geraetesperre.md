# Sperr-PIN je Gerät (Feature `geraete-pin`, D-345)

Neben dem Haushaltspasswort (`sicherheit.md` 2) kann jedes Gerät eine eigene vierstellige Sperr-PIN festlegen. Sie
schützt ein angemeldetes Gerät, das jemand anderes in die Hand bekommt (Handy entsperrt, Kontor im Hintergrund).
Die PIN prüft der Server; die Oberfläche lässt sich nicht daran vorbei bedienen.

Seit D-367 kann eine zweite PIN das Gerät ohne Kontostände und Einnahmen öffnen: `datenschutz.md`.

## 1. Gerät und Sitzung

- Nur mit Anmeldung (`anmeldung = true`). Ohne Anmeldung: `GET /api/geraet` → `verfuegbar=false`, alle übrigen
  Endpunkte 409 `anmeldung_abgeschaltet`.
- **Gerät** = Zufallskennung im Cookie `kontor_geraet` (`HttpOnly`, `SameSite=Strict`, `Path=/`, 400 Tage, `Secure`
  wie das Sitzungscookie). Gespeichert wird nur ihr SHA-256. Das Cookie entsteht beim ersten Festlegen einer PIN.
- Jede Sitzung, die eine PIN festlegt oder sich auf einem Gerät mit PIN anmeldet, ist an das Gerät gebunden. Die
  Sperre hängt an dieser Bindung, nicht am Cookie: Löschen des Geräte-Cookies hebt sie nicht auf.
- Andere Geräte (Sitzungen ohne Bindung) bleiben unberührt; jedes Gerät hat seine eigene PIN oder keine.

## 2. Wann gesperrt wird

Eine Sitzung mit Geräte-PIN wird gesperrt, sobald eines gilt (Systemuhr, nie die Mock-Uhr):

- seit `POST /api/geraet/hintergrund` sind **300 Sekunden** vergangen, ohne dass `POST /api/geraet/vordergrund` sie
  offen zurückgemeldet hat (Abfragen im Hintergrund halten nicht offen);
- die Sitzung hat 300 Sekunden keine Anfrage gestellt (falls die Meldung „Hintergrund“ verloren ging).

Gesperrt bleibt sie, bis die PIN oder das Haushaltspasswort sie öffnet. Die Oberfläche meldet „Hintergrund“, wenn
die Seite nicht mehr sichtbar ist (`visibilitychange`, Handy gesperrt oder andere App), und „Vordergrund“ bei der
Rückkehr.

## 3. REST

`GeraetStatus`: `{verfuegbar, pin_gesetzt, gesperrt, versuche_uebrig (1–5), sperre_nach_sekunden (300)}`,
dazu `datenschutz_pin_gesetzt` und `datenschutz` (`datenschutz.md` 2).

| Endpunkt | Wirkung |
| --- | --- |
| `GET /api/geraet` | Stand der eigenen Sitzung |
| `PUT /api/geraet/pin` `{pin}` | festlegen oder ändern (genau vier Ziffern, sonst 422 ohne den Wert); bindet die Sitzung, setzt beim ersten Mal das Cookie; das Gerät ist danach offen |
| `DELETE /api/geraet/pin` | PIN des Geräts entfernen |
| `POST /api/geraet/entsperren` `{pin}` | offen → 200 ohne Prüfung; richtig → offen; falsch → 403 `pin_falsch` mit `details.versuche_uebrig`; die fünfte falsche PIN nacheinander → 401 `geraet_abgemeldet`, die Sitzung endet (Cookie gelöscht); ohne PIN 409 `keine_geraete_pin` |
| `POST /api/geraet/pin/vergessen` `{passwort, pin}` | Haushaltspasswort richtig → neue PIN, offen; falsch → 403 `anmeldung_fehlgeschlagen`; Bremse wie `POST /api/anmeldung` (429) |
| `POST /api/geraet/hintergrund` | 204; Beginn der Frist (bleibt beim ersten Zeitpunkt) |
| `POST /api/geraet/vordergrund` | Frist auswerten; offen → Hintergrund vergessen; Antwort `GeraetStatus` |

- Gesperrt beantwortet die Hülle jede geschützte REST-Anfrage mit **423 `geraet_gesperrt`**, außer `GET /api/geraet`,
  `POST /api/geraet/entsperren`, `POST /api/geraet/pin/vergessen`, `POST /api/geraet/hintergrund`,
  `POST /api/geraet/vordergrund`, `GET /api/anmeldung` und `POST /api/anmeldung/abmelden`. Hülle, Seiten und
  Dateien unter `/oeffentlich/` laden weiter (die Sperrseite muss erscheinen); sie enthalten keinen Buchbestand.
- Eine Anmeldung mit dem Haushaltspasswort auf einem Gerät mit PIN bindet die neue Sitzung und öffnet das Gerät
  (Zähler der Fehlversuche auf 0). Die PIN bleibt eingerichtet.
- Nach der Abmeldung durch falsche PINs bleibt die PIN des Geräts bestehen; das Haushaltspasswort öffnet wieder.

## 4. Speicherung und Sicherheit

- Tabellen `geraet` (Hash der Kennung, scrypt-Hash der PIN, Fehlversuche, gesperrt, Hintergrund seit, zuletzt) und
  `sitzung_geraet` (Sitzung → Gerät). Betriebszustand wie die Anmeldung: nie Protokoll, Sicherung oder
  Sicherungspunkte. Die Bindung endet mit der Sitzung (Abmelden, Ablauf, Passwortwechsel, Zurücksetzen).
- Die PIN steht nie im Klartext in Datenbank, Antworten, Fehlermeldungen oder Logs.
- Vier Ziffern schützen nur zusammen mit der Grenze von fünf Versuchen; wer die Datenbank hat, kann den Hash
  durchprobieren. Das ist gewollt: Die Sperr-PIN schützt das Gerät, nicht die Daten auf dem Server.

## 5. Oberfläche

- Einstellungen, Bereich „Sicherheit“: Karte „Sperr-PIN für dieses Gerät“ (`data-einstellung="geraete-pin"`) mit
  `geraete-pin-status` (`data-gesetzt` ja/nein), `geraete-pin-neu`, `geraete-pin-wiederholen`,
  `geraete-pin-festlegen` und, wenn gesetzt, `geraete-pin-entfernen` (mit Rückfrage).
- Sperrseite `geraet-sperre` deckt die Anwendung ganz ab (deckender Hintergrund, Anwendung `inert`, Tastenkürzel
  wirkungslos): Feld `geraet-sperre-pin` (Ziffern, sendet bei vier Ziffern), Fehler `geraet-sperre-fehler` mit den
  verbleibenden Versuchen, `geraet-sperre-vergessen` öffnet `geraet-sperre-vergessen-form` (Haushaltspasswort
  `geraet-sperre-passwort`, neue PIN `geraet-sperre-neue-pin`, `geraet-sperre-vergessen-ok`),
  `geraet-sperre-abmelden`.
- Eigenes Ziffernfeld `geraet-sperre-ziffernfeld` mit `geraet-sperre-taste-0` … `-9` und `geraet-sperre-loeschen`
  (D-346): Handys öffnen die Bildschirmtastatur nur nach einer Berührung des Felds, die Sperrseite erscheint aber
  ohne Berührung. Seit D-349 gibt es dort kein Eingabefeld mehr: `geraet-sperre-pin` zeigt vier Punkte
  (`data-laenge` 0–4, `role="status"`), den Fokus bekommt die Überschrift. So blendet kein Handy die
  Systemtastatur ein. Eine echte Tastatur tippt Ziffern und Rücktaste, solange „PIN vergessen“ nicht offen ist.
- Die Sperrseite erscheint beim Start, wenn das Gerät gesperrt ist (vor dem Laden der Seite), bei der Rückkehr in den
  Vordergrund (sofort, wenn die Seite länger als die Frist verborgen war; sonst nach der Antwort des Servers) und bei
  jeder Antwort 423 `geraet_gesperrt`. Danach lädt die aktuelle Seite neu.
- **Abdeckung (D-350):** Wird die Seite verborgen (`visibilitychange` → `hidden`, `pagehide`, `freeze`) und hat das
  Gerät eine PIN, deckt sofort eine undurchsichtige Fläche `geraet-abdeckung` die Anwendung ab (Anwendung `inert`).
  Bei der Rückkehr bleibt sie, bis der Server geantwortet hat: offen → Abdeckung weg; gesperrt → Sperrseite statt
  Abdeckung. War die Seite länger als die Frist verborgen, erscheint die Sperrseite ohne auf den Server zu warten.
  Die zuletzt gezeigte Seite ist so vor der PIN-Abfrage nie zu sehen. (Ohne Antwort des Servers gilt seit D-351
  der folgende Punkt.)
- **Im Zweifel verdeckt (D-351):** Inhalt ist nur zu sehen, wenn der Server die Sitzung ausdrücklich als offen
  bestätigt hat (`POST /api/geraet/vordergrund` bzw. `GET /api/geraet` mit `gesperrt: false`, oder Öffnen mit PIN
  bzw. Haushaltspasswort).
  - Antwortet der Server nicht (offline, Netz nach dem Entsperren des Handys noch nicht da, Fehler 5xx), bleibt die
    Abdeckung stehen und zeigt den Hinweis `geraet-abdeckung-hinweis` („Keine Verbindung zum Server …“). Kontor
    fragt in wachsenden Abständen (2 s bis 30 s) und sofort beim Ereignis `online` erneut.
  - Liegt die letzte bestätigte Antwort des Servers länger als die Frist zurück (Uhr des Geräts), erscheint die
    Sperrseite ohne Rückfrage: bei der Rückkehr, beim Start und alle 15 Sekunden, solange die Seite sichtbar ist
    (z. B. offline offen liegen gelassen, Rechner aus dem Ruhezustand). Die PIN lässt sich nur mit Server prüfen;
    ohne Verbindung meldet `geraet-sperre-fehler` das.
  - Merker im Browser: `localStorage` `kontor.geraet` = `{"pin": true, "frist": <Sekunden>}`, geschrieben nach jeder
    Antwort von `GET /api/geraet`, entfernt, sobald das Gerät keine PIN mehr hat. Er enthält nie die PIN. Steht er,
    setzt das blockierende Skript im Kopf der Hülle (`thema.js`) `data-geraet="verdeckt"` und `visibility: hidden` als
    Stil am `html`-Element (wirkt auch, solange `app.css` lädt oder fehlt); die
    Anwendung (`app`) wird dann nicht gezeichnet (`visibility: hidden`), bis der Server bestätigt. So ist auch beim
    Start (Neuladen, Handy hat den Tab verworfen) vom ersten Bild an nichts zu sehen.
  - Nach dem Öffnen lädt eine Seite, die zwischenzeitlich mit 423 abgewiesen wurde, einmal neu.


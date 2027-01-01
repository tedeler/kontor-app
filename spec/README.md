Spezifikation für Kontor

- `konzept.md` – Fachkonzept
- `testkonzept.md` – Testkonzept
- `api/` – Schnittstellenspezifikation (REST in `api/openapi.yaml`, Oberfläche in `api/oberflaeche.md`, sonst eine Datei je Thema)
- `meilensteine.md` – Meilensteinplan bis M32 und Übersicht der Features danach
- `definitionen/` – freigegebene Meilenstein-Definitionen bis M32 (Bestand)

Seit dem Testumbau (2026-11-23, D-253; Aufbau der Tests in `../tests/README.md`) liegt die Spezifikation in kontor-app und wird mit jedem
Feature fortgeschrieben. Neue Entscheidungen stehen in `../ENTSCHEIDUNGEN.md`; `api/entscheidungen.md` (`E-…`)
ist Bestand. Wo ältere Texte „kontor-tests“ nennen, ist heute `../gesamt-tests/` gemeint (die eingefrorene Kopie `legacy-tests/` ist seit D-328 entfernt).

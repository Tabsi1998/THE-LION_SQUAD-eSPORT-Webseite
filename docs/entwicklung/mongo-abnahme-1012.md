# Abnahme: Datenintegrität und parallele Abläufe mit echter MongoDB (#1012)

Stand: Dezember 2026. Geprüft wurde nie gegen die Produktion, sondern gegen eine Wegwerf-MongoDB auf dem eigenen Rechner.

## Umgebung

- **Server:** dasselbe Image wie `docker-compose.yml` (`mongo:7.0.40-jammy`), einzelner Server ohne Replica Set – wie in
  der Produktion. Speicher im RAM, Cache klein:

  ```bash
  docker run --detach --name flow-mongo --publish 127.0.0.1:27217:27017 --tmpfs /data/db:size=2g \
    mongo:7.0.40-jammy --wiredTigerCacheSizeGB 1
  ```

- **Sicherung:** `backend/tests/flow_mongo.py` lässt nur `localhost`/`127.0.0.1` ohne Zugangsdaten zu und rührt nur
  Datenbanken mit dem Präfix `flowtest_` an (siehe dort).
- **Aufruf:** `FLOW_MONGO_URL=mongodb://127.0.0.1:27217 python scripts/flow_mongo_tests.py -n 4` (die CI macht dasselbe im
  Job „Backend-Abläufe auf MongoDB“).

## Ergebnis

Die Abläufe zu Reset-Link, Wiederherstellungscodes (MFA), Rückerstattungsgrenzen, Einladungen, Link-Limits,
Eventkapazität, Anmelde-Ansturm vor Ort, Begleitpersonen, Bestellwiederherstellung, Einladung durch die Verwaltung und
Migrationssperre liefen auf MongoDB 7.0.40: **146 bestanden, 2 übersprungen** (die zwei Altdubletten-Tests laufen nur mit
`TLS_MONGO_INTEGRATION_URL`).

Neu in diesem Stand: `test_mongo_processes_integration.py` startet **echte Betriebssystem-Prozesse** (eigene Verbindung
je Prozess) statt Aufgaben im selben Prozess:

| Fall | Ergebnis |
| --- | --- |
| Sechs Starts gleichzeitig, eine Migration | läuft genau einmal, Sperre danach frei |
| Halter der Migrationssperre wird hart beendet (SIGKILL) | Sperre läuft ab, der nächste Start migriert |
| Derselbe Wiederherstellungscode in acht Prozessen | genau eine Anmeldung gewinnt, Code ist verbraucht |

Es wurden keine neuen Fehler gefunden; daher keine Folge-Issues.

## Grenzen

- Ein einzelner Server, kein Replica Set: Transaktionen über mehrere Dokumente gibt es in der Produktion nicht und werden nicht
  geprüft; die Abläufe verlassen sich auf bedingte Einzelschreibvorgänge.
- Parallele Anfragen an Reset-Link, Rückerstattung, Einladungslimit und Eventkapazität laufen als gleichzeitige Aufgaben in
  einem Prozess (echtes MongoDB, aber eine Verbindung); nur Sperre und Wiederherstellungscode laufen über mehrere Prozesse.
- Die Altdubletten-Tests brauchen `TLS_MONGO_INTEGRATION_URL` und laufen nicht in der CI.
- Shop-Zahlung und Kasse sind bewusst nicht Teil dieses Auftrags.

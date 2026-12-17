# Turniere: Map-Voting und Veto (#2285)

Map-Voting und Veto für **Turniere** – das Gegenstück zum Liga-Veto D.3 (#1618, [`docs/LIGA.md`](../LIGA.md)). Turniere und Liga
bleiben getrennte Systeme (Nr. 79): eigene Vorlage, eigene Einstellung am Turnier. Gemeinsam ist nur die Rechnung über den Pool
(`league_veto_rules`: Simulation, „jede Map nur einmal je Serie“, nur Maps, mit denen die Serie aufgeht).

## Stand

| Teil | Inhalt | Stand |
| --- | --- | --- |
| 1 | Regeln ohne Datenbank: `backend/services/tournament_map_vote.py`, Tests `test_tournament_map_vote_unit.py` | dieser PR |
| 2 | Einstellung am Turnier (`map_vote`), Route der Verwaltung, Prüfung „Was fehlt noch?“ | offen |
| 3 | Ablauf am Spiel: Zustand in `flow.map_vote`, Züge mit Version, Frist-Job, Eingriffe der Leitung, Protokoll | offen |
| 4 | Matchseite, Verwaltung, App und TV | offen |

Bis Teil 2 liest kein Weg die neue Einstellung – Turniere verhalten sich unverändert. **Migration: keine.**

## Vorlage

Die Einstellung eines Turniers: `{"default": Vorlage, "phases": {section: Vorlage}}`. Eine Phase ist die `section` des Spiels
(`main`, `loser`, `grand_final`, `bronze`, `swiss` …, Schlüssel `[a-z0-9_]`, höchstens 20). Ohne eigene Vorlage gilt `default`; eine
Phase mit `enabled: false` schaltet das Voting dort ab. `template_for(config, section)` liefert die aktive Vorlage oder `None` (aus,
leer oder kaputt – ein verbogener Wert schaltet aus, er sperrt nichts).

| Feld | Werte | Vorgabe | Bedeutung |
| --- | --- | --- | --- |
| `enabled` | bool | `false` | an/aus |
| `method` | `vote` \| `veto` | `vote` | Voting für beliebig viele Entries; Veto (Sperren, Wählen, Decider wie D.3) nur bei genau zwei |
| `visibility` | `open` \| `hidden` | `open` | offene oder verdeckte Abstimmung (nur `vote`) |
| `tie_rule` | `pool_order` \| `random` \| `seed` | `pool_order` | Gleichstand, vorab festgelegt (nur `vote`) |
| `step_seconds` | 10–600 | 60 | Zeit je Runde oder Schritt |
| `rounds` | `[{mode, position}]` | `[]` | Voting: je Position der Serie eine Abstimmung im Modus |
| `steps` | wie D.3 ohne `preset` | `[]` | Veto: Schritte mit Team A/B – A und B sind die beiden Entries |

**Prüfung** (`template_problems`, `fits_problem`): Eine Runde zählt wie eine Wahl im Liga-Veto, also dieselben Sätze zu Position,
Modusfolge und Poolgröße („Runde“ statt „Schritt“). Dazu die Teilnehmerzahl: Veto genau zwei, Voting mindestens zwei. Die Vorgabe der
Woche gibt es nur in der Liga.

## Solo und Team

Ein **Entry** ist die `registration_id` eines Slots (`entries_of`). Ob dahinter ein Spieler oder ein Team steht, sieht das Modul nicht –
Solo-Spieler handeln für sich selbst über dieselbe Vorlage. Wer für ein Team-Entry abstimmen darf (Captain, Vertreter), entscheidet
Teil 3 wie beim Check-in.

## Abstimmung

- `open_round` öffnet die nächste Runde: Modus, Position und nur die Maps, mit denen die Serie noch aufgeht.
- `cast`: **eine Stimme je Entry und Runde**, danach endgültig (zweite Stimme 409, fremder Entry 403, Map außerhalb der Wahl 422).
- `tally`: die meisten Stimmen gewinnen. Gleichstand nach `tie_rule`:
  - `pool_order` – die erste der gleichauf liegenden Maps in Pool-Reihenfolge;
  - `random` – das Los, nur unter den gleichauf liegenden (`secrets.SystemRandom`);
  - `seed` – die Stimme des am besten gesetzten Entries, der für eine der gleichauf liegenden Maps gestimmt hat; ohne Setzliste
    Pool-Reihenfolge.
  Ohne jede Stimme (Frist abgelaufen) liegen alle wählbaren Maps gleichauf, die Regel entscheidet.
  Das Ergebnis nennt `by` (`votes` oder die Regel) und `tied`.

## Kein Leck bei verdeckter Abstimmung

Nach außen gehen Stimmen nur über `view` (Ansicht) und `audit_entry` (Protokoll, Ereignisse). Teil 3 darf den Rohzustand nie
ausliefern.

| | offen | verdeckt, Runde läuft | verdeckt, Runde zu |
| --- | --- | --- | --- |
| wer schon abgestimmt hat | ja | ja | ja |
| eigene Stimme | ja | ja | ja |
| Stimmen anderer | ja | nein | nein |
| Zahlen je Map | ja | nein | ja |
| Protokoll mit Map | ja | nein | nein |

"""Tests Cassandra : schéma, chargement et les 5 requêtes.

Prérequis : Cassandra démarrée, puis
    python -m scripts.generate_data
    python -m scripts.load_cassandra
Lancer ensuite :
    python -m scripts.test_cassandra
"""
import csv
import sys
from datetime import datetime, timedelta
from pathlib import Path

from database.cassandra_db import KEYSPACE, LOGIN_TYPES, PARTITION_KEYS, close, count_rows, get_session
from queries import cassandra_queries as q

IMPORTS = Path(__file__).resolve().parent.parent / "imports"
failures = 0


def check(name, condition):
    global failures
    print(f"[{'OK' if condition else 'ECHEC'}] {name}")
    if not condition:
        failures += 1


def is_desc(rows):
    times = [r["event_time"] for r in rows]
    return times == sorted(times, reverse=True)


def main():
    path = IMPORTS / "events.csv"
    if not path.exists():
        sys.exit("imports/events.csv introuvable : lancez d'abord python -m scripts.generate_data")
    with open(path, encoding="utf-8", newline="") as f:
        events = list(csv.DictReader(f))
    sample = events[0]

    session = get_session()
    try:
        # --- schéma
        tables = {r.table_name for r in session.execute(
            "SELECT table_name FROM system_schema.tables WHERE keyspace_name = %s", (KEYSPACE,))}
        check(f"les {len(PARTITION_KEYS)} tables existent", set(PARTITION_KEYS) <= tables)

        # --- chargement
        counts = count_rows(session)
        check("events_by_user >= nombre d'événements du CSV", counts["events_by_user"] >= len(events))
        check("events_by_device >= nombre d'événements du CSV", counts["events_by_device"] >= len(events))
        check("events_by_day >= nombre d'événements du CSV", counts["events_by_day"] >= len(events))
        check("login_history_by_user non vide", counts["login_history_by_user"] > 0)
        check("events_by_incident non vide", counts["events_by_incident"] > 0)

        # --- requête 1 : par user
        rows = q.get_events_by_user(session, sample["user_id"], limit=1000)
        check("par user : résultats", len(rows) > 0)
        check("par user : tous du bon utilisateur", all(r["user_id"] == sample["user_id"] for r in rows))
        check("par user : plus récent d'abord", is_desc(rows))
        check("par user : limit respectée", len(q.get_events_by_user(session, sample["user_id"], limit=3)) <= 3)

        # --- requête 2 : par device
        rows = q.get_events_by_device(session, sample["device_id"], limit=1000)
        check("par device : résultats", len(rows) > 0)
        check("par device : tous du bon appareil", all(r["device_id"] == sample["device_id"] for r in rows))
        check("par device : plus récent d'abord", is_desc(rows))

        # --- requête 3 : par période
        day = datetime.strptime(sample["event_time"][:10], "%Y-%m-%d")
        rows = q.get_events_by_period(session, sample["event_time"][:10], sample["event_time"][:10], limit=5000)
        check("par période (1 jour) : résultats", len(rows) > 0)
        check("par période : toutes les dates dans le jour demandé",
              all(day <= r["event_time"] < day + timedelta(days=1) for r in rows))
        rows = q.get_events_by_period(session, day, day + timedelta(days=3), limit=5000)
        check("par période (3 jours) : plus de résultats qu'un jour seul",
              len(rows) >= len(q.get_events_by_period(session, day, day, limit=5000)))
        check("par période : plus récent d'abord", is_desc(rows))
        check("par période : intervalle vide => aucun résultat",
              q.get_events_by_period(session, "2000-01-01", "2000-01-02") == [])

        # --- requête 4 : historique de connexion
        user = next((e["user_id"] for e in events if e["event_type"] == "login_failed"), sample["user_id"])
        rows = q.get_login_history(session, user, limit=1000)
        check("historique : résultats", len(rows) > 0)
        check("historique : uniquement login/logout", all(r["event_type"] in LOGIN_TYPES for r in rows))
        failed = q.get_login_history(session, user, failed_only=True)
        check("historique : filtre échecs", all(r["event_type"] == "login_failed" for r in failed))

        # --- requête 5 : événements d'un incident
        rows = q.get_events_by_incident(session, "INC001")
        check("incident INC001 : résultats", len(rows) > 0)
        check("incident INC001 : tous liés à l'incident", all(r["incident_id"] == "INC001" for r in rows))
        check("incident INC001 : ordre chronologique", [r["event_time"] for r in rows] == sorted(r["event_time"] for r in rows))
        check("incident INC001 : au moins 10 échecs de connexion",
              sum(r["event_type"] == "login_failed" for r in rows) >= 10)
        check("incident inconnu : aucun résultat", q.get_events_by_incident(session, "INC000") == [])
    finally:
        close(session)

    print()
    if failures:
        print(f"{failures} test(s) en échec")
        sys.exit(1)
    print("Tous les tests Cassandra sont OK")


if __name__ == "__main__":
    main()

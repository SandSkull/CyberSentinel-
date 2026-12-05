"""Requêtes Cassandra (Étudiant B).

Fonctions : par user, par device, par période, historique de connexion, événements d'un incident.

En ligne de commande (depuis la racine du projet) :
    python -m queries.cassandra_queries counts
    python -m queries.cassandra_queries user USR001 --limit 10
    python -m queries.cassandra_queries device DEV001
    python -m queries.cassandra_queries period 2026-11-10 2026-11-12
    python -m queries.cassandra_queries login USR001 --failed
    python -m queries.cassandra_queries incident INC001
"""
import argparse
from datetime import datetime, timedelta

from database.cassandra_db import close, count_rows, get_session

COLUMNS = "event_id, event_time, user_id, device_id, server_id, event_type, source_ip, success, incident_id"


def _fetch(session, cql, params):
    return [row._asdict() for row in session.execute(cql, params)]


def parse_dt(value, end_of_day=False):
    """Accepte datetime, 'AAAA-MM-JJ', 'AAAA-MM-JJ HH:MM:SS' ou ISO 8601 ('...T...Z').
    Pour une borne de fin donnée en date seule, le jour entier est inclus."""
    if isinstance(value, datetime):
        return value
    text = str(value).strip().rstrip("Z").replace(" ", "T")
    if len(text) == 10:
        day = datetime.strptime(text, "%Y-%m-%d")
        return day + timedelta(days=1) if end_of_day else day
    return datetime.strptime(text, "%Y-%m-%dT%H:%M:%S")


# --------------------------------------------------------------------------- les 5 requêtes
def get_events_by_user(session, user_id, limit=50):
    """Événements d'un utilisateur, du plus récent au plus ancien."""
    return _fetch(session, f"SELECT {COLUMNS} FROM events_by_user WHERE user_id = %s LIMIT %s",
                  (user_id, limit))


def get_events_by_device(session, device_id, limit=50):
    """Événements d'un appareil, du plus récent au plus ancien."""
    return _fetch(session, f"SELECT {COLUMNS} FROM events_by_device WHERE device_id = %s LIMIT %s",
                  (device_id, limit))


def get_events_by_period(session, start, end, limit=100):
    """Événements entre start (inclus) et end (exclu), du plus récent au plus ancien.
    La table est partitionnée par jour : on interroge un jour à la fois, en partant du dernier."""
    start, end = parse_dt(start), parse_dt(end, end_of_day=True)
    results = []
    day = end.date()
    while day >= start.date() and len(results) < limit:
        results += _fetch(
            session,
            f"SELECT {COLUMNS} FROM events_by_day "
            "WHERE day = %s AND event_time >= %s AND event_time < %s LIMIT %s",
            (day.isoformat(), start, end, limit - len(results)))
        day -= timedelta(days=1)
    return results


def get_login_history(session, user_id, limit=50, failed_only=False):
    """Historique de connexion (login_success, login_failed, logout), du plus récent au plus ancien."""
    if failed_only:
        rows = _fetch(session, f"SELECT {COLUMNS} FROM login_history_by_user WHERE user_id = %s", (user_id,))
        return [r for r in rows if r["event_type"] == "login_failed"][:limit]
    return _fetch(session, f"SELECT {COLUMNS} FROM login_history_by_user WHERE user_id = %s LIMIT %s",
                  (user_id, limit))


def get_events_by_incident(session, incident_id, chronological=True):
    """Tous les événements liés à un incident (par défaut dans l'ordre chronologique)."""
    rows = _fetch(session, f"SELECT {COLUMNS} FROM events_by_incident WHERE incident_id = %s",
                  (incident_id,))
    return rows[::-1] if chronological else rows


# --------------------------------------------------------------------------- affichage
def print_rows(rows):
    if not rows:
        print("(aucun résultat)")
        return
    for r in rows:
        print(f"{r['event_time']:%Y-%m-%d %H:%M:%S}  {r['event_id']:<9} {r['event_type']:<21} "
              f"user={r['user_id']} dev={r['device_id']} srv={r['server_id']} "
              f"ip={r['source_ip']} ok={r['success']} inc={r['incident_id'] or '-'}")
    print(f"-> {len(rows)} ligne(s)")


def main():
    parser = argparse.ArgumentParser(description="Requêtes Cassandra CyberSentinel.")
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("counts", help="nombre de lignes par table")
    for name in ("user", "device", "login"):
        p = sub.add_parser(name)
        p.add_argument("identifier", help="USR001 / DEV001")
        p.add_argument("--limit", type=int, default=20)
        if name == "login":
            p.add_argument("--failed", action="store_true", help="échecs de connexion seulement")
    p = sub.add_parser("period")
    p.add_argument("start", help="AAAA-MM-JJ ou AAAA-MM-JJTHH:MM:SS")
    p.add_argument("end", help="AAAA-MM-JJ (jour inclus) ou AAAA-MM-JJTHH:MM:SS (exclu)")
    p.add_argument("--limit", type=int, default=50)
    p = sub.add_parser("incident")
    p.add_argument("identifier", help="INC001")

    args = parser.parse_args()
    session = get_session()
    try:
        if args.command == "counts":
            for table, n in count_rows(session).items():
                print(f"{table:<24} {n:>6}")
        elif args.command == "user":
            print_rows(get_events_by_user(session, args.identifier, args.limit))
        elif args.command == "device":
            print_rows(get_events_by_device(session, args.identifier, args.limit))
        elif args.command == "login":
            print_rows(get_login_history(session, args.identifier, args.limit, args.failed))
        elif args.command == "period":
            print_rows(get_events_by_period(session, args.start, args.end, args.limit))
        elif args.command == "incident":
            print_rows(get_events_by_incident(session, args.identifier))
    finally:
        close(session)


if __name__ == "__main__":
    main()

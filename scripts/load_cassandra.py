"""Crée le keyspace + les tables Cassandra et charge les événements depuis imports/.

Utilisation (depuis la racine du projet, Cassandra démarrée) :
    python -m scripts.load_cassandra
    python -m scripts.load_cassandra --reset          # vide les tables avant de recharger
    python -m scripts.load_cassandra --format json
"""
import argparse
import csv
import json
import sys
from pathlib import Path

from database.cassandra_db import (close, count_rows, create_schema, get_session,
                                   insert_events, truncate_tables)

IMPORTS = Path(__file__).resolve().parent.parent / "imports"


def read_events(fmt):
    path = IMPORTS / f"events.{fmt}"
    if not path.exists():
        sys.exit(f"Fichier introuvable : {path}\nLancez d'abord : python -m scripts.generate_data")
    with open(path, encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f)) if fmt == "csv" else json.load(f)


def main():
    parser = argparse.ArgumentParser(description="Charge les événements dans Cassandra.")
    parser.add_argument("--format", choices=["csv", "json"], default="csv")
    parser.add_argument("--reset", action="store_true", help="vide les tables avant le chargement")
    args = parser.parse_args()

    events = read_events(args.format)
    print(f"{len(events)} événements lus dans imports/events.{args.format}")

    session = get_session(use_keyspace=False)
    try:
        create_schema(session)
        print("Keyspace et tables prêts.")
        if args.reset:
            truncate_tables(session)
            print("Tables vidées.")
        written = insert_events(session, events)
        print(f"{written} lignes écrites (un événement peut être écrit dans plusieurs tables).")
        print("Lignes par table :")
        for table, n in count_rows(session).items():
            print(f"  {table:<24} {n:>6}")
    finally:
        close(session)


if __name__ == "__main__":
    main()

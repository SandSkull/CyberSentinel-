"""Simulateur d'événements et scénario d'attaque (Étudiant B).

Deux modes (depuis la racine du projet, après scripts.generate_data) :

  normal : événements de connexion « normaux » en continu
      python -m scripts.simulator normal --count 30 --delay 0.5

  attack : scénario d'attaque par force brute en 6 phases
      python -m scripts.simulator attack --victim USR005 --incident INC900 --delay 0.3

      1. rafale d'échecs de connexion depuis une adresse externe
      2. connexion réussie
      3. élévation de privilèges
      4. accès à des fichiers sur le serveur de base de données
      5. transferts de données vers l'extérieur
      6. déconnexion

Les événements sont écrits dans Cassandra, et enregistrés en JSON dans imports/ :
  imports/simulated_events.json   et   imports/simulated_incident.json (pour MongoDB / Neo4j)
Option --no-cassandra : produit seulement les fichiers JSON (aucune base nécessaire).
"""
import argparse
import csv
import json
import random
import sys
import time
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path

IMPORTS = Path(__file__).resolve().parent.parent / "imports"
TIME_FMT = "%Y-%m-%dT%H:%M:%SZ"
NORMAL_TYPES = ["login_success", "logout", "file_access", "login_failed"]
NORMAL_WEIGHTS = [45, 25, 22, 8]


def utc_now():
    return datetime.now(timezone.utc).replace(tzinfo=None, microsecond=0)


def new_event_id():
    return "EVTS" + uuid.uuid4().hex[:8]


def read_table(name):
    path = IMPORTS / f"{name}.csv"
    if not path.exists():
        sys.exit(f"Fichier introuvable : {path}\nLancez d'abord : python -m scripts.generate_data")
    with open(path, encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def make_event(when, user, device, server, etype, success, ip, incident_id=""):
    return {
        "event_id": new_event_id(),
        "event_time": when,
        "user_id": user["user_id"],
        "device_id": device["device_id"],
        "server_id": server["server_id"],
        "event_type": etype,
        "source_ip": ip,
        "success": success,
        "incident_id": incident_id,
    }


def find_server(servers, service):
    return next((s for s in servers if s["service"] == service), servers[0])


# --------------------------------------------------------------------------- scénarios
def build_normal_event(rng, users, devices, servers, when):
    user = rng.choice(users)
    own = [d for d in devices if d["user_id"] == user["user_id"]] or devices
    device = rng.choice(own)
    etype = rng.choices(NORMAL_TYPES, NORMAL_WEIGHTS)[0]
    return make_event(when, user, device, rng.choice(servers), etype,
                      etype != "login_failed", device["ip_address"])


def build_attack(rng, users, devices, servers, victim_id, incident_id, start, attacker_ip=None):
    """Retourne (incident, événements) du scénario d'attaque, événements dans l'ordre chronologique."""
    victim = next((u for u in users if u["user_id"] == victim_id), None)
    if victim is None:
        raise ValueError(f"Utilisateur inconnu : {victim_id}")
    device = next((d for d in devices if d["user_id"] == victim_id), devices[0])
    auth_server = find_server(servers, "authentication")
    db_server = find_server(servers, "database")
    attacker_ip = attacker_ip or f"203.0.113.{rng.randint(2, 250)}"

    events, t = [], start

    def add(etype, success, server, ip, gap):
        nonlocal t
        t += timedelta(seconds=rng.randint(*gap))
        events.append(make_event(t, victim, device, server, etype, success, ip, incident_id))

    for _ in range(15):                                  # phase 1
        add("login_failed", False, auth_server, attacker_ip, (2, 6))
    add("login_success", True, auth_server, attacker_ip, (3, 10))        # phase 2
    add("privilege_escalation", True, auth_server, attacker_ip, (30, 90))  # phase 3
    for _ in range(6):                                   # phase 4
        add("file_access", True, db_server, attacker_ip, (10, 40))
    for _ in range(3):                                   # phase 5
        add("data_transfer", True, db_server, attacker_ip, (15, 60))
    add("logout", True, db_server, attacker_ip, (10, 30))                # phase 6

    incident = {
        "incident_id": incident_id,
        "incident_type": "brute_force",
        "title": f"Compromission du compte {victim['username']} (simulation)",
        "severity": "critical",
        "status": "open",
        "user_id": victim["user_id"],
        "device_id": device["device_id"],
        "server_id": db_server["server_id"],
        "detected_at": (t + timedelta(minutes=2)).strftime(TIME_FMT),
        "description": (f"Scénario simulé : 15 échecs de connexion depuis {attacker_ip}, connexion réussie, "
                        f"élévation de privilèges, accès fichiers et transferts de données."),
    }
    return incident, events


# --------------------------------------------------------------------------- sorties
def to_json_rows(events):
    return [{**e, "event_time": e["event_time"].strftime(TIME_FMT)} for e in events]


def save_json(name, data):
    IMPORTS.mkdir(parents=True, exist_ok=True)
    path = IMPORTS / name
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    return path


def show(event):
    print(f"{event['event_time']:%Y-%m-%d %H:%M:%S}  {event['event_id']:<13} {event['event_type']:<21} "
          f"user={event['user_id']} srv={event['server_id']} ip={event['source_ip']} "
          f"ok={event['success']} inc={event['incident_id'] or '-'}")


def emit(events, delay, to_cassandra):
    """Écrit (et affiche) les événements un par un. Retourne la liste des événements traités."""
    done = []
    session = None
    if to_cassandra:
        from database.cassandra_db import create_schema, get_session
        session = get_session(use_keyspace=False)
        create_schema(session)
    try:
        for event in events:
            if session is not None:
                from database.cassandra_db import insert_events
                insert_events(session, [event])
            show(event)
            done.append(event)
            if delay:
                time.sleep(delay)
    finally:
        if session is not None:
            from database.cassandra_db import close
            close(session)
    return done


def main():
    parser = argparse.ArgumentParser(description="Simulateur d'événements CyberSentinel.")
    sub = parser.add_subparsers(dest="mode", required=True)
    for name in ("normal", "attack"):
        p = sub.add_parser(name)
        p.add_argument("--delay", type=float, default=0.0, help="pause entre deux événements (secondes)")
        p.add_argument("--seed", type=int, default=None)
        p.add_argument("--no-cassandra", action="store_true", help="n'écrit que les fichiers JSON")
    sub.choices["normal"].add_argument("--count", type=int, default=30)
    sub.choices["attack"].add_argument("--victim", default="USR005")
    sub.choices["attack"].add_argument("--incident", default="INC900")
    args = parser.parse_args()

    rng = random.Random(args.seed)
    users, devices, servers = read_table("users"), read_table("devices"), read_table("servers")

    if args.mode == "normal":
        # génération « en direct » : chaque événement prend l'heure réelle au moment où il est créé
        live = (build_normal_event(rng, users, devices, servers, utc_now()) for _ in range(args.count))
        events = emit(live, args.delay, not args.no_cassandra)
        save_json("simulated_events.json", to_json_rows(events))
    else:
        start = utc_now() - timedelta(minutes=10)
        try:
            incident, events = build_attack(rng, users, devices, servers, args.victim, args.incident, start)
        except ValueError as exc:
            sys.exit(str(exc))
        print(f"Scénario d'attaque : victime {args.victim}, incident {args.incident}")
        events = emit(events, args.delay, not args.no_cassandra)
        save_json("simulated_events.json", to_json_rows(events))
        path = save_json("simulated_incident.json", incident)
        print(f"\nIncident enregistré dans {path} (à importer côté MongoDB / Neo4j) :")
        print(json.dumps(incident, ensure_ascii=False, indent=2))

    print(f"\nTerminé : {len(events)} événements. Voir : python -m queries.cassandra_queries "
          + ("incident " + args.incident if args.mode == "attack" else "counts"))


if __name__ == "__main__":
    main()

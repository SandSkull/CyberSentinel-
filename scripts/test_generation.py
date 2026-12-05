"""Tests de la génération de données et du scénario d'attaque (aucune base de données nécessaire).

    python -m scripts.test_generation
"""
import random
import re
import sys
import tempfile
from datetime import datetime, timedelta
from pathlib import Path

from scripts.generate_data import FIELDS, TIME_FMT, build_dataset, write_all
from scripts.simulator import build_attack, build_normal_event

failures = 0


def check(name, condition):
    global failures
    print(f"[{'OK' if condition else 'ECHEC'}] {name}")
    if not condition:
        failures += 1


def all_match(rows, key, pattern):
    return all(re.fullmatch(pattern, r[key]) for r in rows)


def main():
    data = build_dataset(n_users=30, n_events=500, n_incidents=10, seed=1)
    users, devices, servers = data["users"], data["devices"], data["servers"]
    incidents, events = data["incidents"], data["events"]

    # --- volumes
    check("30 utilisateurs", len(users) == 30)
    check("10 serveurs", len(servers) == 10)
    check("au moins 1 appareil par utilisateur", len(devices) >= len(users))
    check("10 incidents", len(incidents) == 10)
    check("événements = 500 normaux + événements d'incidents", len(events) > 500)

    # --- format des identifiants
    check("user_id = USR###", all_match(users, "user_id", r"USR\d{3}"))
    check("device_id = DEV###", all_match(devices, "device_id", r"DEV\d{3}"))
    check("server_id = SRV###", all_match(servers, "server_id", r"SRV\d{3}"))
    check("incident_id = INC###", all_match(incidents, "incident_id", r"INC\d{3}"))
    check("event_id = EVT####", all_match(events, "event_id", r"EVT\d{4,}"))
    check("dates au format ISO 8601 UTC", all_match(events, "event_time", r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ"))

    # --- unicité
    for name, rows, key in [("users", users, "user_id"), ("devices", devices, "device_id"),
                            ("servers", servers, "server_id"), ("incidents", incidents, "incident_id"),
                            ("events", events, "event_id")]:
        check(f"{key} uniques", len({r[key] for r in rows}) == len(rows))
    check("usernames uniques", len({u["username"] for u in users}) == len(users))

    # --- cohérence entre les tables
    uid = {u["user_id"] for u in users}
    did = {d["device_id"] for d in devices}
    sid = {s["server_id"] for s in servers}
    iid = {i["incident_id"] for i in incidents}
    check("devices -> users valides", all(d["user_id"] in uid for d in devices))
    check("incidents -> users/devices/servers valides",
          all(i["user_id"] in uid and i["device_id"] in did and i["server_id"] in sid for i in incidents))
    check("events -> users/devices/servers valides",
          all(e["user_id"] in uid and e["device_id"] in did and e["server_id"] in sid for e in events))
    check("events.incident_id -> incidents valides",
          all(e["incident_id"] in iid for e in events if e["incident_id"]))
    dev_owner = {d["device_id"]: d["user_id"] for d in devices}
    check("chaque appareil d'événement appartient à son utilisateur",
          all(dev_owner[e["device_id"]] == e["user_id"] for e in events))

    # --- ordre chronologique et période
    times = [e["event_time"] for e in events]
    check("événements triés par date", times == sorted(times))
    check("tous les incidents ont au moins 5 événements",
          all(sum(1 for e in events if e["incident_id"] == i) >= 5 for i in iid))
    brute = [e for e in events if e["incident_id"] == "INC001"]
    check("INC001 = force brute (>= 10 échecs, puis succès, puis élévation de privilèges)",
          sum(e["event_type"] == "login_failed" for e in brute) >= 10
          and [e["event_type"] for e in brute if e["event_type"] != "login_failed"][:2]
          == ["login_success", "privilege_escalation"])

    # --- déterminisme
    again = build_dataset(n_users=30, n_events=500, n_incidents=10, seed=1)
    check("même seed => mêmes données", again == data)

    # --- écriture des fichiers
    with tempfile.TemporaryDirectory() as tmp:
        write_all(data, tmp)
        names = sorted(p.name for p in Path(tmp).iterdir())
        check("10 fichiers (.csv + .json) écrits", len(names) == 10)
        header = (Path(tmp) / "events.csv").read_text(encoding="utf-8").splitlines()[0]
        check("en-tête events.csv correct", header.split(",") == FIELDS["events"])

    # --- simulateur
    rng = random.Random(3)
    start = datetime(2026, 12, 4, 10, 0, 0)
    incident, sim = build_attack(rng, users, devices, servers, "USR005", "INC900", start)
    check("attaque : 27 événements", len(sim) == 27)
    check("attaque : 15 échecs de connexion", sum(e["event_type"] == "login_failed" for e in sim) == 15)
    check("attaque : ordre chronologique", [e["event_time"] for e in sim] == sorted(e["event_time"] for e in sim))
    check("attaque : tous liés à INC900 et USR005",
          all(e["incident_id"] == "INC900" and e["user_id"] == "USR005" for e in sim))
    check("attaque : ids d'événements uniques", len({e["event_id"] for e in sim}) == len(sim))
    check("attaque : incident cohérent",
          incident["incident_id"] == "INC900" and incident["user_id"] == "USR005"
          and incident["device_id"] in did and incident["server_id"] in sid)
    check("attaque : détecté après le dernier événement",
          datetime.strptime(incident["detected_at"], TIME_FMT) > sim[-1]["event_time"])
    normal = build_normal_event(rng, users, devices, servers, start)
    check("événement normal valide", normal["user_id"] in uid and normal["incident_id"] == "")
    try:
        build_attack(rng, users, devices, servers, "USR999", "INC900", start)
        check("victime inconnue refusée", False)
    except ValueError:
        check("victime inconnue refusée", True)

    print()
    if failures:
        print(f"{failures} test(s) en échec")
        sys.exit(1)
    print("Tous les tests de génération sont OK")


if __name__ == "__main__":
    main()

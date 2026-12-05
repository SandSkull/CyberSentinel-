"""Génération de données fictives pour CyberSentinel (Étudiant B).

Produit dans imports/ :
    users, devices, servers, incidents, events  (en .csv ET en .json)

Format des identifiants (à valider avec le groupe) :
    USR001, DEV001, SRV001, INC001, EVT0001
Dates : ISO 8601 UTC, ex. 2026-12-01T14:30:00Z

Utilisation (depuis la racine du projet) :
    python -m scripts.generate_data
    python -m scripts.generate_data --users 80 --events 5000 --seed 7
"""
import argparse
import csv
import json
import random
import re
import unicodedata
from datetime import datetime, timedelta
from pathlib import Path

from faker import Faker

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_OUT = ROOT / "imports"
TIME_FMT = "%Y-%m-%dT%H:%M:%SZ"

DEPARTMENTS = ["Finance", "RH", "IT", "Ventes", "Marketing", "Production", "Support", "Direction"]
ROLES = ["employee", "employee", "employee", "developer", "analyst", "sysadmin", "manager"]
DEVICE_TYPES = ["laptop", "desktop", "workstation", "mobile"]
OS_BY_TYPE = {
    "laptop": ["Windows 11", "Ubuntu 22.04", "macOS 14"],
    "desktop": ["Windows 11", "Windows 10"],
    "workstation": ["Ubuntu 22.04", "Windows 11"],
    "mobile": ["Android 14", "iOS 17"],
}
# (nom, service, criticité)
SERVERS = [
    ("web-prod", "web", "high"),
    ("db-prod", "database", "critical"),
    ("auth-server", "authentication", "critical"),
    ("file-server", "files", "high"),
    ("mail-server", "mail", "medium"),
    ("vpn-gateway", "vpn", "high"),
    ("backup-server", "backup", "medium"),
    ("dev-server", "development", "low"),
    ("hr-app", "application", "high"),
    ("monitoring", "monitoring", "medium"),
]

NORMAL_TYPES = ["login_success", "logout", "file_access", "login_failed"]
NORMAL_WEIGHTS = [45, 25, 22, 8]
# Poids par heure (0h..23h) : activité surtout en journée
HOUR_WEIGHTS = [1, 1, 1, 1, 1, 1, 2, 4, 10, 12, 12, 10, 6, 10, 12, 12, 10, 6, 3, 2, 2, 1, 1, 1]

INCIDENT_KINDS = ["brute_force", "data_exfiltration", "privilege_abuse", "malware", "phishing"]
INCIDENT_INFO = {
    "brute_force": ("Attaque par force brute sur le compte {username}", "high",
                    "{n} échecs de connexion depuis {ip}, suivis d'une connexion réussie "
                    "et d'une élévation de privilèges sur {server}."),
    "data_exfiltration": ("Fuite de données depuis {server}", "critical",
                          "Accès massif à des fichiers puis transferts vers {ip} "
                          "depuis le compte {username}."),
    "privilege_abuse": ("Abus de privilèges du compte {username}", "high",
                        "Élévations de privilèges inhabituelles sur {server} "
                        "par le compte {username}."),
    "malware": ("Alerte logiciel malveillant sur {device}", "medium",
                "Alerte antivirus sur {device}, accès suspects à des fichiers "
                "et communication avec {ip}."),
    "phishing": ("Compte {username} compromis après hameçonnage", "medium",
                 "Connexion depuis l'adresse externe {ip} avec les identifiants de {username}."),
}
STATUSES = ["open", "investigating", "resolved", "closed"]

FIELDS = {
    "users": ["user_id", "username", "full_name", "email", "department", "role"],
    "devices": ["device_id", "user_id", "hostname", "device_type", "os", "ip_address"],
    "servers": ["server_id", "hostname", "ip_address", "service", "criticality"],
    "incidents": ["incident_id", "incident_type", "title", "severity", "status",
                  "user_id", "device_id", "server_id", "detected_at", "description"],
    "events": ["event_id", "event_time", "user_id", "device_id", "server_id",
               "event_type", "source_ip", "success", "incident_id"],
}


def slug(text):
    text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", "", text.lower())


def external_ip(rng):
    """Adresse externe fictive (plages réservées à la documentation)."""
    return f"{rng.choice(['203.0.113', '198.51.100'])}.{rng.randint(2, 250)}"


def random_time(rng, start, end):
    """Date aléatoire dans [start, end[, avec plus d'activité en journée."""
    days = (end - start).days
    day = start + timedelta(days=rng.randrange(days))
    hour = rng.choices(range(24), weights=HOUR_WEIGHTS)[0]
    return day + timedelta(hours=hour, minutes=rng.randrange(60), seconds=rng.randrange(60))


def build_users(fake, rng, n):
    users, used = [], set()
    for i in range(1, n + 1):
        first, last = fake.first_name(), fake.last_name()
        base = f"{slug(first)}.{slug(last)}"
        username, k = base, 2
        while username in used:
            username = f"{base}{k}"
            k += 1
        used.add(username)
        users.append({
            "user_id": f"USR{i:03d}",
            "username": username,
            "full_name": f"{first} {last}",
            "email": f"{username}@cybersentinel.local",
            "department": rng.choice(DEPARTMENTS),
            "role": rng.choice(ROLES),
        })
    return users


def build_devices(fake, rng, users):
    devices, n = [], 0
    for u in users:
        for _ in range(rng.choice([1, 1, 2])):
            n += 1
            dtype = rng.choice(DEVICE_TYPES)
            devices.append({
                "device_id": f"DEV{n:03d}",
                "user_id": u["user_id"],
                "hostname": f"{dtype[:3].upper()}-{n:03d}",
                "device_type": dtype,
                "os": rng.choice(OS_BY_TYPE[dtype]),
                "ip_address": fake.ipv4_private(),
            })
    return devices


def build_servers(fake):
    return [{
        "server_id": f"SRV{i:03d}",
        "hostname": name,
        "ip_address": fake.ipv4_private(),
        "service": service,
        "criticality": crit,
    } for i, (name, service, crit) in enumerate(SERVERS, start=1)]


def build_noise_events(rng, users, devs_by_user, servers, n, start, end):
    events = []
    for _ in range(n):
        user = rng.choice(users)
        device = rng.choice(devs_by_user[user["user_id"]])
        etype = rng.choices(NORMAL_TYPES, NORMAL_WEIGHTS)[0]
        events.append({
            "event_time": random_time(rng, start, end),
            "user_id": user["user_id"],
            "device_id": device["device_id"],
            "server_id": rng.choice(servers)["server_id"],
            "event_type": etype,
            "source_ip": device["ip_address"],
            "success": etype != "login_failed",
            "incident_id": "",
        })
    return events


def incident_steps(kind, rng):
    """Liste de (event_type, success, depuis_ip_externe, (délai_min, délai_max) en secondes)."""
    steps = []
    if kind == "brute_force":
        steps += [("login_failed", False, True, (2, 8))] * rng.randint(10, 18)
        steps += [("login_success", True, True, (3, 10)),
                  ("privilege_escalation", True, True, (30, 90))]
        steps += [("file_access", True, True, (10, 60))] * rng.randint(2, 5)
    elif kind == "data_exfiltration":
        steps += [("login_success", True, False, (5, 20))]
        steps += [("file_access", True, False, (5, 40))] * rng.randint(5, 10)
        steps += [("data_transfer", True, True, (20, 120))] * rng.randint(2, 4)
    elif kind == "privilege_abuse":
        steps += [("login_success", True, False, (5, 20))]
        steps += [("privilege_escalation", True, False, (60, 300))] * rng.randint(2, 3)
        steps += [("file_access", True, False, (20, 120))] * rng.randint(2, 4)
    elif kind == "malware":
        steps += [("malware_alert", True, False, (5, 20))]
        steps += [("file_access", True, False, (10, 90))] * rng.randint(3, 6)
        steps += [("data_transfer", True, True, (30, 200))] * rng.randint(1, 2)
    else:  # phishing
        steps += [("login_success", True, True, (5, 20))]
        steps += [("file_access", True, True, (20, 120))] * rng.randint(2, 4)
        steps += [("data_transfer", True, True, (30, 200))]
    return steps


def build_incidents(rng, users, devs_by_user, servers, n, start, end):
    incidents, events = [], []
    for i in range(1, n + 1):
        kind = INCIDENT_KINDS[(i - 1) % len(INCIDENT_KINDS)]
        user = rng.choice(users)
        device = rng.choice(devs_by_user[user["user_id"]])
        server = rng.choice(servers)
        attacker_ip = external_ip(rng)
        t = random_time(rng, start, end - timedelta(days=1))
        incident_id = f"INC{i:03d}"
        steps = incident_steps(kind, rng)
        n_failed = sum(1 for s in steps if s[0] == "login_failed")
        for etype, success, external, (lo, hi) in steps:
            t += timedelta(seconds=rng.randint(lo, hi))
            events.append({
                "event_time": t,
                "user_id": user["user_id"],
                "device_id": device["device_id"],
                "server_id": server["server_id"],
                "event_type": etype,
                "source_ip": attacker_ip if external else device["ip_address"],
                "success": success,
                "incident_id": incident_id,
            })
        title, severity, desc = INCIDENT_INFO[kind]
        values = {"username": user["username"], "server": server["hostname"],
                  "device": device["hostname"], "ip": attacker_ip, "n": n_failed}
        incidents.append({
            "incident_id": incident_id,
            "incident_type": kind,
            "title": title.format(**values),
            "severity": severity,
            "status": rng.choice(STATUSES),
            "user_id": user["user_id"],
            "device_id": device["device_id"],
            "server_id": server["server_id"],
            "detected_at": (t + timedelta(minutes=rng.randint(1, 30))).strftime(TIME_FMT),
            "description": desc.format(**values),
        })
    return incidents, events


def build_dataset(n_users=50, n_events=3000, n_incidents=15, seed=42, end_date="2026-12-03", days=30):
    """Construit toutes les données en mémoire (déterministe pour un seed donné)."""
    rng = random.Random(seed)
    fake = Faker("fr_FR")
    fake.seed_instance(seed)

    end = datetime.strptime(end_date, "%Y-%m-%d") + timedelta(days=1)
    start = end - timedelta(days=days)

    users = build_users(fake, rng, n_users)
    devices = build_devices(fake, rng, users)
    servers = build_servers(fake)
    devs_by_user = {}
    for d in devices:
        devs_by_user.setdefault(d["user_id"], []).append(d)

    incidents, incident_events = build_incidents(
        rng, users, devs_by_user, servers, n_incidents, start, end)
    events = build_noise_events(rng, users, devs_by_user, servers, n_events, start, end)
    events += incident_events
    events.sort(key=lambda e: e["event_time"])

    width = max(4, len(str(len(events))))
    for i, e in enumerate(events, start=1):
        e["event_id"] = f"EVT{i:0{width}d}"
        e["event_time"] = e["event_time"].strftime(TIME_FMT)

    return {"users": users, "devices": devices, "servers": servers,
            "incidents": incidents, "events": events}


def write_all(dataset, out_dir):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    for name, rows in dataset.items():
        csv_rows = [{k: (str(v).lower() if isinstance(v, bool) else v) for k, v in r.items()}
                    for r in rows]
        with open(out_dir / f"{name}.csv", "w", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=FIELDS[name])
            writer.writeheader()
            writer.writerows(csv_rows)
        with open(out_dir / f"{name}.json", "w", encoding="utf-8") as f:
            json.dump(rows, f, ensure_ascii=False, indent=2)


def main():
    parser = argparse.ArgumentParser(description="Génère les données fictives CyberSentinel.")
    parser.add_argument("--users", type=int, default=50)
    parser.add_argument("--events", type=int, default=3000, help="événements normaux (hors incidents)")
    parser.add_argument("--incidents", type=int, default=15)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--end", default="2026-12-03", help="dernier jour (AAAA-MM-JJ)")
    parser.add_argument("--days", type=int, default=30, help="durée de la période en jours (min. 2)")
    parser.add_argument("--out", default=str(DEFAULT_OUT))
    args = parser.parse_args()
    if args.days < 2:
        parser.error("--days doit être >= 2")

    dataset = build_dataset(args.users, args.events, args.incidents, args.seed, args.end, args.days)
    write_all(dataset, args.out)

    print(f"Fichiers écrits dans : {args.out}")
    for name, rows in dataset.items():
        print(f"  {name:<10} {len(rows):>6} lignes  (.csv + .json)")


if __name__ == "__main__":
    main()

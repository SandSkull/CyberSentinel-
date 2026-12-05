"""Connexion, schéma et écriture Cassandra (Étudiant B).

Principe Cassandra : on crée UNE TABLE PAR TYPE DE REQUÊTE.
Un même événement est donc écrit dans plusieurs tables (dénormalisation).

    table                   clé de partition   sert à ...
    events_by_user          user_id            événements d'un utilisateur
    events_by_device        device_id          événements d'un appareil
    events_by_day           day (AAAA-MM-JJ)   événements d'une période
    login_history_by_user   user_id            historique de connexion (login/logout)
    events_by_incident      incident_id        événements d'un incident

Dans chaque partition, les lignes sont triées par event_time décroissant (plus récent d'abord).
"""
import os
import sys
import time
from datetime import datetime

from cassandra.cluster import Cluster
from cassandra.concurrent import execute_concurrent_with_args

CASSANDRA_HOST = os.getenv("CASSANDRA_HOST", "127.0.0.1")
CASSANDRA_PORT = int(os.getenv("CASSANDRA_PORT", "9042"))
KEYSPACE = "cybersentinel"

LOGIN_TYPES = ("login_success", "login_failed", "logout")

EVENT_COLUMNS = {
    "event_time": "timestamp",
    "event_id": "text",
    "user_id": "text",
    "device_id": "text",
    "server_id": "text",
    "event_type": "text",
    "source_ip": "text",
    "success": "boolean",
    "incident_id": "text",
}

# table -> colonne de partition
PARTITION_KEYS = {
    "events_by_user": "user_id",
    "events_by_device": "device_id",
    "events_by_day": "day",
    "login_history_by_user": "user_id",
    "events_by_incident": "incident_id",
}


# --------------------------------------------------------------------------- connexion
def get_session(use_keyspace=True, retries=12, wait=5):
    """Se connecte à Cassandra (réessaie : le démarrage du conteneur est lent)."""
    options = {"port": CASSANDRA_PORT, "protocol_version": 4}
    if sys.version_info >= (3, 12):  # asyncore n'existe plus à partir de Python 3.12
        from cassandra.io.asyncioreactor import AsyncioConnection
        options["connection_class"] = AsyncioConnection

    last_error = None
    for attempt in range(1, retries + 1):
        try:
            cluster = Cluster([CASSANDRA_HOST], **options)
            session = cluster.connect()
            session.default_timeout = 30
            if use_keyspace:
                session.set_keyspace(KEYSPACE)
            return session
        except Exception as exc:  # noqa: BLE001
            last_error = exc
            if use_keyspace and "does not exist" in str(exc).lower():
                raise RuntimeError(
                    f"Le keyspace '{KEYSPACE}' n'existe pas. "
                    "Lancez d'abord : python -m scripts.load_cassandra") from exc
            print(f"Cassandra pas prête (essai {attempt}/{retries}), nouvelle tentative dans {wait}s...")
            time.sleep(wait)
    raise RuntimeError(f"Connexion à Cassandra impossible : {last_error}")


def close(session):
    session.cluster.shutdown()


# --------------------------------------------------------------------------- schéma
def columns_for(table):
    cols = list(EVENT_COLUMNS)
    if PARTITION_KEYS[table] == "day":
        cols.insert(0, "day")
    return cols


def table_ddl(table):
    cols = {c: EVENT_COLUMNS.get(c, "text") for c in columns_for(table)}
    definitions = ", ".join(f"{name} {ctype}" for name, ctype in cols.items())
    pk = PARTITION_KEYS[table]
    return (f"CREATE TABLE IF NOT EXISTS {table} ({definitions}, "
            f"PRIMARY KEY (({pk}), event_time, event_id)) "
            "WITH CLUSTERING ORDER BY (event_time DESC, event_id ASC)")


def create_schema(session):
    session.execute(
        f"CREATE KEYSPACE IF NOT EXISTS {KEYSPACE} "
        "WITH replication = {'class': 'SimpleStrategy', 'replication_factor': 1}")
    session.set_keyspace(KEYSPACE)
    for table in PARTITION_KEYS:
        session.execute(table_ddl(table))


def truncate_tables(session):
    for table in PARTITION_KEYS:
        session.execute(f"TRUNCATE {table}")


# --------------------------------------------------------------------------- écriture
def parse_time(value):
    """Accepte un datetime ou une chaîne ISO 8601 (avec ou sans 'Z'). Résultat : datetime UTC naïf."""
    if isinstance(value, datetime):
        return value
    return datetime.strptime(str(value).rstrip("Z"), "%Y-%m-%dT%H:%M:%S")


def to_bool(value):
    if isinstance(value, bool):
        return value
    return str(value).strip().lower() in ("true", "1", "yes")


def normalize_event(raw):
    """Convertit un événement (ligne CSV/JSON) en valeurs prêtes pour Cassandra."""
    when = parse_time(raw["event_time"])
    return {
        "event_id": raw["event_id"],
        "event_time": when,
        "day": when.strftime("%Y-%m-%d"),
        "user_id": raw["user_id"],
        "device_id": raw["device_id"],
        "server_id": raw["server_id"],
        "event_type": raw["event_type"],
        "source_ip": raw.get("source_ip") or None,
        "success": to_bool(raw.get("success")),
        "incident_id": raw.get("incident_id") or None,
    }


def target_tables(event):
    tables = ["events_by_user", "events_by_device", "events_by_day"]
    if event["event_type"] in LOGIN_TYPES:
        tables.append("login_history_by_user")
    if event["incident_id"]:
        tables.append("events_by_incident")
    return tables


def insert_events(session, events, concurrency=50):
    """Écrit les événements dans toutes les tables concernées. Retourne le nombre de lignes écrites."""
    prepared = {}
    for table in PARTITION_KEYS:
        cols = columns_for(table)
        cql = f"INSERT INTO {table} ({', '.join(cols)}) VALUES ({', '.join('?' * len(cols))})"
        prepared[table] = (session.prepare(cql), cols)

    batches = {table: [] for table in PARTITION_KEYS}
    for raw in events:
        event = normalize_event(raw)
        for table in target_tables(event):
            batches[table].append([event[c] for c in prepared[table][1]])

    written = 0
    for table, params in batches.items():
        if params:
            execute_concurrent_with_args(session, prepared[table][0], params, concurrency=concurrency)
            written += len(params)
    return written


def count_rows(session):
    """Nombre de lignes par table (COUNT(*) : acceptable sur un petit jeu de données)."""
    return {table: session.execute(f"SELECT COUNT(*) FROM {table}").one()[0]
            for table in PARTITION_KEYS}

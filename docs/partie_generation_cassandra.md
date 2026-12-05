# Partie « Génération de données et Cassandra »

Projet CyberSentinel (détection d'incidents), module NoSQL. Cette partie couvre la production des données de test, leur stockage dans Cassandra, les requêtes demandées et un simulateur d'événements avec scénario d'attaque.

## 1. Objectifs

1. Produire un jeu de données fictif et cohérent (utilisateurs, appareils, serveurs, incidents, événements) partagé par toutes les bases.
2. Stocker les événements de connexion dans Cassandra, adaptée aux écritures massives et aux données horodatées.
3. Fournir les cinq requêtes : par utilisateur, par appareil, par période, historique de connexion, événements d'un incident.
4. Simuler un flux d'événements et une attaque pour la démonstration et les tests de détection.

## 2. Données générées

Le script `scripts/generate_data.py` (Faker, graine fixe `42`, donc reproductible) écrit dans `imports/` cinq jeux de données, chacun en CSV et en JSON.

| Fichier | Contenu | Volume par défaut |
|---|---|---|
| users | `user_id`, `username`, `full_name`, `email`, `department`, `role` | 50 |
| devices | `device_id`, `user_id`, `hostname`, `device_type`, `os`, `ip_address` | environ 75 |
| servers | `server_id`, `hostname`, `ip_address`, `service`, `criticality` | 10 |
| incidents | `incident_id`, `incident_type`, `title`, `severity`, `status`, `user_id`, `device_id`, `server_id`, `detected_at`, `description` | 15 |
| events | `event_id`, `event_time`, `user_id`, `device_id`, `server_id`, `event_type`, `source_ip`, `success`, `incident_id` | environ 3 200 |

**Conventions communes** (à confirmer par le groupe) :

- Identifiants : `USR001`, `DEV001`, `SRV001`, `INC001`, `EVT0001`.
- Noms de champs en minuscules avec underscore : `user_id`, `device_id`, `server_id`, `incident_id`.
- Dates en ISO 8601 UTC : `2026-12-01T14:30:00Z`.
- Les références sont cohérentes : chaque appareil appartient à un utilisateur, chaque événement référence un utilisateur, l'un de ses appareils et un serveur existants.
- Les adresses externes utilisent les plages réservées à la documentation (`203.0.113.x`, `198.51.100.x`).

Les événements « normaux » (connexions, déconnexions, accès fichiers, quelques échecs) sont concentrés sur les heures de bureau. Les 15 incidents suivent cinq types (`brute_force`, `data_exfiltration`, `privilege_abuse`, `malware`, `phishing`) et chacun est accompagné de sa séquence d'événements, liée par `incident_id`. L'incident `INC001` est toujours une attaque par force brute (au moins 10 échecs, une connexion réussie, une élévation de privilèges).

## 3. Modèle Cassandra

Cassandra impose de concevoir les tables à partir des requêtes, pas des entités. Chaque requête a donc sa table, et un événement est écrit dans plusieurs tables (dénormalisation).

Keyspace `cybersentinel`, réplication simple (`SimpleStrategy`, facteur 1, adapté à un nœud unique).

| Table | Clé de partition | Clés de tri | Requête servie |
|---|---|---|---|
| `events_by_user` | `user_id` | `event_time` DESC, `event_id` | événements d'un utilisateur |
| `events_by_device` | `device_id` | `event_time` DESC, `event_id` | événements d'un appareil |
| `events_by_day` | `day` (AAAA-MM-JJ) | `event_time` DESC, `event_id` | événements d'une période |
| `login_history_by_user` | `user_id` | `event_time` DESC, `event_id` | historique de connexion |
| `events_by_incident` | `incident_id` | `event_time` DESC, `event_id` | événements d'un incident |

Choix de conception :

- **Tri décroissant** : les événements les plus récents sont lus en premier, sans tri supplémentaire.
- **Partition par jour** pour les périodes : une plage de dates devient une série de lectures d'une partition chacune (`day = ...` plus un filtre sur `event_time`), ce qui évite les partitions démesurées et le filtrage coûteux.
- **`login_history_by_user`** ne contient que `login_success`, `login_failed` et `logout`. Elle permet de lire un historique de connexion sans parcourir les autres événements.
- **`event_id`** est ajouté à la clé de tri pour que deux événements simultanés ne s'écrasent pas.
- Les écritures utilisent des requêtes préparées et sont exécutées en parallèle (`execute_concurrent_with_args`).

## 4. Requêtes

Implémentées dans `queries/cassandra_queries.py`, utilisables en Python ou en ligne de commande.

| Besoin | Fonction | Exemple en ligne de commande |
|---|---|---|
| Par utilisateur | `get_events_by_user` | `python -m queries.cassandra_queries user USR001` |
| Par appareil | `get_events_by_device` | `python -m queries.cassandra_queries device DEV001` |
| Par période | `get_events_by_period` | `python -m queries.cassandra_queries period 2026-11-10 2026-11-12` |
| Historique de connexion | `get_login_history` | `python -m queries.cassandra_queries login USR001 --failed` |
| Événements d'un incident | `get_events_by_incident` | `python -m queries.cassandra_queries incident INC001` |

Pour la période, une date seule en borne de fin inclut le jour entier ; avec une heure, la borne est exclue.

## 5. Simulateur et scénario d'attaque

`scripts/simulator.py` propose deux modes.

- **normal** : produit des événements de connexion en continu, horodatés à l'instant de leur création.
- **attack** : déroule une attaque par force brute en six phases : (1) rafale de 15 échecs de connexion depuis une adresse externe, (2) connexion réussie, (3) élévation de privilèges, (4) six accès à des fichiers sur le serveur de base de données, (5) trois transferts de données vers l'extérieur, (6) déconnexion.

Les événements sont écrits dans Cassandra et sauvegardés en JSON dans `imports/simulated_events.json`. Le mode `attack` produit aussi `imports/simulated_incident.json` (incident `INC900` par défaut) : cet enregistrement peut être repris côté MongoDB et Neo4j pour que la démonstration soit cohérente dans les trois bases. L'option `--no-cassandra` ne produit que les fichiers.

## 6. Tests

| Script | Rôle | Prérequis |
|---|---|---|
| `scripts/test_generation.py` | format et unicité des identifiants, cohérence entre fichiers, reproductibilité, scénario d'attaque | aucun |
| `scripts/test_cassandra.py` | présence des tables, chargement, les cinq requêtes (ordre, filtres, limites, cas vides) | Cassandra démarrée et données chargées |

## 7. Points à valider avec le groupe

- Format des identifiants et des dates (section 2).
- Rédaction de `schema.md` et `config.yaml`, absents du dépôt.
- Reprise de `imports/simulated_incident.json` par les parties MongoDB et Neo4j pour la démonstration.

## 8. Limites

- Cassandra est utilisée sur un seul nœud : la réplication n'est pas illustrée.
- Les volumes (quelques milliers d'événements) sont adaptés à une démonstration, pas à un test de charge.
- Les données sont fictives et générées aléatoirement.

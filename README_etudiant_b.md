# CyberSentinel : génération de données, Cassandra et simulation

Ce document décrit comment installer, exécuter et tester la partie « génération de données + Cassandra + simulation ». La conception est détaillée dans `docs/partie_generation_cassandra.md`.

## Contenu

```
database/cassandra_db.py        connexion, schéma, écriture Cassandra
queries/cassandra_queries.py    les 5 requêtes (Python + ligne de commande)
scripts/generate_data.py        génération Faker -> imports/ (CSV + JSON)
scripts/load_cassandra.py       création des tables + chargement
scripts/simulator.py            simulateur d'événements + scénario d'attaque
scripts/test_generation.py      tests de la génération (sans base de données)
scripts/test_cassandra.py       tests des tables et des requêtes
docs/partie_generation_cassandra.md   partie du dossier
imports/                        fichiers générés (créés par generate_data)
```

Les fichiers `__init__.py` des dossiers `database`, `queries` et `scripts` existent déjà dans le dépôt. Les commandes se lancent **depuis la racine du projet**, avec `python -m ...`.

## 1. Installation

```powershell
python -m venv venv
.\venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

`cassandra-driver` a été ajouté à `requirements.txt`. Un `.gitignore` (`__pycache__/`, `*.pyc`, `venv/`, `.env`) est ajouté pour ne plus publier les fichiers générés par Python.

## 2. Générer les données (sans Docker)

```powershell
python -m scripts.generate_data
python -m scripts.test_generation
```

Résultat attendu : le détail des fichiers écrits dans `imports/`, puis `Tous les tests de génération sont OK`.

Options utiles : `--users 80 --events 5000 --incidents 20 --seed 7`. Avec le même `--seed`, les données sont identiques.

## 3. Démarrer Cassandra

```powershell
docker compose up -d cassandra
docker logs cybersentinel_cassandra --tail 5
```

Cassandra met 1 à 3 minutes à démarrer. Attendre la ligne `Startup complete` dans les journaux.

## 4. Charger les données

```powershell
python -m scripts.load_cassandra
```

Résultat attendu : le nombre d'événements lus, puis le nombre de lignes dans chaque table. Pour recharger depuis zéro : `python -m scripts.load_cassandra --reset`.

## 5. Interroger Cassandra

```powershell
python -m queries.cassandra_queries counts
python -m queries.cassandra_queries user USR001 --limit 10
python -m queries.cassandra_queries device DEV001
python -m queries.cassandra_queries period 2026-11-10 2026-11-12
python -m queries.cassandra_queries login USR001 --failed
python -m queries.cassandra_queries incident INC001
```

Utilisation depuis Python :

```python
from database.cassandra_db import get_session, close
from queries.cassandra_queries import get_events_by_user

session = get_session()
rows = get_events_by_user(session, "USR001", limit=10)   # liste de dictionnaires
close(session)
```

## 6. Simulateur

```powershell
python -m scripts.simulator normal --count 30 --delay 0.5
python -m scripts.simulator attack --victim USR005 --incident INC900 --delay 0.3
python -m queries.cassandra_queries incident INC900
```

Le mode `attack` crée aussi `imports/simulated_incident.json`, un enregistrement d'incident prêt à être importé dans MongoDB et Neo4j pour la démonstration. Sans Docker : ajouter `--no-cassandra`.

## 7. Tests Cassandra

```powershell
python -m scripts.test_cassandra
```

Résultat attendu : une liste de lignes `[OK]`, puis `Tous les tests Cassandra sont OK`.

## 8. Arrêt

```powershell
docker compose down
```

Les données restent dans le volume `cassandra_data`. Ne pas ajouter `-v` sauf pour tout effacer.

## 9. En cas de problème

| Message | Cause probable | Solution |
|---|---|---|
| `No module named 'faker'` / `'cassandra'` | environnement virtuel non activé | `.\venv\Scripts\Activate.ps1` |
| `No module named 'database'` | commande lancée hors de la racine ou sans `-m` | se placer à la racine, utiliser `python -m ...` |
| `Cassandra pas prête` / `NoHostAvailable` | démarrage en cours | attendre 1 à 2 minutes, le script réessaie seul |
| `Le keyspace 'cybersentinel' n'existe pas` | chargement jamais lancé | `python -m scripts.load_cassandra` |
| `Fichier introuvable : imports/...` | données non générées | `python -m scripts.generate_data` |

## 10. Ce qui est attendu du groupe

- Valider le format des identifiants (`USR001`, `DEV001`, `SRV001`, `INC001`) et des dates (ISO 8601 UTC).
- Décider qui rédige `schema.md` et `config.yaml`.
- MongoDB / Neo4j : reprendre `imports/users`, `devices`, `servers`, `incidents` (CSV ou JSON) pour partager les mêmes identifiants.
- Démonstration : reprendre `imports/simulated_incident.json` (`INC900`) pour que le scénario soit cohérent dans les trois bases.

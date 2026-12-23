# Worklist radiologie

Application de bureau qui affiche, à côté de la console d'imagerie, les patients demandés dans le dossier médical. Le manipulateur vérifie l'identité, copie le nom ou l'identifiant, puis le colle dans la console.

![Liste de travail](docs/liste.png)

> Ce n'est pas une worklist DICOM : l'application ne communique pas avec la console. Tous les patients présents dans ce dépôt sont fictifs.

## Fonctions

- Source au choix : base de données (MySQL, PostgreSQL, SQL Server), fichier CSV ou API JSON
- Notification et son à l'arrivée d'un patient, urgences en tête de liste
- Alerte d'homonyme avec comparaison des patients avant la copie
- Alerte de connexion perdue
- Mode compact à placer à côté de la console
- Historique et statistiques des examens
- Configuration protégée par mot de passe
- Option : serveur worklist DICOM (C-FIND) pour envoyer la liste directement à la console

## Installation (Windows)

Python 3.10 ou plus récent est nécessaire.

```
python -m pip install -r requirements.txt
python app_qt.py
```

On peut aussi double-cliquer sur `Lancer.bat`.

## Essai avec des patients fictifs

- **CSV** : dans Configuration, choisir « Fichier CSV » et `patients_100.csv`.
- **MySQL** : importer `patients_test.sql`, qui crée la base `worklist_test`, puis choisir « Base de données » avec la requête :

```sql
SELECT id, nom, prenom, naissance, examen, urgence FROM ma_vue_worklist
```

## Essai sans base de données (API)

`api_test.py` sert les patients fictifs de `patients_100.csv` :

```
python api_test.py
```

Dans Configuration, choisir « API web » avec l'adresse `http://127.0.0.1:8000/api/worklist` et le jeton `test123`.

## Serveur worklist DICOM (option)

Désactivé par défaut. Dans Configuration → DICOM :

1. Activer le serveur et régler l'AE Title, l'adresse IP d'écoute, le port et la modalité.
2. Enregistrer, puis autoriser l'application dans le pare-feu Windows.
3. Déclarer dans la console l'AE Title, l'IP et le port affichés sous « À déclarer dans la console ».

La console reçoit les examens non terminés du poste ; les urgences ont la priorité STAT. DICOM n'ayant pas de mot de passe, activer « Accepter uniquement cette console ».

Test depuis un autre poste avec DCMTK :

```
findscu -W -aet FUJI -aec WORKLIST -k PatientName -k PatientID IP_DU_POSTE 104
```

## Raccourcis

| Touche | Action |
|---|---|
| F2 | Copier le nom |
| F3 | Copier l'identifiant |
| F4 | Fait / En attente |
| F5 | Copier le nom et passer en cours |
| F8 | Mode compact |
| Ctrl+F | Rechercher |

## Fichiers

| Fichier | Rôle |
|---|---|
| `app_qt.py` | Application principale |
| `parametres.py` | Page de configuration |
| `theme.py` | Couleurs, icônes et contrôles |
| `worklist_patients.py` | Lecture des sources (et ancienne interface Tkinter) |
| `historique.py` | Historique local (SQLite) |
| `securite.py` | Mots de passe et chiffrement Windows |
| `sons.py` | Sons des alertes |
| `dicom_worklist.py` | Serveur worklist DICOM (option) |
| `api_test.py` | API de test avec les patients fictifs |

## Données et sécurité

- `config.json`, `etat.json` et `historique.db` sont créés sur le poste. Ils contiennent des réglages ou des données patients et sont exclus du dépôt par `.gitignore`.
- Utiliser un compte de base de données en lecture seule, limité à la vue nécessaire.
- Limiter l'accès au dossier de l'application sur le poste.

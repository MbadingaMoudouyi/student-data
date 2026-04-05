# 📊 Student Data Pipeline — Université Numérique du Gabon

Système web de gestion et d'analyse des résultats académiques des étudiants de l'**Université Numérique du Gabon (UNG)**. L'application permet d'importer des fichiers CSV de résultats par filière et par semestre, d'en effectuer le nettoyage automatique, et de visualiser les statistiques académiques sur un tableau de bord.

---

## Table des matières

- [Aperçu fonctionnel](#aperçu-fonctionnel)
- [Architecture du projet](#architecture-du-projet)
- [Modèle de données](#modèle-de-données)
- [Pipeline de traitement CSV](#pipeline-de-traitement-csv)
- [Format des matricules](#format-des-matricules)
- [Filières supportées](#filières-supportées)
- [Installation](#installation)
- [Configuration de la base de données](#configuration-de-la-base-de-données)
- [Lancement](#lancement)
- [Pages de l'application](#pages-de-lapplication)
- [Format des fichiers CSV attendus](#format-des-fichiers-csv-attendus)
- [Règles d'import](#règles-dimport)
- [Structure des fichiers](#structure-des-fichiers)

---

## Aperçu fonctionnel

```
Fichier CSV (résultats d'une filière)
        │
        ▼
┌───────────────────────────────┐
│   Pipeline de nettoyage       │  • Suppression lignes vides
│   (pipeline.py)               │  • Normalisation noms → MAJUSCULES
│                               │  • Conversion notes (virgule → point)
│                               │  • Plafonnement notes > 20
│                               │  • Détection absents (notes à 0)
│                               │  • Génération automatique des matricules
└───────────────┬───────────────┘
                │
                ▼
┌───────────────────────────────┐
│   Base de données PostgreSQL  │  ImportCSV → Etudiant → ResultatUE → NoteMatiere
└───────────────┬───────────────┘
                │
                ▼
┌───────────────────────────────┐
│   Interface web Django        │  Liste · Statistiques · Import · Résultats
└───────────────────────────────┘
```

---

## Architecture du projet

```
src_student_data/
├── manage.py
├── requirements.txt
│
├── student_data_pipeline/          # Projet Django (configuration)
│   ├── settings.py                 # Configuration DB, apps, timezone
│   ├── urls.py                     # Routage racine
│   ├── wsgi.py
│   └── asgi.py
│
├── student_data_app/               # Application principale
│   ├── models.py                   # Modèles : ImportCSV, Etudiant, ResultatUE, NoteMatiere
│   ├── views.py                    # Vues : index, import_csv, statistiques, resultats_import
│   ├── urls.py                     # Routes de l'application
│   ├── forms.py                    # Formulaire d'import CSV
│   ├── pipeline.py                 # Moteur de nettoyage et d'analyse (générique)
│   ├── admin.py
│   ├── apps.py
│   ├── migrations/                 # 3 migrations appliquées
│   └── templates/student_data_app/
│       ├── index.html              # Liste des étudiants + filtres
│       ├── import.html             # Page d'upload CSV (dropzone)
│       ├── resultats_import.html   # Résultats après import
│       ├── statistiques.html       # Tableau de bord statistiques
│       └── confirm_supprimer.html  # Confirmation de suppression
│
├── scripts/
│   └── nettoyage_donnees.py        # Script standalone (ligne de commande)
│
└── data/                           # Fichiers CSV et XLSX sources
    ├── resultat_etudiants_dev.csv
    ├── resultat_etudiants_fibre.csv
    ├── resultat_etudiants_genie_industriel.csv
    ├── resultat_etudiants_genie_thermique.csv
    ├── resultat_etudiants_sis.csv
    └── ...
```

---

## Modèle de données

Le schéma est **générique** : il fonctionne pour toutes les filières, quel que soit le nombre d'UE ou de matières par semestre.

```
ImportCSV
  │  (filière × niveau × semestre × année) — contrainte unique
  │
  └──< Etudiant
           │  matricule · nom · prenom · moy_semestre · decision · est_absent
           │
           └──< ResultatUE
                    │  numero_ue · moy_ue · credits
                    │
                    └──< NoteMatiere
                             label_matiere · note
```

### ImportCSV

Trace chaque téléversement. La contrainte `unique_together` sur `(filière, niveau, semestre, annee_academique)` empêche tout doublon : on ne peut importer qu'une seule fois les résultats d'une même promotion sur un même semestre.

| Champ | Type | Description |
|---|---|---|
| `filiere` | CharField (3) | Code filière (`DAW`, `SIS`, `TFO`…) |
| `niveau` | PositiveSmallIntegerField | 1 = L1, 2 = L2, 3 = L3, 4 = M1, 5 = M2 |
| `semestre` | PositiveSmallIntegerField | Numéro de semestre (auto-détecté depuis le CSV) |
| `annee_academique` | CharField (9) | Ex. `2024-2025` |
| `nb_etudiants` | PositiveIntegerField | Total importé |
| `nb_absents` | PositiveIntegerField | Étudiants avec toutes les notes à 0 |
| `nb_valides` | PositiveIntegerField | Semestres validés (décision = Validé) |
| `notes_plafonnees` | PositiveIntegerField | Notes > 20 corrigées automatiquement |

### Etudiant

| Champ | Description |
|---|---|
| `matricule` | Identifiant unique généré automatiquement |
| `nom` / `prenom` | En majuscules (normalisés à l'import) |
| `filiere` | Code filière |
| `niveau` / `semestre` | Cursus académique |
| `moy_semestre` | Moyenne générale du semestre (/20) |
| `total_credits` | Crédits ECTS obtenus |
| `decision` | `Validé` ou `Non Validé` |
| `est_absent` | `True` si toutes les notes sont à 0 |

### ResultatUE / NoteMatiere

Stockent les détails par UE et par matière. Les libellés des matières sont extraits dynamiquement de l'en-tête CSV, ce qui rend le système compatible avec n'importe quelle structure de cours.

---

## Pipeline de traitement CSV

Le fichier `pipeline.py` est le cœur du système. Il analyse automatiquement la structure de n'importe quel CSV de résultats grâce à la fonction `analyser_entete()`.

### Détection automatique de la structure

Le parseur identifie :
- les colonnes **matières** (colonnes entre l'en-tête et la première colonne `Moy UE`)
- les colonnes **Moy UE** (marquées par le mot « moy » suivi de « ue »)
- les colonnes **crédits** (marquées par « nbre » ou « crédit »)
- la colonne **Moy Semestre X** dont X donne le numéro de semestre
- les colonnes **Spécialité** et **Année académique** en fin de ligne

### Opérations de nettoyage

| Opération | Détail |
|---|---|
| Lignes vides | Supprimées (colonnes parasites `;;;;;` ignorées) |
| Noms / Prénoms | `JEAN LUC` → `JEAN LUC` (majuscules, espaces normalisés) |
| Notes | Virgule → point · vides → `0.0` · conversion en `float` |
| Notes > 20 | Plafonnées à `20.0` (tracées dans le rapport) |
| Absents | Détectés si toutes les notes matières sont à 0 |
| Décision | `Semestre Validé` → `Validé` / autres → `Non Validé` |

### Appel depuis Django

```python
from student_data_app.pipeline import traiter_upload

result = traiter_upload(
    file_obj,            # InMemoryUploadedFile Django
    filiere_code='DAW',  # code filière
    niveau=3,            # 1–5
    annee_academique='2024-2025'
)

# result['etudiants']   → liste de dicts prêts pour la BDD
# result['rapport']     → anomalies détectées (absents, plafonnements…)
# result['stats']       → statistiques calculées
# result['semestre']    → numéro détecté depuis l'en-tête CSV
```

### Appel en ligne de commande (standalone)

```bash
cd src_student_data
python -m student_data_app.pipeline
```

---

## Format des matricules

```
UNG - {FIL} - {NIV} - S{SEM} - {AAAA} - {NNN}
```

| Segment | Valeurs | Exemple |
|---|---|---|
| `FIL` | Code filière | `DAW`, `SIS`, `TFO`, `GTE`, `GIP` |
| `NIV` | Niveau | `L1`, `L2`, `L3`, `M1`, `M2` |
| `SEM` | Semestre | `1` à `10` |
| `AAAA` | Première année | `2024` |
| `NNN` | Séquence | `001`, `002`… |

**Exemples :**

```
UNG-DAW-L3-S5-2024-001   → L3 Développeur App Web, Semestre 5, 2024-2025, n°1
UNG-SIS-M1-S7-2025-003   → M1 Système d'Information de Santé, Sem. 7, 2025-2026
UNG-TFO-L1-S1-2024-007   → L1 Technicien Fibre Optique, Semestre 1, 2024-2025
```

---

## Filières supportées

| Code | Intitulé |
|---|---|
| `DAW` | Développeur Application Web et Mobile |
| `SIS` | Système d'Information de Santé |
| `TFO` | Technicien Fibre Optique |
| `GTE` | Génie Thermique et Energétique |
| `GIP` | Génie Industriel et Productique |
| `ANT` | Anthropologie du Patrimoine |
| `LEA` | Langue Étrangère Appliquée |
| `MOS` | Management des Organisations Sportives |
| `ECO` | Économie Numérique |
| `DTN` | Droit du Numérique |

---

## Installation

### Prérequis

- Python 3.11+
- PostgreSQL 14+
- pip

### Étapes

```bash
# 1. Cloner / décompresser le projet
cd src_student_data

# 2. Créer et activer l'environnement virtuel
python -m venv venv
# Windows
venv\Scripts\activate
# macOS / Linux
source venv/bin/activate

# 3. Installer les dépendances
pip install django psycopg2-binary
```

---

## Configuration de la base de données

Créez la base de données PostgreSQL puis renseignez les paramètres dans `student_data_pipeline/settings.py` :

```python
DATABASES = {
    'default': {
        'ENGINE':   'django.db.backends.postgresql',
        'NAME':     'student_data_base',   # nom de votre base
        'USER':     'postgres',            # utilisateur PostgreSQL
        'PASSWORD': 'votre_mot_de_passe',
        'HOST':     'localhost',
        'PORT':     '5432',
    }
}
```

> **Important :** ne commitez jamais vos identifiants en clair. Utilisez des variables d'environnement en production.

---

## Lancement

```bash
# Appliquer les migrations
python manage.py migrate

# (Optionnel) Créer un compte administrateur
python manage.py createsuperuser

# Démarrer le serveur de développement
python manage.py runserver
```

L'application est accessible à l'adresse : **http://127.0.0.1:8000/**

L'interface d'administration Django : **http://127.0.0.1:8000/admin/**

---

## Pages de l'application

| URL | Vue | Description |
|---|---|---|
| `/` | `index` | Liste de tous les étudiants avec filtres (filière, niveau, année, semestre) et tri par colonne |
| `/import/` | `import_csv` | Formulaire d'upload CSV avec dropzone drag & drop. Affiche les imports récents. |
| `/import/<id>/` | `resultats_import` | Résultats détaillés d'un import : KPIs, podium, répartition des mentions, tableau par UE |
| `/import/<id>/supprimer/` | `supprimer_import` | Suppression d'un import et de toutes ses données (cascade) |
| `/statistiques/` | `statistiques` | Tableau de bord : statistiques globales, par filière × semestre × année, et analyse par semestre |
| `/admin/` | Admin Django | Gestion des données brutes |

---

## Pages de l'application — détail des statistiques

### Page Statistiques (`/statistiques/`)

Trois niveaux d'analyse sont disponibles :

**1. Vue globale** — sur l'ensemble des étudiants actifs (hors absents) :
- Moyenne générale, meilleure et pire note
- Taux de réussite global
- Podium (meilleur / moins bon étudiant)
- Répartition des 5 mentions (Très Bien / Bien / Assez Bien / Passable / Insuffisant)

**2. Comparatif des filières** — une ligne par combinaison `(filière × semestre × année)` :
- Libellé complet de la filière, badge semestre, badge année
- Effectif, moyenne, meilleure note (avec nom), note minimale (avec nom)
- Taux de réussite, barre de performance

**3. Analyse par semestre & année** — une carte par combinaison `(semestre × année)` :
- Meilleure moyenne du semestre (note + nom)
- Pire moyenne du semestre (note + nom)
- Moyenne générale du semestre
- Taux de réussite avec barre colorée
- Nombre de semestres validés / total

---

## Format des fichiers CSV attendus

### Structure générale

```
Noms ; Prénoms ; Matière_1 ; Matière_2 ; Moy UE ; Nbre Crédits ; ... ; Moy Semestre X ; Total Crédits ; DECISION ; Spécialité ; Année académique
```

### Règles de structure

- **Séparateur** : point-virgule (`;`)
- **Encodage** : Latin-1 ou UTF-8 (auto-détecté)
- **Ligne 1** : en-tête avec les noms de colonnes
- **Colonnes matières** : n'importe quel libellé, doivent précéder `Moy UE`
- **`Moy UE`** : doit contenir les mots « moy » et « ue » (insensible à la casse)
- **`Nbre Crédits`** : doit contenir « nbre » ou « crédit » (suit immédiatement `Moy UE`)
- **`Moy Semestre X`** : X = numéro du semestre (1–10), auto-détecté par le pipeline
- **Colonnes finales** : `DECISION`, `Spécialité`, `Année académique` (dans cet ordre)
- **Notes** : format français (`12,5`) ou anglais (`12.5`), les deux sont acceptés

### Exemple de ligne de données

```
BIBOROU BIKALA ; Arcad ; 9 ; 16,75 ; 12,88 ; 6 ; 18 ; 17,5 ; 17 ; 17,50 ; 9 ; ... ; 15,72 ; 30 ; Semestre Validé ; Licence 3 Développeur d'Application Web et Mobile ; 2024-2025
```

### Fichiers CSV fournis (dossier `data/`)

| Fichier | Filière | Semestre | Étudiants |
|---|---|---|---|
| `resultat_etudiants_dev.csv` | DAW — Développeur App Web | S5 2024-2025 | 22 |
| `resultat_etudiants_sis.csv` | SIS — Système Info Santé | S5 2024-2025 | 18 |
| `resultat_etudiants_fibre.csv` | TFO — Technicien Fibre Optique | S5 2024-2025 | 9 |
| `resultat_etudiants_genie_thermique.csv` | GTE — Génie Thermique | S5 2024-2025 | 15 |
| `resultat_etudiants_genie_industriel.csv` | GIP — Génie Industriel | S5 2024-2025 | 15 |
| `resultat_s5_devApp_23-24.csv` | DAW | S5 2023-2024 | — |
| `resultat_s5_fibre_23-24.csv` | TFO | S5 2023-2024 | — |
| `resultat_s5_sis_23-24.csv` | SIS | S5 2023-2024 | — |

---

## Règles d'import

1. **Un seul import autorisé** par combinaison `(filière × niveau × semestre × année académique)`. Si vous tentez de téléverser un fichier déjà importé, l'application affiche un message d'erreur avec un lien vers l'import existant.

2. **Pour réimporter**, supprimez d'abord l'import existant via le bouton 🗑 ou la page de confirmation. La suppression est en cascade : tous les étudiants, UE et notes associés sont supprimés.

3. **Taille maximale** du fichier CSV : 5 Mo.

4. **Le semestre est auto-détecté** depuis la colonne `Moy Semestre X` du CSV. Il n'est pas nécessaire de le saisir manuellement.

5. **Les absents** (toutes notes à 0) sont détectés automatiquement, comptabilisés séparément et exclus du calcul des moyennes.

---

## Structure des fichiers

```
student_data_app/
├── models.py       Modèles Django : ImportCSV, Etudiant, ResultatUE, NoteMatiere
├── pipeline.py     Moteur de traitement CSV générique (nettoyage + statistiques)
├── views.py        5 vues : index, import_csv, resultats_import, statistiques, supprimer_import
├── urls.py         5 routes
├── forms.py        ImportCSVForm avec validation (extension, taille, format année)
├── admin.py        Enregistrement des modèles dans l'admin Django
└── templates/
    └── student_data_app/
        ├── index.html              Liste étudiants (filtres + tri)
        ├── import.html             Upload CSV (dropzone, règles, imports récents)
        ├── resultats_import.html   Résultats post-import (KPIs, mentions, tableau UE)
        ├── statistiques.html       Dashboard (global + filières + semestres)
        └── confirm_supprimer.html  Page de confirmation de suppression
```

---

## Technologies utilisées

| Technologie | Version | Usage |
|---|---|---|
| Python | 3.11+ | Langage principal |
| Django | 4.2 | Framework web |
| PostgreSQL | 14+ | Base de données |
| psycopg2 | — | Connecteur PostgreSQL |
| HTML / CSS / JS | — | Interface (vanilla, sans framework JS) |
| Google Fonts | — | Playfair Display + DM Sans |

---

## Auteur

Projet développé pour l'**Université Numérique du Gabon (UNG)** dans le cadre du système de gestion des résultats académiques.

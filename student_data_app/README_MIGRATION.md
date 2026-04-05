# Étapes d'intégration

## 1. Remplacer les fichiers
Copier tous les fichiers `.py` et `templates/` dans votre `student_data_app/`.

## 2. Créer les migrations
```bash
python manage.py makemigrations student_data_app
python manage.py migrate
```

## 3. Optionnel — tester le pipeline standalone
```bash
cd src
python -m student_data_app.pipeline
```

## Nouveaux modèles
- `ImportCSV`     : journal des imports (contrainte de doublon)
- `Etudiant`      : générique (toutes filières)
- `ResultatUE`    : une ligne par UE par étudiant
- `NoteMatiere`   : une ligne par matière par UE

## Format matricule
`UNG-{FIL}-{NIV}-S{SEM}-{AAAA}-{NNN}`
- FIL : code filière (DAW, SIS, TFO, GTE, GIP…)
- NIV : L1 / L2 / L3 / M1 / M2
- SEM : numéro de semestre (1–10, auto-détecté depuis CSV)
- AAAA : première année de l'année académique
- NNN : séquence sur 3 chiffres

## Règle anti-doublon
Un seul import autorisé par (filière × niveau × semestre × année académique).
Pour ré-importer, supprimer d'abord via l'interface ou l'admin Django.

"""
╔══════════════════════════════════════════════════════════════════╗
║      PIPELINE DONNÉES ACADÉMIQUES — Université Numérique du Gabon
║      Script de nettoyage + analyse statistique
╠══════════════════════════════════════════════════════════════════╣
║  ÉTAPE 1 — NETTOYAGE                                             ║
║    • Suppression des lignes et colonnes parasites vides          ║
║    • Noms / prénoms → MAJUSCULES, espaces normalisés             ║
║    • Notes : virgule → point, vides → 0.0, > 20 → plafonnées    ║
║    • Génération automatique des matricules (UNG-L3-AAAA-NNN)     ║
║    • Détection des absents (toutes notes à 0)                    ║
║                                                                  ║
║  ÉTAPE 2 — STATISTIQUES                                          ║
║    • Moyenne, meilleure note, pire note par filière              ║
║    • Moyenne, meilleure note, pire note par année académique     ║
║    • Croisement filière × année                                  ║
║    • Détail par UE, taux de réussite, répartition des mentions   ║
║    • Export CSV statistiques + affichage console                 ║
╚══════════════════════════════════════════════════════════════════╝
"""

import csv
import os
from collections import defaultdict
from datetime import date

# ══════════════════════════════════════════════════════════════════
#  CHEMINS
# ══════════════════════════════════════════════════════════════════
INPUT_CSV       = os.path.join(os.path.dirname(__file__), 'data', 'resultat_etudiants_dev.csv')
OUTPUT_CSV      = os.path.join(os.path.dirname(__file__), 'data', 'etudiants_nettoyes.csv')
OUTPUT_STATS    = os.path.join(os.path.dirname(__file__), 'data', 'statistiques_academiques.csv')

# ══════════════════════════════════════════════════════════════════
#  INDEX DES COLONNES DU CSV SOURCE
# ══════════════════════════════════════════════════════════════════
COL_NOM           = 0
COL_PRENOM        = 1
COL_ARCHI_WEB     = 2   # UE1 — matière 1
COL_SYS_MOBILE    = 3   # UE1 — matière 2
COL_MOY_UE1       = 4
COL_CREDITS_UE1   = 5
COL_BDD_OO        = 6   # UE2 — matière 1
COL_SECU_BDD      = 7   # UE2 — matière 2
COL_BDD_DIST      = 8   # UE2 — matière 3
COL_MOY_UE2       = 9
COL_CREDITS_UE2   = 10
COL_DEV_MOBILE    = 11  # UE3 — matière 1
COL_FRAMEWORK     = 12  # UE3 — matière 2
COL_SYS_EMBARQ    = 13  # UE3 — matière 3
COL_MOY_UE3       = 14
COL_CREDITS_UE3   = 15
COL_CARTO         = 16  # UE4 — matière 1
COL_STOCKAGE      = 17  # UE4 — matière 2
COL_MOY_UE4       = 18
COL_CREDITS_UE4   = 19
COL_MOY_SEM       = 20
COL_TOTAL_CREDITS = 21
COL_DECISION      = 22
COL_SPECIALITE    = 23
COL_ANNEE         = 24

NOTES_SUR_20 = [
    COL_ARCHI_WEB, COL_SYS_MOBILE,  COL_MOY_UE1,
    COL_BDD_OO,    COL_SECU_BDD,    COL_BDD_DIST, COL_MOY_UE2,
    COL_DEV_MOBILE,COL_FRAMEWORK,   COL_SYS_EMBARQ, COL_MOY_UE3,
    COL_CARTO,     COL_STOCKAGE,    COL_MOY_UE4,
    COL_MOY_SEM,
]

NOMS_COLONNES = {
    COL_ARCHI_WEB:     'archi_web',
    COL_SYS_MOBILE:    'sys_exploitation_mobile',
    COL_MOY_UE1:       'moy_ue1',
    COL_CREDITS_UE1:   'credits_ue1',
    COL_BDD_OO:        'bdd_oo_nosql',
    COL_SECU_BDD:      'securite_bdd',
    COL_BDD_DIST:      'bdd_distribuees',
    COL_MOY_UE2:       'moy_ue2',
    COL_CREDITS_UE2:   'credits_ue2',
    COL_DEV_MOBILE:    'dev_mobile',
    COL_FRAMEWORK:     'framework_multiplateforme',
    COL_SYS_EMBARQ:    'systemes_embarques',
    COL_MOY_UE3:       'moy_ue3',
    COL_CREDITS_UE3:   'credits_ue3',
    COL_CARTO:         'cartographie_geoloc',
    COL_STOCKAGE:      'stockage_mobile',
    COL_MOY_UE4:       'moy_ue4',
    COL_CREDITS_UE4:   'credits_ue4',
    COL_MOY_SEM:       'moy_semestre',
    COL_TOTAL_CREDITS: 'total_credits',
}

# Libellés lisibles pour l'affichage
LABELS_MATIERES = {
    'archi_web':                  'Architecture web (côté client)',
    'sys_exploitation_mobile':    "Systèmes d'exploitation mobiles",
    'moy_ue1':                    'Moyenne UE 1',
    'bdd_oo_nosql':               'BDD Orienté Objet & NoSQL',
    'securite_bdd':               'Sécurité des bases de données',
    'bdd_distribuees':            'BDD Distribuées et réparties',
    'moy_ue2':                    'Moyenne UE 2',
    'dev_mobile':                 'Développement Mobile',
    'framework_multiplateforme':  'Framework multiplateforme',
    'systemes_embarques':         'Systèmes embarqués',
    'moy_ue3':                    'Moyenne UE 3',
    'cartographie_geoloc':        'Cartographie et Géolocalisation',
    'stockage_mobile':            'Stockage des données mobile',
    'moy_ue4':                    'Moyenne UE 4',
}

GROUPES_UE = {
    'UE 1 — Architecture & Systèmes mobiles':  ['archi_web', 'sys_exploitation_mobile'],
    'UE 2 — Bases de données':                  ['bdd_oo_nosql', 'securite_bdd', 'bdd_distribuees'],
    'UE 3 — Développement mobile':              ['dev_mobile', 'framework_multiplateforme', 'systemes_embarques'],
    'UE 4 — Cartographie & Stockage mobile':    ['cartographie_geoloc', 'stockage_mobile'],
}

MENTIONS = [
    ('Très Bien',   16.0, 20.0),
    ('Bien',        14.0, 16.0),
    ('Assez Bien',  12.0, 14.0),
    ('Passable',    10.0, 12.0),
    ('Insuffisant',  0.0, 10.0),
]


# ══════════════════════════════════════════════════════════════════
#  UTILITAIRES
# ══════════════════════════════════════════════════════════════════

def parse_note(valeur: str) -> float | None:
    v = valeur.strip().replace(',', '.')
    if v in ('', '-', 'N/A'):
        return None
    try:
        return float(v)
    except ValueError:
        return None

def normaliser_texte(texte: str) -> str:
    return ' '.join(texte.strip().split()).upper()

def generer_matricule(index: int, annee: str) -> str:
    annee_short = annee[:4] if annee else str(date.today().year)
    return f"UNG-L3-{annee_short}-{index:03d}"

def ligne_est_vide(row: list) -> bool:
    return all(c.strip() == '' for c in row[:COL_ANNEE + 1])

def etudiant_absent(notes: dict) -> bool:
    """Toutes les notes à 0 → absent."""
    matieres = ['archi_web', 'sys_exploitation_mobile', 'bdd_oo_nosql',
                'securite_bdd', 'bdd_distribuees', 'dev_mobile',
                'framework_multiplateforme', 'systemes_embarques',
                'cartographie_geoloc', 'stockage_mobile']
    valeurs = [notes[m] for m in matieres]
    return all(v == 0.0 for v in valeurs)

def mention_label(note: float) -> str:
    for label, seuil_min, seuil_max in MENTIONS:
        if seuil_min <= note < seuil_max:
            return label
    return 'Très Bien' if note >= 20.0 else 'Insuffisant'

def _arrondi(valeur: float, decimales: int = 2) -> float:
    return round(valeur, decimales)


# ══════════════════════════════════════════════════════════════════
#  CALCUL DES STATISTIQUES SUR UN GROUPE D'ÉTUDIANTS
# ══════════════════════════════════════════════════════════════════

def calculer_stats_groupe(etudiants: list[dict], exclure_absents: bool = True) -> dict:
    """
    Calcule les statistiques complètes pour un groupe d'étudiants.

    Paramètres
    ----------
    etudiants        : liste de dicts (une entrée par étudiant, issue du nettoyage)
    exclure_absents  : si True, les étudiants avec moy_semestre == 0 ne comptent pas
                       dans les moyennes (mais restent dans l'effectif total)

    Retourne un dict avec :
      - effectif_total, effectif_actif (hors absents)
      - moyenne, meilleure_note, pire_note  (sur moy_semestre)
      - meilleur_etudiant, pire_etudiant
      - taux_reussite
      - nb_valides, nb_non_valides
      - stats_par_ue  : {ue: {moyenne, meilleure, pire}}
      - stats_par_matiere : {matiere: {moyenne, meilleure, pire}}
      - repartition_mentions : {mention: {count, pct}}
    """
    if not etudiants:
        return {}

    actifs = [e for e in etudiants
              if not (exclure_absents and e['moy_semestre'] == 0.0)]

    moyennes = [e['moy_semestre'] for e in actifs]

    if not moyennes:
        return {'effectif_total': len(etudiants), 'effectif_actif': 0}

    meilleur = max(actifs, key=lambda e: e['moy_semestre'])
    pire     = min(actifs, key=lambda e: e['moy_semestre'])

    nb_valides     = sum(1 for e in actifs if e['decision'] == 'Validé')
    nb_non_valides = len(actifs) - nb_valides

    # Répartition par mention
    repartition = {}
    for label, _, _ in MENTIONS:
        count = sum(1 for e in actifs if mention_label(e['moy_semestre']) == label)
        repartition[label] = {
            'count': count,
            'pct':   _arrondi(count / len(actifs) * 100) if actifs else 0,
        }

    # Stats par UE (moyenne des moyennes UE)
    stats_ue = {}
    for ue_label, matieres in GROUPES_UE.items():
        ue_key = ue_label.split('—')[0].strip().replace(' ', '_').lower()
        moy_col = 'moy_' + ue_key.replace('ue_', 'ue')  # ex: moy_ue1
        # récupérer la clé réelle de la colonne moy
        moy_col_reelle = next(
            (c for c in ['moy_ue1', 'moy_ue2', 'moy_ue3', 'moy_ue4']
             if c in LABELS_MATIERES and ue_label.split('—')[0].strip() in LABELS_MATIERES[c]),
            None
        )
        # fallback : prendre la moyenne des matières de l'UE
        vals_ue = []
        for e in actifs:
            notes_mat = [e[m] for m in matieres if e[m] > 0]
            if notes_mat:
                vals_ue.append(sum(notes_mat) / len(notes_mat))

        if vals_ue:
            stats_ue[ue_label] = {
                'moyenne':       _arrondi(sum(vals_ue) / len(vals_ue)),
                'meilleure':     _arrondi(max(vals_ue)),
                'pire':          _arrondi(min(vals_ue)),
                'nb_etudiants':  len(vals_ue),
            }

    # Stats par matière individuelle
    stats_matieres = {}
    for matiere in LABELS_MATIERES:
        if matiere.startswith('moy_'):
            continue  # on n'analyse que les notes brutes, pas les moyennes UE
        vals = [e[matiere] for e in actifs if e[matiere] > 0]
        if vals:
            stats_matieres[matiere] = {
                'label':     LABELS_MATIERES[matiere],
                'moyenne':   _arrondi(sum(vals) / len(vals)),
                'meilleure': _arrondi(max(vals)),
                'pire':      _arrondi(min(vals)),
                'nb_notes':  len(vals),
            }

    return {
        'effectif_total':        len(etudiants),
        'effectif_actif':        len(actifs),
        'nb_absents':            len(etudiants) - len(actifs),
        'moyenne':               _arrondi(sum(moyennes) / len(moyennes)),
        'meilleure_note':        _arrondi(max(moyennes)),
        'pire_note':             _arrondi(min(moyennes)),
        'meilleur_etudiant':     f"{meilleur['nom']} {meilleur['prenom']}",
        'pire_etudiant':         f"{pire['nom']} {pire['prenom']}",
        'nb_valides':            nb_valides,
        'nb_non_valides':        nb_non_valides,
        'taux_reussite':         _arrondi(nb_valides / len(actifs) * 100),
        'repartition_mentions':  repartition,
        'stats_par_ue':          stats_ue,
        'stats_par_matiere':     stats_matieres,
    }


# ══════════════════════════════════════════════════════════════════
#  ÉTAPE 1 — NETTOYAGE
# ══════════════════════════════════════════════════════════════════

def nettoyer(input_path: str, output_path: str) -> list[dict]:
    """
    Nettoie le CSV source et retourne la liste des étudiants (dicts).
    Écrit également le CSV nettoyé dans output_path.
    """
    rapport = {
        'lignes_lues':       0,
        'lignes_vides_sup':  0,
        'etudiants_absents': [],
        'notes_plafonnees':  [],
        'notes_manquantes':  [],
        'etudiants_traites': 0,
    }

    os.makedirs(os.path.dirname(output_path) or '.', exist_ok=True)

    etudiants   = []
    lignes_csv  = []
    compteur    = 1

    en_tetes = [
        'matricule', 'nom', 'prenom',
        'archi_web', 'sys_exploitation_mobile', 'moy_ue1', 'credits_ue1',
        'bdd_oo_nosql', 'securite_bdd', 'bdd_distribuees', 'moy_ue2', 'credits_ue2',
        'dev_mobile', 'framework_multiplateforme', 'systemes_embarques', 'moy_ue3', 'credits_ue3',
        'cartographie_geoloc', 'stockage_mobile', 'moy_ue4', 'credits_ue4',
        'moy_semestre', 'total_credits', 'decision', 'specialite', 'annee_academique',
    ]

    with open(input_path, encoding='latin-1', newline='') as f:
        reader = csv.reader(f, delimiter=';')
        for i, row in enumerate(reader):
            rapport['lignes_lues'] += 1
            if i == 0:
                continue                       # en-tête source
            if ligne_est_vide(row):
                rapport['lignes_vides_sup'] += 1
                continue

            while len(row) <= COL_ANNEE:
                row.append('')

            nom       = normaliser_texte(row[COL_NOM])
            prenom    = normaliser_texte(row[COL_PRENOM])
            specialite = row[COL_SPECIALITE].strip()
            annee      = row[COL_ANNEE].strip()
            matricule  = generer_matricule(compteur, annee)
            compteur  += 1

            notes = {}
            for idx, label in NOMS_COLONNES.items():
                raw  = row[idx] if idx < len(row) else ''
                note = parse_note(raw)

                if note is None:
                    rapport['notes_manquantes'].append((nom, label))
                    note = 0.0

                if idx in NOTES_SUR_20 and note > 20.0:
                    rapport['notes_plafonnees'].append((nom, label, note))
                    note = 20.0

                notes[label] = round(note, 2)

            decision_raw = row[COL_DECISION].strip() if COL_DECISION < len(row) else ''
            decision = (
                'Validé' if 'validé' in decision_raw.lower()
                         and 'non' not in decision_raw.lower()
                else 'Non Validé'
            )

            if etudiant_absent(notes):
                rapport['etudiants_absents'].append(nom)

            etudiant = {
                'matricule': matricule, 'nom': nom, 'prenom': prenom,
                'specialite': specialite, 'annee_academique': annee,
                'decision': decision,
                **notes,
            }
            etudiants.append(etudiant)

            lignes_csv.append([
                matricule, nom, prenom,
                notes['archi_web'], notes['sys_exploitation_mobile'],
                notes['moy_ue1'], int(notes['credits_ue1']),
                notes['bdd_oo_nosql'], notes['securite_bdd'], notes['bdd_distribuees'],
                notes['moy_ue2'], int(notes['credits_ue2']),
                notes['dev_mobile'], notes['framework_multiplateforme'], notes['systemes_embarques'],
                notes['moy_ue3'], int(notes['credits_ue3']),
                notes['cartographie_geoloc'], notes['stockage_mobile'],
                notes['moy_ue4'], int(notes['credits_ue4']),
                notes['moy_semestre'], int(notes['total_credits']),
                decision, specialite, annee,
            ])
            rapport['etudiants_traites'] += 1

    with open(output_path, 'w', encoding='utf-8', newline='') as f:
        writer = csv.writer(f, delimiter=';')
        writer.writerow(en_tetes)
        writer.writerows(lignes_csv)

    return etudiants, rapport


# ══════════════════════════════════════════════════════════════════
#  ÉTAPE 2 — STATISTIQUES
# ══════════════════════════════════════════════════════════════════

def analyser(etudiants: list[dict], output_stats: str) -> dict:
    """
    Regroupe les étudiants et calcule les statistiques :
      - par filière (spécialité)
      - par année académique
      - par filière × année (croisement)
      - global (tous étudiants confondus)
    Exporte un CSV de synthèse et retourne le dict complet.
    """

    # ── Regroupements ──────────────────────────────────────────────
    par_filiere    = defaultdict(list)
    par_annee      = defaultdict(list)
    par_croise     = defaultdict(list)   # clé : (filiere, annee)

    for e in etudiants:
        filiere = e['specialite'] or 'Filière inconnue'
        annee   = e['annee_academique'] or 'Année inconnue'
        par_filiere[filiere].append(e)
        par_annee[annee].append(e)
        par_croise[(filiere, annee)].append(e)

    resultats = {
        'global':        calculer_stats_groupe(etudiants),
        'par_filiere':   {f: calculer_stats_groupe(lst)  for f, lst  in sorted(par_filiere.items())},
        'par_annee':     {a: calculer_stats_groupe(lst)  for a, lst  in sorted(par_annee.items())},
        'par_croise':    {k: calculer_stats_groupe(lst)  for k, lst  in sorted(par_croise.items())},
    }

    # ── Export CSV statistiques ─────────────────────────────────────
    _exporter_stats_csv(resultats, output_stats)

    return resultats


def _exporter_stats_csv(resultats: dict, path: str) -> None:
    """Exporte un CSV de synthèse des statistiques par filière et année."""
    os.makedirs(os.path.dirname(path) or '.', exist_ok=True)

    lignes = []

    # ── Global ──
    s = resultats['global']
    lignes.append({
        'groupe': 'GLOBAL', 'filiere': 'Toutes', 'annee': 'Toutes',
        'effectif_total':  s.get('effectif_total', 0),
        'effectif_actif':  s.get('effectif_actif', 0),
        'nb_absents':      s.get('nb_absents', 0),
        'moyenne':         s.get('moyenne', ''),
        'meilleure_note':  s.get('meilleure_note', ''),
        'pire_note':       s.get('pire_note', ''),
        'taux_reussite_%': s.get('taux_reussite', ''),
        'nb_valides':      s.get('nb_valides', 0),
        'nb_non_valides':  s.get('nb_non_valides', 0),
        'meilleur_etudiant': s.get('meilleur_etudiant', ''),
        'pire_etudiant':     s.get('pire_etudiant', ''),
    })

    # ── Par filière ──
    for filiere, s in resultats['par_filiere'].items():
        lignes.append({
            'groupe': 'PAR FILIÈRE', 'filiere': filiere, 'annee': 'Toutes',
            'effectif_total':  s.get('effectif_total', 0),
            'effectif_actif':  s.get('effectif_actif', 0),
            'nb_absents':      s.get('nb_absents', 0),
            'moyenne':         s.get('moyenne', ''),
            'meilleure_note':  s.get('meilleure_note', ''),
            'pire_note':       s.get('pire_note', ''),
            'taux_reussite_%': s.get('taux_reussite', ''),
            'nb_valides':      s.get('nb_valides', 0),
            'nb_non_valides':  s.get('nb_non_valides', 0),
            'meilleur_etudiant': s.get('meilleur_etudiant', ''),
            'pire_etudiant':     s.get('pire_etudiant', ''),
        })

    # ── Par année ──
    for annee, s in resultats['par_annee'].items():
        lignes.append({
            'groupe': 'PAR ANNÉE', 'filiere': 'Toutes', 'annee': annee,
            'effectif_total':  s.get('effectif_total', 0),
            'effectif_actif':  s.get('effectif_actif', 0),
            'nb_absents':      s.get('nb_absents', 0),
            'moyenne':         s.get('moyenne', ''),
            'meilleure_note':  s.get('meilleure_note', ''),
            'pire_note':       s.get('pire_note', ''),
            'taux_reussite_%': s.get('taux_reussite', ''),
            'nb_valides':      s.get('nb_valides', 0),
            'nb_non_valides':  s.get('nb_non_valides', 0),
            'meilleur_etudiant': s.get('meilleur_etudiant', ''),
            'pire_etudiant':     s.get('pire_etudiant', ''),
        })

    # ── Croisement filière × année ──
    for (filiere, annee), s in resultats['par_croise'].items():
        lignes.append({
            'groupe': 'FILIÈRE × ANNÉE', 'filiere': filiere, 'annee': annee,
            'effectif_total':  s.get('effectif_total', 0),
            'effectif_actif':  s.get('effectif_actif', 0),
            'nb_absents':      s.get('nb_absents', 0),
            'moyenne':         s.get('moyenne', ''),
            'meilleure_note':  s.get('meilleure_note', ''),
            'pire_note':       s.get('pire_note', ''),
            'taux_reussite_%': s.get('taux_reussite', ''),
            'nb_valides':      s.get('nb_valides', 0),
            'nb_non_valides':  s.get('nb_non_valides', 0),
            'meilleur_etudiant': s.get('meilleur_etudiant', ''),
            'pire_etudiant':     s.get('pire_etudiant', ''),
        })

    champs = [
        'groupe', 'filiere', 'annee',
        'effectif_total', 'effectif_actif', 'nb_absents',
        'moyenne', 'meilleure_note', 'pire_note',
        'taux_reussite_%', 'nb_valides', 'nb_non_valides',
        'meilleur_etudiant', 'pire_etudiant',
    ]
    with open(path, 'w', encoding='utf-8', newline='') as f:
        writer = csv.DictWriter(f, fieldnames=champs, delimiter=';')
        writer.writeheader()
        writer.writerows(lignes)


# ══════════════════════════════════════════════════════════════════
#  AFFICHAGE CONSOLE — RAPPORT COMPLET
# ══════════════════════════════════════════════════════════════════

W   = 68                      # largeur des encadrés
SEP = '─' * W
DBL = '═' * W

def _centre(texte: str, largeur: int = W) -> str:
    return texte.center(largeur)

def _barre_progression(note: float, maxi: float = 20.0, largeur: int = 20) -> str:
    """Retourne une barre ASCII proportionnelle à la note."""
    rempli = int(note / maxi * largeur)
    return '█' * rempli + '░' * (largeur - rempli)

def _medaille(note: float) -> str:
    if note >= 16: return '🏅'
    if note >= 14: return '✨'
    if note >= 12: return '👍'
    if note >= 10: return '✔️ '
    return '⚠️ '


def afficher_rapport_nettoyage(rapport: dict, output_csv: str) -> None:
    print(f'\n{DBL}')
    print(_centre('RAPPORT DE NETTOYAGE'))
    print(_centre('Université Numérique du Gabon'))
    print(DBL)

    print(f'\n  📂  Données nettoyées → {output_csv}')
    print(f'\n{SEP}')
    print('  RÉSUMÉ')
    print(SEP)
    print(f"  {'Lignes lues':<35} {rapport['lignes_lues']:>5}")
    print(f"  {'Lignes vides supprimées':<35} {rapport['lignes_vides_sup']:>5}")
    print(f"  {'Étudiants traités':<35} {rapport['etudiants_traites']:>5}")

    if rapport['etudiants_absents']:
        print(f'\n{SEP}')
        print(f"  ⚠️  ABSENTS DÉTECTÉS ({len(rapport['etudiants_absents'])}) — toutes notes à 0")
        print(SEP)
        for nom in rapport['etudiants_absents']:
            print(f'    • {nom}')

    if rapport['notes_plafonnees']:
        print(f'\n{SEP}')
        print(f"  🔧  NOTES PLAFONNÉES À 20 ({len(rapport['notes_plafonnees'])})")
        print(SEP)
        for nom, col, val in rapport['notes_plafonnees']:
            print(f'    • {nom} — {col} : {val:.2f} → 20.00')

    if rapport['notes_manquantes']:
        print(f'\n{SEP}')
        print(f"  ❓  NOTES MANQUANTES remplacées par 0 ({len(rapport['notes_manquantes'])})")
        print(SEP)
        for nom, col in rapport['notes_manquantes']:
            print(f'    • {nom} — {col}')


def _bloc_stats(s: dict, titre: str, prefixe: str = '  ') -> None:
    """Affiche un bloc stats (effectifs, notes, taux, mentions, UE)."""
    if not s or 'moyenne' not in s:
        print(f'{prefixe}  (aucune donnée)')
        return

    print(f'{prefixe}{SEP}')
    print(f'{prefixe}  {titre}')
    print(f'{prefixe}{SEP}')
    print(f'{prefixe}  {"Effectif total":<30} {s["effectif_total"]:>5}')
    print(f'{prefixe}  {"Effectif actif (hors absents)":<30} {s["effectif_actif"]:>5}')
    if s['nb_absents']:
        print(f'{prefixe}  {"Absents":<30} {s["nb_absents"]:>5}')

    print(f'{prefixe}')
    print(f'{prefixe}  ┌─────────────────────────────────────────────────┐')
    print(f'{prefixe}  │  {"MOYENNE GÉNÉRALE":^47} │')
    bar = _barre_progression(s["moyenne"])
    print(f'{prefixe}  │  {s["moyenne"]:>5.2f} / 20   {bar}  {_medaille(s["moyenne"])} │')
    print(f'{prefixe}  ├─────────────────────────────────────────────────┤')
    bar_m = _barre_progression(s["meilleure_note"])
    print(f'{prefixe}  │  🏆  Meilleure  {s["meilleure_note"]:>5.2f}   {bar_m}   │')
    print(f'{prefixe}  │      {s["meilleur_etudiant"]:<43} │')
    print(f'{prefixe}  ├─────────────────────────────────────────────────┤')
    bar_p = _barre_progression(s["pire_note"])
    print(f'{prefixe}  │  📉  Plus basse {s["pire_note"]:>5.2f}   {bar_p}   │')
    print(f'{prefixe}  │      {s["pire_etudiant"]:<43} │')
    print(f'{prefixe}  └─────────────────────────────────────────────────┘')

    print(f'{prefixe}')
    print(f'{prefixe}  {"Semestres validés":<30} {s["nb_valides"]:>3}  /  {s["effectif_actif"]}')
    print(f'{prefixe}  {"Taux de réussite":<30} {s["taux_reussite"]:>5.1f} %')

    # Répartition des mentions
    print(f'{prefixe}')
    print(f'{prefixe}  RÉPARTITION DES MENTIONS')
    BARRE_W = 25
    for label, _, _ in MENTIONS:
        d     = s['repartition_mentions'].get(label, {'count': 0, 'pct': 0})
        count = d['count']
        pct   = d['pct']
        rempli = int(pct / 100 * BARRE_W)
        barre  = '█' * rempli + '░' * (BARRE_W - rempli)
        print(f'{prefixe}  {label:<14} {barre}  {count:>2} étu.  {pct:>5.1f} %')

    # Stats par UE
    if s.get('stats_par_ue'):
        print(f'{prefixe}')
        print(f'{prefixe}  STATISTIQUES PAR UE')
        print(f'{prefixe}  {"UE":<45} {"Moy":>6}  {"Max":>6}  {"Min":>6}')
        print(f'{prefixe}  {"-"*45} {"---":>6}  {"---":>6}  {"---":>6}')
        for ue, stats in s['stats_par_ue'].items():
            label_court = ue.split('—')[1].strip() if '—' in ue else ue
            print(f'{prefixe}  {label_court:<45} {stats["moyenne"]:>6.2f}  {stats["meilleure"]:>6.2f}  {stats["pire"]:>6.2f}')

    # Stats par matière
    if s.get('stats_par_matiere'):
        print(f'{prefixe}')
        print(f'{prefixe}  STATISTIQUES PAR MATIÈRE')
        print(f'{prefixe}  {"Matière":<45} {"Moy":>6}  {"Max":>6}  {"Min":>6}')
        print(f'{prefixe}  {"-"*45} {"---":>6}  {"---":>6}  {"---":>6}')
        for key, stats in s['stats_par_matiere'].items():
            label = stats['label'][:45]
            print(f'{prefixe}  {label:<45} {stats["moyenne"]:>6.2f}  {stats["meilleure"]:>6.2f}  {stats["pire"]:>6.2f}')


def afficher_rapport_stats(resultats: dict, output_stats: str) -> None:
    print(f'\n{DBL}')
    print(_centre('ANALYSE STATISTIQUE'))
    print(_centre('Université Numérique du Gabon'))
    print(DBL)
    print(f'\n  📊  Statistiques exportées → {output_stats}')

    # ── Global ──────────────────────────────────────────────────────
    print(f'\n{"▓" * W}')
    print(_centre(' VUE GLOBALE — TOUS ÉTUDIANTS '))
    print(f'{"▓" * W}')
    _bloc_stats(resultats['global'], 'Ensemble de la promotion', prefixe='')

    # ── Par filière ─────────────────────────────────────────────────
    print(f'\n{"▓" * W}')
    print(_centre(' STATISTIQUES PAR FILIÈRE '))
    print(f'{"▓" * W}')
    for filiere, s in resultats['par_filiere'].items():
        titre = f'Filière : {filiere}'
        _bloc_stats(s, titre, prefixe='')

    # ── Par année ───────────────────────────────────────────────────
    print(f'\n{"▓" * W}')
    print(_centre(' STATISTIQUES PAR ANNÉE ACADÉMIQUE '))
    print(f'{"▓" * W}')
    for annee, s in resultats['par_annee'].items():
        titre = f'Année académique : {annee}'
        _bloc_stats(s, titre, prefixe='')

    # ── Croisement filière × année ──────────────────────────────────
    if len(resultats['par_croise']) > 1:   # n'afficher que si plusieurs groupes
        print(f'\n{"▓" * W}')
        print(_centre(' CROISEMENT FILIÈRE × ANNÉE '))
        print(f'{"▓" * W}')
        for (filiere, annee), s in resultats['par_croise'].items():
            titre = f'{filiere}  —  {annee}'
            _bloc_stats(s, titre, prefixe='')

    print(f'\n{DBL}')
    print(_centre('✅  Pipeline terminé avec succès !'))
    print(f'{DBL}\n')


# ══════════════════════════════════════════════════════════════════
#  POINT D'ENTRÉE
# ══════════════════════════════════════════════════════════════════

def main() -> None:
    # ── 1. Nettoyage ──
    print(f'\n  ⏳  Nettoyage de {INPUT_CSV} …')
    etudiants, rapport = nettoyer(INPUT_CSV, OUTPUT_CSV)
    afficher_rapport_nettoyage(rapport, OUTPUT_CSV)

    # ── 2. Statistiques ──
    print(f'\n  ⏳  Calcul des statistiques …')
    resultats = analyser(etudiants, OUTPUT_STATS)
    afficher_rapport_stats(resultats, OUTPUT_STATS)


if __name__ == '__main__':
    main()

"""
╔══════════════════════════════════════════════════════════════════╗
║   PIPELINE GÉNÉRIQUE — Université Numérique du Gabon            ║
║   Nettoyage + Analyse statistique de tout CSV de résultats      ║
╠══════════════════════════════════════════════════════════════════╣
║  Compatible avec TOUTES les filières (structure UE variable).   ║
║  Peut être appelé depuis la ligne de commande OU depuis         ║
║  une vue Django (traiter_upload).                               ║
╚══════════════════════════════════════════════════════════════════╝

Format de matricule : UNG-{FIL}-{NIV}-S{SEM}-{AAAA}-{NNN}
  Exemples :
    UNG-DAW-L3-S5-2024-001   (L3 Dev App Web, Semestre 5, 2024-2025)
    UNG-SIS-L1-S1-2025-007   (L1 SIS, Semestre 1, 2025-2026)
    UNG-TFO-M1-S7-2024-003   (M1 Fibre, Semestre 7, 2024-2025)
"""

import csv
import io
import os
import re
import unicodedata
from collections import defaultdict
from datetime import date

# ══════════════════════════════════════════════════════════════════
#  CHEMINS (mode standalone uniquement)
# ══════════════════════════════════════════════════════════════════

INPUT_CSV    = os.path.join(os.path.dirname(__file__), 'data', 'resultat_etudiants_dev.csv')
OUTPUT_CSV   = os.path.join(os.path.dirname(__file__), 'data', 'etudiants_nettoyes.csv')
OUTPUT_STATS = os.path.join(os.path.dirname(__file__), 'data', 'statistiques_academiques.csv')

# ══════════════════════════════════════════════════════════════════
#  LABELS — mentions, filières
# ══════════════════════════════════════════════════════════════════

NIVEAU_LABELS = {1: 'L1', 2: 'L2', 3: 'L3', 4: 'M1', 5: 'M2'}

MENTIONS = [
    ('Très Bien',   16.0, 20.01),
    ('Bien',        14.0, 16.0),
    ('Assez Bien',  12.0, 14.0),
    ('Passable',    10.0, 12.0),
    ('Insuffisant',  0.0, 10.0),
]

# Correspondance nom-dans-CSV → code filière
FILIERE_MAPPING = {
    "developpeur application web et mobile":        "DAW",
    "developpeur d'application web et mobile":      "DAW",
    "licence 3 developpeur":                        "DAW",
    "genie industriel et productique":              "GIP",
    "genie thermique et energetique":               "GTE",
    "genie thermique":                              "GTE",
    "systeme d'information de sante":               "SIS",
    "systeme information de sante":                 "SIS",
    "technicien fibre optique":                     "TFO",
    "fibre optique":                                "TFO",
    "anthropologie du patrimoine":                  "ANT",
    "langue etrangere appliquee":                   "LEA",
    "management des organisations sportives":       "MOS",
    "economie numerique":                           "ECO",
    "droit du numerique":                           "DTN",
}


# ══════════════════════════════════════════════════════════════════
#  UTILITAIRES
# ══════════════════════════════════════════════════════════════════

def _norm(s: str) -> str:
    """Minuscules + suppression accents (pour comparaisons)."""
    s = s.lower().strip()
    s = unicodedata.normalize('NFD', s)
    return ''.join(c for c in s if unicodedata.category(c) != 'Mn')


def parse_note(valeur: str) -> float | None:
    """Virgule → point ; None si vide ou non numérique."""
    v = valeur.strip().replace(',', '.')
    if v in ('', '-', 'N/A', 'n/a', '/'):
        return None
    try:
        return float(v)
    except ValueError:
        return None


def normaliser_texte(texte: str) -> str:
    """MAJUSCULES + espaces normalisés."""
    return ' '.join(texte.strip().split()).upper()


def generer_matricule(filiere_code: str, niveau: int, semestre: int,
                      annee: str, sequence: int) -> str:
    """
    Format : UNG-{FIL}-{NIV}-S{SEM}-{AAAA}-{NNN}
    Ex.    : UNG-DAW-L3-S5-2024-001
    """
    niv_label   = NIVEAU_LABELS.get(niveau, f'N{niveau}')
    annee_court = (annee[:4] if annee else str(date.today().year))
    return f"UNG-{filiere_code}-{niv_label}-S{semestre}-{annee_court}-{sequence:03d}"


def mention_label(note: float) -> str:
    for label, seuil_min, seuil_max in MENTIONS:
        if seuil_min <= note < seuil_max:
            return label
    return 'Très Bien' if note >= 20.0 else 'Insuffisant'


def detecter_filiere(specialite_raw: str) -> str:
    """Devine le code filière depuis la colonne Spécialité du CSV."""
    n = _norm(specialite_raw)
    for fragment, code in FILIERE_MAPPING.items():
        if fragment in n:
            return code
    return 'DAW'  # fallback


# ══════════════════════════════════════════════════════════════════
#  PARSEUR D'EN-TÊTE — générique, tous CSV
# ══════════════════════════════════════════════════════════════════

def _est_moy_ue(s: str) -> bool:
    return 'moy' in s and ('ue' in s or 'u.e' in s) and 'semestre' not in s

def _est_moy_semestre(s: str) -> bool:
    return 'moy' in s and 'semestre' in s

def _est_credits(s: str) -> bool:
    return ('nbre' in s or 'nombre' in s or 'total' in s) and ('credit' in s or 'cr' in s)


def analyser_entete(cols: list[str]) -> dict:
    """
    Analyse l'en-tête CSV et retourne la carte des colonnes :
    {
      'ues': [{'numero': 1, 'moy_idx': X, 'credits_idx': Y,
               'matieres': [(idx, 'label'), ...]}, ...],
      'moy_semestre': idx,
      'total_credits': idx,
      'decision': idx,
      'specialite': idx,
      'annee': idx,
      'semestre': int,          # extrait de "Moy Semestre 5"
    }
    """
    norms = [_norm(c) for c in cols]

    # Trouver l'index de la colonne "Moy Semestre X"
    moy_sem_idx = next(
        (i for i, s in enumerate(norms) if _est_moy_semestre(s)), None
    )
    if moy_sem_idx is None:
        raise ValueError("Colonne 'Moy Semestre' introuvable dans le CSV.")

    # Extraire le numéro de semestre
    m = re.search(r'\d+', norms[moy_sem_idx])
    semestre_num = int(m.group()) if m else None

    # Colonnes finales (après moy_semestre)
    total_credits_idx = moy_sem_idx + 1
    decision_idx      = moy_sem_idx + 2
    specialite_idx    = moy_sem_idx + 3
    annee_idx         = moy_sem_idx + 4

    # Parcourir de la col 2 jusqu'à moy_semestre pour trouver les UEs
    ues              = []
    current_matieres = []
    ue_num           = 1
    i                = 2

    while i < moy_sem_idx:
        s = norms[i]
        if _est_moy_ue(s):
            # Chercher la colonne crédits qui suit immédiatement
            credits_idx = None
            if i + 1 < moy_sem_idx and _est_credits(norms[i + 1]):
                credits_idx = i + 1

            ues.append({
                'numero':      ue_num,
                'moy_idx':     i,
                'credits_idx': credits_idx,
                'matieres':    list(current_matieres),
            })
            current_matieres = []
            ue_num += 1
            i = (credits_idx + 1) if credits_idx is not None else (i + 1)

        elif _est_credits(s):
            # Colonne crédits isolée (déjà capturée ci-dessus si collée à moy) → skip
            i += 1
        else:
            label = cols[i].strip()
            if label:
                current_matieres.append((i, label))
            i += 1

    return {
        'ues':           ues,
        'moy_semestre':  moy_sem_idx,
        'total_credits': total_credits_idx,
        'decision':      decision_idx,
        'specialite':    specialite_idx,
        'annee':         annee_idx,
        'semestre':      semestre_num,
    }


# ══════════════════════════════════════════════════════════════════
#  NETTOYAGE D'UNE LIGNE
# ══════════════════════════════════════════════════════════════════

def _ligne_vide(row: list[str], moy_sem_idx: int) -> bool:
    return all(c.strip() == '' for c in row[:moy_sem_idx + 1])


def _etudiant_absent(notes_brutes: list[float | None]) -> bool:
    """Toutes les notes matières à 0 (ou None) → absent."""
    valides = [n for n in notes_brutes if n is not None]
    return len(valides) > 0 and all(n == 0.0 for n in valides)


def _nettoyer_ligne(row: list[str], entete: dict,
                    rapport: dict) -> dict | None:
    """
    Nettoie une ligne de données et retourne un dict étudiant,
    ou None si la ligne est vide.
    """
    moy_sem_idx = entete['moy_semestre']

    # Étendre la ligne si tronquée
    while len(row) <= entete['annee']:
        row.append('')

    if _ligne_vide(row, moy_sem_idx):
        rapport['lignes_vides_sup'] += 1
        return None

    nom    = normaliser_texte(row[0])
    prenom = normaliser_texte(row[1])

    # ── Notes par UE ──────────────────────────────────────────────
    ues_data        = []
    notes_matieres_flat = []

    for ue in entete['ues']:
        matieres_notes = []
        for idx, label in ue['matieres']:
            raw  = row[idx] if idx < len(row) else ''
            note = parse_note(raw)
            if note is None:
                rapport['notes_manquantes'].append((nom, label))
                note = 0.0
            if note > 20.0:
                rapport['notes_plafonnees'].append((nom, label, note))
                note = 20.0
            matieres_notes.append((label, round(note, 2)))
            notes_matieres_flat.append(note)

        # Moy UE
        raw_moy = row[ue['moy_idx']] if ue['moy_idx'] < len(row) else ''
        moy     = parse_note(raw_moy)
        if moy is None:
            moy = round(sum(n for _, n in matieres_notes) / len(matieres_notes), 2) \
                  if matieres_notes else 0.0
        if moy > 20.0:
            rapport['notes_plafonnees'].append((nom, 'Moy UE', moy))
            moy = 20.0

        # Crédits
        credits = 0
        if ue['credits_idx'] is not None:
            raw_cr = row[ue['credits_idx']] if ue['credits_idx'] < len(row) else ''
            cr = parse_note(raw_cr)
            credits = int(cr) if cr is not None else 0

        ues_data.append({
            'numero':   ue['numero'],
            'moy_ue':   round(moy, 2),
            'credits':  credits,
            'matieres': matieres_notes,
        })

    # ── Bilan semestre ────────────────────────────────────────────
    raw_moy_sem = row[moy_sem_idx] if moy_sem_idx < len(row) else ''
    moy_sem = parse_note(raw_moy_sem)
    if moy_sem is None:
        moy_sem = 0.0
    if moy_sem > 20.0:
        rapport['notes_plafonnees'].append((nom, 'Moy Semestre', moy_sem))
        moy_sem = 20.0

    raw_credits = row[entete['total_credits']] if entete['total_credits'] < len(row) else ''
    total_credits = int(parse_note(raw_credits) or 0)

    raw_decision  = row[entete['decision']].strip()   if entete['decision']  < len(row) else ''
    raw_specialite= row[entete['specialite']].strip() if entete['specialite']< len(row) else ''
    raw_annee     = row[entete['annee']].strip()      if entete['annee']     < len(row) else ''

    decision = ('Validé'
                if 'valide' in _norm(raw_decision) and 'non' not in _norm(raw_decision)
                else 'Non Validé')

    absent = _etudiant_absent(notes_matieres_flat)
    if absent:
        rapport['etudiants_absents'].append(nom)

    return {
        'nom':           nom,
        'prenom':        prenom,
        'specialite':    raw_specialite,
        'annee':         raw_annee,
        'moy_semestre':  round(moy_sem, 2),
        'total_credits': total_credits,
        'decision':      decision,
        'est_absent':    absent,
        'ues':           ues_data,
    }


# ══════════════════════════════════════════════════════════════════
#  STATISTIQUES SUR UN GROUPE
# ══════════════════════════════════════════════════════════════════

def calculer_stats(etudiants: list[dict],
                   exclure_absents: bool = True) -> dict:
    """Calcule les statistiques pour un groupe d'étudiants (dicts)."""
    if not etudiants:
        return {}

    actifs = [e for e in etudiants
              if not (exclure_absents and e.get('est_absent', False))]
    if not actifs:
        return {'effectif_total': len(etudiants), 'effectif_actif': 0}

    moyennes = [e['moy_semestre'] for e in actifs]

    meilleur = max(actifs, key=lambda e: e['moy_semestre'])
    pire     = min(actifs, key=lambda e: e['moy_semestre'])

    nb_valides = sum(1 for e in actifs if e['decision'] == 'Validé')
    n          = len(actifs)

    # Mentions
    repartition = {}
    for label, smin, smax in MENTIONS:
        count = sum(1 for e in actifs if smin <= e['moy_semestre'] < smax)
        repartition[label] = {
            'count': count,
            'pct':   round(count / n * 100, 1),
        }

    return {
        'effectif_total':       len(etudiants),
        'effectif_actif':       n,
        'nb_absents':           len(etudiants) - n,
        'moyenne':              round(sum(moyennes) / n, 2),
        'meilleure_note':       round(max(moyennes), 2),
        'pire_note':            round(min(moyennes), 2),
        'meilleur_etudiant':    f"{meilleur['nom']} {meilleur['prenom']}",
        'pire_etudiant':        f"{pire['nom']} {pire['prenom']}",
        'nb_valides':           nb_valides,
        'nb_non_valides':       n - nb_valides,
        'taux_reussite':        round(nb_valides / n * 100, 1),
        'repartition_mentions': repartition,
    }


# ══════════════════════════════════════════════════════════════════
#  POINT D'ENTRÉE PRINCIPAL — traiter_upload
#  Appelé depuis la vue Django avec le fichier uploadé
# ══════════════════════════════════════════════════════════════════

def traiter_upload(file_obj,
                   filiere_code: str,
                   niveau: int,
                   annee_academique: str) -> dict:
    """
    Traite un fichier CSV téléversé depuis Django.

    Paramètres
    ----------
    file_obj         : fichier Django (InMemoryUploadedFile ou similaire)
    filiere_code     : code filière ex. 'DAW', 'SIS', 'TFO'
    niveau           : entier 1-5 (1=L1 … 5=M2)
    annee_academique : ex. '2024-2025'

    Retourne
    --------
    {
      'etudiants': [...],        # liste de dicts prêts pour la BDD
      'rapport':   {...},        # anomalies détectées
      'stats':     {...},        # statistiques calculées
      'entete':    {...},        # structure détectée des colonnes
      'semestre':  int,          # numéro de semestre (auto-détecté)
      'filiere_detectee': str,   # code filière détecté depuis le CSV
    }
    """
    rapport = {
        'lignes_lues':       0,
        'lignes_vides_sup':  0,
        'etudiants_absents': [],
        'notes_plafonnees':  [],
        'notes_manquantes':  [],
    }

    # ── Lecture et décodage (latin-1 puis utf-8) ──────────────────
    raw = file_obj.read() if hasattr(file_obj, 'read') else open(file_obj, 'rb').read()
    contenu = None
    for encoding in ('latin-1', 'utf-8', 'cp1252'):
        try:
            contenu = raw.decode(encoding)
            break
        except UnicodeDecodeError:
            continue
    if contenu is None:
        raise ValueError("Impossible de décoder le fichier (encodage inconnu).")

    lines = contenu.splitlines()

    # ── Analyse de l'en-tête ──────────────────────────────────────
    if not lines:
        raise ValueError("Le fichier CSV est vide.")

    cols   = lines[0].split(';')
    entete = analyser_entete(cols)

    semestre_detecte = entete['semestre']
    filiere_detectee = filiere_code  # utilisé tel quel depuis le form

    # ── Traitement de chaque ligne ────────────────────────────────
    etudiants = []
    sequence  = 1

    for i, line in enumerate(lines[1:], start=2):
        row = line.split(';')
        rapport['lignes_lues'] += 1

        etudiant = _nettoyer_ligne(row, entete, rapport)
        if etudiant is None:
            continue

        # Auto-détection filière depuis la 1re ligne de données
        if sequence == 1 and etudiant['specialite']:
            detected = detecter_filiere(etudiant['specialite'])
            if detected != 'DAW':       # si on détecte mieux que le fallback
                filiere_detectee = detected

        # Génération du matricule
        etudiant['matricule']        = generer_matricule(
                                           filiere_code, niveau,
                                           semestre_detecte or 1,
                                           annee_academique, sequence)
        etudiant['filiere']          = filiere_code
        etudiant['niveau']           = niveau
        etudiant['semestre']         = semestre_detecte or 1
        etudiant['annee_academique'] = annee_academique
        etudiants.append(etudiant)
        sequence += 1

    # ── Statistiques ──────────────────────────────────────────────
    stats = calculer_stats(etudiants)

    return {
        'etudiants':        etudiants,
        'rapport':          rapport,
        'stats':            stats,
        'entete':           entete,
        'semestre':         semestre_detecte,
        'filiere_detectee': filiere_detectee,
    }


# ══════════════════════════════════════════════════════════════════
#  MODE STANDALONE (ligne de commande)
# ══════════════════════════════════════════════════════════════════

def main_standalone() -> None:
    """Lance le pipeline sur INPUT_CSV et affiche le rapport."""
    print(f"\n  Traitement de : {INPUT_CSV}")
    with open(INPUT_CSV, 'rb') as f:
        result = traiter_upload(f, 'DAW', 3, '2024-2025')

    rapport   = result['rapport']
    stats     = result['stats']
    etudiants = result['etudiants']
    sem       = result['semestre']

    W = 66
    print(f"\n{'═'*W}")
    print(f"  RAPPORT — {len(etudiants)} étudiants — S{sem}  {etudiants[0]['annee_academique'] if etudiants else ''}")
    print(f"{'═'*W}")
    print(f"  Lignes lues              : {rapport['lignes_lues']}")
    print(f"  Lignes vides supprimées  : {rapport['lignes_vides_sup']}")

    if rapport['etudiants_absents']:
        print(f"\n  ⚠️  Absents : {', '.join(rapport['etudiants_absents'])}")

    if rapport['notes_plafonnees']:
        print(f"\n  🔧  Notes plafonnées à 20 :")
        for nom, col, val in rapport['notes_plafonnees']:
            print(f"      {nom} — {col} : {val:.2f} → 20.00")

    if stats:
        print(f"\n{'─'*W}")
        print(f"  STATISTIQUES")
        print(f"{'─'*W}")
        print(f"  Effectif actif   : {stats['effectif_actif']} / {stats['effectif_total']}")
        print(f"  Moyenne générale : {stats['moyenne']:.2f} / 20")
        print(f"  Meilleure note   : {stats['meilleure_note']:.2f}  ({stats['meilleur_etudiant']})")
        print(f"  Note la plus basse: {stats['pire_note']:.2f}  ({stats['pire_etudiant']})")
        print(f"  Taux de réussite : {stats['taux_reussite']}%")
        print(f"\n  Mentions :")
        for label, _, _ in MENTIONS:
            d = stats['repartition_mentions'].get(label, {'count': 0, 'pct': 0})
            bar = '█' * int(d['pct'] / 4)
            print(f"    {label:<14} {bar:<25} {d['count']:>2}  ({d['pct']}%)")

    print(f"\n{'═'*W}")


if __name__ == '__main__':
    main_standalone()

from django.shortcuts import render, redirect, get_object_or_404
from django.contrib import messages
from django.db import IntegrityError
from django.db.models import Avg, Max, Min, Count, Q

from .models import (Etudiant, ImportCSV, ResultatUE, NoteMatiere,
                     Filiere, Decision, NIVEAU_LABELS)
from .forms import ImportCSVForm
from .pipeline import traiter_upload


# ══════════════════════════════════════════════════════════════════
#  PAGE D'IMPORT CSV
# ══════════════════════════════════════════════════════════════════

def import_csv(request):
    """
    GET  → affiche le formulaire d'upload.
    POST → traite le CSV, vérifie le doublon, enregistre en BDD,
           puis redirige vers la page de résultats de cet import.
    """
    form = ImportCSVForm()

    if request.method == 'POST':
        form = ImportCSVForm(request.POST, request.FILES)

        if form.is_valid():
            fichier          = request.FILES['fichier_csv']
            filiere_code     = form.cleaned_data['filiere']
            niveau           = form.cleaned_data['niveau']
            annee_academique = form.cleaned_data['annee_academique']

            # ── 1. Traitement du CSV ──────────────────────────────
            try:
                result = traiter_upload(
                    fichier, filiere_code, niveau, annee_academique
                )
            except ValueError as e:
                messages.error(request, f"Erreur lors de l'analyse du fichier : {e}")
                return render(request, 'student_data_app/import.html', {'form': form})

            etudiants_data = result['etudiants']
            rapport        = result['rapport']
            stats          = result['stats']
            semestre       = result['semestre'] or 1

            if not etudiants_data:
                messages.warning(request, "Le fichier ne contient aucun étudiant valide.")
                return render(request, 'student_data_app/import.html', {'form': form})

            # ── 2. Vérification doublon ───────────────────────────
            doublon_qs = ImportCSV.objects.filter(
                filiere=filiere_code,
                niveau=niveau,
                semestre=semestre,
                annee_academique=annee_academique,
            )
            if doublon_qs.exists():
                imp_existant = doublon_qs.first()
                messages.error(
                    request,
                    f"⛔ Un import existe déjà pour "
                    f"« {imp_existant.get_filiere_display()} — "
                    f"{imp_existant.get_niveau_display()} S{semestre} "
                    f"{annee_academique} » "
                    f"(importé le {imp_existant.date_import.strftime('%d/%m/%Y à %H:%M')}). "
                    f"Pour réimporter, supprimez d'abord l'entrée existante."
                )
                return render(request, 'student_data_app/import.html',
                              {'form': form, 'import_existant': imp_existant})

            # ── 3. Sauvegarde en base ─────────────────────────────
            try:
                import_obj = ImportCSV.objects.create(
                    fichier_nom      = fichier.name,
                    filiere          = filiere_code,
                    niveau           = niveau,
                    semestre         = semestre,
                    annee_academique = annee_academique,
                    nb_etudiants     = len(etudiants_data),
                    nb_absents       = len(rapport['etudiants_absents']),
                    nb_valides       = stats.get('nb_valides', 0),
                    notes_plafonnees = len(rapport['notes_plafonnees']),
                )
            except IntegrityError:
                messages.error(request, "Cet import existe déjà (contrainte de doublons).")
                return render(request, 'student_data_app/import.html', {'form': form})

            # Sauvegarde de chaque étudiant + ses UE + ses notes
            for e in etudiants_data:
                etudiant_obj = Etudiant.objects.create(
                    import_csv       = import_obj,
                    matricule        = e['matricule'],
                    nom              = e['nom'],
                    prenom           = e['prenom'],
                    filiere          = filiere_code,
                    niveau           = niveau,
                    semestre         = semestre,
                    annee_academique = annee_academique,
                    moy_semestre     = e['moy_semestre'],
                    total_credits    = e['total_credits'],
                    decision         = e['decision'],
                    est_absent       = e['est_absent'],
                )
                for ue in e['ues']:
                    ue_obj = ResultatUE.objects.create(
                        etudiant  = etudiant_obj,
                        numero_ue = ue['numero'],
                        moy_ue    = ue['moy_ue'],
                        credits   = ue['credits'],
                    )
                    for label, note in ue['matieres']:
                        NoteMatiere.objects.create(
                            resultat_ue   = ue_obj,
                            label_matiere = label,
                            note          = note,
                        )

            messages.success(
                request,
                f"✅ {len(etudiants_data)} étudiants importés avec succès "
                f"({len(rapport['etudiants_absents'])} absent(s) détecté(s))."
            )
            return redirect('student_data_app:resultats_import',
                            import_id=import_obj.pk)

    # Liste des imports récents pour la sidebar
    imports_recents = ImportCSV.objects.all()[:10]
    context = {
        'form':           form,
        'imports_recents': imports_recents,
    }
    return render(request, 'student_data_app/import.html', context)


# ══════════════════════════════════════════════════════════════════
#  PAGE RÉSULTATS D'UN IMPORT
# ══════════════════════════════════════════════════════════════════

def resultats_import(request, import_id):
    """
    Affiche les résultats détaillés d'un import particulier :
    liste des étudiants, leurs notes par UE, et statistiques.
    
    Nouvelles données passées au template :
  - stats_filieres  : groupé par (filière × semestre × année) — avec label, semestre, annee
  - stats_semestres : groupé par (semestre × année) — meilleure, pire, moyenne, taux
    """
    import_obj = get_object_or_404(ImportCSV, pk=import_id)
    etudiants  = import_obj.etudiants.prefetch_related(
                     'resultats_ue__notes'
                 ).order_by('nom', 'prenom')

    # Labels des UEs (issues du premier étudiant non absent)
    labels_ue = []
    premier   = etudiants.filter(est_absent=False).first()
    if premier:
        labels_ue = [
            (ue.numero_ue, [n.label_matiere for n in ue.notes.all()])
            for ue in premier.resultats_ue.all()
        ]

    # Stats de cet import
    actifs  = etudiants.filter(est_absent=False)
    n_actif = actifs.count()
    stats   = {}
    if n_actif:
        agg = actifs.aggregate(
            moyenne  = Avg('moy_semestre'),
            max_note = Max('moy_semestre'),
            min_note = Min('moy_semestre'),
        )
        meilleur = actifs.order_by('-moy_semestre').first()
        pire     = actifs.order_by('moy_semestre').first()

        mentions = []
        seuils   = [(16,'tres-bien','Très Bien'),(14,'bien','Bien'),
                    (12,'assez-bien','Assez Bien'),(10,'passable','Passable'),
                    (0,'insuffisant','Insuffisant')]
        seuils_max = [20, 16, 14, 12, 10]
        for i, (smin, slug, label) in enumerate(seuils):
            smax  = seuils_max[i]
            count = actifs.filter(moy_semestre__gte=smin,
                                  moy_semestre__lt=smax).count()
            mentions.append({
                'label': label, 'slug': slug,
                'count': count,
                'pct':   round(count / n_actif * 100, 1),
            })

        stats = {
            'moyenne':           round(float(agg['moyenne']), 2),
            'meilleure_note':    float(agg['max_note']),
            'pire_note':         float(agg['min_note']),
            'meilleur_etudiant': meilleur,
            'pire_etudiant':     pire,
            'nb_valides':        actifs.filter(decision='Validé').count(),
            'taux_reussite':     round(
                                     actifs.filter(decision='Validé').count()
                                     / n_actif * 100, 1),
            'mentions':          mentions,
        }

    context = {
        'import_obj': import_obj,
        'etudiants':  etudiants,
        'labels_ue':  labels_ue,
        'stats':      stats,
        'n_actif':    n_actif,
    }
    return render(request, 'student_data_app/resultats_import.html', context)


# ══════════════════════════════════════════════════════════════════
#  LISTE DES ÉTUDIANTS (vue globale multi-filières)
# ══════════════════════════════════════════════════════════════════

def index(request):
    etudiants = Etudiant.objects.all()

    # Filtres
    q              = request.GET.get('q', '').strip()
    filiere_filter = request.GET.get('filiere', '')
    niveau_filter  = request.GET.get('niveau', '')
    annee_filter   = request.GET.get('annee', '')
    sem_filter     = request.GET.get('semestre', '')

    if q:
        etudiants = etudiants.filter(
            Q(nom__icontains=q) | Q(prenom__icontains=q)
            | Q(matricule__icontains=q)
        )
    if filiere_filter:
        etudiants = etudiants.filter(filiere=filiere_filter)
    if niveau_filter:
        etudiants = etudiants.filter(niveau=niveau_filter)
    if annee_filter:
        etudiants = etudiants.filter(annee_academique=annee_filter)
    if sem_filter:
        etudiants = etudiants.filter(semestre=sem_filter)

    # Tri
    sort  = request.GET.get('sort', 'nom')
    order = request.GET.get('order', 'asc')
    etudiants = etudiants.order_by(sort if order == 'asc' else f'-{sort}')

    # Valeurs pour les filtres
    annees    = (Etudiant.objects.values_list('annee_academique', flat=True)
                                 .distinct().order_by('annee_academique'))
    semestres = (Etudiant.objects.values_list('semestre', flat=True)
                                 .distinct().order_by('semestre'))

    context = {
        'etudiants':       etudiants,
        'total':           etudiants.count(),
        'filieres':        Filiere.choices,
        'niveaux':         [(1,'L1'),(2,'L2'),(3,'L3'),(4,'M1'),(5,'M2')],
        'annees':          annees,
        'semestres':       semestres,
        'q':               q,
        'filiere_filter':  filiere_filter,
        'niveau_filter':   niveau_filter,
        'annee_filter':    annee_filter,
        'sem_filter':      sem_filter,
        'sort':            sort,
        'order':           order,
        'imports_recents': ImportCSV.objects.all()[:5],
    }
    return render(request, 'student_data_app/index.html', context)


# ══════════════════════════════════════════════════════════════════
#  STATISTIQUES GLOBALES
# ══════════════════════════════════════════════════════════════════


def statistiques(request):
    """
    Statistiques agrégées affichées sur le tableau de bord.
    Alimente les contextes :
      stats_global, stats_filieres, stats_semestres, mentions, taux_reussite
    """
    all_etu = Etudiant.objects.filter(est_absent=False)

    if not all_etu.exists():
        return render(request, 'student_data_app/statistiques.html',
                      {'no_data': True})

    # ── Stats globales ────────────────────────────────────────────
    agg_global = all_etu.aggregate(
        moyenne  = Avg('moy_semestre'),
        max_note = Max('moy_semestre'),
        min_note = Min('moy_semestre'),
        total    = Count('id'),
    )
    meilleur_global = all_etu.order_by('-moy_semestre').first()
    pire_global     = all_etu.order_by('moy_semestre').first()
    nb_valides_glob = all_etu.filter(decision='Validé').count()
    n_total         = agg_global['total']
    taux_global     = round(nb_valides_glob / n_total * 100, 1)

    # ── Stats par filière × semestre × année ──────────────────────
    # On regroupe sur les trois dimensions pour avoir une ligne
    # « Génie Thermique · S5 · 2024-2025 » distincte de
    # « Génie Thermique · S6 · 2024-2025 »
    combos = (all_etu
              .values('filiere', 'semestre', 'annee_academique')
              .distinct()
              .order_by('filiere', 'annee_academique', 'semestre'))

    stats_filieres = []
    for combo in combos:
        qs = all_etu.filter(
            filiere          = combo['filiere'],
            semestre         = combo['semestre'],
            annee_academique = combo['annee_academique'],
        )
        if not qs.exists():
            continue

        agg = qs.aggregate(
            moyenne  = Avg('moy_semestre'),
            max_note = Max('moy_semestre'),
            min_note = Min('moy_semestre'),
            total    = Count('id'),
        )
        nv = qs.filter(decision='Validé').count()

        # Libellé lisible de la filière
        label = dict(Filiere.choices).get(combo['filiere'], combo['filiere'])

        stats_filieres.append({
            'code':            combo['filiere'],
            'label':           label,
            'semestre':        combo['semestre'],
            'annee_academique':combo['annee_academique'],
            'total':           agg['total'],
            'moyenne':         round(float(agg['moyenne']), 2),
            'meilleure':       round(float(agg['max_note']), 2),
            'pire':            round(float(agg['min_note']), 2),
            'nb_valides':      nv,
            'taux_reussite':   round(nv / agg['total'] * 100, 1),
            # Étudiants aux extrêmes (pour afficher le nom sous la note)
            'meilleur':        qs.order_by('-moy_semestre').first(),
            'moins_bon':       qs.order_by('moy_semestre').first(),
        })

    # ── Stats par semestre × année (nouvelle section) ────────────
    sem_annees = (all_etu
                  .values('semestre', 'annee_academique')
                  .distinct()
                  .order_by('annee_academique', 'semestre'))

    stats_semestres = []
    for sa in sem_annees:
        qs = all_etu.filter(
            semestre         = sa['semestre'],
            annee_academique = sa['annee_academique'],
        )
        if not qs.exists():
            continue

        agg = qs.aggregate(
            moyenne  = Avg('moy_semestre'),
            max_note = Max('moy_semestre'),
            min_note = Min('moy_semestre'),
            total    = Count('id'),
        )
        nv = qs.filter(decision='Validé').count()

        stats_semestres.append({
            'semestre':        sa['semestre'],
            'annee_academique':sa['annee_academique'],
            'total':           agg['total'],
            'moyenne':         round(float(agg['moyenne']), 2),
            'meilleure_note':  round(float(agg['max_note']), 2),
            'pire_note':       round(float(agg['min_note']), 2),
            'nb_valides':      nv,
            'taux_reussite':   round(nv / agg['total'] * 100, 1),
            'meilleur_etudiant': qs.order_by('-moy_semestre').first(),
            'pire_etudiant':     qs.order_by('moy_semestre').first(),
        })

    # ── Mentions globales ─────────────────────────────────────────
    seuils = [
        (16, 20.01, 'tres-bien',   'Très Bien',   '#2ECC71'),
        (14, 16,    'bien',        'Bien',         '#3498DB'),
        (12, 14,    'assez-bien',  'Assez Bien',   '#F39C12'),
        (10, 12,    'passable',    'Passable',     '#E67E22'),
        ( 0, 10,    'insuffisant', 'Insuffisant',  '#E74C3C'),
    ]
    mentions = []
    for smin, smax, slug, label, color in seuils:
        count = all_etu.filter(
            moy_semestre__gte=smin, moy_semestre__lt=smax
        ).count()
        mentions.append({
            'label': label, 'slug': slug, 'color': color,
            'count': count,
            'pct':   round(count / n_total * 100, 1),
        })

    # ── Stats globales (alias pour les templates existants) ───────
    stats = {
        'moyenne':   round(float(agg_global['moyenne']), 2),
        'meilleure': round(float(agg_global['max_note']), 2),
        'pire':      round(float(agg_global['min_note']), 2),
        'total':     n_total,
    }

    context = {
        'no_data':         False,
        'stats':           stats,
        'taux_reussite':   taux_global,
        'meilleur':        meilleur_global,
        'pire_etudiant':   pire_global,
        'mentions':        mentions,
        'stats_filieres':  stats_filieres,   # filière × semestre × année
        'stats_semestres': stats_semestres,  # semestre × année (nouvelle section)
        'imports_recents': ImportCSV.objects.all()[:5],
    }
    return render(request, 'student_data_app/statistiques.html', context)


# ══════════════════════════════════════════════════════════════════
#  SUPPRESSION D'UN IMPORT (avec toutes ses données)
# ══════════════════════════════════════════════════════════════════

def supprimer_import(request, import_id):
    """Supprime un import et toutes les données associées (CASCADE)."""
    import_obj = get_object_or_404(ImportCSV, pk=import_id)
    if request.method == 'POST':
        label = str(import_obj)
        import_obj.delete()
        messages.success(request, f"Import « {label} » supprimé avec succès.")
        return redirect('student_data_app:import_csv')
    return render(request, 'student_data_app/confirm_supprimer.html',
                  {'import_obj': import_obj})

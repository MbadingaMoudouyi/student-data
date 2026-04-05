from django.db import models
from django.core.validators import MinValueValidator, MaxValueValidator

# ══════════════════════════════════════════════════════════════════
#  CONSTANTES PARTAGÉES
# ══════════════════════════════════════════════════════════════════

NIVEAU_CHOICES = [
    (1, 'Licence 1'), (2, 'Licence 2'), (3, 'Licence 3'),
    (4, 'Master 1'),  (5, 'Master 2'),
]

NIVEAU_LABELS = {1: 'L1', 2: 'L2', 3: 'L3', 4: 'M1', 5: 'M2'}


# ══════════════════════════════════════════════════════════════════
#  FILIÈRES
# ══════════════════════════════════════════════════════════════════

class Filiere(models.TextChoices):
    GENIE_INDUSTRIEL   = 'GIP', 'Génie Industriel et Productique'
    GENIE_THERMIQUE    = 'GTE', 'Génie Thermique et Energétique'
    DEV_APP            = 'DAW', 'Développeur Application Web et Mobile'
    SIS                = 'SIS', "Système d'Information de Santé"
    FIBRE              = 'TFO', 'Technicien Fibre Optique'
    ANTHROPOLOGIE      = 'ANT', 'Anthropologie du Patrimoine'
    LANGUE_ETRANGERE   = 'LEA', 'Langue Étrangère Appliquée'
    MANAGEMENT_SPORT   = 'MOS', 'Management des Organisations Sportives'
    ECONOMIE_NUMERIQUE = 'ECO', 'Économie Numérique'
    DROIT_NUMERIQUE    = 'DTN', 'Droit du Numérique'


class Decision(models.TextChoices):
    VALIDE     = 'Validé',     'Semestre Validé'
    NON_VALIDE = 'Non Validé', 'Semestre Non Validé'


# ══════════════════════════════════════════════════════════════════
#  IMPORT CSV — journal des téléversements
# ══════════════════════════════════════════════════════════════════

class ImportCSV(models.Model):
    """
    Trace chaque import. La contrainte unique_together garantit qu'on
    ne peut importer qu'une seule fois par (filière × niveau × semestre × année).
    """
    fichier_nom      = models.CharField(max_length=255, verbose_name="Fichier source")
    filiere          = models.CharField(max_length=3, choices=Filiere.choices, verbose_name="Filière")
    niveau           = models.PositiveSmallIntegerField(choices=NIVEAU_CHOICES, verbose_name="Niveau")
    semestre         = models.PositiveSmallIntegerField(verbose_name="Semestre")
    annee_academique = models.CharField(max_length=9, verbose_name="Année académique")
    date_import      = models.DateTimeField(auto_now_add=True, verbose_name="Date d'import")
    nb_etudiants     = models.PositiveIntegerField(default=0, verbose_name="Étudiants importés")
    nb_absents       = models.PositiveIntegerField(default=0, verbose_name="Absents détectés")
    nb_valides       = models.PositiveIntegerField(default=0, verbose_name="Semestres validés")
    notes_plafonnees = models.PositiveIntegerField(default=0, verbose_name="Notes plafonnées")

    class Meta:
        verbose_name        = "Import CSV"
        verbose_name_plural = "Imports CSV"
        ordering            = ['-date_import']
        unique_together     = [['filiere', 'niveau', 'semestre', 'annee_academique']]

    def __str__(self):
        return (f"{self.get_filiere_display()} — "
                f"{self.get_niveau_display()} S{self.semestre} "
                f"{self.annee_academique}")

    @property
    def niveau_label(self):
        return NIVEAU_LABELS.get(self.niveau, f'N{self.niveau}')

    @property
    def taux_reussite(self):
        actifs = self.nb_etudiants - self.nb_absents
        return round(self.nb_valides / actifs * 100, 1) if actifs else 0


# ══════════════════════════════════════════════════════════════════
#  ÉTUDIANT
# ══════════════════════════════════════════════════════════════════

class Etudiant(models.Model):
    """
    Générique : fonctionne pour toutes les filières.
    Les notes détaillées sont dans ResultatUE → NoteMatiere.
    """
    import_csv = models.ForeignKey(
        ImportCSV, on_delete=models.CASCADE,
        related_name='etudiants', null=True, blank=True,
        verbose_name="Import source"
    )
    matricule        = models.CharField(max_length=30, unique=True, verbose_name="Matricule",
                           help_text="UNG-{FIL}-{NIV}-S{SEM}-{AAAA}-{NNN}")
    nom              = models.CharField(max_length=100, verbose_name="Nom")
    prenom           = models.CharField(max_length=100, verbose_name="Prénom")
    filiere          = models.CharField(max_length=3, choices=Filiere.choices, verbose_name="Filière")
    niveau           = models.PositiveSmallIntegerField(choices=NIVEAU_CHOICES, verbose_name="Niveau")
    semestre         = models.PositiveSmallIntegerField(verbose_name="Semestre")
    annee_academique = models.CharField(max_length=9, verbose_name="Année académique")
    date_inscription = models.DateField(auto_now_add=True)
    moy_semestre     = models.DecimalField(max_digits=5, decimal_places=2,
                           validators=[MinValueValidator(0), MaxValueValidator(20)],
                           verbose_name="Moyenne du semestre")
    total_credits    = models.PositiveSmallIntegerField(default=0, verbose_name="Total crédits")
    decision         = models.CharField(max_length=15, choices=Decision.choices, verbose_name="Décision")
    est_absent       = models.BooleanField(default=False, verbose_name="Absent")

    class Meta:
        verbose_name        = "Étudiant"
        verbose_name_plural = "Étudiants"
        ordering            = ['nom', 'prenom']
        indexes = [
            models.Index(fields=['filiere', 'annee_academique', 'semestre']),
            models.Index(fields=['decision']),
        ]

    def __str__(self):
        return f"{self.matricule} — {self.nom} {self.prenom}"

    @property
    def note_finale(self):
        return float(self.moy_semestre)

    @property
    def niveau_label(self):
        return NIVEAU_LABELS.get(self.niveau, f'N{self.niveau}')

    @property
    def mention(self):
        note = float(self.moy_semestre)
        if note >= 16: return ('Très Bien',  'tres-bien')
        if note >= 14: return ('Bien',        'bien')
        if note >= 12: return ('Assez Bien',  'assez-bien')
        if note >= 10: return ('Passable',    'passable')
        return              ('Insuffisant',  'insuffisant')

    @property
    def est_valide(self):
        return self.decision == Decision.VALIDE

    @property
    def semestre_complet(self):
        return self.total_credits >= 30


# ══════════════════════════════════════════════════════════════════
#  RÉSULTAT PAR UE
# ══════════════════════════════════════════════════════════════════

class ResultatUE(models.Model):
    etudiant  = models.ForeignKey(Etudiant, on_delete=models.CASCADE, related_name='resultats_ue')
    numero_ue = models.PositiveSmallIntegerField(verbose_name="N° UE")
    label_ue  = models.CharField(max_length=300, blank=True, verbose_name="Intitulé UE")
    moy_ue    = models.DecimalField(max_digits=5, decimal_places=2,
                    validators=[MinValueValidator(0), MaxValueValidator(20)],
                    verbose_name="Moyenne UE")
    credits   = models.PositiveSmallIntegerField(default=0, verbose_name="Crédits")

    class Meta:
        ordering        = ['numero_ue']
        unique_together = [['etudiant', 'numero_ue']]

    def __str__(self):
        return f"UE{self.numero_ue} — {self.etudiant.matricule}"

    @property
    def est_validee(self):
        return float(self.moy_ue) >= 10.0


# ══════════════════════════════════════════════════════════════════
#  NOTE PAR MATIÈRE
# ══════════════════════════════════════════════════════════════════

class NoteMatiere(models.Model):
    resultat_ue   = models.ForeignKey(ResultatUE, on_delete=models.CASCADE, related_name='notes')
    label_matiere = models.CharField(max_length=300, verbose_name="Matière")
    note          = models.DecimalField(max_digits=5, decimal_places=2,
                        validators=[MinValueValidator(0), MaxValueValidator(20)],
                        verbose_name="Note /20")

    class Meta:
        ordering = ['id']

    def __str__(self):
        return f"{self.label_matiere} : {self.note}/20"

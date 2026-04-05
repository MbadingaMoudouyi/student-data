from django import forms
from .models import Filiere, NIVEAU_CHOICES
import re


class ImportCSVForm(forms.Form):
    """Formulaire de téléversement d'un fichier CSV de résultats."""

    fichier_csv = forms.FileField(
        label="Fichier CSV",
        help_text="Format attendu : CSV séparé par point-virgule (;), encodage Latin-1 ou UTF-8.",
        widget=forms.FileInput(attrs={
            'accept': '.csv',
            'class': 'file-input',
        })
    )

    filiere = forms.ChoiceField(
        label="Filière",
        choices=Filiere.choices,
        widget=forms.Select(attrs={'class': 'form-select'})
    )

    niveau = forms.ChoiceField(
        label="Niveau",
        choices=NIVEAU_CHOICES,
        widget=forms.Select(attrs={'class': 'form-select'})
    )

    annee_academique = forms.CharField(
        label="Année académique",
        initial='2024-2025',
        max_length=9,
        widget=forms.TextInput(attrs={
            'class': 'form-input',
            'placeholder': 'ex : 2024-2025',
        }),
        help_text="Format : AAAA-AAAA (ex : 2024-2025)"
    )

    def clean_annee_academique(self):
        annee = self.cleaned_data['annee_academique'].strip()
        if not re.match(r'^\d{4}-\d{4}$', annee):
            raise forms.ValidationError(
                "Format invalide. Attendu : AAAA-AAAA (ex : 2024-2025)."
            )
        debut, fin = int(annee[:4]), int(annee[5:])
        if fin != debut + 1:
            raise forms.ValidationError(
                "L'année de fin doit être l'année de début + 1."
            )
        return annee

    def clean_fichier_csv(self):
        fichier = self.cleaned_data.get('fichier_csv')
        if fichier:
            if not fichier.name.lower().endswith('.csv'):
                raise forms.ValidationError("Seuls les fichiers .csv sont acceptés.")
            if fichier.size > 5 * 1024 * 1024:   # 5 Mo max
                raise forms.ValidationError("Le fichier ne doit pas dépasser 5 Mo.")
        return fichier

    def clean(self):
        cleaned = super().clean()
        niveau = cleaned.get('niveau')
        # Convertir en entier pour les validations
        if niveau is not None:
            cleaned['niveau'] = int(niveau)
        return cleaned

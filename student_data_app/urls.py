from django.urls import path
from . import views

app_name = 'student_data_app'

urlpatterns = [
    path('',                                views.index,            name='index'),
    path('import/',                         views.import_csv,       name='import_csv'),
    path('import/<int:import_id>/',         views.resultats_import, name='resultats_import'),
    path('import/<int:import_id>/supprimer/',views.supprimer_import,name='supprimer_import'),
    path('statistiques/',                   views.statistiques,     name='statistiques'),
]

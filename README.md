# modele-carte-aire-geo

Outil QGIS (testé avec QGIS 3.28 LTR) : point d'entrée unique "Calcul des emprises" pour la carte aire-geo.

## Ce que fait l'outil

Au double-clic dans la boîte à outils Traitements (Scripts > Emprises > Calcul des emprises) :

1. Affiche un formulaire (identification de la demande, dates, sources...)
2. Écrit les valeurs saisies dans les variables du projet, utilisables dans toute la mise en forme de la carte et les compositions Atlas via les expressions @REF_INAO, @DATE_CN, @SIGNE_SIQO, etc.
3. Exécute la chaîne de calcul des emprises (l'ancien modèle Processing "calcul des emprises", intégré au script)
4. Écrase la couche emprise_atlas du GeoPackage du projet avec le résultat
5. Recharge la couche dans le projet et rafraîchit la carte

## Installation

Copier le fichier calcul_emprises.py dans le dossier des scripts Processing du profil QGIS, puis relancer QGIS :

- Windows : %AppData%\QGIS\QGIS3\profiles\<profil>\processing\scripts\
- Linux : ~/.local/share/QGIS/QGIS3/profiles/<profil>/processing/scripts/

L'outil apparaît dans la boîte à outils Traitements, sous Scripts > Emprises > Calcul des emprises.

## Configuration

La section CONFIGURATION en tête du script contient :

- NOM_COUCHE_GPKG : nom de la couche emprise_atlas dans le GeoPackage
- CHEMIN_GPKG : chemin du GeoPackage (par défaut, détection automatique depuis le projet ou la couche emprise_atlas)
- COUCHE_COMMUNE_2010, COUCHE_EMPRISE_PERSO, COUCHE_COMMUNE_2026 : identifiants des couches du projet utilisées par la chaîne de calcul (à mettre à jour si les couches sont supprimées ou rechargées)
- VARIABLES : liste des variables de projet instanciées par le formulaire (types disponibles : number, string, date, enum)

## Remarques

- Le pas "Extraire commune 2010" s'appuie sur une sélection préexistante sur la couche des communes 2010.
- Éviter de lancer l'outil pendant qu'une couche du GeoPackage est en session d'édition (risque de verrou OGR).
- Si le modèle évolue dans le modeleur QGIS, reporter les changements dans la chaîne intégrée au script.
- En cas d'échec, le pas fautif est identifié dans l'onglet Journal de la boîte de dialogue et dans le panneau Messages (Vue > Panneaux > Messages, onglet Processing).

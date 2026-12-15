# modele-carte-aire-geo

Outil QGIS (testé avec QGIS 3.28 LTR) : point d'entrée unique "Génération des cartes d'aire-geo" pour la carte aire-geo.

## Ce que fait l'outil

Au double-clic dans la boîte à outils Traitements (Scripts > Génération des cartes d'aire-geo > Formulaire et calcul des emprises) :

1. Affiche un formulaire (identification de la demande, dates, sources...)
2. Écrit les valeurs saisies dans les variables du projet, utilisables dans toute la mise en forme de la carte et les compositions Atlas via les expressions @REF_INAO, @DATE_CN, @SIGNE_SIQO, etc.
3. Exécute la chaîne de calcul des emprises (l'ancien modèle Processing "calcul des emprises", intégré au script)
4. Écrase la couche emprise_atlas du GeoPackage du projet avec le résultat
5. Recharge la couche dans le projet et rafraîchit la carte

## Formulaire et contrôles de saisie

- Signe : liste déroulante AOP / IGP / STG
- Type de CN : liste déroulante AGRO / VIN
- Type de dépôt : liste déroulante MAE / DF / PNO
- Référence INAO : obligatoire, forme aaaa-CNxxxx ou aaaa-CPxxxx (aaaa = l'année, chaque x peut rester la lettre x ou être remplacé par un chiffre), ex. 2026-CN0123, 2026-CP1234, 2025-CPxxxx
- Identifiant de la dénomination : obligatoire, 4 chiffres ou "xxxx"
- Nom du SIQO : obligatoire (ne peut pas rester vide)
- Date du CN : obligatoire
- Début et fin de consultation : si le type de dépôt choisi est MAE, ces deux dates sont exigées au lancement
- Date des données IGN : retirée du formulaire (la variable @DATE_IGN du projet n'est plus touchée par l'outil)

En QGIS 3.28, une valeur refusée est signalée au moment d'exécuter : le champ est surligné (fond jaune) et la barre de messages affiche "Wrong or missing parameter value" en nommant le champ. Les versions plus récentes de QGIS signalent ces erreurs en direct pendant la saisie.

## Installation

Copier le fichier calcul_emprises.py dans le dossier des scripts Processing du profil QGIS, puis relancer QGIS :

- Windows : %AppData%\QGIS\QGIS3\profiles\<profil>\processing\scripts\
- Linux : ~/.local/share/QGIS/QGIS3/profiles/<profil>/processing/scripts/

L'outil apparaît dans la boîte à outils Traitements, sous Scripts > Génération des cartes d'aire-geo > Formulaire et calcul des emprises.

## Installation automatique (macro projet)

Pour que l'outil s'installe tout seul à l'ouverture du projet sur un autre poste :

1. Placer calcul_emprises.py dans le même dossier que le fichier projet .qgs
2. Ouvrir Projet > Propriétés > Macros et remplacer le contenu de l'éditeur par le code de macro_projet.py
3. Enregistrer le projet
4. Sur chaque poste : Paramètres > Options > Général > Autoriser les macros du projet à être exécutées : "Demander" ou "Toujours"

À l'ouverture du projet, QGIS demande l'autorisation d'exécuter les macros ; après acceptation, le script est copié dans le profil et l'outil apparaît dans la boîte à outils. Diffuser le dossier complet du projet (projet .qgs, GeoPackage et script) suffit alors pour installer l'outil sur un nouveau poste.

## Configuration

La section CONFIGURATION en tête du script contient :

- NOM_COUCHE_GPKG : nom de la couche emprise_atlas dans le GeoPackage (le filtre d'affichage "mini_vue" = 1 de la couche est conservé après écrasement)
- COUCHE_AIREGEO : identifiant de la couche aire-geo, qui pré-remplit le formulaire
- CHEMIN_GPKG : chemin du GeoPackage (par défaut, détection automatique depuis la couche emprise_atlas du projet)
- COUCHE_COMMUNE_2010, COUCHE_EMPRISE_PERSO, COUCHE_COMMUNE_2026 : identifiants des couches du projet utilisées par la chaîne de calcul (à mettre à jour si les couches sont supprimées ou rechargées)
- VARIABLES : liste des variables de projet instanciées par le formulaire. Types disponibles : number, string, date, enum. Clés optionnelles : 'motif' (expression régulière que la valeur d'un champ texte doit respecter), 'obligatoire' (rend une date requise), 'multiligne' (texte long)

## Remarques

- Avant le calcul, sélectionner sur la couche "sélectionnez les communes à cartographier en partie" les communes à afficher en partie : le script interrompt avec un message clair si aucune sélection n'est active.
- Éviter de lancer l'outil pendant qu'une couche du GeoPackage est en session d'édition (risque de verrou OGR).
- Si le modèle évolue dans le modeleur QGIS, reporter les changements dans la chaîne intégrée au script (section "Étape 3", balisée et commentée pas par pas).
- En cas d'échec, le pas fautif est identifié dans l'onglet Journal de la boîte de dialogue et dans le panneau Messages (Vue > Panneaux > Messages, onglet Processing).

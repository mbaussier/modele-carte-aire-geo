
# -*- coding: utf-8 -*-
"""
Génération des cartes d'aire-geo (point d'entrée unique)
=========================================================

Ce script est un "algorithme" pour la boîte à outils Traitements de
QGIS. Il remplace deux manipulations par un seul double-clic :
- l'ancien modèle "calcul des emprises" (26 pas enchaînés) ;
- l'écrasement manuel de la couche emprise_atlas du GeoPackage.

CE QU'IL FAIT, DANS L'ORDRE
---------------------------

1. Il affiche un FORMULAIRE (référence INAO, nom du SIQO, dates,
   sources, etc.).
2. Les valeurs saisies sont enregistrées dans les VARIABLES DU
   PROJET : elles deviennent utilisables partout dans la carte et
   les compositions Atlas via des expressions du type
   @REF_INAO, @DATE_CN, @SIGNE_SIQO...
   (dans QGIS : mise en forme définie par données, étiquettes,
   textes de composition, etc.)
3. Il exécute la chaîne de calcul des emprises (l'ancien modèle,
   converti en Python et intégré à la section "Étape 3" ci-dessous).
4. Il ÉCRASE la couche "emprise_atlas" du GeoPackage avec le
   résultat du calcul.
5. Il rafraîchit la couche à l'écran (et peut sauvegarder le
   projet, en option).

INSTALLATION
------------

Enregistrer ce fichier dans le dossier des scripts Processing du
profil, puis relancer QGIS :

  Windows : %AppData%\\QGIS\\QGIS3\\profiles\\<profil>\\processing\\scripts\\
  Linux   : ~/.local/share/QGIS/QGIS3/profiles/<profil>/processing/scripts/

L'outil apparaît alors dans la boîte à outils Traitements, sous
Scripts > Génération des cartes d'aire-geo > "Formulaire et calcul
des emprises".

MODE D'EMPLOI
-------------

1. Sélectionner AU PRÉALABLE, sur la couche "sélectionnez les
   communes à cartographier en partie", les communes à afficher
   en partie (sinon le script s'arrête avec un message clair).
2. Double-cliquer sur l'outil, remplir le formulaire, Exécuter.
   Certains champs sont contrôlés (listes déroulantes, valeurs
   obligatoires, formats refusés) : une valeur incorrecte est
   signalée au moment d'exécuter (champ surligné + message).
3. La couche emprise_atlas est recalculée puis écrasée dans le
   GeoPackage ; la carte se met à jour toute seule.

EN CAS D'ÉCHEC
--------------

Le pas fautif et le message d'erreur sont visibles dans l'onglet
"Journal" de la boîte de dialogue, ainsi que dans le panneau
Messages (Vue > Panneaux > Messages, onglet Processing).

COMMENT SE REPÉRER DANS CE FICHIER
-----------------------------------

- Les lignes commençant par # sont des COMMENTAIRES : Python les
  ignore complètement. Tout le reste lui sert à calculer.

- Le fichier se découpe en deux grandes parties :
    PARTIE 1 : CONFIGURATION  -> les seules lignes que vous êtes
                                 censé adapter à votre projet.
    PARTIE 2 : L'ALGORITHME   -> le fonctionnement. À ne modifier
                                 que si vous savez ce que vous
                                 faites (chaque section est
                                 balisée et commentée).

- IMPORTANT : la chaîne de calcul de la PARTIE 2 (Étape 3) est
  la copie, nettoyée et commentée, de l'export Python du modèle
  "calcul des emprises". Si vous modifiez le modèle dans le
  modeleur QGIS, il faut répercuter les changements ici.
"""

# ---------------------------------------------------------------------------
# IMPORTATIONS
# ---------------------------------------------------------------------------
# Python et QGIS fournissent des "briques" toutes prêtes. Ces lignes
# disent simplement : "j'aurai besoin des briques suivantes".
# Rien à modifier ici.

import os                      # chemins de fichiers (existe, existe pas...)
import re                      # motifs de texte (validation du formulaire)

from qgis.core import (        # briques du coeur de QGIS
    QgsProcessing,             #   utilitaires Processing (sorties temporaires)
    QgsProcessingAlgorithm,    #   la "moule" d'un algorithme Processing
    QgsProcessingException,    #   les erreurs affichables dans le journal
    QgsProcessingMultiStepFeedback,  # barre de progression multi-pas
    QgsProcessingParameterNumber,    # champ numérique du formulaire
    QgsProcessingParameterString,    # champ texte du formulaire
    QgsProcessingParameterEnum,      # liste déroulante du formulaire
    QgsProcessingParameterBoolean,   # case à cocher du formulaire
    QgsProcessingParameterDateTime,  # sélecteur de date du formulaire
    QgsProcessingParameterVectorLayer,  # sélecteur de couche du formulaire
    QgsProject,                 #  le projet QGIS ouvert
    QgsExpressionContextUtils, #  lecture/écriture des variables du projet
    QgsProcessingUtils,        #  retrouver une couche créée par le calcul
    QgsVectorLayer,            #  une couche vectorielle
    QgsVectorFileWriter,       #  écriture de fichiers (dont GeoPackage)
)
from qgis import processing    # moteur d'exécution des algorithmes


# ===========================================================================
# VALIDATION DU FORMULAIRE
# ===========================================================================
# Un "champ contrôlé" est un champ texte qui refuse les valeurs ne
# respectant pas un motif donné (une expression régulière : une
# sorte de gabarit que le texte doit épouser).
#
# En QGIS 3.28, une valeur refusée est signalée AU MOMENT D'EXÉCUTER :
# le champ est surligné (fond jaune) et la barre de messages affiche
# "Wrong or missing parameter value" en nommant le champ. Les
# versions plus récentes de QGIS font la même vérification en direct
# pendant la saisie : ce code restera valable tel quel.
#
# Les motifs sont fournis par les entrées de la liste VARIABLES
# (clé 'motif') : rien à écrire ici pour ajouter un contrôle.
#
# COMMENT LIRE UN MOTIF (légende des symboles utilisés dans ce fichier)
# ---------------------------------------------------------------------
#   ^            début du texte
#   $            fin du texte (rien ne doit suivre)
#   \d           un chiffre (de 0 à 9)
#   \d{4}        exactement 4 chiffres, ex. 2026
#   [0-9xX]      un caractère au choix : un chiffre, x ou X
#   [0-9xX]{4}   4 caractères de ce genre, ex. 0123 ou xxxx
#   (A|B)        soit A, soit B
#
#   [NP]         la lettre N ou la lettre P, au choix
#
# Exemple : le motif ^\d{4}-C[NP][0-9xX]{4}$ se lit "4 chiffres,
# puis -CN ou -CP, puis 4 caractères (chiffre ou x), et rien d'autre".
# Il accepte 2026-CN0123, 2026-CP1234 et 2025-CPxxxx,
# mais pas 26-CN01 ni 2026-CQ0123.

class ParametreTexteControle(QgsProcessingParameterString):
    """Un champ texte qui n'accepte que les valeurs respectant
    le motif (expression régulière) fourni au constructeur."""

    def __init__(self, name='', description='', motif='', **kwargs):
        # On mémorise le motif, puis on laisse la classe de base
        # de QGIS construire le champ normalement.
        self.motif = motif
        super(ParametreTexteControle, self).__init__(
            name, description, **kwargs)

    def checkValueIsAcceptable(self, value, context=None):
        # QGIS appelle cette méthode pour décider si la valeur
        # saisie est acceptable. Ordre des vérifications :
        #   1) la classe de base (champ obligatoire non vide) ;
        #   2) le motif (gabarit) du champ.
        if not super(ParametreTexteControle,
                     self).checkValueIsAcceptable(value, context):
            return False
        texte = '' if value is None else str(value)
        return re.match(self.motif, texte) is not None

    def clone(self):
        # Copie du champ (utilisée par QGIS dans certains cas).
        return ParametreTexteControle(
            self.name(), self.description(), self.motif,
            defaultValue=self.defaultValue(),
            multiLine=self.multiLine())


# ===========================================================================
# PARTIE 1 : CONFIGURATION
# ===========================================================================
# C'est la seule partie du fichier que vous êtes censé modifier :
# elle adapte le script à VOTRE projet (noms de couches, variables).
# Chaque réglage est expliqué en dessous de la ligne concernée.

# ---------------------------------------------------------------------------
# 1.1. Le GeoPackage
# ---------------------------------------------------------------------------

# Chemin complet du GeoPackage (fichier .gpkg qui contient les données).
# None = détection AUTOMATIQUE (essayée dans cet ordre) :
#   1) le fichier projet est enregistré dans un .gpkg ;
#   2) une couche du projet pointe vers le .gpkg (celui de
#      emprise_atlas, en pratique).
# Ne renseignez CHEMIN_GPKG que si la détection automatique échoue.
# Exemple : r'C:/Users/baussier/Desktop/modeleRGEO.gpkg'
CHEMIN_GPKG = None

# Nom de la couche, DANS le GeoPackage, que le calcul écrase.
# C'est la couche utilisée par la mise en forme de la carte et
# l'Atlas. Dans le projet, elle est affichée avec un filtre
# "mini_vue" = 1 ; ce filtre est conservé après écrasement.
NOM_COUCHE_GPKG = 'emprise_atlas'

# ---------------------------------------------------------------------------
# 1.2. Les couches du projet utilisées par le calcul
# ---------------------------------------------------------------------------
# Dans QGIS, chaque couche possède un IDENTIFIANT INTERNE unique
# (différent de son nom visible). L'identifiant est plus fiable que
# le nom : deux couches peuvent porter le même nom, jamais le même
# identifiant.
#
# ATTENTION : l'identifiant CHANGE si la couche est supprimée puis
# rechargée dans le projet. Pour retrouver l'identifiant courant
# d'une couche, ouvrir la console Python (Ctrl+Alt+P) et taper :
#
#   for lid, c in QgsProject.instance().mapLayers().items():
#       print(c.name(), '=>', lid)
#
# puis recopier la valeur ici.

# Couche "AIRE-GEOGRAPHIQUE" (dans modeleRGEO.gpkg, table AOC).
# C'est le périmètre de la dénomination : elle pré-remplit le
# champ "aire-geo" du formulaire.
COUCHE_AIREGEO = (
    'Couche_regroup_e_e93aca3e_7a41_4c12_af79_bd81ea620e32')

# Couche "sélectionnez les communes à cartographier en partie"
# (PostgreSQL, ign_bdcarto_commune_2010). L'utilisateur doit
# SÉLECTIONNER dessus les communes concernées avant de lancer
# l'outil (c'est contrôlé au lancement).
COUCHE_COMMUNE_2010 = (
    'ign_bdcarto_commune_2010_b5d2fa06_0b8a_4ef2_88b7_cea138eece31')

# Couche "ajoutez des emprises personnalisées"
# (dans modeleRGEO.gpkg) : emprises dessinées à la main, ajoutées
# au résultat.
COUCHE_EMPRISE_PERSO = (
    'emprise_personnalise_53afdf66_ee7f_4c9d_b775_7e1242973288')

# Couche "communes 2026" (PostgreSQL, dgfip_commune_2026) : la
# référence des communes actuelles.
COUCHE_COMMUNE_2026 = (
    'dgfip_commune_2026_a52409ec_0233_4e0b_b260_4a358f882b8e')

# ---------------------------------------------------------------------------
# 1.3. Les variables du projet instanciées par le formulaire
# ---------------------------------------------------------------------------
# Chaque ligne de la liste VARIABLES ci-dessous fabrique AUTOMATIQUEMENT :
#   - un champ dans la boîte de dialogue (grâce à initAlgorithm),
#   - et une VARIABLE DE PROJPT une fois la valeur saisie, utilisable
#     partout dans QGIS via @nom_variable (étiquettes, compositions
#     Atlas, mise en forme définie par données, expressions...).
#
# Chaque entrée est un "dictionnaire" (des paires clé: valeur entre
# accolades). Les clés utilisées :
#   'type'    : le genre de champ. Valeurs possibles :
#                 'number' -> champ numérique (précisez 'entier': True
#                             pour un nombre entier)
#                 'string' -> champ texte ('multiligne': True pour un
#                             texte long ; 'motif': expression
#                             régulière que la valeur doit respecter,
#                             sinon elle est refusée au lancement)
#                 'date'   -> sélecteur de date (facultatif par
#                             défaut ; 'obligatoire': True pour le
#                             rendre requis ; laissé vide = la valeur
#                             actuelle du projet est conservée)
#                 'enum'   -> liste déroulante (clé 'options'
#                             obligatoire)
#   'param'   : nom interne du champ (ne pas changer sans raison).
#   'label'   : texte affiché dans le formulaire.
#   'var'     : nom de la variable projet : @var, utilisable dans
#               les expressions de la carte.
#   'defaut'  : valeur pré-remplie dans le formulaire.
#   'motif'   : (facultatif, champ texte) expression régulière que
#               la valeur doit respecter.
#   'obligatoire' : (facultatif, date) True = champ requis.
#
# Pour AJOUTER une variable : copier un bloc existant, coller,
# adapter. Pour la RETIRER : supprimer le bloc.

VARIABLES = [
    # ---- Identification de la demande ----
    # Référence INAO : forme aaaa-CNxxxx ou aaaa-CPxxxx (aaaa = l'année,
    # chaque x peut rester la lettre x ou être remplacé par un chiffre).
    # Exemples valides : 2026-CN0123, 2026-CP1234, 2025-CPxxxx.
    # Tout autre format est refusé au lancement (champ surligné + message).
    {
        'type': 'string', 'param': 'REF_INAO',
        'label': 'Référence INAO (aaaa-CNxxxx ou aaaa-CPxxxx)',
        'var': 'REF_INAO',
        'defaut': '2026-CNxxxx',
        'motif': r'^\d{4}-C[NP][0-9xX]{4}$',   # légende en tête de fichier
    },
    # Identifiant de la dénomination : 4 chiffres OU "xxxx".
    # Toute autre valeur (vide, moins de 4 chiffres, mélange de
    # chiffres et de lettres...) est refusée au lancement.
    {
        'type': 'string', 'param': 'ID_DENOM',
        'label': 'ID dénomination (4 chiffres ou xxxx)',
        'var': 'ID_DENOM',
        'defaut': 'xxxx',
        'motif': r'^(\d{4}|[xX]{4})$',   # 4 chiffres OU xxxx
    },
    # Nom du SIQO : obligatoire (le champ ne peut pas rester vide).
    {
        'type': 'string', 'param': 'NOM_SIQO',
        'label': 'Nom du SIQO', 'var': 'NOM_SIQO',
        'defaut': 'MonSIQO',
    },
    # Signe : liste déroulante. La valeur écrite dans le projet est
    # le TEXTE choisi (AOP, IGP ou STG), pas un numéro.
    {
        'type': 'enum', 'param': 'SIGNE_SIQO',
        'label': 'Signe', 'var': 'SIGNE_SIQO',
        'options': ['AOP', 'IGP', 'STG'], 'defaut': 0,
    },
    # Type de comité national : liste déroulante.
    {
        'type': 'enum', 'param': 'TYPE_CN',
        'label': 'Type de CN', 'var': 'TYPE_CN',
        'options': ['AGRO', 'VIN'], 'defaut': 0,
    },
    # Type de dépôt : liste déroulante. Si « MAE » est choisi, les
    # dates de début et de fin de consultation deviennent
    # OBLIGATOIRES (contrôle au lancement, Étape 2).
    {
        'type': 'enum', 'param': 'TYPE_DEPOT',
        'label': 'Type de dépôt', 'var': 'TYPE_DEPOT',
        'options': ['MAE', 'DF', 'PNO'], 'defaut': 0,
    },
    # ---- Dates ----
    # Laisser une date vide = la valeur actuelle de la variable dans
    # le projet est conservée (aucun changement).
    # La date du CN est OBLIGATOIRE.
    {
        'type': 'date', 'param': 'DATE_CN',
        'label': 'Date du CN', 'var': 'DATE_CN',
        'format': 'dd/MM/yyyy', 'defaut': None,
        'obligatoire': True,
    },
    # Dates de consultation : exigées au lancement si le type de
    # dépôt choisi est MAE.
    {
        'type': 'date', 'param': 'DATE_DEB_CONSULTATION',
        'label': 'Début consultation', 'var': 'DATE_DEB_CONSULTATION',
        'format': 'dd/MM/yyyy', 'defaut': None,
    },
    {
        'type': 'date', 'param': 'DATE_FIN_CONSULTATION',
        'label': 'Fin consultation', 'var': 'DATE_FIN_CONSULTATION',
        'format': 'dd/MM/yyyy', 'defaut': None,
    },
    # ---- Sources (texte long) ----
    {
        'type': 'string', 'param': 'SOURCES',
        'label': 'Sources', 'var': 'SOURCES',
        'defaut': 'INAO 2026, INSEE 2026, DGFIP 2026, '
                  'SANDRE 2017, IGN 2026',
        'multiligne': True,
    },
    # NB : les variables AOC_AGRO, AOC_VIN, IGP_AGRO, IGP_VIN (intitulés
    # complets des comités nationaux) et DATE_IGN (date des données
    # IGN, retirée du formulaire) ne figurent PAS dans le
    # formulaire : elles conservent leur valeur actuelle dans le
    # projet, sans être touchées par l'outil.
]


# ===========================================================================
# PARTIE 2 : L'ALGORITHME
# ===========================================================================
# Un "algorithme Processing" est une classe Python (un moule) qui
# hérite de QgsProcessingAlgorithm. À partir de ce moule, QGIS sait
# construire TOUT SEUL :
#   - la boîte de dialogue (un champ par paramètre déclaré),
#   - l'affichage dans la boîte à outils (nom, groupe, aide),
#   - l'exécution et le journal.
# Nous n'avons donc qu'à décrire : le formulaire (initAlgorithm),
# le travail (processAlgorithm) et quelques fonctions utilitaires.

class CalculEmprisesFormulaire(QgsProcessingAlgorithm):

    # ------------------------------------------------------------------
    # 2.1. Carte d'identité de l'outil
    # ------------------------------------------------------------------
    # Ces petites méthodes disent à QGIS comment appeler et ranger
    # l'outil. Elles ne calculent rien.

    def name(self):
        # Nom interne technique (sans espaces ni accents). Il est
        # DIFFÉRENT du libellé affiché : le renommage ci-dessous ne
        # doit pas l'entraîner, sinon les appels du type
        # processing.run("calcul_emprises_formulaire", ...) casseraient.
        return 'calcul_emprises_formulaire'

    def displayName(self):
        # Nom de l'outil dans la boîte à outils (feuille de
        # l'arborescence, sous le dossier ci-dessous).
        return 'Formulaire et calcul des emprises'

    def group(self):
        # Dossier de rangement dans la boîte à outils, sous la
        # rubrique Scripts.
        return "Génération des cartes d'aire-geo"

    def groupId(self):
        # Identifiant interne du dossier (sans espaces ni accents).
        return 'generation_cartes_aire_geo'

    def createInstance(self):
        # Permet à QGIS de créer une copie vierge de l'outil
        # (utilisé à chaque ouverture de la boîte de dialogue).
        return CalculEmprisesFormulaire()

    def flags(self):
        # Force l'exécution dans le thread principal de QGIS.
        # C'est INDISPENSABLE ici : l'outil modifie le projet
        # (variables, sauvegarde) et rafraîchit la carte, choses
        # interdites depuis un thread d'arrière-plan.
        return super().flags() | QgsProcessingAlgorithm.FlagNoThreading

    def shortHelpString(self):
        # Texte d'aide affiché dans le panneau droit de la boîte
        # de dialogue (onglet "Aide").
        return (
            "Ouvre un formulaire, instancie les variables du projet "
            "(accessibles via @nom_variable dans toute la mise en forme "
            "de la carte et les compositions Atlas), puis exécute la "
            "chaîne de calcul des emprises et écrase la couche "
            "emprise_atlas dans le GeoPackage du projet."
        )

    # ------------------------------------------------------------------
    # 2.2. Le formulaire (ce que voit l'utilisateur au lancement)
    # ------------------------------------------------------------------
    # initAlgorithm est appelée par QGIS au moment de construire la
    # boîte de dialogue. Chaque appel à self.addParameter ajoute un
    # champ. Les champs sont déclarés dans l'ordre d'affichage.

    def initAlgorithm(self, config=None):

        # ---- Couche d'entrée de la chaîne de calcul ----
        # Sélecteur de couche, pré-rempli avec COUCHE_AIREGEO si la
        # couche existe encore dans le projet (sinon, l'utilisateur
        # la choisit dans la liste déroulante).
        self.addParameter(QgsProcessingParameterVectorLayer(
            'AIREGEO', 'aire-geo (dénomination)',
            types=[QgsProcessing.TypeVectorPolygon],
            defaultValue=COUCHE_AIREGEO))

        # ---- Les champs du formulaire : un par variable ----
        # La liste VARIABLES (PARTIE 1) décrit les champs ; cette
        # boucle crée le bon type de champ pour chaque entrée.
        for v in VARIABLES:
            if v['type'] == 'number':
                # Champ numérique : entier ou décimal.
                self.addParameter(QgsProcessingParameterNumber(
                    v['param'], v['label'],
                    type=(QgsProcessingParameterNumber.Integer
                          if v.get('entier')
                          else QgsProcessingParameterNumber.Double),
                    defaultValue=v['defaut']))
            elif v['type'] == 'string':
                # Champ texte (une ou plusieurs lignes). Si un
                # 'motif' est précisé, le champ refuse les valeurs
                # qui ne le respectent pas (voir la classe
                # ParametreTexteControle en tête de fichier).
                if v.get('motif'):
                    self.addParameter(ParametreTexteControle(
                        v['param'], v['label'], motif=v['motif'],
                        defaultValue=v['defaut'],
                        multiLine=v.get('multiligne', False)))
                else:
                    self.addParameter(QgsProcessingParameterString(
                        v['param'], v['label'], defaultValue=v['defaut'],
                        multiLine=v.get('multiligne', False)))
            elif v['type'] == 'date':
                # Sélecteur de date. Facultatif par défaut ; devient
                # OBLIGATOIRE si 'obligatoire': True dans VARIABLES
                # (le lancement est refusé tant qu'il est vide).
                self.addParameter(QgsProcessingParameterDateTime(
                    v['param'], v['label'],
                    type=QgsProcessingParameterDateTime.Date,
                    optional=not v.get('obligatoire', False),
                    defaultValue=v.get('defaut')))
            elif v['type'] == 'enum':
                # Liste déroulante : QGIS renverra un NUMÉRO
                # d'option, traduit en texte plus loin
                # (voir processAlgorithm, Étape 1).
                self.addParameter(QgsProcessingParameterEnum(
                    v['param'], v['label'], options=v['options'],
                    defaultValue=v['defaut']))
            else:
                # Filet de sécurité : une entrée de VARIABLES avec un
                # 'type' mal orthographié est signalée tout de suite.
                raise ValueError('Type de variable inconnu : %s' % v['type'])

        # ---- Options d'exécution (cases à cocher) ----
        # Permet de ne mettre à jour QUE les variables (sans
        # relancer le calcul), ou d'automatiser le rechargement
        # et la sauvegarde.
        # NB : les libellés sont volontairement courts, pour que
        # le formulaire reste compact à l'écran.
        self.addParameter(QgsProcessingParameterBoolean(
            'LANCER_CALCUL', 'Relancer le calcul',
            defaultValue=True))
        self.addParameter(QgsProcessingParameterBoolean(
            'RAFRAICHIR_COUCHE',
            'Recharger la couche emprise_atlas',
            defaultValue=True))
        self.addParameter(QgsProcessingParameterBoolean(
            'SAUVER_PROJET',
            'Sauvegarder le projet',
            defaultValue=False))

    # ------------------------------------------------------------------
    # 2.3. Exécutant d'un pas de la chaîne
    # ------------------------------------------------------------------
    # Petite méthode utilitaire : elle exécute UN algorithme de la
    # chaîne et, s'il échoue, réaffiche l'erreur en précisant QUEL
    # pas a planté. Sans elle, une erreur de géométrie au pas 9
    # afficherait un message technique générique ; avec elle, le
    # journal dit par exemple :
    #   Échec du pas "RepareCom2026" (native:fixgeometries) : ...

    @staticmethod
    def _pas(nom, algo, alg_params, context, multi, outputs):
        """Exécute un algorithme enfant et signale précisément le pas
        en échec dans le journal, avec l'erreur d'origine."""
        try:
            # processing.run = "exécute l'algorithme 'algo' avec les
            # paramètres 'alg_params'". Le résultat (un dictionnaire,
            # ici rangé dans outputs[nom]) contient au minimum
            # 'OUTPUT' : la couche produite par le pas.
            outputs[nom] = processing.run(
                algo, alg_params, context=context, feedback=multi,
                is_child_algorithm=True)
        except QgsProcessingException as e:
            # Erreur "normale" d'un algorithme (données invalides,
            # couche manquante...) : on la reformule avec le nom
            # du pas, puis on stoppe l'outil.
            raise QgsProcessingException(
                u'Échec du pas "%s" (%s) : %s' % (nom, algo, str(e)))
        except Exception as e:  # erreur inattendue (contournerait le pas)
            # Erreur hors Processing (bug pur) : même principe, on
            # précise le pas pour pouvoir localiser le problème.
            raise QgsProcessingException(
                u'Erreur inattendue au pas "%s" (%s) : %r'
                % (nom, algo, e))

    # ------------------------------------------------------------------
    # 2.4. Le déroulé de l'outil
    # ------------------------------------------------------------------
    # processAlgorithm est LA méthode que QGIS appelle quand on
    # clique sur "Exécuter". "parameters" contient les valeurs
    # saisies dans le formulaire ; "feedback" permet d'écrire dans
    # le journal et la barre de progression ; "context" porte les
    # infos d'exécution (couches temporaires notamment).
    #
    # Le déroulé se lit en 5 étapes balisées :
    #   Étape 1 : lire le formulaire -> écrire les variables projet
    #   Étape 2 : vérifications avant calcul (messages d'erreur clairs)
    #   Étape 3 : la chaîne de calcul (ex-modèle, 27 pas)
    #   Étape 4 : écrasement de la couche emprise_atlas du GeoPackage
    #   Étape 5 : rechargement de la couche + sauvegarde éventuelle

    def processAlgorithm(self, parameters, context, feedback):
        projet = QgsProject.instance()

        # ------------------------------------------------------------------
        # ÉTAPE 1 : lecture du formulaire et écriture des variables projet
        # ------------------------------------------------------------------
        # Pour chaque champ déclaré dans VARIABLES, on récupère la
        # valeur saisie puis on l'enregistre comme variable du projet.
        # Une fois écrite, la variable est immédiatement lisible par
        # la carte et les compositions, via @nom_variable.
        # (type_depot mémorisera le type de dépôt choisi : il sert au
        # contrôle des dates de consultation, Étape 2.)
        type_depot = None
        for v in VARIABLES:
            if v['type'] == 'number':
                # Les nombres sont lus en entier ou en décimal.
                if v.get('entier'):
                    valeur = self.parameterAsInt(
                        parameters, v['param'], context)
                else:
                    valeur = self.parameterAsDouble(
                        parameters, v['param'], context)
            elif v['type'] == 'string':
                # Les textes sont lus tels quels.
                valeur = self.parameterAsString(
                    parameters, v['param'], context)
            elif v['type'] == 'date':
                # Les dates sont converties au format indiqué dans
                # VARIABLES (ex. dd/MM/yyyy -> 25/12/2026).
                date = self.parameterAsDateTime(
                    parameters, v['param'], context)
                if date.isValid():
                    valeur = date.toString(v.get('format', 'dd/MM/yyyy'))
                else:
                    # Champ laissé vide : on ne touche à rien, la
                    # variable garde sa valeur actuelle dans le
                    # projet. C'est un choix volontaire : une date
                    # non renseignée ne doit pas écraser l'existant.
                    feedback.pushInfo(
                        '@%s non renseignée, valeur actuelle conservée.'
                        % v['var'])
                    continue
            else:  # enum : on stocke la valeur, pas l'index
                # Les listes déroulantes renvoient un NUMÉRO
                # d'option (0, 1, 2...) : on le traduit en texte
                # avant de l'enregistrer dans le projet.
                index = self.parameterAsEnum(parameters, v['param'], context)
                valeur = v['options'][index]

            # C'est ICI que la variable du projet est écrite.
            QgsExpressionContextUtils.setProjectVariable(
                projet, v['var'], valeur)
            # Chaque écriture est confirmée dans le journal.
            feedback.pushInfo('Variable @%s = %s' % (v['var'], valeur))
            # Mémorisation du type de dépôt (contrôle de l'Étape 2).
            if v['param'] == 'TYPE_DEPOT':
                type_depot = valeur

        # L'utilisateur peut décocher "Relancer le calcul" pour ne
        # faire QUE la mise à jour des variables : on s'arrête là.
        if not self.parameterAsBoolean(parameters, 'LANCER_CALCUL', context):
            feedback.pushInfo(
                'Variables mises à jour. Calcul non relancé.')
            return {}

        # ------------------------------------------------------------------
        # ÉTAPE 2 : contrôles préalables (messages d'erreur explicites)
        # ------------------------------------------------------------------
        # On vérifie AVANT de calculer que tout est en place, pour
        # éviter des erreurs techniques incompréhensibles en plein
        # milieu de la chaîne. Chaque contrôle, s'il échoue, affiche
        # une phrase claire dans le journal et stoppe proprement.

        # Contrôle 1 : la couche aire-geo doit être choisie.
        if parameters.get('AIREGEO') is None:
            raise QgsProcessingException(
                "Sélectionnez la couche aire-geo dans le formulaire.")

        # Contrôle 2 : les trois couches de travail doivent exister
        # dans le projet, avec l'identifiant annoncé en PARTIE 1.
        # (Si une couche a été supprimée/rechargée, son identifiant
        # a changé : il faut mettre à jour la CONFIGURATION.)
        for identifiant, libelle in [
                (COUCHE_COMMUNE_2010, 'communes 2010 (IGN)'),
                (COUCHE_EMPRISE_PERSO, 'emprise personnalisée'),
                (COUCHE_COMMUNE_2026, 'communes 2026 (DGFIP)')]:
            if projet.mapLayer(identifiant) is None:
                raise QgsProcessingException(
                    u'La couche "%s" est introuvable dans le projet. '
                    u'Son identifiant a peut-être changé : mettez à jour '
                    u'la section CONFIGURATION du script (voir la '
                    u'commande Python indiquée en commentaire).'
                    % libelle)

        # Contrôle 3 : la couche des communes 2010 doit avoir une
        # SÉLECTION. Ce sont les communes à cartographier en partie ;
        # sans sélection, le calcul produirait un résultat vide.
        couche_com10 = projet.mapLayer(COUCHE_COMMUNE_2010)
        if couche_com10 is not None and \
                couche_com10.selectedFeatureCount() == 0:
            raise QgsProcessingException(
                u"Aucune commune sélectionnée sur la couche « sélectionnez "
                u"les communes à cartographier en partie ». Sélectionnez "
                u"d'abord les communes à afficher en partie, puis "
                u"relancez l'outil.")

        # Contrôle 4 : dépôt MAE -> dates de consultation obligatoires.
        # QGIS 3.28 ne peut pas afficher/masquer des champs du
        # formulaire selon le choix d'une liste déroulante : ce
        # contrôle au lancement remplace ce comportement.
        if type_depot == 'MAE':
            for param, libelle in [
                    ('DATE_DEB_CONSULTATION', 'Début de consultation'),
                    ('DATE_FIN_CONSULTATION', 'Fin de consultation')]:
                date = self.parameterAsDateTime(parameters, param, context)
                if date is None or not date.isValid():
                    raise QgsProcessingException(
                        u"Type de dépôt « MAE » : la date « %s » doit être "
                        u"renseignée (obligatoire pour un dépôt MAE)."
                        % libelle)

        # Contrôle 5 : retrouver le GeoPackage où écrire le résultat.
        chemin_gpkg = self._chemin_gpkg(feedback)

        # ------------------------------------------------------------------
        # ÉTAPE 3 : chaîne de calcul (l'ancien modèle, converti en Python)
        # ------------------------------------------------------------------
        # Cette section est la transcription, nettoyée et commentée, de
        # l'export Python du modèle "calcul des emprises". Le principe :
        #
        #   - la chaîne comporte 26 PAS, exécutés dans l'ordre ;
        #   - chaque pas produit une COUCHE TEMPORAIRE (disparaît à la
        #     fermeture de QGIS) rangée dans le dictionnaire "outputs" :
        #     outputs['NomDuPas']['OUTPUT'] ;
        #   - le pas suivant la reprend comme entrée 'INPUT' (on
        #     "branche" les algos les uns aux autres, comme dans le
        #     modeleur) ;
        #   - chaque 'native:xxx' est un algorithme de la boîte à
        #     outils (dissolve, clip, fieldcalculator...) : ce sont
        #     exactement les mêmes outils que ceux que l'on clique
        #     dans l'interface ;
        #   - avant chaque pas, deux lignes répétitives mettent à
        #     jour la barre de progression (multi.setCurrentStep) et
        #     vérifient si l'utilisateur a cliqué sur "Annuler".
        #
        # Deux points d'attache à préserver si vous retouchez :
        #   1) l'ENTRÉE du premier pas : parameters['AIREGEO'] ;
        #   2) le dernier pas doit s'appeler 'Mini_vue' (son résultat
        #      est repris à l'ÉTAPE 4 pour écraser le GeoPackage).
        #
        # Si le nombre de pas change, penser à :
        #   - corriger le compteur de QgsProcessingMultiStepFeedback :
        #     la barre de progression compte 27 crans, le dernier
        #     (setCurrentStep(26)) clôturant la chaîne, structure
        #     héritée de l'export d'origine du modèle ;
        #   - renuméroter les multi.setCurrentStep(n) en suivant.
        #
        multi = QgsProcessingMultiStepFeedback(27, feedback)
        outputs = {}

        # --- PAS 1/26 : Regrouper -------------------------------------------
        # "dissolve" : fusionne toutes les formes de l'aire-geo en
        # une seule (utile si le périmètre est composé de plusieurs
        # morceaux : Îles, enclaves...).
        self._pas('Regrouper', 'native:dissolve', {
            'FIELD': [''],
            'INPUT': parameters['AIREGEO'],
            'SEPARATE_DISJOINT': False,
            'OUTPUT': QgsProcessing.TEMPORARY_OUTPUT,
        }, context, multi, outputs)

        multi.setCurrentStep(1)
        if multi.isCanceled():
            return {}

        # --- PAS 2/26 : Extraire commune 2010 --------------------------------
        # Copie dans une couche temporaire les communes 2010
        # SÉLECTIONNÉES au préalable (celles à cartographier en
        # partie).
        self._pas('ExtraireCommune2010', 'native:saveselectedfeatures', {
            'INPUT': COUCHE_COMMUNE_2010,
            'OUTPUT': QgsProcessing.TEMPORARY_OUTPUT,
        }, context, multi, outputs)

        multi.setCurrentStep(2)
        if multi.isCanceled():
            return {}

        # --- PAS 3/26 : Extraire par expression ------------------------------
        # Copie les emprises personnalisées (l'expression 'true'
        # signifie "toutes", sans filtre).
        self._pas('ExtraireParExpression', 'native:extractbyexpression', {
            'EXPRESSION': 'true',
            'INPUT': COUCHE_EMPRISE_PERSO,
            'OUTPUT': QgsProcessing.TEMPORARY_OUTPUT,
        }, context, multi, outputs)

        multi.setCurrentStep(3)
        if multi.isCanceled():
            return {}

        # --- PAS 4/26 : Réparer les géométries (communes 2010) ---------------
        # Corrige les formes invalides (auto-intersections, sommets
        # en double...) qui feraient échouer les pas suivants.
        self._pas('RpareGeomCom2010', 'native:fixgeometries', {
            'INPUT': outputs['ExtraireCommune2010']['OUTPUT'],
            'METHOD': 0,  # Ligne de travail
            'OUTPUT': QgsProcessing.TEMPORARY_OUTPUT,
        }, context, multi, outputs)

        multi.setCurrentStep(4)
        if multi.isCanceled():
            return {}

        # --- PAS 5/26 : Aire communes 2010 ------------------------------------
        # Ajoute une colonne "airecom10" : la superficie de chaque
        # commune en hectares ($area est en m2, on divise par 10 000).
        self._pas('AireCom2010', 'native:fieldcalculator', {
            'FIELD_LENGTH': 0,
            'FIELD_NAME': 'airecom10',
            'FIELD_PRECISION': 0,
            'FIELD_TYPE': 1,  # Entier (32bit)
            'FORMULA': '$area/10000',
            'INPUT': outputs['RpareGeomCom2010']['OUTPUT'],
            'OUTPUT': QgsProcessing.TEMPORARY_OUTPUT,
        }, context, multi, outputs)

        multi.setCurrentStep(5)
        if multi.isCanceled():
            return {}

        # --- PAS 6/26 : Point dans la surface ---------------------------------
        # Calcule un point représentatif à l'intérieur de chaque
        # commune 2010 (servira à repérer la commune 2026 qui la
        # recouvre).
        self._pas('PointDansLaSurface', 'native:pointonsurface', {
            'ALL_PARTS': False,
            'INPUT': outputs['RpareGeomCom2010']['OUTPUT'],
            'OUTPUT': QgsProcessing.TEMPORARY_OUTPUT,
        }, context, multi, outputs)

        multi.setCurrentStep(6)
        if multi.isCanceled():
            return {}

        # --- PAS 7/26 : Sélection par localisation -----------------------------
        # Sélectionne, dans les communes 2026, celles qui CONTIENNENT
        # un des points calculés au pas 6 (relation spatiale
        # "intersecte").
        self._pas('SlectionParLocalisation', 'native:selectbylocation', {
            'INPUT': COUCHE_COMMUNE_2026,
            'INTERSECT': outputs['PointDansLaSurface']['OUTPUT'],
            'METHOD': 0,  # Créer une nouvelle sélection
            'PREDICATE': [0],  # intersecte
        }, context, multi, outputs)

        multi.setCurrentStep(7)
        if multi.isCanceled():
            return {}

        # --- PAS 8/26 : Extraire les communes 2026 ------------------------------
        # Copie la sélection dans une couche temporaire.
        self._pas('ExtraireLesCommunes2026', 'native:saveselectedfeatures', {
            'INPUT': COUCHE_COMMUNE_2026,
            'OUTPUT': QgsProcessing.TEMPORARY_OUTPUT,
        }, context, multi, outputs)

        # Nettoyage : on retire la sélection laissée sur la couche
        # des communes 2026 (l'extraction a déjà été faite ci-dessus,
        # il ne faut pas la laisser visible à l'écran).
        couche_com26 = projet.mapLayer(COUCHE_COMMUNE_2026)
        if couche_com26:
            couche_com26.removeSelection()

        multi.setCurrentStep(8)
        if multi.isCanceled():
            return {}

        # --- PAS 9/26 : Réparer les géométries (communes 2026) ----------------
        self._pas('RepareCom2026', 'native:fixgeometries', {
            'INPUT': outputs['ExtraireLesCommunes2026']['OUTPUT'],
            'METHOD': 0,  # Ligne de travail
            'OUTPUT': QgsProcessing.TEMPORARY_OUTPUT,
        }, context, multi, outputs)

        multi.setCurrentStep(9)
        if multi.isCanceled():
            return {}

        # --- PAS 10/26 : Aire communes 2026 -------------------------------------
        # Superficie de chaque commune 2026 en hectares.
        self._pas('AireCom2026', 'native:fieldcalculator', {
            'FIELD_LENGTH': 0,
            'FIELD_NAME': 'airecom26',
            'FIELD_PRECISION': 0,
            'FIELD_TYPE': 1,  # Entier (32bit)
            'FORMULA': '$area/10000',
            'INPUT': outputs['RepareCom2026']['OUTPUT'],
            'OUTPUT': QgsProcessing.TEMPORARY_OUTPUT,
        }, context, multi, outputs)

        multi.setCurrentStep(10)
        if multi.isCanceled():
            return {}

        # --- PAS 11/26 : xmin des communes 2026 -----------------------------------
        # Coordonnée X minimale de chaque commune 2026 (bord ouest).
        self._pas('Xmin_com26', 'native:fieldcalculator', {
            'FIELD_LENGTH': 0,
            'FIELD_NAME': 'xmin_com26',
            'FIELD_PRECISION': 0,
            'FIELD_TYPE': 1,  # Entier (32bit)
            'FORMULA': 'x_min($geometry)',
            'INPUT': outputs['AireCom2026']['OUTPUT'],
            'OUTPUT': QgsProcessing.TEMPORARY_OUTPUT,
        }, context, multi, outputs)

        multi.setCurrentStep(11)
        if multi.isCanceled():
            return {}

        # --- PAS 12/26 : xmax des communes 2026 -----------------------------------
        # Coordonnée X maximale (bord est). Les pas s'enchaînent
        # couche après couche : chacun reprend la sortie du précédent.
        self._pas('Xmax_com26', 'native:fieldcalculator', {
            'FIELD_LENGTH': 0,
            'FIELD_NAME': 'xmax_com26',
            'FIELD_PRECISION': 0,
            'FIELD_TYPE': 1,  # Entier (32bit)
            'FORMULA': ' x_max($geometry)',
            'INPUT': outputs['Xmin_com26']['OUTPUT'],
            'OUTPUT': QgsProcessing.TEMPORARY_OUTPUT,
        }, context, multi, outputs)

        multi.setCurrentStep(12)
        if multi.isCanceled():
            return {}

        # --- PAS 13/26 : ymin des communes 2026 -----------------------------------
        # Coordonnée Y minimale (bord sud).
        self._pas('Ymin_com26', 'native:fieldcalculator', {
            'FIELD_LENGTH': 0,
            'FIELD_NAME': 'ymin_com26',
            'FIELD_PRECISION': 0,
            'FIELD_TYPE': 1,  # Entier (32bit)
            'FORMULA': 'y_min($geometry)',
            'INPUT': outputs['Xmax_com26']['OUTPUT'],
            'OUTPUT': QgsProcessing.TEMPORARY_OUTPUT,
        }, context, multi, outputs)

        multi.setCurrentStep(13)
        if multi.isCanceled():
            return {}

        # --- PAS 14/26 : ymax des communes 2026 -----------------------------------
        # Coordonnée Y maximale (bord nord).
        self._pas('Ymax_com26', 'native:fieldcalculator', {
            'FIELD_LENGTH': 0,
            'FIELD_NAME': 'ymax_com26',
            'FIELD_PRECISION': 0,
            'FIELD_TYPE': 1,  # Entier (32bit)
            'FORMULA': ' y_max($geometry)',
            'INPUT': outputs['Ymin_com26']['OUTPUT'],
            'OUTPUT': QgsProcessing.TEMPORARY_OUTPUT,
        }, context, multi, outputs)

        multi.setCurrentStep(14)
        if multi.isCanceled():
            return {}

        # --- PAS 15/26 : Joindre les attributs par localisation -------------------
        # Rapproche chaque commune 2010 de la commune 2026 qui la
        # recouvre le plus (jointure spatiale) : les infos de 2026
        # (nom, insee, aire, coordonnées) sont ajoutées à côté de
        # celles de 2010, avec un préfixe "_". Les communes sans
        # correspondance sont écartées (DISCARD_NONMATCHING).
        self._pas('JoindreLesAttributsParLocalisation',
                  'native:joinattributesbylocation', {
            'DISCARD_NONMATCHING': True,
            'INPUT': outputs['AireCom2010']['OUTPUT'],
            'JOIN': outputs['Ymax_com26']['OUTPUT'],
            'JOIN_FIELDS': [''],
            'METHOD': 2,  # Plus grand chevauchement (un à un)
            'PREDICATE': [0],  # intersecte
            'PREFIX': '_',
            'OUTPUT': QgsProcessing.TEMPORARY_OUTPUT,
        }, context, multi, outputs)

        multi.setCurrentStep(15)
        if multi.isCanceled():
            return {}

        # --- PAS 16/26 : Couper ------------------------------------------------------
        # Découpe les communes jointes avec le périmètre de
        # l'aire-geo (issu du pas 1) : on ne garde que la partie
        # située DANS l'aire géographique.
        self._pas('Couper', 'native:clip', {
            'INPUT': outputs['JoindreLesAttributsParLocalisation']['OUTPUT'],
            'OVERLAY': outputs['Regrouper']['OUTPUT'],
            'OUTPUT': QgsProcessing.TEMPORARY_OUTPUT,
        }, context, multi, outputs)

        multi.setCurrentStep(16)
        if multi.isCanceled():
            return {}

        # --- PAS 17/26 : Fusionner des couches vecteur --------------------------------
        # Empile le résultat du pas 16 et les emprises
        # personnalisées (pas 3) dans une couche unique.
        self._pas('FusionnerDesCouchesVecteur', 'native:mergevectorlayers', {
            'CRS': None,
            'LAYERS': [outputs['Couper']['OUTPUT'],
                       outputs['ExtraireParExpression']['OUTPUT']],
            'OUTPUT': QgsProcessing.TEMPORARY_OUTPUT,
        }, context, multi, outputs)

        multi.setCurrentStep(17)
        if multi.isCanceled():
            return {}

        # --- PAS 18/26 : Refactoriser les champs ---------------------------------------
        # Grand ménage des colonnes : on garde et renomme ce qui est
        # utile pour la carte. Chaque ligne de FIELDS_MAPPING fait :
        #   'expression' -> calculé depuis les colonnes existantes
        #   'name'       -> nouveau nom de colonne
        #   'type'       -> type de données (10 = texte, 2 = entier...)
        #   'length'     -> longueur maximale du texte
        self._pas('RefactoriserLesChamps', 'native:refactorfields', {
            'FIELDS_MAPPING': [
                {'expression': 'upper("_nom")', 'length': 254,
                 'name': 'new_nomcom', 'precision': 0,
                 'sub_type': 0, 'type': 10, 'type_name': 'text'},
                {'expression': 'upper("nom_comm")', 'length': 254,
                 'name': 'old_nomcom', 'precision': 0,
                 'sub_type': 0, 'type': 10, 'type_name': 'text'},
                {'expression': '"_id"', 'length': 5,
                 'name': 'new_insee', 'precision': 0,
                 'sub_type': 0, 'type': 10, 'type_name': 'text'},
                {'expression': '"insee_comm"', 'length': 5,
                 'name': 'old_insee', 'precision': 0,
                 'sub_type': 0, 'type': 10, 'type_name': 'text'},
                {'expression': 'airecom10', 'length': 0,
                 'name': 'airecom10', 'precision': 0,
                 'sub_type': 0, 'type': 2, 'type_name': 'integer'},
                {'expression': '_airecom26', 'length': 0,
                 'name': 'airecom26', 'precision': 0,
                 'sub_type': 0, 'type': 2, 'type_name': 'integer'},
                {'expression': '_xmin_com26', 'length': 0,
                 'name': 'xmin_com26', 'precision': 0,
                 'sub_type': 0, 'type': 0, 'type_name': ''},
                {'expression': '_xmax_com26', 'length': 0,
                 'name': 'xmax_com26', 'precision': 0,
                 'sub_type': 0, 'type': 0, 'type_name': ''},
                {'expression': '_ymin_com26', 'length': 0,
                 'name': 'ymin_com26', 'precision': 0,
                 'sub_type': 0, 'type': 0, 'type_name': ''},
                {'expression': '_ymax_com26', 'length': 0,
                 'name': 'ymax_com26', 'precision': 0,
                 'sub_type': 0, 'type': 0, 'type_name': ''},
            ],
            'INPUT': outputs['FusionnerDesCouchesVecteur']['OUTPUT'],
            'OUTPUT': QgsProcessing.TEMPORARY_OUTPUT,
        }, context, multi, outputs)

        multi.setCurrentStep(18)
        if multi.isCanceled():
            return {}

        # --- PAS 19/26 : xmin de l'emprise -----------------------------------------------
        # Coordonnée X minimale de CHAQUE emprise finale (bord ouest).
        self._pas('Xmin', 'native:fieldcalculator', {
            'FIELD_LENGTH': 0,
            'FIELD_NAME': 'xmin',
            'FIELD_PRECISION': 0,
            'FIELD_TYPE': 1,  # Entier (32bit)
            'FORMULA': 'x_min($geometry)',
            'INPUT': outputs['RefactoriserLesChamps']['OUTPUT'],
            'OUTPUT': QgsProcessing.TEMPORARY_OUTPUT,
        }, context, multi, outputs)

        multi.setCurrentStep(19)
        if multi.isCanceled():
            return {}

        # --- PAS 20/26 : xmax de l'emprise -----------------------------------------------
        self._pas('Xmax', 'native:fieldcalculator', {
            'FIELD_LENGTH': 0,
            'FIELD_NAME': 'xmax',
            'FIELD_PRECISION': 0,
            'FIELD_TYPE': 1,  # Entier (32bit)
            'FORMULA': ' x_max($geometry)',
            'INPUT': outputs['Xmin']['OUTPUT'],
            'OUTPUT': QgsProcessing.TEMPORARY_OUTPUT,
        }, context, multi, outputs)

        multi.setCurrentStep(20)
        if multi.isCanceled():
            return {}

        # --- PAS 21/26 : ymin de l'emprise -----------------------------------------------
        self._pas('Ymin', 'native:fieldcalculator', {
            'FIELD_LENGTH': 0,
            'FIELD_NAME': 'ymin',
            'FIELD_PRECISION': 0,
            'FIELD_TYPE': 1,  # Entier (32bit)
            'FORMULA': 'y_min($geometry)',
            'INPUT': outputs['Xmax']['OUTPUT'],
            'OUTPUT': QgsProcessing.TEMPORARY_OUTPUT,
        }, context, multi, outputs)

        multi.setCurrentStep(21)
        if multi.isCanceled():
            return {}

        # --- PAS 22/26 : ymax de l'emprise -----------------------------------------------
        # À ce stade, chaque emprise connaît les limites de sa
        # propre rectangle englobant (xmin, xmax, ymin, ymax).
        self._pas('Ymax', 'native:fieldcalculator', {
            'FIELD_LENGTH': 0,
            'FIELD_NAME': 'ymax',
            'FIELD_PRECISION': 0,
            'FIELD_TYPE': 1,  # Entier (32bit)
            'FORMULA': ' y_max($geometry)',
            'INPUT': outputs['Ymin']['OUTPUT'],
            'OUTPUT': QgsProcessing.TEMPORARY_OUTPUT,
        }, context, multi, outputs)

        multi.setCurrentStep(22)
        if multi.isCanceled():
            return {}

        # --- PAS 23/26 : échelle ------------------------------------------------------------
        # Calcule l'échelle (colonne "scale") à laquelle afficher
        # l'emprise pour qu'elle tienne dans le cadre de la carte
        # (200 unités de largeur/hauteur disponibles, marge de 5 %).
        self._pas('Scale', 'native:fieldcalculator', {
            'FIELD_LENGTH': 0,
            'FIELD_NAME': 'scale',
            'FIELD_PRECISION': 0,
            'FIELD_TYPE': 1,  # Entier (32bit)
            'FORMULA': '1/min(200/(xmax-xmin),200/(ymax-ymin))*1000*1.05',
            'INPUT': outputs['Ymax']['OUTPUT'],
            'OUTPUT': QgsProcessing.TEMPORARY_OUTPUT,
        }, context, multi, outputs)

        multi.setCurrentStep(23)
        if multi.isCanceled():
            return {}

        # --- PAS 24/26 : fusion ---------------------------------------------------------------
        # Drapeau "fusion" : 1 si la commune 2010 et la commune 2026
        # diffèrent de plus de 10 % en superficie (sinon 0). Sert à
        # repérer les communes dont le périmètre a fusionné avec le
        # voisin entre les deux millésimes.
        self._pas('Fusion', 'native:fieldcalculator', {
            'FIELD_LENGTH': 0,
            'FIELD_NAME': 'fusion',
            'FIELD_PRECISION': 0,
            'FIELD_TYPE': 1,  # Entier (32bit)
            'FORMULA': (' CASE\n'
                        ' WHEN min("airecom26","airecom10")/'
                        'max("airecom26","airecom10") < 0.9\n'
                        ' THEN 1\n'
                        ' ELSE 0\n'
                        ' END\n'),
            'INPUT': outputs['Scale']['OUTPUT'],
            'OUTPUT': QgsProcessing.TEMPORARY_OUTPUT,
        }, context, multi, outputs)

        multi.setCurrentStep(24)
        if multi.isCanceled():
            return {}

        # --- PAS 25/26 : partie -----------------------------------------------------------------
        # Drapeau "partie" : 1 si l'emprise ne couvre qu'une partie
        # de la commune 2026 (l'emprise et la commune diffèrent de
        # plus de 10 %), sinon 0. Ce sont les communes "en partie".
        self._pas('Partie', 'native:fieldcalculator', {
            'FIELD_LENGTH': 0,
            'FIELD_NAME': 'partie',
            'FIELD_PRECISION': 0,
            'FIELD_TYPE': 1,  # Entier (32bit)
            'FORMULA': ('(min($area/10000,"airecom26")/'
                        'max($area/10000,"airecom26"))<0.9 \n'),
            'INPUT': outputs['Fusion']['OUTPUT'],
            'OUTPUT': QgsProcessing.TEMPORARY_OUTPUT,
        }, context, multi, outputs)

        multi.setCurrentStep(25)
        if multi.isCanceled():
            return {}

        # --- PAS 26/26 : Mini_vue ----------------------------------------------------------------
        # Drapeau "mini_vue" : 1 = l'emprise doit apparaître en vue
        # principale, 0 = elle ne sert qu'en vue de situation.
        # C'est cette colonne que filtre la couche emprise_atlas du
        # projet ("mini_vue" = 1).
        #
        # NB : dans l'export d'origine du modèle, ce pas contenait
        # une clé 'OUTPUT' en double (tentative d'écriture directe
        # dans le GPKG, écrasée par TEMPORARY_OUTPUT) : le résultat
        # était perdu. Ici : sortie temporaire, puis écrasement
        # explicite de la couche du GPKG à l'ÉTAPE 4.
        self._pas('Mini_vue', 'native:fieldcalculator', {
            'FIELD_LENGTH': 0,
            'FIELD_NAME': 'mini_vue',
            'FIELD_PRECISION': 0,
            'FIELD_TYPE': 1,  # Entier (32bit)
            'FORMULA': ('CASE\n'
                        'WHEN "partie" = 1 or "new_insee" is null '
                        'then 1 \n'
                        'ELSE 0\n'
                        'END'),
            'INPUT': outputs['Partie']['OUTPUT'],
            'OUTPUT': QgsProcessing.TEMPORARY_OUTPUT,
        }, context, multi, outputs)

        multi.setCurrentStep(26)
        if multi.isCanceled():
            return {}

        # ------------------------------------------------------------------
        # ÉTAPE 4 : écrasement de la couche emprise_atlas du GeoPackage
        # ------------------------------------------------------------------
        # La chaîne est terminée : son résultat final (outputs
        # ['Mini_vue'], une couche temporaire) remplace la couche
        # "emprise_atlas" DANS le GeoPackage. La couche temporaire
        # disparaîtra à la fermeture de QGIS ; le GeoPackage, lui,
        # gardera le résultat.
        self._ecraser_couche_gpkg(
            chemin_gpkg, outputs['Mini_vue']['OUTPUT'], context, feedback)

        # ------------------------------------------------------------------
        # ÉTAPE 5 : rafraîchissement et sauvegarde éventuels
        # ------------------------------------------------------------------
        # La couche emprise_atlas du projet pointe toujours vers le
        # GeoPackage : il suffit de la RECHARGER pour qu'elle montre
        # les nouvelles données (sinon l'écran afficherait encore
        # l'ancien contenu).
        if self.parameterAsBoolean(parameters, 'RAFRAICHIR_COUCHE', context):
            self._rafraichir_couche(projet, chemin_gpkg, feedback)

        # Sauvegarde optionnelle du projet dans le GeoPackage
        # (décochée par défaut : QGIS propose déjà Ctrl+S).
        if self.parameterAsBoolean(parameters, 'SAUVER_PROJET', context):
            if projet.write():
                feedback.pushInfo('Projet sauvegardé.')
            else:
                feedback.pushWarning(
                    'Échec de la sauvegarde du projet dans le GeoPackage.')

        # Message final : s'il apparaît dans le journal, tout a marché.
        feedback.pushInfo('Terminé.')
        return {}

    # ---------------------------------------------------------------------
    # 2.5. Fonctions utilitaires
    # ---------------------------------------------------------------------

    @staticmethod
    def _chemin_gpkg(feedback):
        """Trouve le chemin du GeoPackage : CHEMIN_GPKG forcé, sinon
        le fichier du projet s'il est enregistré dans un .gpkg, sinon
        la source de la couche emprise_atlas du projet."""
        # Stratégie 1 : le chemin a été forcé dans la CONFIGURATION.
        if CHEMIN_GPKG:
            if not os.path.exists(CHEMIN_GPKG):
                raise QgsProcessingException(
                    'GeoPackage introuvable : %s' % CHEMIN_GPKG)
            return CHEMIN_GPKG

        projet = QgsProject.instance()

        # Stratégie 2 : le projet est-il enregistré DANS un .gpkg ?
        # (QGIS permet de ranger le projet et les données dans un
        # même fichier GeoPackage. Le '|layername=' éventuel est
        # retiré : on ne garde que le chemin du fichier.)
        fichier = (projet.fileName() or '').split('|')[0]
        if fichier.lower().endswith('.gpkg') and os.path.exists(fichier):
            feedback.pushInfo('GeoPackage détecté depuis le projet : %s'
                              % fichier)
            return fichier

        # Stratégie 3 : on inspecte toutes les couches du projet et
        # on repère celle qui vient de la couche emprise_atlas d'un
        # .gpkg. C'est cette stratégie qui fonctionne quand le
        # projet est enregistré en .qgs à côté du GeoPackage.
        cible = 'layername=%s' % NOM_COUCHE_GPKG
        for couche in list(projet.mapLayers().values()):
            uri = couche.dataProvider().dataSourceUri()
            if cible in uri.lower():
                chemin = uri.split('|')[0]
                if os.path.exists(chemin):
                    feedback.pushInfo(
                        'GeoPackage détecté depuis la couche %s : %s'
                        % (NOM_COUCHE_GPKG, chemin))
                    return chemin

        # Rien trouvé : on explique quoi faire plutôt que d'afficher
        # une erreur technique obscure.
        raise QgsProcessingException(
            "Impossible de trouver le GeoPackage automatiquement : "
            "le projet n'est pas enregistré dans un .gpkg et aucune "
            "couche du projet ne pointe vers '%s'. Renseignez "
            "CHEMIN_GPKG en tête de script." % NOM_COUCHE_GPKG)

    @staticmethod
    def _ecraser_couche_gpkg(chemin_gpkg, chemin_source, context, feedback):
        """Écrase la couche NOM_COUCHE_GPKG du GeoPackage avec le
        résultat de la chaîne de calcul."""
        # Sécurité : le GeoPackage doit exister.
        if not os.path.exists(chemin_gpkg):
            raise QgsProcessingException(
                'GeoPackage introuvable : %s' % chemin_gpkg)

        # Le résultat de la chaîne est une couche temporaire
        # référencée par son IDENTIFIANT dans le contexte Processing
        # (pas un simple chemin de fichier) : on la résout via le
        # contexte, avec repli sur une lecture directe du chemin.
        couche = QgsProcessingUtils.mapLayerFromString(
            chemin_source, context)
        if couche is None:
            couche = QgsVectorLayer(
                chemin_source, 'emprises_calculees', 'ogr')
        if not couche or not couche.isValid():
            raise QgsProcessingException(
                "Impossible de lire le résultat du calcul : %s"
                % chemin_source)

        # Préparation de l'écriture : on demande au pilote GPKG de
        # REMPLACER la couche existante (CreateOrOverwriteLayer) au
        # lieu de tout le fichier (les autres couches du GeoPackage
        # ne sont pas touchées).
        options = QgsVectorFileWriter.SaveVectorOptions()
        options.driverName = 'GPKG'
        options.layerName = NOM_COUCHE_GPKG
        options.actionOnExistingFile = \
            QgsVectorFileWriter.CreateOrOverwriteLayer

        # Écriture effective. Selon la version de QGIS,
        # writeAsVectorFormatV3 renvoie un tuple de 2, 3 ou 4
        # valeurs (code d'erreur, message d'erreur, nouveau nom de
        # fichier, nouvelle couche). Dans tous les cas, la PREMIÈRE
        # valeur est le code d'erreur et la deuxième le message :
        # on lit donc par position, sans jamais déballer le tuple
        # en nombre fixe de variables (c'est ce qui faisait planter
        # les premières versions du script).
        retour = QgsVectorFileWriter.writeAsVectorFormatV3(
            couche, chemin_gpkg,
            QgsProject.instance().transformContext(), options)
        if isinstance(retour, (tuple, list)):
            erreur = retour[0]
            message = retour[1] if len(retour) > 1 else u''
        else:
            erreur, message = retour, u''
        if erreur != QgsVectorFileWriter.NoError:
            raise QgsProcessingException(
                "Erreur d'écriture dans le GeoPackage (%s) : %s"
                % (erreur, message))
        # Confirmation dans le journal : c'est le premier des trois
        # messages attendus en cas de succès.
        feedback.pushInfo(
            'Couche "%s" écrasée dans le GeoPackage.' % NOM_COUCHE_GPKG)

    @staticmethod
    def _rafraichir_couche(projet, chemin_gpkg, feedback):
        """Recharge les couches du projet pointant vers la couche écrasée."""
        # On parcourt toutes les couches du projet et on repère
        # celles dont la source pointe vers le GeoPackage ET la
        # couche emprise_atlas. (Les comparaisons se font en
        # minuscules avec des '/' pour être insensibles aux
        # différences d'écriture des chemins Windows.)
        gpkg_norm = os.path.abspath(chemin_gpkg).replace('\\', '/').lower()
        cible = 'layername=%s' % NOM_COUCHE_GPKG
        nb = 0
        for couche in list(projet.mapLayers().values()):
            if not isinstance(couche, QgsVectorLayer):
                continue
            uri = couche.dataProvider().dataSourceUri()
            uri_norm = uri.replace('\\', '/').lower()
            if gpkg_norm in uri_norm and cible in uri_norm:
                # reloadData() relit le contenu du GeoPackage :
                # la couche du projet affiche immédiatement le
                # nouveau résultat, filtre d'affichage conservé.
                couche.dataProvider().reloadData()
                couche.triggerRepaint()   # redessine la carte
                nb += 1
                # NB : reloadData suppose que la structure des champs est
                # inchangée. Si l'écrasement modifie les champs, il faut
                # retirer puis réajouter la couche au projet.
        if nb:
            feedback.pushInfo(
                '%d couche(s) emprise_atlas rechargée(s) dans le projet.'
                % nb)
        else:
            feedback.pushInfo(
                'Aucune couche du projet ne pointe vers "%s" : '
                'ajoutez-la au projet si besoin.' % NOM_COUCHE_GPKG)

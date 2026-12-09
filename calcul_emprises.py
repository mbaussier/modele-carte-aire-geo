# -*- coding: utf-8 -*-
"""
Calcul des emprises (point d'entrée unique)
===========================================

Enchaîne : formulaire -> variables du projet -> chaîne de calcul
(intégrée, ex-modele "calcul des emprises") -> écrasement de la couche
"emprise_atlas" dans le GeoPackage -> rafraîchissement de la carte.

Le chemin du GeoPackage est détecté automatiquement : soit le projet
est enregistré dans le .gpkg, soit la couche emprise_atlas du projet
pointe vers lui (voir _chemin_gpkg). Forcer un chemin : renseigner
CHEMIN_GPKG dans la section CONFIGURATION.

Installation : enregistrer ce fichier dans le dossier des scripts
Processing du profil, puis relancer QGIS.

  Windows : %AppData%\\QGIS\\QGIS3\\profiles\\default\\processing\\scripts\\
  Linux   : ~/.local/share/QGIS/QGIS3/profiles/default/processing/scripts/

L'outil apparaît dans la boîte à outils, sous Scripts > Emprises >
"Calcul des emprises".

IMPORTANT : la chaîne de calcul ci-dessous est une copie de l'export
Python du modele "calcul des emprises". Si vous modifiez le modele
dans le modeleur, pensez a répercuter les changements ici.

En cas d'échec, le pas fautif et le message d'erreur sont visibles
dans l'onglet "Journal" de la boîte de dialogue, ainsi que dans le
panneau Messages (Vue > Panneaux > Messages, onglet Processing).
"""

import os

from qgis.core import (
    QgsProcessing,
    QgsProcessingAlgorithm,
    QgsProcessingException,
    QgsProcessingMultiStepFeedback,
    QgsProcessingParameterNumber,
    QgsProcessingParameterString,
    QgsProcessingParameterEnum,
    QgsProcessingParameterBoolean,
    QgsProcessingParameterDateTime,
    QgsProcessingParameterVectorLayer,
    QgsProject,
    QgsExpressionContextUtils,
    QgsProcessingUtils,
    QgsVectorLayer,
    QgsVectorFileWriter,
)
from qgis import processing


# =============================================================================
# 1. CONFIGURATION
# =============================================================================

# Chemin du GeoPackage (données + projet).
# None = détection automatique. Renseignez-le uniquement si la
# détection échoue.
CHEMIN_GPKG = None

# Nom de la couche "emprise_atlas" à écraser dans le GeoPackage
# (dans le projet : modeleRGEO.gpkg, filtre d'affichage "mini_vue" = 1,
# conservé après écrasement et rechargement).
NOM_COUCHE_GPKG = 'emprise_atlas'

# Identifiant de la couche aire-geo, qui pré-remplit le formulaire.
# Dans le projet : couche "AIRE-GEOGRAPHIQUE" (modeleRGEO.gpkg, AOC).
COUCHE_AIREGEO = (
    'Couche_regroup_e_e93aca3e_7a41_4c12_af79_bd81ea620e32')

# Identifiants des couches du projet utilisées par la chaîne de calcul.
# Dans le projet :
#   - communes 2010 : "sélectionnez les communes à cartographier
#     en partie" (PostgreSQL, ign_bdcarto_commune_2010)
#   - emprise personnalisée : "ajoutez des emprises personnalisées"
#     (modeleRGEO.gpkg)
#   - communes 2026 : "communes 2026" (PostgreSQL, dgfip_commune_2026)
# ATTENTION : un identifiant change si la couche est supprimée puis
# rechargée dans le projet. Pour retrouver l'identifiant courant, tapez
# dans la console Python :
#   for lid, c in QgsProject.instance().mapLayers().items():
#       print(c.name(), '=>', lid)
COUCHE_COMMUNE_2010 = (
    'ign_bdcarto_commune_2010_b5d2fa06_0b8a_4ef2_88b7_cea138eece31')
COUCHE_EMPRISE_PERSO = (
    'emprise_personnalise_53afdf66_ee7f_4c9d_b775_7e1242973288')
COUCHE_COMMUNE_2026 = (
    'dgfip_commune_2026_a52409ec_0233_4e0b_b260_4a358f882b8e')

# Liste des variables de projet instanciées par le formulaire.
# Chaque entrée génère :
#   - un champ dans la boîte de dialogue (paramètre Processing),
#   - une variable de projet accessible partout via @nom_variable
#     (mise en forme définie par données, étiquettes, compositions
#     Atlas, expressions...).
#
# Types disponibles :
#   'number' : champ numérique ('entier': True pour un entier)
#   'string' : champ texte ('multiligne': True pour un texte long)
#   'date'   : sélecteur de date, facultatif (vide = variable
#              actuelle du projet conservée)
#   'enum'   : liste déroulante ('options' obligatoire)
VARIABLES = [
    # ---- Identification de la demande ----
    {
        'type': 'string', 'param': 'REF_INAO',
        'label': 'Référence INAO', 'var': 'REF_INAO',
        'defaut': '2026-CNxxx',
    },
    {
        'type': 'string', 'param': 'ID_DENOM',
        'label': 'Identifiant de la dénomination', 'var': 'ID_DENOM',
        'defaut': '1234',
    },
    {
        'type': 'string', 'param': 'NOM_SIQO',
        'label': 'Nom du SIQO', 'var': 'NOM_SIQO',
        'defaut': 'MonSIQO',
    },
    {
        'type': 'string', 'param': 'SIGNE_SIQO',
        'label': 'Signe (AOP, IGP...)', 'var': 'SIGNE_SIQO',
        'defaut': 'AOP',
        # Pour restreindre le choix à une liste déroulante, remplacez
        # par : 'type': 'enum', 'options': ['AOP', 'IGP'], 'defaut': 0,
    },
    {
        'type': 'string', 'param': 'TYPE_CN',
        'label': 'Type de CN (AGRO, VIN...)', 'var': 'TYPE_CN',
        'defaut': 'AGRO',
        # Liste déroulante possible :
        # 'type': 'enum', 'options': ['AGRO', 'VIN'], 'defaut': 0,
    },
    {
        'type': 'string', 'param': 'TYPE_DEPOT',
        'label': 'Type de dépôt', 'var': 'TYPE_DEPOT',
        'defaut': 'MAE',
    },
    # ---- Dates ----
    {
        'type': 'date', 'param': 'DATE_CN',
        'label': 'Date du CN', 'var': 'DATE_CN',
        'format': 'dd/MM/yyyy', 'defaut': None,
    },
    {
        'type': 'date', 'param': 'DATE_DEB_CONSULTATION',
        'label': 'Début de consultation', 'var': 'DATE_DEB_CONSULTATION',
        'format': 'dd/MM/yyyy', 'defaut': None,
    },
    {
        'type': 'date', 'param': 'DATE_FIN_CONSULTATION',
        'label': 'Fin de consultation', 'var': 'DATE_FIN_CONSULTATION',
        'format': 'dd/MM/yyyy', 'defaut': None,
    },
    {
        'type': 'date', 'param': 'DATE_IGN',
        'label': 'Date des données IGN', 'var': 'DATE_IGN',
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
    # complets des comités nationaux) ne figurent pas dans le
    # formulaire : elles conservent leur valeur actuelle dans le projet.
]


# =============================================================================
# 2. ALGORITHME
# =============================================================================

class CalculEmprisesFormulaire(QgsProcessingAlgorithm):

    def name(self):
        return 'calcul_emprises_formulaire'

    def displayName(self):
        return 'Calcul des emprises'

    def group(self):
        return 'Emprises'

    def groupId(self):
        return 'emprises'

    def createInstance(self):
        return CalculEmprisesFormulaire()

    def flags(self):
        # Force l'exécution dans le thread principal : indispensable
        # pour modifier le projet, le sauvegarder et rafraîchir la carte.
        return super().flags() | QgsProcessingAlgorithm.FlagNoThreading

    def shortHelpString(self):
        return (
            "Ouvre un formulaire, instancie les variables du projet "
            "(accessibles via @nom_variable dans toute la mise en forme "
            "de la carte et les compositions Atlas), puis exécute la "
            "chaîne de calcul des emprises et écrase la couche "
            "emprise_atlas dans le GeoPackage du projet."
        )

    def initAlgorithm(self, config=None):
        # ---- Couche d'entrée de la chaîne de calcul ----
        # Pré-remplie avec COUCHE_AIREGEO si la couche existe
        # encore dans le projet ; sinon, l'utilisateur la choisit.
        self.addParameter(QgsProcessingParameterVectorLayer(
            'AIREGEO', 'aire-geo (périmètre de la dénomination)',
            types=[QgsProcessing.TypeVectorPolygon],
            defaultValue=COUCHE_AIREGEO))

        # ---- Le formulaire : un paramètre = un champ ----
        for v in VARIABLES:
            if v['type'] == 'number':
                self.addParameter(QgsProcessingParameterNumber(
                    v['param'], v['label'],
                    type=(QgsProcessingParameterNumber.Integer
                          if v.get('entier')
                          else QgsProcessingParameterNumber.Double),
                    defaultValue=v['defaut']))
            elif v['type'] == 'string':
                self.addParameter(QgsProcessingParameterString(
                    v['param'], v['label'], defaultValue=v['defaut'],
                    multiLine=v.get('multiligne', False)))
            elif v['type'] == 'date':
                self.addParameter(QgsProcessingParameterDateTime(
                    v['param'], v['label'],
                    type=QgsProcessingParameterDateTime.Date,
                    optional=True, defaultValue=v.get('defaut')))
            elif v['type'] == 'enum':
                self.addParameter(QgsProcessingParameterEnum(
                    v['param'], v['label'], options=v['options'],
                    defaultValue=v['defaut']))
            else:
                raise ValueError('Type de variable inconnu : %s' % v['type'])

        # ---- Options d'exécution ----
        self.addParameter(QgsProcessingParameterBoolean(
            'LANCER_CALCUL', 'Relancer le calcul des emprises',
            defaultValue=True))
        self.addParameter(QgsProcessingParameterBoolean(
            'RAFRAICHIR_COUCHE',
            "Recharger la couche emprise_atlas dans le projet",
            defaultValue=True))
        self.addParameter(QgsProcessingParameterBoolean(
            'SAUVER_PROJET',
            'Sauvegarder le projet dans le GeoPackage',
            defaultValue=False))

    # ---------------------------------------------------------------------
    # Exécution d'un pas de la chaîne, avec message d'erreur contextualisé
    # ---------------------------------------------------------------------

    @staticmethod
    def _pas(nom, algo, alg_params, context, multi, outputs):
        """Exécute un algorithme enfant et signale précisément le pas
        en échec dans le journal, avec l'erreur d'origine."""
        try:
            outputs[nom] = processing.run(
                algo, alg_params, context=context, feedback=multi,
                is_child_algorithm=True)
        except QgsProcessingException as e:
            raise QgsProcessingException(
                u'Échec du pas "%s" (%s) : %s' % (nom, algo, str(e)))
        except Exception as e:  # erreur inattendue (contournerait le pas)
            raise QgsProcessingException(
                u'Erreur inattendue au pas "%s" (%s) : %r'
                % (nom, algo, e))

    def processAlgorithm(self, parameters, context, feedback):
        projet = QgsProject.instance()

        # ------------------------------------------------------------------
        # Étape 1 : lecture du formulaire et écriture des variables projet
        # ------------------------------------------------------------------
        for v in VARIABLES:
            if v['type'] == 'number':
                if v.get('entier'):
                    valeur = self.parameterAsInt(
                        parameters, v['param'], context)
                else:
                    valeur = self.parameterAsDouble(
                        parameters, v['param'], context)
            elif v['type'] == 'string':
                valeur = self.parameterAsString(
                    parameters, v['param'], context)
            elif v['type'] == 'date':
                date = self.parameterAsDateTime(
                    parameters, v['param'], context)
                if date.isValid():
                    valeur = date.toString(v.get('format', 'dd/MM/yyyy'))
                else:
                    # Champ non renseigné : la variable actuelle du
                    # projet est conservée telle quelle.
                    feedback.pushInfo(
                        '@%s non renseignée, valeur actuelle conservée.'
                        % v['var'])
                    continue
            else:  # enum : on stocke la valeur, pas l'index
                index = self.parameterAsEnum(parameters, v['param'], context)
                valeur = v['options'][index]

            QgsExpressionContextUtils.setProjectVariable(
                projet, v['var'], valeur)
            feedback.pushInfo('Variable @%s = %s' % (v['var'], valeur))

        if not self.parameterAsBoolean(parameters, 'LANCER_CALCUL', context):
            feedback.pushInfo(
                'Variables mises à jour. Calcul non relancé.')
            return {}

        # ------------------------------------------------------------------
        # Étape 2 : contrôles préalables (messages d'erreur explicites)
        # ------------------------------------------------------------------
        if parameters.get('AIREGEO') is None:
            raise QgsProcessingException(
                "Sélectionnez la couche aire-geo dans le formulaire.")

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

        # Contrôle spécifique : la couche des communes 2010 doit avoir
        # une sélection (ce sont les communes à cartographier en
        # partie), sinon le calcul produit un résultat vide.
        couche_com10 = projet.mapLayer(COUCHE_COMMUNE_2010)
        if couche_com10 is not None and \
                couche_com10.selectedFeatureCount() == 0:
            raise QgsProcessingException(
                u"Aucune commune sélectionnée sur la couche « sélectionnez "
                u"les communes à cartographier en partie ». Sélectionnez "
                u"d'abord les communes à afficher en partie, puis "
                u"relancez l'outil.")

        chemin_gpkg = self._chemin_gpkg(feedback)

        # ------------------------------------------------------------------
        # Étape 3 : chaîne de calcul (intégrée depuis l'export du modele)
        # ------------------------------------------------------------------
        multi = QgsProcessingMultiStepFeedback(27, feedback)
        outputs = {}

        # --- Regrouper (dissolve de l'aire-geo) ---
        self._pas('Regrouper', 'native:dissolve', {
            'FIELD': [''],
            'INPUT': parameters['AIREGEO'],
            'SEPARATE_DISJOINT': False,
            'OUTPUT': QgsProcessing.TEMPORARY_OUTPUT,
        }, context, multi, outputs)

        multi.setCurrentStep(1)
        if multi.isCanceled():
            return {}

        # --- Extraire commune 2010 ---
        self._pas('ExtraireCommune2010', 'native:saveselectedfeatures', {
            'INPUT': COUCHE_COMMUNE_2010,
            'OUTPUT': QgsProcessing.TEMPORARY_OUTPUT,
        }, context, multi, outputs)

        multi.setCurrentStep(2)
        if multi.isCanceled():
            return {}

        # --- Extraire par expression ---
        self._pas('ExtraireParExpression', 'native:extractbyexpression', {
            'EXPRESSION': 'true',
            'INPUT': COUCHE_EMPRISE_PERSO,
            'OUTPUT': QgsProcessing.TEMPORARY_OUTPUT,
        }, context, multi, outputs)

        multi.setCurrentStep(3)
        if multi.isCanceled():
            return {}

        # --- Répare geom com 2010 ---
        self._pas('RpareGeomCom2010', 'native:fixgeometries', {
            'INPUT': outputs['ExtraireCommune2010']['OUTPUT'],
            'METHOD': 0,  # Ligne de travail
            'OUTPUT': QgsProcessing.TEMPORARY_OUTPUT,
        }, context, multi, outputs)

        multi.setCurrentStep(4)
        if multi.isCanceled():
            return {}

        # --- aire com 2010 ---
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

        # --- Point dans la surface ---
        self._pas('PointDansLaSurface', 'native:pointonsurface', {
            'ALL_PARTS': False,
            'INPUT': outputs['RpareGeomCom2010']['OUTPUT'],
            'OUTPUT': QgsProcessing.TEMPORARY_OUTPUT,
        }, context, multi, outputs)

        multi.setCurrentStep(6)
        if multi.isCanceled():
            return {}

        # --- Sélection par localisation ---
        self._pas('SlectionParLocalisation', 'native:selectbylocation', {
            'INPUT': COUCHE_COMMUNE_2026,
            'INTERSECT': outputs['PointDansLaSurface']['OUTPUT'],
            'METHOD': 0,  # Créer une nouvelle sélection
            'PREDICATE': [0],  # intersecte
        }, context, multi, outputs)

        multi.setCurrentStep(7)
        if multi.isCanceled():
            return {}

        # --- Extraire les communes 2026 ---
        self._pas('ExtraireLesCommunes2026', 'native:saveselectedfeatures', {
            'INPUT': COUCHE_COMMUNE_2026,
            'OUTPUT': QgsProcessing.TEMPORARY_OUTPUT,
        }, context, multi, outputs)

        # Nettoyage : la sélection laissée sur la couche des communes
        # 2026 est retirée (l'extraction a déjà été faite ci-dessus).
        couche_com26 = projet.mapLayer(COUCHE_COMMUNE_2026)
        if couche_com26:
            couche_com26.removeSelection()

        multi.setCurrentStep(8)
        if multi.isCanceled():
            return {}

        # --- repare com 2026 ---
        self._pas('RepareCom2026', 'native:fixgeometries', {
            'INPUT': outputs['ExtraireLesCommunes2026']['OUTPUT'],
            'METHOD': 0,  # Ligne de travail
            'OUTPUT': QgsProcessing.TEMPORARY_OUTPUT,
        }, context, multi, outputs)

        multi.setCurrentStep(9)
        if multi.isCanceled():
            return {}

        # --- aire com 2026 ---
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

        # --- xmin_com26 ---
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

        # --- xmax_com26 ---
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

        # --- ymin_com26 ---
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

        # --- ymax_com26 ---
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

        # --- Joindre les attributs par localisation ---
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

        # --- Couper ---
        self._pas('Couper', 'native:clip', {
            'INPUT': outputs['JoindreLesAttributsParLocalisation']['OUTPUT'],
            'OVERLAY': outputs['Regrouper']['OUTPUT'],
            'OUTPUT': QgsProcessing.TEMPORARY_OUTPUT,
        }, context, multi, outputs)

        multi.setCurrentStep(16)
        if multi.isCanceled():
            return {}

        # --- Fusionner des couches vecteur ---
        self._pas('FusionnerDesCouchesVecteur', 'native:mergevectorlayers', {
            'CRS': None,
            'LAYERS': [outputs['Couper']['OUTPUT'],
                       outputs['ExtraireParExpression']['OUTPUT']],
            'OUTPUT': QgsProcessing.TEMPORARY_OUTPUT,
        }, context, multi, outputs)

        multi.setCurrentStep(17)
        if multi.isCanceled():
            return {}

        # --- Refactoriser les champs ---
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

        # --- xmin ---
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

        # --- xmax ---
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

        # --- ymin ---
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

        # --- ymax ---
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

        # --- scale ---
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

        # --- fusion ---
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

        # --- partie ---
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

        # --- mini_vue ---
        # NB : dans l'export d'origine, ce pas contenait une clé
        # 'OUTPUT' en double (tentative d'écriture directe dans le
        # GPKG, écrasée par TEMPORARY_OUTPUT) : le résultat était
        # perdu. Ici : sortie temporaire, puis écrasement explicite
        # de la couche du GPKG à l'étape 4.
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
        # Étape 4 : écrasement de la couche emprise_atlas du GeoPackage
        # ------------------------------------------------------------------
        self._ecraser_couche_gpkg(
            chemin_gpkg, outputs['Mini_vue']['OUTPUT'], context, feedback)

        # ------------------------------------------------------------------
        # Étape 5 : rafraîchissement et sauvegarde éventuels
        # ------------------------------------------------------------------
        if self.parameterAsBoolean(parameters, 'RAFRAICHIR_COUCHE', context):
            self._rafraichir_couche(projet, chemin_gpkg, feedback)

        if self.parameterAsBoolean(parameters, 'SAUVER_PROJET', context):
            if projet.write():
                feedback.pushInfo('Projet sauvegardé.')
            else:
                feedback.pushWarning(
                    'Échec de la sauvegarde du projet dans le GeoPackage.')

        feedback.pushInfo('Terminé.')
        return {}

    # ---------------------------------------------------------------------
    # Fonctions utilitaires
    # ---------------------------------------------------------------------

    @staticmethod
    def _chemin_gpkg(feedback):
        """Trouve le chemin du GeoPackage : CHEMIN_GPKG forcé, sinon
        le fichier du projet s'il est enregistré dans un .gpkg, sinon
        la source de la couche emprise_atlas du projet."""
        if CHEMIN_GPKG:
            if not os.path.exists(CHEMIN_GPKG):
                raise QgsProcessingException(
                    'GeoPackage introuvable : %s' % CHEMIN_GPKG)
            return CHEMIN_GPKG

        projet = QgsProject.instance()

        # 1) Le projet est-il enregistré dans le GeoPackage ?
        fichier = (projet.fileName() or '').split('|')[0]
        if fichier.lower().endswith('.gpkg') and os.path.exists(fichier):
            feedback.pushInfo('GeoPackage détecté depuis le projet : %s'
                              % fichier)
            return fichier

        # 2) Une couche du projet venant du GeoPackage ?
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

        raise QgsProcessingException(
            "Impossible de trouver le GeoPackage automatiquement : "
            "le projet n'est pas enregistré dans un .gpkg et aucune "
            "couche du projet ne pointe vers '%s'. Renseignez "
            "CHEMIN_GPKG en tête de script." % NOM_COUCHE_GPKG)

    @staticmethod
    def _ecraser_couche_gpkg(chemin_gpkg, chemin_source, context, feedback):
        """Écrase la couche NOM_COUCHE_GPKG du GeoPackage avec le
        résultat de la chaîne de calcul."""
        if not os.path.exists(chemin_gpkg):
            raise QgsProcessingException(
                'GeoPackage introuvable : %s' % chemin_gpkg)

        # Le résultat de la chaîne est une couche temporaire référencée
        # par son identifiant dans le contexte Processing : on la
        # résout depuis le contexte (ou le projet), avec repli sur
        # une lecture directe du chemin.
        couche = QgsProcessingUtils.mapLayerFromString(
            chemin_source, context)
        if couche is None:
            couche = QgsVectorLayer(
                chemin_source, 'emprises_calculees', 'ogr')
        if not couche or not couche.isValid():
            raise QgsProcessingException(
                "Impossible de lire le résultat du calcul : %s"
                % chemin_source)

        options = QgsVectorFileWriter.SaveVectorOptions()
        options.driverName = 'GPKG'
        options.layerName = NOM_COUCHE_GPKG
        options.actionOnExistingFile = \
            QgsVectorFileWriter.CreateOrOverwriteLayer

        # Selon la version de QGIS, writeAsVectorFormatV3 renvoie un
        # tuple de 2, 3 ou 4 valeurs (code d'erreur, message d'erreur,
        # nouveau nom de fichier, nouvelle couche). Dans tous les cas,
        # la première valeur est le code d'erreur et la deuxième le
        # message : on ne déballera donc plus jamais le tuple en
        # nombre fixe de variables.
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
        feedback.pushInfo(
            'Couche "%s" écrasée dans le GeoPackage.' % NOM_COUCHE_GPKG)

    @staticmethod
    def _rafraichir_couche(projet, chemin_gpkg, feedback):
        """Recharge les couches du projet pointant vers la couche écrasée."""
        gpkg_norm = os.path.abspath(chemin_gpkg).replace('\\', '/').lower()
        cible = 'layername=%s' % NOM_COUCHE_GPKG
        nb = 0
        for couche in list(projet.mapLayers().values()):
            if not isinstance(couche, QgsVectorLayer):
                continue
            uri = couche.dataProvider().dataSourceUri()
            uri_norm = uri.replace('\\', '/').lower()
            if gpkg_norm in uri_norm and cible in uri_norm:
                couche.dataProvider().reloadData()
                couche.triggerRepaint()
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

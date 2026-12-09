# -*- coding: utf-8 -*-
"""
Macro projet QGIS : installation automatique du script "Calcul des emprises".

Mise en place :
  1. Placer calcul_emprises.py dans le meme dossier que le projet .qgs
  2. Projet > Proprietes > Macros : remplacer le contenu de l'editeur
     par ce code, puis enregistrer le projet
  3. Sur chaque poste : Parametres > Options > General >
     "Autoriser les macros du projet a etre executees" : Demander ou Toujours

A chaque ouverture du projet (apres acceptation des macros par QGIS), la macro :
  - copie calcul_emprises.py depuis le dossier du projet vers le dossier des
    scripts Processing du profil (uniquement si le script du projet est plus
    recent que celui du profil) ;
  - rafraichit le fournisseur "Scripts" de la boite a outils Traitements.

Diffuser le dossier complet du projet (projet .qgs, GeoPackage, script)
suffit alors a installer l'outil sur un nouveau poste.
"""

import os
import shutil

from qgis.core import QgsApplication, QgsProject
from qgis.utils import iface

NOM_SCRIPT = 'calcul_emprises.py'


def openProject():
    try:
        _installer_script()
    except Exception as e:
        _avertir(u"Erreur a l'installation du script : {0}".format(e))


def _installer_script():
    dossier_projet = QgsProject.instance().homePath()
    if not dossier_projet:
        _avertir(u"Impossible de determiner le dossier du projet.")
        return

    source = os.path.join(dossier_projet, NOM_SCRIPT)
    if not os.path.isfile(source):
        _avertir(u"{0} introuvable dans le dossier du projet.".format(NOM_SCRIPT))
        return

    try:
        from processing.script import ScriptUtils
    except ImportError:
        _avertir(u"Le module Traitements (processing) n'est pas disponible.")
        return

    dossier_scripts = ScriptUtils.defaultScriptsFolder()
    if not dossier_scripts:
        _avertir(u"Impossible de determiner le dossier des scripts du profil.")
        return

    destination = os.path.join(dossier_scripts, NOM_SCRIPT)

    # Copie uniquement si le script du projet est plus recent (ou absent)
    if os.path.abspath(source) == os.path.abspath(destination):
        copie = False
    elif not os.path.isfile(destination):
        copie = True
    else:
        copie = os.path.getmtime(source) > os.path.getmtime(destination)

    if copie:
        try:
            shutil.copy2(source, destination)
        except OSError as e:
            _avertir(u"Impossible d'installer le script : {0}".format(e))
            return

    # Rafraichit le fournisseur "Scripts" de la boite a outils
    fournisseur = QgsApplication.processingRegistry().providerById('script')
    if fournisseur is not None:
        fournisseur.refreshAlgorithms()


def _avertir(message):
    barre = iface.messageBar()
    if barre is not None:
        barre.pushWarning(u"Calcul des emprises", message)


def saveProject():
    pass


def closeProject():
    pass

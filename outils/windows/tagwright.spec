# Lu par PyInstaller ; lancé par outils/compiler.py.
import os

import wx
from PyInstaller.utils.hooks import collect_data_files

RACINE = os.path.dirname(os.path.dirname(SPECPATH))
ICI = SPECPATH
TRAVAIL = os.environ["TAGWRIGHT_TRAVAIL"]
FRANCAIS = os.path.join("locale", "fr", "LC_MESSAGES")

donnees = collect_data_files("tagwright") + [
    (os.path.join(os.path.dirname(wx.__file__), FRANCAIS, "wxstd*.mo"),
     os.path.join("wx", FRANCAIS))]
SANS = ["tkinter", "pytest", "numpy", "IPython", "setuptools", "pip"]


def analyser(nom):
    return Analysis([os.path.join(ICI, nom)], pathex=[RACINE],
                    datas=donnees, excludes=SANS)


def programme(analyse, nom, console):
    return EXE(PYZ(analyse.pure), analyse.scripts, exclude_binaries=True,
               name=nom, console=console, upx=False,
               icon=os.path.join(TRAVAIL, "tagwright.ico"),
               version=os.path.join(TRAVAIL, "version.txt"))


f, c = analyser("fenetre.py"), analyser("commande.py")
COLLECT(programme(f, "TagWright", False), f.binaries, f.datas,
        programme(c, "tagwright-cmd", True), c.binaries, c.datas,
        name="TagWright", upx=False)

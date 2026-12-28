"""
Application wxPython de TagWright.

Crée l'application et lance la fenêtre principale. C'est le point que
main.py et `python -m tagwright` appellent tous les deux.
"""

import os

import wx
from .main_frame import MainFrame


def traduire_wx():
    """
    Met en français les textes propres à wxPython (« Cancel »…). On évite
    wx.Locale, qui changerait aussi l'écriture des nombres.
    """
    wx.FileTranslationsLoader.AddCatalogLookupPathPrefix(
        os.path.join(os.path.dirname(wx.__file__), "locale"))
    traductions = wx.Translations()
    wx.Translations.Set(traductions)
    traductions.SetLanguage(wx.LANGUAGE_FRENCH)
    traductions.AddStdCatalog()


def main(pdf=None):
    """pdf : le document à ouvrir, facultatif."""
    app = wx.App()
    traduire_wx()
    frame = MainFrame()
    frame.Show()
    if pdf:
        wx.CallAfter(frame.ouvrir_chemin, pdf)
    app.MainLoop()

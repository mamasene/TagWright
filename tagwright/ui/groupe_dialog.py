"""Choisir combien d'éléments voisins une opération concerne."""

import wx

from . import theme
from .a11y import set_accessible_name


class GroupeDialog(wx.Dialog):
    """
    libelles : l'élément choisi, puis ceux qui le suivent. choix : libellés
    d'une liste facultative (rôle, numérotation), titrée par titre_choix.
    """

    def __init__(self, parent, titre, explication, libelles, minimum=1,
                 titre_choix="", choix=(), nombre=None):
        super().__init__(parent, title=titre, size=(620, 460),
                         style=wx.DEFAULT_DIALOG_STYLE | wx.RESIZE_BORDER)
        self._libelles = libelles
        s = wx.BoxSizer(wx.VERTICAL)
        texte = wx.StaticText(self, label=explication)
        texte.Wrap(580)
        s.Add(texte, 0, wx.ALL, 10)

        self.choix = None
        if choix:
            s.Add(wx.StaticText(self, label=titre_choix), 0, wx.LEFT, 10)
            self.choix = wx.Choice(self, choices=list(choix))
            self.choix.SetSelection(0)
            s.Add(self.choix, 0, wx.EXPAND | wx.ALL, 10)

        s.Add(wx.StaticText(
            self, label="&Nombre d'éléments, à partir de celui-ci :"),
            0, wx.LEFT, 10)
        self.nombre = wx.SpinCtrl(
            self, min=minimum, max=len(libelles),
            initial=min(nombre or minimum, len(libelles)))
        set_accessible_name(self.nombre, "Nombre d'éléments")
        s.Add(self.nombre, 0, wx.ALL, 10)

        s.Add(wx.StaticText(self, label="&Éléments concernés :"),
              0, wx.LEFT, 10)
        self.concernes = wx.ListBox(self)
        set_accessible_name(self.concernes, "Éléments concernés")
        s.Add(self.concernes, 1, wx.EXPAND | wx.ALL, 10)

        bas = wx.StdDialogButtonSizer()
        bas.AddButton(wx.Button(self, wx.ID_OK, "Appliquer"))
        bas.AddButton(wx.Button(self, wx.ID_CANCEL, "Annuler"))
        bas.Realize()
        s.Add(bas, 0, wx.ALL | wx.ALIGN_RIGHT, 10)
        self.SetSizer(s)
        theme.habiller(self)
        self.nombre.Bind(wx.EVT_SPINCTRL, lambda _e: self._remplir())
        self.nombre.Bind(wx.EVT_TEXT, lambda _e: self._remplir())
        self._remplir()
        (self.choix or self.nombre).SetFocus()

    def _remplir(self):
        self.concernes.Set(self._libelles[:self.nombre.GetValue()])

    def resultat(self) -> tuple:
        """(nombre, rang du choix ou None)"""
        return (self.nombre.GetValue(),
                self.choix.GetSelection() if self.choix else None)

"""Accepter ou refuser une à une des propositions de TagWright."""

import wx

from . import theme
from .a11y import announce, set_accessible_name

OUI, NON = "Appliquer", "Ignorer"


class PropositionsDialog(wx.Dialog):

    def __init__(self, parent, titre, explication, propositions):
        super().__init__(parent, title=titre, size=(820, 460),
                         style=wx.DEFAULT_DIALOG_STYLE | wx.RESIZE_BORDER)
        self._decisions = [True] * len(propositions)
        s = wx.BoxSizer(wx.VERTICAL)
        texte = wx.StaticText(self, label=explication)
        texte.Wrap(780)
        s.Add(texte, 0, wx.ALL, 10)
        s.Add(wx.StaticText(
            self, label="&Propositions (Espace change la décision) :"),
            0, wx.LEFT, 10)
        self.liste = wx.ListCtrl(self, style=wx.LC_REPORT | wx.LC_SINGLE_SEL)
        set_accessible_name(self.liste,
                            "Propositions. Espace change la décision.")
        self.liste.InsertColumn(0, "Décision", width=100)
        self.liste.InsertColumn(1, "Proposition", width=660)
        for i, p in enumerate(propositions):
            self.liste.InsertItem(i, OUI)
            self.liste.SetItem(i, 1, p)
        s.Add(self.liste, 1, wx.EXPAND | wx.ALL, 10)
        bas = wx.StdDialogButtonSizer()
        bas.AddButton(wx.Button(self, wx.ID_OK, "&Appliquer les décisions"))
        bas.AddButton(wx.Button(self, wx.ID_CANCEL, "Annuler"))
        bas.Realize()
        s.Add(bas, 0, wx.ALL | wx.ALIGN_RIGHT, 10)
        self.SetSizer(s)
        theme.habiller(self)
        self.liste.Bind(wx.EVT_KEY_DOWN, self._sur_touche)
        self.liste.Select(0)
        self.liste.Focus(0)
        self.liste.SetFocus()

    def _sur_touche(self, event):
        i = self.liste.GetFocusedItem()
        if event.GetKeyCode() != wx.WXK_SPACE or i < 0:
            event.Skip()
            return
        self._decisions[i] = not self._decisions[i]
        mot = OUI if self._decisions[i] else NON
        self.liste.SetItem(i, 0, mot)
        announce(mot)

    def decisions(self) -> list:
        return list(self._decisions)

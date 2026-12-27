"""
Vue « Document » : où en est le document, l'action conseillée, et ses
informations (titre, langue…).
"""

import wx

from . import theme
from .a11y import set_accessible_name
from .metadata_panel import MetadataPanel


class DocumentPanel(wx.Panel):

    def __init__(self, parent, on_modifie, parcours):
        super().__init__(parent)
        self._action = None
        s = wx.BoxSizer(wx.VERTICAL)
        s.Add(theme.soustitre(self, "À faire maintenant"), 0,
              wx.EXPAND | wx.LEFT | wx.RIGHT, 8)
        self.conseil = wx.StaticText(self, label="")
        s.Add(self.conseil, 0, wx.EXPAND | wx.ALL, 8)
        ligne = wx.BoxSizer(wx.HORIZONTAL)
        self.b_agir = theme.principal(wx.Button(self, label="Continuer"))
        self.b_agir.Bind(wx.EVT_BUTTON, lambda _e: self._action())
        self.b_parcours = wx.Button(self, label="Toutes les étapes…")
        self.b_parcours.SetMinSize(self.FromDIP(wx.Size(-1, 34)))
        self.b_parcours.Bind(wx.EVT_BUTTON, lambda _e: parcours())
        ligne.Add(self.b_agir, 0, wx.RIGHT, 8)
        ligne.Add(self.b_parcours, 0)
        s.Add(ligne, 0, wx.LEFT | wx.RIGHT, 8)

        s.AddSpacer(24)
        s.Add(theme.soustitre(self, "État du document"), 0,
              wx.EXPAND | wx.LEFT | wx.RIGHT, 8)
        self.etat = wx.TextCtrl(self, style=(
            wx.TE_MULTILINE | wx.TE_READONLY | wx.TE_NO_VSCROLL
            | wx.BORDER_NONE))
        self.etat.SetMinSize(wx.Size(-1, self.etat.GetCharHeight() * 5 + 6))
        theme.fond(self.etat)
        theme.encre(self.etat)
        set_accessible_name(self.etat, "État du document")
        s.Add(self.etat, 0, wx.EXPAND | wx.LEFT | wx.RIGHT | wx.TOP, 8)

        self.metadonnees = MetadataPanel(self, on_modifie=on_modifie)
        s.Add(self.metadonnees, 1, wx.EXPAND | wx.TOP, 16)
        self.SetSizer(s)

    def presenter(self, conseil, libelle, action, etat):
        self._action = action
        self.conseil.SetLabel(conseil)
        self.b_agir.SetLabel(libelle)
        self.b_agir.SetMinSize(wx.DefaultSize)
        taille = self.b_agir.GetBestSize()
        self.b_agir.SetMinSize(wx.Size(taille.width + self.FromDIP(16),
                                       self.FromDIP(34)))
        if self.etat.GetValue() != etat:
            self.etat.SetValue(etat)
        self.Layout()

    def focus_action(self):
        self.b_agir.SetFocus()

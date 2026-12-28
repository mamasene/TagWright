"""
Vue « Document » : où en est le document, l'action conseillée, et ses
informations (titre, langue…).
"""

import wx
from wx.lib.scrolledpanel import ScrolledPanel

from . import theme
from .a11y import set_accessible_name
from .fil_panel import FilPanel
from .metadata_panel import MetadataPanel


class DocumentPanel(ScrolledPanel):

    def __init__(self, parent, on_modifie, parcours):
        super().__init__(parent)
        self._action = None
        s = wx.BoxSizer(wx.VERTICAL)
        self.constat = theme.titre(self, taille=1.5)
        s.Add(self.constat, 0, wx.EXPAND | wx.LEFT | wx.RIGHT, 8)
        self.conseil = wx.StaticText(self, label="", style=(
            wx.ST_NO_AUTORESIZE))
        s.Add(self.conseil, 0, wx.EXPAND | wx.ALL, 8)
        ligne = wx.BoxSizer(wx.HORIZONTAL)
        self.b_agir = theme.principal(wx.Button(self, label="Continuer"))
        self.b_agir.Bind(wx.EVT_BUTTON, lambda _e: self._action())
        self.b_parcours = wx.Button(self, label="Toutes les étapes…")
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
        deux = wx.BoxSizer(wx.HORIZONTAL)
        deux.Add(s, 6, wx.EXPAND)
        d = self.a_droite = wx.BoxSizer(wx.VERTICAL)
        self.legende = theme.soustitre(self, "")
        d.Add(self.legende, 0, wx.EXPAND | wx.BOTTOM, 8)
        self.fil = FilPanel(self)
        d.Add(self.fil, 1, wx.EXPAND)
        deux.Add(d, 5, wx.EXPAND | wx.LEFT, 24)
        self.SetSizer(deux)
        theme.defiler(self)
        self.Bind(wx.EVT_SIZE, self._sur_taille)

    def _sur_taille(self, event):
        # Trop étroit pour deux colonnes : le texte passe avant l'image.
        self.a_droite.ShowItems(event.GetSize().width > self.FromDIP(760))
        self._couper_conseil()
        event.Skip()

    def _couper_conseil(self):
        """Le conseil passe à la ligne : jamais coupé."""
        large = self.GetClientSize().width
        if self.fil.IsShown():
            large = large * 6 // 11 - self.FromDIP(24)
        self.conseil.SetLabel(getattr(self, "_conseil", ""))
        self.conseil.Wrap(max(large - self.FromDIP(16), 200))

    def montrer_page(self, chemin, page, etapes):
        """La page qui illustre l'état, et son fil de lecture."""
        if chemin != self.fil._chemin:
            self.fil.ouvrir(chemin)
        self.fil.suivre(page, etapes)
        self.legende.SetLabel(
            f"Page {page + 1}, dans l'ordre de lecture" if etapes
            else f"Page {page + 1}, sans aucune balise")

    def presenter(self, constat, conseil, libelle, action, etat):
        self._action, self._conseil = action, conseil
        self.constat.SetLabel(constat)
        self._couper_conseil()
        self.b_agir.SetLabel(libelle)
        theme.aerer(self.b_agir)
        if self.etat.GetValue() != etat:
            self.etat.SetValue(etat)
        self.Layout()

    def focus_action(self):
        self.b_agir.SetFocus()

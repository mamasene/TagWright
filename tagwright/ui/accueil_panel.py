"""L'écran d'accueil : ouvrir, reprendre, auditer un dossier."""

import os

import wx

from ..core import reglages
from . import theme
from .a11y import set_accessible_name
from .fil_panel import IllustrationPanel

MAXIMUM = 8


def recents() -> list:
    """Chemins des derniers documents, s'ils existent encore."""
    connus = reglages.lire("recents", [])
    if not isinstance(connus, list):
        return []
    return [c for c in connus if isinstance(c, str) and os.path.isfile(c)]


def retenir(chemin):
    chemin = os.path.abspath(chemin)
    autres = [c for c in recents()
              if os.path.normcase(c) != os.path.normcase(chemin)]
    reglages.ecrire("recents", [chemin, *autres][:MAXIMUM])


def oublier():
    reglages.ecrire("recents", [])


class AccueilPanel(wx.Panel):

    def __init__(self, parent, ouvrir, ouvrir_chemin, auditer_dossier,
                 comparer):
        super().__init__(parent)
        self._ouvrir_chemin = ouvrir_chemin
        self._chemins = []
        s = wx.BoxSizer(wx.VERTICAL)
        s.Add(theme.titre(self, "Rendre un PDF accessible", 2.2), 0,
              wx.EXPAND | wx.BOTTOM, 8)
        self.explication = wx.StaticText(self, label=(
            "TagWright trouve ce qui bloque un lecteur d'écran, puis vous "
            "aide à le corriger.\nVotre fichier d'origine ne change pas tant "
            "que vous ne demandez pas à le remplacer."))
        s.Add(self.explication, 0, wx.BOTTOM, 24)

        ligne = wx.WrapSizer(wx.HORIZONTAL)
        self.b_ouvrir = theme.principal(
            wx.Button(self, label="Ouvrir un PDF…"))
        self.b_dossier = wx.Button(self, label="Auditer un dossier…")
        self.b_couleurs = wx.Button(self, label="Comparer deux couleurs…")
        for bouton, action in ((self.b_ouvrir, ouvrir),
                               (self.b_dossier, auditer_dossier),
                               (self.b_couleurs, comparer)):
            bouton.Bind(wx.EVT_BUTTON, lambda _e, a=action: a())
            ligne.Add(bouton, 0, wx.RIGHT | wx.BOTTOM, 8)
        s.Add(ligne, 0, wx.EXPAND | wx.BOTTOM, 24)

        self.lbl = theme.soustitre(self, "Documents récents")
        s.Add(self.lbl, 0, wx.EXPAND | wx.BOTTOM, 8)
        self.liste = wx.ListCtrl(self, style=(
            wx.LC_REPORT | wx.LC_SINGLE_SEL))
        for i, (nom, largeur) in enumerate((("Document", 280),
                                            ("Dossier", 400))):
            self.liste.InsertColumn(i, nom, width=self.FromDIP(largeur))
        theme.rangees(self.liste, 32)
        theme.etirer(self.liste, 1)
        self.liste.SetMinSize(self.FromDIP(wx.Size(320, 90)))
        set_accessible_name(self.liste, "Documents récents, Entrée pour "
                                        "ouvrir")
        self.liste.Bind(wx.EVT_LIST_ITEM_ACTIVATED, self._reprendre)
        s.Add(self.liste, 1, wx.EXPAND | wx.BOTTOM, 8)
        self.b_oublier = wx.Button(self, label="Effacer cette liste")
        self.b_oublier.Bind(wx.EVT_BUTTON, self._sur_oublier)
        s.Add(self.b_oublier, 0)
        self.vide = wx.StaticText(self, label=(
            "Vos derniers documents apparaîtront ici. Vous pouvez aussi "
            "déposer un PDF dans la fenêtre."))
        s.Add(self.vide, 0)
        dehors = wx.BoxSizer(wx.HORIZONTAL)
        dehors.Add(s, 11, wx.EXPAND | wx.ALL, 40)
        self.illustration = IllustrationPanel(self)
        dehors.Add(self.illustration, 9, wx.EXPAND)
        self.SetSizer(dehors)
        self.Bind(wx.EVT_SIZE, self._sur_taille)
        self.actualiser()

    def _sur_taille(self, event):
        """Le dessin ne reste que s'il laisse sa place au texte."""
        large = event.GetSize().width > self.FromDIP(1000)
        self.illustration.Show(large and theme.palette_active())
        event.Skip()

    def actualiser(self):
        self._chemins = recents()
        self.liste.DeleteAllItems()
        for i, chemin in enumerate(self._chemins):
            self.liste.InsertItem(i, os.path.basename(chemin))
            self.liste.SetItem(i, 1, os.path.dirname(chemin))
        for c in (self.lbl, self.liste, self.b_oublier):
            c.Show(bool(self._chemins))
        self.vide.Show(not self._chemins)
        if self._chemins:
            self.liste.Select(0)
            self.liste.Focus(0)
        self.Layout()

    def _reprendre(self, event):
        self._ouvrir_chemin(self._chemins[event.GetIndex()])

    def _sur_oublier(self, _event):
        oublier()
        self.actualiser()
        self.focus()

    def focus(self):
        self.b_ouvrir.SetFocus()

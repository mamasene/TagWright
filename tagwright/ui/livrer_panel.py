"""Vue « Livrer » : ce qui manque encore, enregistrer, valider, rendre compte."""

import wx
from wx.lib.scrolledpanel import ScrolledPanel

from . import theme
from .a11y import set_accessible_name


class LivrerPanel(ScrolledPanel):

    def __init__(self, parent, creer_verapdf, enregistrer, exporter, aller):
        """
        creer_verapdf : fonction(parent) -> VeraPDFPanel.
        aller : fonction(vue), pour finir ce qui ne l'est pas.
        """
        super().__init__(parent)
        self._vues = []
        s = wx.BoxSizer(wx.VERTICAL)
        s.Add(theme.titre(self, "Avant de livrer", 1.5), 0,
              wx.EXPAND | wx.LEFT | wx.RIGHT | wx.BOTTOM, 8)
        # Windows nomme une liste d'après le texte qui la précède.
        s.Add(wx.StaticText(self, label="Étapes, Entrée pour les finir :"), 0,
              wx.LEFT, 8)
        self.liste = wx.ListCtrl(self, style=(
            wx.LC_REPORT | wx.LC_SINGLE_SEL | wx.LC_NO_HEADER
            | wx.BORDER_NONE))
        for i, (nom, large) in enumerate((("Étape", 190), ("État", 300))):
            self.liste.InsertColumn(i, nom, width=self.FromDIP(large))
        theme.rangees(self.liste, 30)
        theme.etirer(self.liste, 1)
        self.liste.SetMinSize(self.FromDIP(wx.Size(-1, 4 * 31 + 4)))
        set_accessible_name(self.liste, "Étapes, Entrée pour les finir")
        self.liste.Bind(wx.EVT_LIST_ITEM_ACTIVATED, lambda e: (
            self._vues[e.GetIndex()] is not None
            and aller(self._vues[e.GetIndex()])))
        s.Add(self.liste, 0, wx.EXPAND | wx.ALL, 8)

        ligne = wx.WrapSizer(wx.HORIZONTAL)
        self.b_enregistrer = theme.principal(
            wx.Button(self, label="Enregistrer sous…"))
        self.b_exporter = wx.Button(self, label="Exporter le rapport…")
        for bouton, action in ((self.b_enregistrer, enregistrer),
                               (self.b_exporter, exporter)):
            bouton.Bind(wx.EVT_BUTTON, lambda _e, a=action: a(None))
            ligne.Add(bouton, 0, wx.RIGHT, 8)
        s.Add(ligne, 0, wx.LEFT | wx.RIGHT, 8)
        s.AddSpacer(20)
        s.Add(theme.soustitre(self, "Valider avec veraPDF"), 0,
              wx.EXPAND | wx.LEFT | wx.RIGHT, 8)
        self.verapdf = creer_verapdf(self)
        s.Add(self.verapdf, 1, wx.EXPAND)
        self.SetSizer(s)
        theme.defiler(self)

    def presenter(self, lignes):
        """lignes : (étape, état, fait ?, vue où la finir ou None)."""
        self._vues = [vue for *_, vue in lignes]
        for i, (etape, etat, fait, _) in enumerate(lignes):
            if i == self.liste.GetItemCount():
                self.liste.InsertItem(i, etape)
            if self.liste.GetItemText(i, 1) != etat:
                self.liste.SetItem(i, 1, etat)
            self.liste.SetItemImage(i, theme.FAIT if fait else theme.A_VOIR)

    def focus_liste(self):
        if self.liste.GetFirstSelected() < 0 and self.liste.GetItemCount():
            self.liste.Select(0)
            self.liste.Focus(0)
        self.liste.SetFocus()

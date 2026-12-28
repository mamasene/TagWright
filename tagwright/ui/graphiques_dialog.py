"""
Décider, pour chaque image ou dessin, s'il est décoratif ou informatif.

La décision est écrite en toutes lettres dans la première colonne : elle est
lue par le lecteur d'écran, sans dépendre d'une case à cocher.
"""

import wx

from . import theme
from .a11y import announce, set_accessible_name

FIGURE = "Figure à décrire"
DECORATIF = "Décoratif"


class GraphiquesDialog(wx.Dialog):

    def __init__(self, parent, graphiques):
        super().__init__(
            parent, title="Images et éléments graphiques", size=(860, 540),
            style=wx.DEFAULT_DIALOG_STYLE | wx.RESIZE_BORDER)
        # Ce qui demande vraiment une décision vient en premier.
        self._rangs = sorted(
            range(len(graphiques)),
            key=lambda i: graphiques[i].decoratif_probable)
        self._decisions = [
            DECORATIF if graphiques[i].decoratif_probable else FIGURE
            for i in self._rangs]
        a_decider = self._decisions.count(FIGURE)

        s = wx.BoxSizer(wx.VERTICAL)
        texte = wx.StaticText(self, label=(
            f"{a_decider} image(s) ou dessin(s), puis "
            f"{len(graphiques) - a_decider} filet(s), cadre(s), fond(s) ou "
            "puce(s) proposés comme décoratifs. Vérifiez chaque ligne. "
            "Une figure devra ensuite recevoir un texte alternatif. "
            "Un élément décoratif est ignoré par les lecteurs d'écran."))
        texte.Wrap(820)
        s.Add(texte, 0, wx.ALL, 8)

        etiquette = wx.StaticText(
            self, label="&Éléments (Espace change la décision) :")
        s.Add(etiquette, 0, wx.LEFT | wx.RIGHT, 8)
        self.liste = wx.ListCtrl(self, style=wx.LC_REPORT)
        set_accessible_name(
            self.liste, "Éléments graphiques. Espace change la décision.")
        self.liste.InsertColumn(0, "Décision", width=130)
        self.liste.InsertColumn(1, "Élément", width=680)
        for ligne, i in enumerate(self._rangs):
            self.liste.InsertItem(ligne, self._decisions[ligne])
            self.liste.SetItem(ligne, 1, graphiques[i].description)
        s.Add(self.liste, 1, wx.EXPAND | wx.ALL, 8)

        ligne = wx.BoxSizer(wx.HORIZONTAL)
        for libelle, decision in (("Sélection : &figure à décrire", FIGURE),
                                  ("Sélection : &décoratif", DECORATIF)):
            bouton = wx.Button(self, label=libelle)
            bouton.Bind(wx.EVT_BUTTON,
                        lambda _e, d=decision: self._decider(d))
            ligne.Add(bouton, 0, wx.RIGHT, 8)
        s.Add(ligne, 0, wx.LEFT | wx.RIGHT, 8)

        bas = wx.StdDialogButtonSizer()
        appliquer = wx.Button(self, wx.ID_OK, "&Appliquer les décisions")
        bas.AddButton(appliquer)
        bas.AddButton(wx.Button(self, wx.ID_CANCEL, "Plus tard"))
        bas.Realize()
        s.Add(bas, 0, wx.ALL | wx.ALIGN_RIGHT, 8)
        self.SetSizer(s)
        theme.habiller(self)

        self.liste.Bind(wx.EVT_KEY_DOWN, self._sur_touche)
        if self._rangs:
            self.liste.Select(0)
            self.liste.Focus(0)
        self.liste.SetFocus()

    def _selection(self):
        i = self.liste.GetFirstSelected()
        while i != -1:
            yield i
            i = self.liste.GetNextSelected(i)

    def _sur_touche(self, event):
        if event.GetKeyCode() != wx.WXK_SPACE:
            event.Skip()
            return
        i = self.liste.GetFocusedItem()
        if i >= 0:
            self._decider(
                FIGURE if self._decisions[i] == DECORATIF else DECORATIF)

    def _decider(self, decision):
        lignes = list(self._selection())
        for i in lignes:
            self._decisions[i] = decision
            self.liste.SetItem(i, 0, decision)
        if lignes:
            announce(decision if len(lignes) == 1
                     else f"{decision} : {len(lignes)} éléments")

    def decisions(self) -> dict:
        """{rang dans graphiques_non_qualifies() : "figure" ou "artefact"}"""
        return {rang: "artefact" if d == DECORATIF else "figure"
                for rang, d in zip(self._rangs, self._decisions, strict=True)}

"""Relire la description de chaque lien et champ avant de les baliser."""

import wx

from ..core.interactifs import CHAMP, LIEN
from . import theme
from .a11y import set_accessible_name


class InteractifsDialog(wx.Dialog):

    def __init__(self, parent, presents):
        super().__init__(
            parent, title="Liens et champs de formulaire", size=(860, 560),
            style=wx.DEFAULT_DIALOG_STYLE | wx.RESIZE_BORDER)
        # Ce qui reste à faire vient en premier.
        self._presents = sorted(
            presents, key=lambda i: i.balise and bool(i.description))
        self._textes = [i.description or i.proposition
                        for i in self._presents]
        self._courant = -1
        a_baliser = sum(not i.balise for i in presents)
        sans = sum(not i.description for i in presents)

        s = wx.BoxSizer(wx.VERTICAL)
        texte = wx.StaticText(self, label=(
            f"{len(presents)} lien(s), champ(s) ou annotation(s) : "
            f"{a_baliser} à baliser, {sans} sans description. TagWright "
            "propose une description d'après la page. Corrigez celles qui "
            "ne disent pas où mène le lien, ou ce qu'il faut saisir."))
        texte.Wrap(820)
        s.Add(texte, 0, wx.ALL, 10)

        s.Add(wx.StaticText(self, label="&Liens et champs :"), 0, wx.LEFT, 10)
        self.liste = wx.ListCtrl(self, style=wx.LC_REPORT | wx.LC_SINGLE_SEL)
        set_accessible_name(self.liste, "Liens et champs")
        for i, (nom, largeur) in enumerate((
                ("Description", 300), ("Nature", 230), ("Page", 60),
                ("État", 220))):
            self.liste.InsertColumn(i, nom, width=largeur)
        for i, p in enumerate(self._presents):
            self.liste.InsertItem(i, self._textes[i] or "(sans description)")
            nature = {LIEN: "lien vers ", CHAMP: ""}.get(p.genre, "annotation ")
            self.liste.SetItem(i, 1, nature + p.detail)
            self.liste.SetItem(i, 2, str(p.page + 1))
            self.liste.SetItem(i, 3, self._etat(p))
        s.Add(self.liste, 1, wx.EXPAND | wx.ALL, 10)

        s.Add(wx.StaticText(self, label="&Description de l'élément choisi :"),
              0, wx.LEFT, 10)
        self.champ = wx.TextCtrl(self)
        set_accessible_name(self.champ, "Description de l'élément choisi")
        s.Add(self.champ, 0, wx.EXPAND | wx.ALL, 10)

        bas = wx.StdDialogButtonSizer()
        bas.AddButton(wx.Button(self, wx.ID_OK, "&Baliser et décrire"))
        bas.AddButton(wx.Button(self, wx.ID_CANCEL, "Annuler"))
        bas.Realize()
        s.Add(bas, 0, wx.ALL | wx.ALIGN_RIGHT, 10)
        self.SetSizer(s)
        theme.habiller(self)

        self.liste.Bind(wx.EVT_LIST_ITEM_SELECTED, self._sur_selection)
        self.champ.Bind(wx.EVT_TEXT, self._sur_texte)
        self.liste.Select(0)
        self.liste.Focus(0)
        self.liste.SetFocus()

    @staticmethod
    def _etat(p) -> str:
        balise = "balisé" if p.balise else "à baliser"
        return balise + (", décrit" if p.description else
                         ", description proposée" if p.proposition
                         else ", à décrire")

    def _sur_selection(self, event):
        self._courant = -1
        self.champ.SetValue(self._textes[event.GetIndex()])
        self._courant = event.GetIndex()

    def _sur_texte(self, event):
        if self._courant >= 0:
            self._textes[self._courant] = self.champ.GetValue()
            self.liste.SetItem(self._courant, 0,
                               self.champ.GetValue() or "(sans description)")
        event.Skip()

    def descriptions(self) -> dict:
        """{(page, rang): description}"""
        return {(p.page, p.rang): t for p, t
                in zip(self._presents, self._textes, strict=True)}

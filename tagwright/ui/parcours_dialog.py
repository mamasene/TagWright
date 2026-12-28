"""Le parcours guidé : où en est le document, et quoi faire ensuite."""

import wx

from ..core.parcours import A_FAIRE, A_VOUS
from . import theme
from .a11y import set_accessible_name


class ParcoursDialog(wx.Dialog):

    def __init__(self, parent, etapes, courante=None):
        super().__init__(parent, title="Parcours guidé", size=(820, 500),
                         style=wx.DEFAULT_DIALOG_STYLE | wx.RESIZE_BORDER)
        self._etapes = etapes
        restantes = [i for i, e in enumerate(etapes) if e.etat == A_FAIRE]
        s = wx.BoxSizer(wx.VERTICAL)
        texte = wx.StaticText(self, label=(
            (f"{len(restantes)} étape(s) à faire. "
             f"La prochaine : {etapes[restantes[0]].titre}."
             if restantes else
             "Rien d'urgent. Il reste ce que vous seul pouvez vérifier.")
            + " Entrée ouvre l'étape choisie."))
        texte.Wrap(780)
        s.Add(texte, 0, wx.ALL, 10)
        s.Add(wx.StaticText(self, label="É&tapes :"), 0, wx.LEFT, 10)
        self.liste = wx.ListCtrl(self, style=wx.LC_REPORT | wx.LC_SINGLE_SEL)
        set_accessible_name(self.liste, "Étapes")
        for i, (nom, largeur) in enumerate((
                ("Étape", 240), ("État", 140), ("Détail", 390))):
            self.liste.InsertColumn(i, nom, width=largeur)
        for i, e in enumerate(etapes):
            self.liste.InsertItem(i, e.titre)
            self.liste.SetItem(i, 1, e.etat)
            self.liste.SetItem(i, 2, e.detail)
        s.Add(self.liste, 1, wx.EXPAND | wx.ALL, 10)
        bas = wx.BoxSizer(wx.HORIZONTAL)
        self.btn_faire = wx.Button(self, wx.ID_OK, "&Ouvrir cette étape")
        self.btn_faire.SetDefault()
        bas.Add(self.btn_faire, 0, wx.RIGHT, 8)
        bas.Add(wx.Button(self, wx.ID_CANCEL, "Fermer"))
        s.Add(bas, 0, wx.ALL | wx.ALIGN_RIGHT, 10)
        self.SetSizer(s)
        theme.habiller(self)
        self.liste.Bind(wx.EVT_LIST_ITEM_ACTIVATED,
                        lambda _e: self.EndModal(wx.ID_OK))
        depart = restantes[0] if restantes else next(
            (i for i, e in enumerate(etapes)
             if e.etat == A_VOUS and e.id != courante), 0)
        self.liste.Select(depart)
        self.liste.Focus(depart)
        self.liste.SetFocus()

    def choisie(self) -> str:
        i = self.liste.GetFirstSelected()
        return self._etapes[max(i, 0)].id

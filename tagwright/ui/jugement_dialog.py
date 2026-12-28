"""Recueillir le jugement de l'auditeur sur un critère ou une règle."""

import wx

from ..core.validations import CONFORME, NON_APPLICABLE, NON_CONFORME
from . import theme
from .a11y import set_accessible_name

_CHOIX = (("Pas encore jugé", None), ("Conforme", CONFORME),
          ("Non conforme", NON_CONFORME),
          ("Non applicable", NON_APPLICABLE))


class JugementDialog(wx.Dialog):

    def __init__(self, parent, question, details, jugement=None, auditeur=""):
        super().__init__(parent, title="Votre jugement", size=(640, 460),
                         style=wx.DEFAULT_DIALOG_STYLE | wx.RESIZE_BORDER)
        jugement = jugement or {}
        s = wx.BoxSizer(wx.VERTICAL)
        # Texte fixe : NVDA le lit à l'ouverture de la boîte.
        texte = wx.StaticText(self, label=f"{question}\n{details}".strip())
        texte.Wrap(600)
        s.Add(texte, 0, wx.ALL, 10)

        self.verdict = wx.RadioBox(
            self, label="Verdict", choices=[c[0] for c in _CHOIX],
            majorDimension=1, style=wx.RA_SPECIFY_COLS)
        valeurs = [c[1] for c in _CHOIX]
        self.verdict.SetSelection(valeurs.index(jugement.get("verdict")))
        s.Add(self.verdict, 0, wx.EXPAND | wx.ALL, 10)

        s.Add(wx.StaticText(self, label="&Commentaire (preuve, page…) :"),
              0, wx.LEFT, 10)
        self.commentaire = wx.TextCtrl(
            self, value=jugement.get("commentaire", ""),
            style=wx.TE_MULTILINE)
        set_accessible_name(self.commentaire, "Commentaire")
        s.Add(self.commentaire, 1, wx.EXPAND | wx.ALL, 10)

        s.Add(wx.StaticText(self, label="&Nom de l'auditeur (facultatif, "
                                        "repris dans le rapport) :"),
              0, wx.LEFT, 10)
        self.auditeur = wx.TextCtrl(self, value=auditeur)
        set_accessible_name(self.auditeur, "Nom de l'auditeur, facultatif")
        s.Add(self.auditeur, 0, wx.EXPAND | wx.ALL, 10)

        bas = wx.StdDialogButtonSizer()
        bas.AddButton(wx.Button(self, wx.ID_OK, "Enregistrer"))
        bas.AddButton(wx.Button(self, wx.ID_CANCEL, "Annuler"))
        bas.Realize()
        s.Add(bas, 0, wx.ALL | wx.ALIGN_RIGHT, 10)
        self.SetSizer(s)
        theme.habiller(self)
        self.verdict.SetFocus()

    def resultat(self) -> tuple:
        """(verdict ou None, commentaire, auditeur)"""
        return (_CHOIX[self.verdict.GetSelection()][1],
                self.commentaire.GetValue(),
                self.auditeur.GetValue().strip())

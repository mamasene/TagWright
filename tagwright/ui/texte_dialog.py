"""Modifier le texte d'un paragraphe, d'un titre ou d'une cellule."""

import wx

from . import theme
from .a11y import set_accessible_name, touche_repetee

_AIDE = ("Corrigez le texte, puis appuyez sur Entrée. La police, la taille et "
         "la couleur sont conservées. Ce changement sera visible dans le "
         "document ; Ctrl+Z l'annule.")


class TexteDialog(wx.Dialog):

    def __init__(self, parent, role, texte):
        super().__init__(parent, title="Modifier le texte", size=(640, 380),
                         style=wx.DEFAULT_DIALOG_STYLE | wx.RESIZE_BORDER)
        s = wx.BoxSizer(wx.VERTICAL)
        aide = wx.StaticText(self, label=_AIDE)
        aide.Wrap(self.FromDIP(590))
        s.Add(aide, 0, wx.ALL, 10)
        s.Add(wx.StaticText(self, label=f"&Texte de l'élément {role} :"),
              0, wx.LEFT, 10)
        self.texte = wx.TextCtrl(self, value=texte, style=wx.TE_MULTILINE)
        set_accessible_name(self.texte, f"Texte de l'élément {role}")
        self.texte.Bind(wx.EVT_KEY_DOWN, self._sur_touche)
        s.Add(self.texte, 1, wx.EXPAND | wx.ALL, 10)

        bas = wx.StdDialogButtonSizer()
        bas.AddButton(wx.Button(self, wx.ID_OK, "Appliquer"))
        bas.AddButton(wx.Button(self, wx.ID_CANCEL, "Annuler"))
        bas.Realize()
        s.Add(bas, 0, wx.ALL | wx.ALIGN_RIGHT, 10)
        self.SetSizer(s)
        theme.habiller(self)
        self.texte.SetFocus()
        self.texte.SetInsertionPoint(0)

    def _sur_touche(self, event):
        # Un paragraphe n'a pas de retour à la ligne à lui : Entrée applique.
        if event.GetKeyCode() in (wx.WXK_RETURN, wx.WXK_NUMPAD_ENTER):
            if not touche_repetee(event):
                self.EndModal(wx.ID_OK)
        else:
            event.Skip()

    def resultat(self) -> str:
        return self.texte.GetValue()

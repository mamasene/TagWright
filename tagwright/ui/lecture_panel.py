"""
Onglet « Ordre de lecture » : le document en texte continu, tel que l'arbre le
donne à un lecteur d'écran. Entrée va à l'élément de la ligne.
"""

import wx

from .a11y import set_accessible_name


class LecturePanel(wx.Panel):

    def __init__(self, parent, on_aller_au_noeud=None):
        super().__init__(parent)
        self._on_aller = on_aller_au_noeud
        self._noeuds = []
        s = wx.BoxSizer(wx.VERTICAL)
        s.Add(wx.StaticText(self, label=(
            "Ce que dit un lecteur d'écran, dans l'ordre. "
            "Entrée va à l'élément dans l'arbre.")), 0, wx.ALL, 8)
        self.texte = wx.TextCtrl(self, style=(
            wx.TE_MULTILINE | wx.TE_READONLY | wx.TE_DONTWRAP | wx.TE_RICH2))
        set_accessible_name(self.texte, "Ordre de lecture")
        self.texte.Bind(wx.EVT_CHAR_HOOK, self._sur_touche)
        s.Add(self.texte, 1, wx.EXPAND | wx.ALL, 8)
        self.SetSizer(s)

    def charger(self, lignes):
        self._noeuds = [n for _, n in lignes]
        self.texte.SetValue("\n".join(
            " ".join(t.split()) for t, _ in lignes))
        self.texte.SetInsertionPoint(0)

    def _sur_touche(self, event):
        if event.GetKeyCode() in (wx.WXK_RETURN, wx.WXK_NUMPAD_ENTER):
            self.aller()
        else:
            event.Skip()

    def noeud_courant(self):
        _, _, ligne = self.texte.PositionToXY(self.texte.GetInsertionPoint())
        return self._noeuds[ligne] if ligne < len(self._noeuds) else None

    def aller(self):
        noeud = self.noeud_courant()
        if noeud is not None and self._on_aller:
            self._on_aller(noeud)

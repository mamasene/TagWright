"""
Attendre que le curseur se pose avant de mettre à jour ce qui en dépend.

Windows ne prévient le lecteur d'écran du nouvel élément qu'une fois la flèche
entièrement traitée. Tout ce qu'on fait à ce moment-là retarde donc la parole,
et chaque contrôle modifié lui envoie un événement de plus à trier. La fiche,
l'aperçu et le reste suivent quand le curseur s'arrête, ou dès qu'une touche va
s'en servir.
"""

import wx

DELAI = 150          # millisecondes ; une touche gardée se répète toutes les 33

# Ce qui quitte la liste ou agit sur la ligne : la fiche doit être à jour.
_AGISSENT = {wx.WXK_RETURN, wx.WXK_NUMPAD_ENTER, wx.WXK_TAB, wx.WXK_ESCAPE,
             wx.WXK_SPACE, wx.WXK_DELETE, wx.WXK_ALT, wx.WXK_CONTROL,
             wx.WXK_WINDOWS_MENU, wx.WXK_MENU,
             *range(wx.WXK_F1, wx.WXK_F12 + 1)}


class Repos:

    def __init__(self, liste, afficher):
        """afficher(ligne) : la mise à jour à faire une fois le curseur posé."""
        self._liste, self._afficher = liste, afficher
        self._attente = None             # (ligne,) ou None
        self._minuteur = None
        liste.Bind(wx.EVT_CHAR_HOOK, self._sur_touche)
        liste.Bind(wx.EVT_KILL_FOCUS, self._sur_depart)

    def demander(self, ligne):
        self._attente = (ligne,)
        if not self._liste.HasFocus():
            self.finir()                 # personne n'est en train de parcourir
        elif self._minuteur is None:
            self._minuteur = wx.CallLater(DELAI, self.finir)
        else:
            self._minuteur.Start(DELAI)

    def annuler(self):
        """La fiche vient d'être remplie autrement, ou la liste a changé."""
        self._attente = None

    def finir(self):
        """Met la fiche à jour maintenant, si elle ne l'est pas."""
        attente, self._attente = self._attente, None
        if attente is not None and self._liste:
            self._afficher(attente[0])

    def _sur_touche(self, event):
        if event.GetKeyCode() in _AGISSENT:
            self.finir()
        event.Skip()

    def _sur_depart(self, event):
        event.Skip()
        self.finir()

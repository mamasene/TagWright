"""
Le corps de la fenêtre : la liste des vues à gauche, la vue choisie à droite.

La liste est une vraie liste Windows, comme les catégories des paramètres de
NVDA : les flèches changent de vue, Entrée va dans la vue. Sans document, un
écran d'accueil prend toute la place.
"""

import wx

from . import dessin, theme
from .a11y import set_accessible_name

(DOCUMENT, CORRIGER, JUGER, STRUCTURE, LECTURE, COULEURS,
 LIVRER) = range(7)


class Vues(wx.Panel):

    def __init__(self, parent, accueil, sur_vue):
        """
        accueil : fonction(parent) -> écran affiché sans document.
        sur_vue : prévenue du numéro de la vue qui vient de s'afficher.
        """
        super().__init__(parent)
        self._sur_vue = sur_vue
        self._pages = []             # (nom, explication, zones)
        self.gauche = wx.Panel(self)
        self.droite = wx.Panel(self)

        g = wx.BoxSizer(wx.VERTICAL)
        self.nom = theme.titre(self.gauche, taille=1.15)
        self.etat = wx.StaticText(self.gauche, label="", style=(
            wx.ST_NO_AUTORESIZE | wx.ST_ELLIPSIZE_END))
        g.Add(self.nom, 0, wx.EXPAND | wx.LEFT | wx.RIGHT | wx.TOP, 16)
        g.AddSpacer(4)
        g.Add(self.etat, 0, wx.EXPAND | wx.LEFT | wx.RIGHT, 16)
        # Windows nomme une liste d'après le texte qui la précède.
        etiquette = wx.StaticText(self.gauche, label="Vues")
        self.liste = wx.ListCtrl(self.gauche, style=(
            wx.LC_REPORT | wx.LC_SINGLE_SEL | wx.LC_NO_HEADER
            | wx.BORDER_NONE))
        self.liste.InsertColumn(0, "Vue")
        theme.rangees(self.liste, 42)
        theme.etirer(self.liste, 0, retrait=0)
        theme.fond(self.liste, theme.PETROLE)
        self.liste.SetFont(self.liste.GetFont().Scaled(1.1))
        if theme.palette_active():
            dessin.peindre(self.liste, self._peindre, par_ligne=True)
        for c in (self.nom, self.etat, etiquette, self.liste):
            theme.encre(c, theme.PAGE)
        set_accessible_name(self.liste, "Vues")
        g.AddSpacer(20)
        g.Add(etiquette, 0, wx.EXPAND | wx.LEFT | wx.RIGHT, 16)
        g.Add(self.liste, 1, wx.EXPAND | wx.TOP, 4)
        self.gauche.SetSizer(g)

        d = wx.BoxSizer(wx.VERTICAL)
        self.titre = theme.titre(self.droite)
        self.aide = wx.StaticText(self.droite, label="", style=(
            wx.ST_NO_AUTORESIZE | wx.ST_ELLIPSIZE_END))
        self.livre = wx.Simplebook(self.droite)
        d.Add(self.titre, 0, wx.EXPAND | wx.LEFT | wx.RIGHT | wx.TOP, 16)
        d.AddSpacer(4)
        d.Add(self.aide, 0, wx.EXPAND | wx.LEFT | wx.RIGHT, 16)
        d.AddSpacer(8)
        d.Add(self.livre, 1, wx.EXPAND | wx.ALL, 8)
        self.droite.SetSizer(d)

        self.accueil = accueil(self)
        s = wx.BoxSizer(wx.HORIZONTAL)
        self.gauche.SetMinSize(self.FromDIP(wx.Size(220, -1)))
        s.Add(self.gauche, 0, wx.EXPAND)
        s.Add(self.droite, 1, wx.EXPAND)
        s.Add(self.accueil, 1, wx.EXPAND)
        self.SetSizer(s)

        self.liste.Bind(wx.EVT_LIST_ITEM_SELECTED, self._sur_choix)
        self.liste.Bind(wx.EVT_LIST_ITEM_DESELECTED, self._sur_abandon)
        self.liste.Bind(wx.EVT_LIST_ITEM_ACTIVATED,
                        lambda _e: self.entrer())

    # ------------------------------------------------------ construction
    def AddPage(self, page, nom, explication="", zones=()):
        """zones : (conteneur, fonction qui y place le focus), pour F6."""
        rang = len(self._pages)
        self._pages.append((nom, explication, list(zones)))
        self.livre.AddPage(page, nom)
        self.liste.InsertItem(rang, nom)
        if rang == 0:
            self.SetSelection(0)

    def habiller(self):
        theme.habiller(self)
        for c in (self.gauche, self.liste):
            theme.fond(c, theme.PETROLE)

    def _peindre(self, dc, taille, etat, rang):
        """Une ligne : le trait ambre de la vue choisie, le nom, le reste."""
        dip = self.FromDIP
        dc.SetBackground(wx.Brush(wx.Colour(theme.PETROLE)))
        dc.Clear()
        choisie = rang == self.GetSelection()
        cadre = wx.Rect(taille).Deflate(dip(8), dip(2))
        if choisie or etat & dessin.SURVOL:
            dessin.arrondi(dc, cadre, dip(6), theme.PETROLE_CLAIR,
                           theme.PAGE if choisie and self.liste.HasFocus()
                           else None, dip(2))
        if choisie:
            dessin.arrondi(dc, wx.Rect(
                cadre.x + dip(5), cadre.y + dip(8), dip(4),
                cadre.height - dip(16)), dip(2), theme.AMBRE)
        nom, _, reste = self.liste.GetItemText(rang).partition(", ")
        dc.SetTextForeground(wx.Colour(theme.PAGE))
        if choisie:
            dc.SetFont(self.liste.GetFont().Bold())
        dc.DrawLabel(nom, wx.Rect(
            cadre.x + dip(18), 0, cadre.width, taille.height),
            wx.ALIGN_CENTER_VERTICAL)
        if reste:
            dc.SetFont(self.GetFont().Bold())
            large = max(dc.GetTextExtent(reste).width + dip(14), dip(26))
            haut = dip(22)
            pastille = wx.Rect(cadre.Right - large - dip(8),
                               (taille.height - haut) // 2, large, haut)
            # Ambre : à corriger. Les autres comptes restent discrets.
            urgent = rang == CORRIGER
            dessin.arrondi(dc, pastille, haut / 2,
                           theme.AMBRE if urgent else theme.PETROLE,
                           None if urgent else theme.PAGE)
            dc.SetTextForeground(wx.Colour(
                theme.PETROLE if urgent else theme.PAGE))
            dc.DrawLabel(reste, pastille, wx.ALIGN_CENTER)

    # --------------------------------------------------------- contenu
    def ouvert(self, oui):
        """Un document est ouvert : les vues ; sinon : l'accueil."""
        self.gauche.Show(oui)
        self.droite.Show(oui)
        self.accueil.Show(not oui)
        self.Layout()

    def GetPageCount(self):
        return self.livre.GetPageCount()

    def GetPage(self, i):
        return self.livre.GetPage(i)

    def GetSelection(self):
        return self.livre.GetSelection()

    def SetSelection(self, i):
        change = i != self.livre.GetSelection() or not self.titre.GetLabel()
        self.livre.ChangeSelection(i)
        if self.liste.GetFirstSelected() != i:
            self.liste.Select(i)
            self.liste.Focus(i)
        for rang in range(self.liste.GetItemCount()):
            self.liste.SetItemImage(
                rang, theme.CHOISI if rang == i else theme.SANS)
        self.liste.Refresh()
        nom, explication, _ = self._pages[i]
        self.titre.SetLabel(nom)
        self.aide.SetLabel(explication)
        if change:
            self._sur_vue(i)

    def compter(self, i, reste):
        """Écrit ce qu'il reste à faire : « À corriger, 12 »."""
        texte = self._pages[i][0] + (f", {reste}" if reste else "")
        if self.liste.GetItemText(i) != texte:
            self.liste.SetItemText(i, texte)

    def presenter(self, nom, etat):
        self.nom.SetLabel(nom.replace("&", "&&"))
        self.nom.SetToolTip(nom)
        self.etat.SetLabel(etat)

    # ----------------------------------------------------------- focus
    def _sur_choix(self, event):
        if event.GetIndex() != self.GetSelection():
            self.SetSelection(event.GetIndex())

    def _sur_abandon(self, event):
        # Un clic dans le vide enlève la sélection : on la remet.
        wx.CallAfter(self._remettre)

    def _remettre(self):
        if self and self.liste.GetFirstSelected() < 0:
            self.liste.Select(self.GetSelection())

    def entrer(self):
        """Place le focus dans la vue affichée."""
        zones = self._pages[self.GetSelection()][2]
        if zones:
            zones[0][1]()

    def _zones(self):
        return [(self.liste, self.liste.SetFocus),
                *self._pages[self.GetSelection()][2]]

    def zone_suivante(self, sens=1, depuis=None):
        """F6 et Maj+F6 : la liste des vues, puis chaque partie de la vue."""
        if self.accueil.IsShown():
            self.accueil.focus()
            return
        ou = depuis or wx.Window.FindFocus()
        zones = self._zones()
        rang = next((i for i, (c, _) in enumerate(zones) if ou is not None
                     and (ou is c or c.IsDescendant(ou))), 0)
        zones[(rang + sens) % len(zones)][1]()

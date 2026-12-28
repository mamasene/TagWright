"""
Le corps de la fenêtre : un bandeau avec le nom du document, puis un onglet par
vue. Sans document, un écran d'accueil prend toute la place.

Les onglets sont ceux de Windows : flèches pour passer de l'un à l'autre, Tab
pour entrer dans la vue, Ctrl+Tab de partout. Seul leur dessin est à nous : les
intercalaires d'un dossier, dont celui qui est ouvert se fond dans la page.
"""

import sys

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
        self._pages = []             # (nom, zones)
        self._survol = -1

        self.bandeau = wx.Panel(self)
        self.nom = theme.titre(self.bandeau, taille=1.45)
        self.etat = wx.StaticText(self.bandeau, label="")
        b = wx.BoxSizer(wx.HORIZONTAL)
        b.Add(self.nom, 1, wx.ALIGN_CENTER_VERTICAL | wx.LEFT, 16)
        b.Add(self.etat, 0, wx.ALIGN_CENTER_VERTICAL | wx.LEFT | wx.RIGHT, 16)
        v = wx.BoxSizer(wx.VERTICAL)
        v.Add(b, 0, wx.EXPAND | wx.TOP | wx.BOTTOM, 10)
        self.bandeau.SetSizer(v)

        self.livre = wx.Notebook(self, style=wx.NB_NOPAGETHEME)
        set_accessible_name(self.livre, "Vues")
        self._peints = theme.palette_active() and sys.platform == "win32"
        # Une image vide élargit les onglets qui portent un compte : la
        # pastille prend plus de place que le texte mesuré par Windows.
        vide = wx.Image(*self.FromDIP(wx.Size(16, 8)))
        vide.InitAlpha()
        vide.SetAlpha(bytes(vide.GetWidth() * vide.GetHeight()))
        images = wx.ImageList(vide.GetWidth(), vide.GetHeight())
        images.Add(wx.Bitmap(vide))
        self.livre.AssignImageList(images)

        self.accueil = accueil(self)
        s = wx.BoxSizer(wx.VERTICAL)
        s.Add(self.bandeau, 0, wx.EXPAND)
        s.Add(self.livre, 1, wx.EXPAND)
        s.Add(self.accueil, 1, wx.EXPAND)
        self.SetSizer(s)

        self.livre.Bind(wx.EVT_NOTEBOOK_PAGE_CHANGED, self._sur_onglet)
        self.Bind(wx.EVT_CHAR_HOOK, self._sur_touche)
        if self._peints:
            self.livre.Bind(wx.EVT_PAINT, self._peindre)
            self.livre.Bind(wx.EVT_ERASE_BACKGROUND, lambda _e: None)
            self.livre.Bind(wx.EVT_MOTION, self._sur_souris)
            self.livre.Bind(wx.EVT_LEAVE_WINDOW, self._sur_souris)
            for evenement in (wx.EVT_SET_FOCUS, wx.EVT_KILL_FOCUS,
                              wx.EVT_SIZE):
                self.livre.Bind(evenement, self._redessiner)

    # ------------------------------------------------------ construction
    def AddPage(self, contenu, nom, titre="", zones=()):
        """titre : celui de la vue, si elle n'en compose pas un elle-même.
        zones : (conteneur, fonction qui y place le focus), pour F6."""
        page = wx.Panel(self.livre)
        s = wx.BoxSizer(wx.VERTICAL)
        s.AddSpacer(self.FromDIP(14))
        if titre:
            s.Add(theme.titre(page, titre, 1.5), 0,
                  wx.EXPAND | wx.LEFT | wx.RIGHT, 16)
            s.AddSpacer(self.FromDIP(8))
        contenu.Reparent(page)
        s.Add(contenu, 1, wx.EXPAND | wx.LEFT | wx.RIGHT | wx.BOTTOM, 8)
        page.SetSizer(s)
        self._pages.append((nom, list(zones)))
        self.livre.AddPage(page, nom)

    def habiller(self):
        theme.habiller(self)
        theme.fond(self.bandeau, theme.PETROLE)
        # Après la création des vues, qui prendraient sinon cette taille.
        self.livre.SetFont(self.livre.GetFont().Scaled(1.08))
        self.livre.SetPadding(self.FromDIP(wx.Size(16, 9)))
        for texte in (self.nom, self.etat):
            theme.encre(texte, theme.PAGE)

    # ---------------------------------------------------------- dessin
    def _rect(self, i):
        """La place d'un onglet, demandée à Windows."""
        import ctypes
        from ctypes import wintypes
        r = wintypes.RECT()
        envoyer = ctypes.windll.user32.SendMessageW
        envoyer(ctypes.c_void_p(self.livre.GetHandle()), 0x130A,
                ctypes.c_size_t(i), ctypes.byref(r))
        return wx.Rect(r.left, r.top, r.right - r.left, r.bottom - r.top)

    def _redessiner(self, event):
        event.Skip()
        self._rafraichir()

    def _rafraichir(self):
        """Redessine la bande des onglets, sans toucher à la vue."""
        self.livre.RefreshRect(wx.Rect(
            0, 0, self.livre.GetClientSize().width, self._bas()), False)

    def _bas(self):
        """Le bas de la bande des onglets."""
        return max((r.y + r.height for r in map(
            self._rect, range(self.livre.GetPageCount()))), default=0)

    def _sur_souris(self, event):
        event.Skip()
        i = -1 if event.Leaving() else self.livre.HitTest(
            event.GetPosition())[0]
        if i != self._survol:
            self._survol = i
            self._rafraichir()

    def _peindre(self, _event):
        ecran = wx.PaintDC(self.livre)
        zone, bas = self.livre.GetClientSize(), self._bas()
        ecran.SetPen(wx.TRANSPARENT_PEN)
        ecran.SetBrush(wx.Brush(wx.Colour(theme.PAGE)))
        ecran.DrawRectangle(0, bas, zone.width, zone.height - bas)
        if bas <= 0 or zone.width <= 0:
            return
        # La bande est dessinée à part puis copiée d'un coup : rien ne
        # clignote. SetDoubleBuffered ferait redessiner toute la vue à chaque
        # flèche dans une liste, et retarderait le lecteur d'écran.
        image = wx.Bitmap(zone.width, bas)
        dc = wx.MemoryDC(image)
        self._peindre_bande(dc, zone, bas)
        ecran.Blit(0, 0, zone.width, bas, dc, 0, 0)

    def _peindre_bande(self, dc, zone, bas):
        dip = self.FromDIP
        rects = [self._rect(i) for i in range(self.livre.GetPageCount())]
        choisi = self.GetSelection()
        dc.SetPen(wx.TRANSPARENT_PEN)
        dc.SetBrush(wx.Brush(wx.Colour(theme.PETROLE)))
        dc.DrawRectangle(0, 0, zone.width, bas)
        police = self.livre.GetFont()
        for i, r in enumerate(rects):
            ouvert = i == choisi
            cadre = wx.Rect(r.x + dip(1), 0, r.width - dip(2), bas)
            if ouvert:
                # Plus haut que la bande : le bas, arrondi, sort de la vue.
                dc.SetClippingRegion(0, 0, zone.width, bas)
                dessin.arrondi(dc, wx.Rect(
                    cadre.x, 0, cadre.width, bas + dip(12)), dip(8),
                    theme.PAGE)
                dc.DestroyClippingRegion()
                if self.livre.HasFocus():
                    dessin.arrondi(dc, wx.Rect(cadre).Deflate(
                        dip(4), dip(4)), dip(5), trait=theme.CANARD,
                        epaisseur=dip(3))
            elif i == self._survol:
                dessin.arrondi(dc, wx.Rect(cadre).Deflate(dip(2), dip(4)),
                               dip(6), theme.PETROLE_CLAIR)
            nom, _, reste = self.livre.GetPageText(i).partition(", ")
            dc.SetFont(police.Bold() if ouvert else police)
            large, haut = dc.GetTextExtent(nom)
            petite = self.GetFont().Bold()
            pastille = 0
            if reste:
                dc.SetFont(petite)
                pastille = max(dc.GetTextExtent(reste).width + dip(12),
                               dip(24))
                dc.SetFont(police.Bold() if ouvert else police)
            total = large + (pastille + dip(7) if reste else 0)
            x = cadre.x + (cadre.width - total) // 2
            encre = theme.ENCRE if ouvert else theme.PAGE
            dc.SetTextForeground(wx.Colour(encre))
            dc.DrawText(nom, x, (bas - haut) // 2)
            if reste:
                # Ambre : à corriger. Les autres comptes restent discrets.
                urgent = i == CORRIGER
                h = dip(21)
                rond = wx.Rect(x + large + dip(7), (bas - h) // 2, pastille, h)
                fond, chiffre, trait = (
                    (theme.PETROLE, theme.AMBRE, None) if urgent and ouvert
                    else (theme.AMBRE, theme.PETROLE, None) if urgent
                    else (None, encre, encre))
                dessin.arrondi(dc, rond, h / 2, fond, trait)
                dc.SetFont(petite)
                dc.SetTextForeground(wx.Colour(chiffre))
                dc.DrawLabel(reste, rond, wx.ALIGN_CENTER)

    # --------------------------------------------------------- contenu
    def ouvert(self, oui):
        """Un document est ouvert : les vues ; sinon : l'accueil."""
        self.bandeau.Show(oui)
        self.livre.Show(oui)
        self.accueil.Show(not oui)
        self.Layout()

    def GetPageCount(self):
        return self.livre.GetPageCount()

    def GetPage(self, i):
        return self.livre.GetPage(i)

    def GetSelection(self):
        return self.livre.GetSelection()

    def SetSelection(self, i):
        self.livre.SetSelection(i)

    def compter(self, i, reste):
        """Écrit ce qu'il reste à faire : « À corriger, 12 »."""
        texte = self._pages[i][0] + (f", {reste}" if reste else "")
        if self.livre.GetPageText(i) != texte:
            self.livre.SetPageText(i, texte)
            if self._peints:
                self.livre.SetPageImage(i, 0 if reste else -1)
            self._rafraichir()

    def presenter(self, nom, etat, urgent=False):
        self.nom.SetLabel(nom.replace("&", "&&"))
        self.nom.SetToolTip(nom)
        self.etat.SetLabel(etat)
        theme.encre(self.etat, theme.AMBRE if urgent else theme.PAGE)
        self.bandeau.Layout()

    # ----------------------------------------------------------- focus
    def _sur_onglet(self, event):
        event.Skip()
        if event.GetEventObject() is self.livre and event.GetSelection() >= 0:
            self._rafraichir()
            self._sur_vue(event.GetSelection())

    def _sur_touche(self, event):
        """
        Entrée, sur un onglet, va dans la vue. Ctrl+Tab, de partout, va à
        l'onglet suivant et y laisse le focus : il est dit en entier.
        """
        if event.GetKeyCode() in (wx.WXK_RETURN, wx.WXK_NUMPAD_ENTER) \
                and wx.Window.FindFocus() is self.livre:
            self.entrer()
            return
        if event.GetKeyCode() != wx.WXK_TAB or not event.ControlDown() \
                or event.AltDown() or not self.livre.IsShown():
            event.Skip()
            return
        sens = -1 if event.ShiftDown() else 1
        self.livre.SetFocus()
        self.SetSelection((self.GetSelection() + sens) % self.GetPageCount())

    def entrer(self):
        """Place le focus dans la vue affichée."""
        zones = self._pages[self.GetSelection()][1]
        if zones:
            zones[0][1]()

    def _zones(self):
        return [(self.livre, self.livre.SetFocus),
                *self._pages[self.GetSelection()][1]]

    def zone_suivante(self, sens=1, depuis=None):
        """F6 et Maj+F6 : les onglets, puis chaque partie de la vue."""
        if self.accueil.IsShown():
            self.accueil.focus()
            return
        ou = depuis or wx.Window.FindFocus()
        zones = self._zones()
        # Les onglets contiennent les vues : on les cherche en dernier.
        rang = next((i for i, (c, _) in list(enumerate(zones))[:0:-1]
                     if ou is not None and (ou is c or c.IsDescendant(ou))), 0)
        zones[(rang + sens) % len(zones)][1]()

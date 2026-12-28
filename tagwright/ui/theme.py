"""
L'aspect de TagWright : un dossier. Un bandeau sombre, des intercalaires, une
page blanche, et le fil de lecture.

Les contrôles restent ceux de Windows, même quand on les peint (dessin.py). En contraste élevé, ou si Windows
affiche les fenêtres sur fond sombre, on ne touche à aucune couleur.
"""

import sys

import wx

from ..core.mots import accorder
from . import dessin

ENCRE = "#14262B"
CANARD = "#0A5A61"
ROUGE = "#A8231B"
OCRE = "#755000"
VERT = "#1F6B3A"
MARGE = "#EDF2F2"
PAGE = "#FFFFFF"
PETROLE = "#0B2E35"          # le bandeau et ses onglets
PETROLE_CLAIR = "#1D5059"    # l'onglet survolé
AMBRE = "#FFC24B"            # le fil, sur fond sombre seulement
GRIS = "#526A6F"             # contours, texte inactif

# Images de rangees(), dans l'ordre. La première est celle par défaut.
SANS, CHOISI, GRAVE, A_VOIR, FAIT = range(5)


def contraste_eleve() -> bool:
    if sys.platform != "win32":
        return False
    import ctypes

    class HighContrast(ctypes.Structure):
        _fields_ = [("taille", ctypes.c_uint), ("drapeaux", ctypes.c_uint),
                    ("nom", ctypes.c_wchar_p)]
    hc = HighContrast()
    hc.taille = ctypes.sizeof(hc)
    return bool(ctypes.windll.user32.SystemParametersInfoW(
        0x42, hc.taille, ctypes.byref(hc), 0) and hc.drapeaux & 1)


def palette_active() -> bool:
    fond = wx.SystemSettings.GetColour(wx.SYS_COLOUR_WINDOW)
    return not contraste_eleve() and fond.GetLuminance() > 0.5


def fond(fenetre, couleur=PAGE):
    if palette_active():
        fenetre.SetBackgroundColour(wx.Colour(couleur))


def encre(fenetre, couleur=ENCRE):
    if palette_active():
        fenetre.SetForegroundColour(wx.Colour(couleur))
        fenetre.Refresh()


def police_titre(police):
    """
    Bahnschrift, le dessin des panneaux routiers allemands : fait pour être lu
    de loin. Présente dans Windows 10 et 11 ; sinon, le gras habituel.
    """
    titre_ = wx.Font(police)
    if sys.platform == "win32" and titre_.SetFaceName("Bahnschrift SemiBold"):
        return titre_
    return police.Bold()


def titre(parent, texte="", taille=1.7):
    """Un titre. Sa taille suit celle choisie dans Windows."""
    t = wx.StaticText(parent, label=texte, style=wx.ST_NO_AUTORESIZE
                      | wx.ST_ELLIPSIZE_END)
    t.SetFont(police_titre(t.GetFont().Scaled(taille)))
    encre(t)
    return t


def soustitre(parent, texte):
    return titre(parent, texte, 1.15)


def principal(bouton):
    """Le bouton de l'action attendue : un seul par vue."""
    bouton.SetFont(bouton.GetFont().Bold())
    bouton.principal = True
    aerer(bouton)
    return bouton


def aerer(bouton):
    """Assez grand pour être visé, avec de l'air autour des mots."""
    bouton.SetMinSize(wx.DefaultSize)
    bouton.InvalidateBestSize()
    bouton.SetMinSize(wx.Size(
        bouton.GetBestSize().width + bouton.FromDIP(16), bouton.FromDIP(36)))


def _peindre_bouton(bouton, dc, taille, etat):
    dc.SetBackground(wx.Brush(bouton.GetParent().GetBackgroundColour()))
    dc.Clear()
    plein = getattr(bouton, "principal", False)
    actif = bouton.IsEnabled()
    survol = etat & (dessin.SURVOL | dessin.ENFONCE)
    if not actif:
        fond_, texte, trait = MARGE, GRIS, None
    elif plein:
        fond_, texte, trait = PETROLE if survol else CANARD, PAGE, None
    else:
        fond_, texte, trait = MARGE if survol else PAGE, ENCRE, GRIS
    rect = wx.Rect(taille)
    rayon = bouton.FromDIP(6)
    if bouton.HasFocus():
        # Un anneau épais, détaché du bouton : visible sur tous les fonds.
        dessin.arrondi(dc, rect, rayon, trait=ENCRE,
                       epaisseur=bouton.FromDIP(2))
        rect = rect.Deflate(bouton.FromDIP(4))
        rayon -= bouton.FromDIP(2)
    dessin.arrondi(dc, rect, rayon, fond_, trait)
    mots, lettre = dessin.touche(bouton.GetLabel())
    dc.SetTextForeground(wx.Colour(texte))
    dc.DrawLabel(mots, wx.Rect(taille), wx.ALIGN_CENTER,
                 lettre if etat & dessin.SOULIGNER else -1)


def peindre_bouton(b):
    """Peint un bouton de Windows aux couleurs de TagWright."""
    if palette_active():
        dessin.peindre(b, lambda *a: _peindre_bouton(b, *a))


def defilement(champ):
    """Pas de barre de défilement grisée quand tout le texte est visible."""
    if sys.platform != "win32":
        return
    import ctypes
    montrer = ctypes.windll.user32.ShowScrollBar

    def ajuster():
        if champ and champ.IsShown():
            _, hauteur = champ.GetClientSize()
            lignes = champ.GetNumberOfLines()
            montrer(ctypes.c_void_p(champ.GetHandle()), 1,
                    lignes * champ.GetCharHeight() > hauteur)

    def plus_tard(event):
        event.Skip()
        wx.CallAfter(ajuster)
    champ.Bind(wx.EVT_TEXT, plus_tard)
    champ.Bind(wx.EVT_SIZE, plus_tard)


def habiller(fenetre, couleur=PAGE, action=None):
    """Le même aspect pour une vue ou un dialogue, et tout ce qu'il contient.
    action : le bouton à mettre en avant dans un dialogue, sinon celui
    d'Entrée ou OK. « Fermer » n'est jamais mis en avant.
    """
    if isinstance(fenetre, wx.Dialog):
        fond(fenetre, couleur)
        action = action or fenetre.GetDefaultItem() \
            or wx.Window.FindWindowById(wx.ID_OK, fenetre)
        if isinstance(action, wx.Button) \
                and action.GetLabelText() != "Fermer":
            principal(action)
    elif isinstance(fenetre, (wx.Panel, wx.SplitterWindow, wx.BookCtrlBase)):
        fond(fenetre, couleur)
    elif isinstance(fenetre, wx.Button):
        aerer(fenetre)
        peindre_bouton(fenetre)
    elif isinstance(fenetre, wx.StaticText):
        if "(s)" in fenetre.GetLabel():
            fenetre.SetLabel(accorder(fenetre.GetLabel()))
    elif isinstance(fenetre, wx.ListCtrl):
        if fenetre.InReportView() \
                and fenetre.GetImageList(wx.IMAGE_LIST_SMALL) is None:
            rangees(fenetre, 26)
    elif isinstance(fenetre, wx.TextCtrl):
        if not fenetre.IsEditable():
            fond(fenetre, MARGE)         # se lit, ne s'écrit pas
            fenetre.SetMargins(fenetre.FromDIP(6))
        if fenetre.IsMultiLine() and not fenetre.HasFlag(wx.TE_NO_VSCROLL):
            defilement(fenetre)
    for enfant in fenetre.GetChildren():
        habiller(enfant, couleur)


def rangees(liste, hauteur=28):
    """
    Donne de l'air aux lignes d'une liste, et un trait de marge à celles qui
    le demandent (SetItemImage). Le trait double un mot déjà écrit.
    """
    large, haut = liste.FromDIP(wx.Size(8, hauteur))
    images = wx.ImageList(large, haut)
    couleurs = (None, CANARD, ROUGE, OCRE, VERT)
    for couleur in couleurs:
        image = wx.Image(large, haut)
        image.InitAlpha()
        alpha = bytearray(large * haut)
        if couleur is not None and palette_active():
            c = wx.Colour(couleur)
            image.SetRGB(wx.Rect(0, 0, large, haut),
                         c.Red(), c.Green(), c.Blue())
            for y in range(haut):
                for x in range(large // 2):
                    alpha[y * large + x] = 255
        image.SetAlpha(bytes(alpha))
        images.Add(wx.Bitmap(image))
    liste.AssignImageList(images, wx.IMAGE_LIST_SMALL)


def rangees_arbre(arbre, hauteur=26):
    """Des lignes aérées, comme celles des listes."""
    if sys.platform == "win32":
        import ctypes
        ctypes.windll.user32.SendMessageW(
            ctypes.c_void_p(arbre.GetHandle()), 0x111B,
            ctypes.c_size_t(arbre.FromDIP(hauteur)), 0)


def etirer(liste, colonne, retrait=4):
    """La colonne prend la largeur qui reste : pas de texte coupé, ni de vide."""
    def ajuster(event):
        event.Skip()
        # Plus tard : pendant l'événement, Windows garderait une barre de
        # défilement devenue inutile.
        wx.CallAfter(placer)

    def placer():
        if not liste:
            return
        autres = sum(liste.GetColumnWidth(i)
                     for i in range(liste.GetColumnCount()) if i != colonne)
        reste = liste.GetClientSize().width - autres - retrait
        if reste > 120 and reste != liste.GetColumnWidth(colonne):
            liste.SetColumnWidth(colonne, reste)
    liste.Bind(wx.EVT_SIZE, ajuster)


def defiler(panneau):
    """
    Un ScrolledPanel qui défile de haut en bas quand la fenêtre est petite,
    et jamais de gauche à droite : il garde la largeur de la fenêtre.
    """
    panneau.SetupScrolling(scroll_x=False)

    def ajuster():
        if panneau:
            panneau.SetVirtualSize(wx.Size(
                panneau.GetClientSize().width,
                panneau.GetSizer().CalcMin().height))
            panneau.Layout()

    def plus_tard(event):
        event.Skip()
        wx.CallAfter(ajuster)
    panneau.Bind(wx.EVT_SIZE, plus_tard)


def au_plus_juste(panneau, liste):
    """
    Donne au panneau la hauteur exacte de son contenu : le reste va à la liste
    placée au-dessus, dont la ligne choisie reste visible. Le calcul de wxPython se trompe dès que des boutons
    peuvent passer à la ligne.
    """
    dessus = panneau.GetParent()

    def ajuster():
        if not panneau or dessus.GetClientSize().width < 50:
            return
        panneau.SetSize(wx.Size(dessus.GetClientSize().width, 2000))
        panneau.Layout()
        bas = max((c.GetRect().Bottom for c in panneau.GetChildren()
                   if c.IsShown()), default=0) + panneau.FromDIP(16)
        panneau.SetMinSize(wx.Size(-1, bas))
        dessus.Layout()
        if liste.GetFirstSelected() >= 0:
            liste.EnsureVisible(liste.GetFirstSelected())

    def plus_tard(event):
        event.Skip()
        wx.CallAfter(ajuster)
    dessus.Bind(wx.EVT_SIZE, plus_tard)
    return ajuster


def deux_colonnes(cloison, gauche, droite, part, voulu=lambda: True,
                  minimum=760):
    """La colonne de droite ne reste que si la fenêtre est assez large."""
    def ajuster():
        if not cloison:
            return
        large = cloison.GetSize().width
        montrer = voulu() and large > cloison.FromDIP(minimum)
        if montrer and not cloison.IsSplit():
            droite.Show()
            cloison.SplitVertically(gauche, droite, int(large * part))
        elif not montrer and cloison.IsSplit():
            cloison.Unsplit(droite)

    def plus_tard(event):
        event.Skip()
        wx.CallAfter(ajuster)
    cloison.Bind(wx.EVT_SIZE, plus_tard)
    return ajuster


def partager(cloison, part=0.5):
    """Place la séparation dès que la fenêtre a sa vraie taille."""
    def longueur():
        taille = cloison.GetSize()
        return taille.width if cloison.GetSplitMode() == wx.SPLIT_VERTICAL \
            else taille.height

    def placer(event):
        event.Skip()
        if cloison.IsSplit() and longueur() > 350:
            cloison.Unbind(wx.EVT_SIZE, handler=placer)
            wx.CallAfter(centrer)

    def centrer():
        if cloison:
            cloison.SetSashPosition(int(longueur() * part))
    cloison.Bind(wx.EVT_SIZE, placer)

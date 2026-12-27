"""
L'aspect de TagWright : une page blanche, une marge, un trait de couleur.

Les contrôles restent ceux de Windows. En contraste élevé, ou si Windows
affiche les fenêtres sur fond sombre, on ne touche à aucune couleur.
"""

import sys

import wx

ENCRE = "#14262B"
CANARD = "#0A5A61"
ROUGE = "#A8231B"
OCRE = "#755000"
VERT = "#1F6B3A"
MARGE = "#EDF2F2"
PAGE = "#FFFFFF"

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


def titre(parent, texte="", taille=1.7):
    """Un titre. Sa taille suit celle choisie dans Windows."""
    t = wx.StaticText(parent, label=texte, style=wx.ST_NO_AUTORESIZE
                      | wx.ST_ELLIPSIZE_END)
    t.SetFont(t.GetFont().Scaled(taille).MakeBold())
    encre(t)
    return t


def soustitre(parent, texte):
    return titre(parent, texte, 1.15)


def principal(bouton):
    """Le bouton de l'action attendue : un seul par vue."""
    bouton.SetFont(bouton.GetFont().Bold())
    if palette_active():
        bouton.SetBackgroundColour(wx.Colour(CANARD))
        bouton.SetForegroundColour(wx.Colour(PAGE))
    bouton.SetMinSize(bouton.FromDIP(wx.Size(-1, 34)))
    return bouton


def habiller(fenetre, couleur=PAGE):
    """Le même fond pour une vue et les panneaux qu'elle contient."""
    if isinstance(fenetre, (wx.Panel, wx.SplitterWindow, wx.BookCtrlBase)):
        fond(fenetre, couleur)
    elif isinstance(fenetre, wx.TextCtrl) and not fenetre.IsEditable():
        fond(fenetre, MARGE)             # se lit, ne s'écrit pas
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


def etirer(liste, colonne):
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
        reste = liste.GetClientSize().width - autres - 4
        if reste > 120 and reste != liste.GetColumnWidth(colonne):
            liste.SetColumnWidth(colonne, reste)
    liste.Bind(wx.EVT_SIZE, ajuster)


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

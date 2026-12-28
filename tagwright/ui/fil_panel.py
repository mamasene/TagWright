"""
Le fil de lecture, dessiné : une page, et dans sa marge ses balises numérotées
dans l'ordre où un lecteur d'écran les dit.

Destiné aux personnes voyantes. La même chose se lit en toutes lettres dans la
vue « Lecture ». Ces dessins ne prennent jamais le focus.
"""

import wx

from ..core.fil import Etape
from . import theme
from .apercu_panel import ApercuPanel

MARGE_FIL = 164


def dessiner(fenetre, dc, page, etapes, sombre=False):
    """page : wx.Rect. etapes : [(Etape, wx.Rect sur l'écran)]."""
    dip = fenetre.FromDIP
    zone = fenetre.GetClientSize()
    rayon, pas = dip(12), dip(32)
    x = page.x - dip(MARGE_FIL) + rayon + dip(8)
    place = max((zone.height - dip(24)) // pas, 1)
    reste = 0
    etapes = sorted(etapes, key=lambda e: e[1].y)
    if len(etapes) > place:
        reste = len(etapes) - place + 1
        etapes = etapes[:place - 1]
    # Chaque repère à la hauteur de son élément, sans se chevaucher.
    ys = []
    for _, r in etapes:
        y = r.y + min(r.height // 2, dip(14))
        ys.append(max(y, ys[-1] + pas) if ys else max(y, rayon + dip(12)))
    bas = zone.height - rayon - dip(12) - (pas if reste else 0)
    for i in range(len(ys) - 1, -1, -1):
        ys[i] = min(ys[i], bas)
        bas = ys[i] - pas

    if sombre:
        trait, faute, encre, chiffre = (
            theme.AMBRE, theme.AMBRE, theme.PAGE, theme.PETROLE)
    elif theme.palette_active():
        trait, faute, encre, chiffre = (
            theme.CANARD, theme.ROUGE, theme.ENCRE, theme.PAGE)
    else:                       # contraste élevé : les couleurs de Windows
        trait = faute = encre = wx.SystemSettings.GetColour(
            wx.SYS_COLOUR_WINDOWTEXT)
        chiffre = wx.SystemSettings.GetColour(wx.SYS_COLOUR_WINDOW)
    gc = wx.GraphicsContext.Create(dc)

    def stylo(couleur, largeur):
        gc.SetPen(gc.CreatePen(wx.GraphicsPenInfo(
            wx.Colour(couleur)).Width(largeur)))
    police = fenetre.GetFont()
    if len(ys) > 1:
        stylo(trait, dip(2))
        gc.StrokeLine(x, ys[0], x, ys[-1])
    for (etape, r), y in zip(etapes, ys, strict=True):
        couleur = faute if etape.a_corriger else trait
        gc.SetFont(police.Bold() if etape.a_corriger else police,
                   wx.Colour(couleur if etape.a_corriger else encre))
        large, haut = gc.GetTextExtent(etape.nom)
        debut = x + rayon + dip(8)
        gc.DrawText(etape.nom, debut, y - haut / 2)
        # Du nom à l'élément, puis son cadre.
        stylo(couleur, dip(1))
        depart, coude = debut + large + dip(6), page.x - dip(8)
        cible = min(max(y, r.y), r.y + r.height)
        if depart < coude:
            gc.StrokeLine(depart, y, coude, y)
        chemin = gc.CreatePath()
        chemin.MoveToPoint(max(depart, coude), y)
        chemin.AddLineToPoint(r.x - dip(3), cible)
        gc.StrokePath(chemin)
        stylo(couleur, dip(3 if etape.a_corriger else 1))
        gc.SetBrush(wx.TRANSPARENT_BRUSH)
        gc.DrawRoundedRectangle(r.x - dip(3), r.y - dip(3),
                                r.width + dip(6), r.height + dip(6), dip(3))
        gc.SetBrush(wx.Brush(wx.Colour(couleur)))
        gc.SetPen(wx.TRANSPARENT_PEN)
        gc.DrawEllipse(x - rayon, y - rayon, 2 * rayon, 2 * rayon)
        gc.SetFont(police.Bold(), wx.Colour(chiffre))
        large, haut = gc.GetTextExtent(str(etape.numero))
        gc.DrawText(str(etape.numero), x - large / 2, y - haut / 2)
    if reste:
        gc.SetFont(police, wx.Colour(encre))
        gc.DrawText(f"et {reste} autres", x - rayon,
                    zone.height - rayon - dip(22))
    gc.Flush()


class FilPanel(ApercuPanel):
    """La vraie page d'un document, avec son fil de lecture."""

    def __init__(self, parent):
        super().__init__(parent)
        self._etapes = []
        self.SetMinSize(self.FromDIP(wx.Size(330, 200)))

    def _marge(self):
        return self.FromDIP(MARGE_FIL) if self._etapes else 0

    def suivre(self, page, etapes):
        self._etapes = etapes
        self.montrer(page, None)

    def _annoter(self, dc, page, echelle):
        dessiner(self, dc, page, [
            (e, wx.Rect(page.x + int(e.boite[0] * echelle),
                        page.y + page.height - int(e.boite[3] * echelle),
                        max(int((e.boite[2] - e.boite[0]) * echelle), 2),
                        max(int((e.boite[3] - e.boite[1]) * echelle), 2)))
            for e in self._etapes])


class IllustrationPanel(wx.Panel):
    """L'écran d'accueil : une page d'exemple et son fil de lecture."""

    # nom, puis place sur une page de 100 sur 141.
    ELEMENTS = (("Titre 1", (10, 11, 62, 9)), ("Paragraphe", (10, 27, 80, 13)),
                ("Image", (10, 48, 80, 34)), ("Titre 2", (10, 90, 44, 6)),
                ("Liste", (10, 102, 70, 23)))

    def __init__(self, parent):
        super().__init__(parent)
        self.SetBackgroundStyle(wx.BG_STYLE_PAINT)
        self.SetMinSize(self.FromDIP(wx.Size(460, -1)))
        self.Bind(wx.EVT_PAINT, self._peindre)
        self.Bind(wx.EVT_SIZE, lambda e: (self.Refresh(), e.Skip()))

    def AcceptsFocus(self):
        return False

    AcceptsFocusFromKeyboard = AcceptsFocus

    def _peindre(self, _event):
        dc = wx.AutoBufferedPaintDC(self)
        dc.SetBackground(wx.Brush(wx.Colour(theme.PETROLE)))
        dc.Clear()
        zone, dip = self.GetClientSize(), self.FromDIP
        u = min((zone.width - dip(MARGE_FIL + 56)) / 100,
                (zone.height - dip(72)) / 141)
        if u < 1:
            return
        page = wx.Rect(0, 0, int(100 * u), int(141 * u))
        page.x = (zone.width + dip(MARGE_FIL) - page.width) // 2
        page.y = (zone.height - page.height) // 2
        gc = wx.GraphicsContext.Create(dc)
        gc.SetPen(wx.TRANSPARENT_PEN)

        def forme(couleur, x, y, w, h, rayon=0.0):
            gc.SetBrush(wx.Brush(wx.Colour(couleur)))
            gc.DrawRoundedRectangle(page.x + x * u, page.y + y * u,
                                    w * u, h * u, rayon * u)
        forme(theme.PAGE, 0, 0, 100, 141)
        forme(theme.ENCRE, 10, 12, 62, 7, 1)
        for y, large in ((28, 80), (32.5, 76), (37, 52)):
            forme(theme.GRIS, 10, y, large, 2, 1)
        # L'image : une colline, un soleil.
        forme("#CFE5E7", 10, 48, 80, 34)
        gc.SetBrush(wx.Brush(wx.Colour(theme.AMBRE)))
        gc.DrawEllipse(page.x + 66 * u, page.y + 53 * u, 11 * u, 11 * u)
        colline = gc.CreatePath()
        for i, (x, y) in enumerate(((10, 82), (10, 74), (34, 57), (52, 71),
                                    (62, 65), (90, 79), (90, 82))):
            (colline.AddLineToPoint if i else colline.MoveToPoint)(
                page.x + x * u, page.y + y * u)
        colline.CloseSubpath()
        gc.SetBrush(wx.Brush(wx.Colour(theme.CANARD)))
        gc.FillPath(colline)
        forme(theme.ENCRE, 10, 91, 44, 4.5, 1)
        for y, large in ((104, 58), (112, 62), (120, 48)):
            forme(theme.CANARD, 11, y - 0.4, 2.8, 2.8, 1.4)
            forme(theme.GRIS, 17, y, large, 2, 1)
        gc.Flush()
        dessiner(self, dc, page, [
            (Etape(i, nom, ()), wx.Rect(
                page.x + int(x * u), page.y + int(y * u),
                int(w * u), int(h * u)))
            for i, (nom, (x, y, w, h)) in enumerate(self.ELEMENTS, 1)], True)


def image_icone(t) -> wx.Image:
    """L'icône de TagWright, une page et son repère ambre, sur t pixels."""
    image = wx.Image(t, t)
    image.InitAlpha()
    image.SetAlpha(bytes(t * t))
    gc = wx.GraphicsContext.Create(image)
    gc.SetPen(wx.TRANSPARENT_PEN)
    for couleur, x, y, w, h, r in (
            (theme.PETROLE, 0, 0, 1, 1, .2),
            (theme.PAGE, .36, .16, .46, .68, .04),
            (theme.PETROLE, .45, .3, .28, .09, .02),
            (theme.PETROLE, .45, .5, .2, .09, .02),
            (theme.AMBRE, .12, .2, .16, .6, .08)):
        gc.SetBrush(wx.Brush(wx.Colour(couleur)))
        gc.DrawRoundedRectangle(x * t, y * t, w * t, h * t, r * t)
    gc.Flush()
    return image


def icone() -> wx.IconBundle:
    """L'icône de la fenêtre."""
    lot = wx.IconBundle()
    for t in (16, 20, 24, 32, 48, 64):
        icon = wx.Icon()
        icon.CopyFromBitmap(wx.Bitmap(image_icone(t)))
        lot.AddIcon(icon)
    return lot

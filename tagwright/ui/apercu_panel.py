"""
Aperçu de la page, avec l'élément choisi encadré.

Destiné aux auditeurs voyants. Tout ce qu'il montre est dit en toutes lettres
dans le champ « Emplacement et apparence » des propriétés. Il ne prend jamais le
focus clavier.

La page est dessinée à part, dans un autre fil : une page chargée ne fige pas la
fenêtre, donc ne fait pas attendre le lecteur d'écran.
"""

import threading

import pypdfium2
import wx

from ..core.garde_fou import PDFIUM
from . import theme

GARDEES = 8          # pages déjà dessinées, gardées en mémoire


def _dessiner_page(donnees, page, zone) -> tuple:
    """(échelle, largeur, hauteur, octets RVB)"""
    with PDFIUM:
        pdf = pypdfium2.PdfDocument(donnees)
        try:
            feuille = pdf[page]
            w, h = feuille.get_size()
            echelle = max(min(zone[0] / w, zone[1] / h), 0.05)
            rendu = feuille.render(scale=echelle).to_pil().convert("RGB")
        finally:
            pdf.close()
    return echelle, rendu.width, rendu.height, rendu.tobytes()


class ApercuPanel(wx.Panel):

    def __init__(self, parent):
        super().__init__(parent)
        self.SetBackgroundStyle(wx.BG_STYLE_PAINT)
        self._chemin = None
        self._page = None
        self._boite = None
        self._donnees = None
        self._images = {}           # (page, zone) -> (échelle, bitmap), ou None
        self._en_cours = None       # ce que l'autre fil dessine
        self.Bind(wx.EVT_PAINT, self._dessiner)
        self.Bind(wx.EVT_SIZE, lambda e: (self.Refresh(), e.Skip()))

    def AcceptsFocus(self):
        return False

    AcceptsFocusFromKeyboard = AcceptsFocus

    def ouvrir(self, chemin):
        """Le fichier suffit, tant qu'aucun texte n'a été modifié."""
        self._chemin, self._page = chemin, None
        self._donnees, self._images = None, {}
        self.Refresh()

    def actualiser(self, donnees):
        """Après la modification d'un texte : le document tel qu'il est."""
        self._donnees, self._images = donnees, {}
        self.Refresh()

    def montrer(self, page, boite):
        """page : index, ou None pour la première ; boite : repère de
        contenu.Page."""
        self._page, self._boite = page or 0, boite
        self.Refresh()

    def _marge(self):
        """Largeur réservée à gauche de la page."""
        return 0

    def _annoter(self, dc, page, echelle):
        """À dessiner par-dessus la page (wx.Rect)."""

    def _lire(self):
        # Lu d'un coup : le fichier n'est pas retenu quand on l'enregistre.
        if self._donnees is None:
            with open(self._chemin, "rb") as f:
                self._donnees = f.read()
        return self._donnees

    def _demander(self, cle):
        """Fait dessiner la page dans un autre fil, une à la fois."""
        if self._en_cours is not None:
            return                       # la suivante sera demandée après
        try:
            donnees = self._lire()
        except OSError:
            self._images[cle] = None
            self.Refresh()
            return
        self._en_cours = cle

        def dessiner():
            try:
                image = _dessiner_page(donnees, *cle)
            except Exception:
                image = None
            try:
                wx.CallAfter(self._recevoir, donnees, cle, image)
            except Exception:
                pass                     # l'application vient de se fermer
        threading.Thread(target=dessiner, daemon=True).start()

    def _recevoir(self, donnees, cle, image):
        if not self:
            return
        self._en_cours = None
        if donnees is self._donnees:     # sinon, un autre document est ouvert
            while len(self._images) >= GARDEES:
                del self._images[next(iter(self._images))]
            self._images[cle] = image and (
                image[0], wx.Bitmap.FromBuffer(*image[1:]))
        self.Refresh()

    def _dessiner(self, _event):
        dc = wx.AutoBufferedPaintDC(self)
        # Fond de marge : la page, blanche, s'en détache.
        dc.SetBackground(wx.Brush(
            wx.Colour(theme.MARGE) if theme.palette_active()
            else wx.SystemSettings.GetColour(wx.SYS_COLOUR_WINDOW)))
        dc.Clear()
        if not self._chemin or self._page is None:
            return
        zone = self.GetClientSize()
        cle = (self._page, (max(zone.width - 24 - self._marge(), 1),
                            max(zone.height - 24, 1)))
        if cle not in self._images:
            self._demander(cle)
            return
        if self._images[cle] is None:
            dc.DrawText("Aperçu impossible", 8, 8)
            return
        echelle, bitmap = self._images[cle]
        gauche = (zone.width + self._marge() - bitmap.Width) // 2
        haut = 12
        dc.DrawBitmap(bitmap, gauche, haut)
        self._annoter(dc, wx.Rect(gauche, haut, bitmap.Width, bitmap.Height),
                      echelle)
        if self._boite:
            x0, y0, x1, y1 = (v * echelle for v in self._boite)
            dc.SetPen(wx.Pen(wx.Colour(theme.ROUGE), 3))
            dc.SetBrush(wx.TRANSPARENT_BRUSH)
            x, y = gauche + int(x0) - 3, haut + int(bitmap.Height - y1) - 3
            dc.DrawRectangle(x, y, int(x1 - x0) + 7, int(y1 - y0) + 7)

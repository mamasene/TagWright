"""
Aperçu de la page, avec l'élément choisi encadré.

Destiné aux auditeurs voyants. Tout ce qu'il montre est dit en toutes lettres
dans le champ « Emplacement et apparence » des propriétés. Il ne prend jamais le
focus clavier.
"""

import pypdfium2
import wx

from ..core.garde_fou import PDFIUM
from . import theme


class ApercuPanel(wx.Panel):

    def __init__(self, parent):
        super().__init__(parent)
        self.SetBackgroundStyle(wx.BG_STYLE_PAINT)
        self._chemin = None
        self._page = None
        self._boite = None
        self._image = None          # (page, échelle, bitmap)
        self.Bind(wx.EVT_PAINT, self._dessiner)
        self.Bind(wx.EVT_SIZE, lambda e: (self.Refresh(), e.Skip()))

    def AcceptsFocus(self):
        return False

    AcceptsFocusFromKeyboard = AcceptsFocus

    def ouvrir(self, chemin):
        """TagWright ne change jamais l'apparence : le fichier suffit."""
        self._chemin, self._page, self._image = chemin, None, None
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

    def _bitmap(self, largeur, hauteur):
        pdf = pypdfium2.PdfDocument(self._chemin)
        try:
            page = pdf[self._page]
            w, h = page.get_size()
            echelle = max(min(largeur / w, hauteur / h), 0.05)
            if self._image is None \
                    or self._image[:2] != (self._page, echelle):
                rendu = page.render(scale=echelle).to_pil().convert("RGB")
                self._image = (self._page, echelle, wx.Bitmap.FromBuffer(
                    rendu.width, rendu.height, rendu.tobytes()))
        finally:
            pdf.close()
        return self._image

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
        # Pendant une analyse, le moteur de rendu est pris : ne pas l'attendre,
        # la fenêtre se figerait. L'aperçu est redessiné ensuite.
        if not PDFIUM.acquire(blocking=False):
            return
        try:
            _, echelle, bitmap = self._bitmap(
                zone.width - 24 - self._marge(), zone.height - 24)
        except (pypdfium2.PdfiumError, OSError, ValueError):
            dc.DrawText("Aperçu impossible", 8, 8)
            return
        finally:
            PDFIUM.release()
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

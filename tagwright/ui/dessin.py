"""
Peindre un contrôle Windows sans le remplacer.

Avant de dessiner un bouton ou une ligne de liste, Windows demande à la fenêtre
qui le contient si elle veut s'en charger (NM_CUSTOMDRAW). On répond oui : seul
l'aspect change. Le contrôle, son nom, son clavier et ce qu'en dit un lecteur
d'écran restent ceux de Windows. Au moindre incident, Windows dessine.
"""

import ctypes
import sys
from ctypes import wintypes

import wx

SELECTION, INACTIF, FOCUS, SURVOL, ENFONCE, SOULIGNER = (
    0x1, 0x2 | 0x4, 0x10, 0x40, 0x1, 0x200)

_WM_NOTIFY, _WM_NCDESTROY = 0x4E, 0x82
_NM_CUSTOMDRAW = -12
_AVANT, _AVANT_LIGNE = 0x1, 0x10001
_DEMANDER_LIGNES, _DEJA_FAIT = 0x20, 0x4
_COPIE = 0x00CC0020


class _Entete(ctypes.Structure):
    _fields_ = [("fenetre", ctypes.c_void_p), ("id", ctypes.c_size_t),
                ("code", ctypes.c_int)]


class _Demande(ctypes.Structure):
    _fields_ = [("entete", _Entete), ("etape", wintypes.DWORD),
                ("hdc", ctypes.c_void_p), ("rect", wintypes.RECT),
                ("ligne", ctypes.c_size_t), ("etat", wintypes.UINT),
                ("donnee", ctypes.c_ssize_t)]


# Contrôles peints : poignée -> (contrôle, fonction, par ligne ?)
_peints: dict = {}
_systeme = None


def peindre(controle, fonction, par_ligne=False) -> bool:
    """
    fonction(dc, taille, etat[, ligne]) dessine à partir de (0, 0).
    Faux si le système ne le permet pas : le contrôle garde son aspect.
    """
    global _systeme
    if sys.platform != "win32":
        return False
    try:
        if _systeme is None:
            _systeme = _Systeme()
        _systeme.ecouter(controle.GetParent().GetHandle())
    except (OSError, AttributeError):
        return False
    _peints[controle.GetHandle()] = (controle, fonction, par_ligne)
    return True


class _Systeme:

    def __init__(self):
        c = ctypes
        self.comctl = c.WinDLL("comctl32")
        self.gdi = c.WinDLL("gdi32")
        type_ = c.WINFUNCTYPE(c.c_ssize_t, c.c_void_p, wintypes.UINT,
                              c.c_size_t, c.c_ssize_t, c.c_size_t, c.c_size_t)
        self.comctl.SetWindowSubclass.argtypes = [
            c.c_void_p, type_, c.c_size_t, c.c_size_t]
        self.comctl.RemoveWindowSubclass.argtypes = [
            c.c_void_p, type_, c.c_size_t]
        self.comctl.DefSubclassProc.argtypes = [
            c.c_void_p, wintypes.UINT, c.c_size_t, c.c_ssize_t]
        self.comctl.DefSubclassProc.restype = c.c_ssize_t
        self.gdi.BitBlt.argtypes = [
            c.c_void_p, c.c_int, c.c_int, c.c_int, c.c_int, c.c_void_p,
            c.c_int, c.c_int, wintypes.DWORD]
        # Gardée ici : Windows l'appelle tant qu'une fenêtre existe.
        self.reponse = type_(self._message)

    def ecouter(self, parent):
        if not self.comctl.SetWindowSubclass(parent, self.reponse, 1, 0):
            raise OSError("SetWindowSubclass")

    def _message(self, fenetre, message, w, donnees, _id, _ref):
        if message == _WM_NOTIFY:
            try:
                reponse = self._demande(donnees)
            except Exception:
                reponse = None                   # Windows dessine lui-même
            if reponse is not None:
                return reponse
        elif message == _WM_NCDESTROY:
            self.comctl.RemoveWindowSubclass(fenetre, self.reponse, 1)
        return self.comctl.DefSubclassProc(fenetre, message, w, donnees)

    def _demande(self, adresse):
        entete = _Entete.from_address(adresse)
        if entete.code != _NM_CUSTOMDRAW or entete.fenetre not in _peints:
            return None
        controle, fonction, par_ligne = _peints[entete.fenetre]
        if not controle:                         # détruit, poignée réutilisée
            del _peints[entete.fenetre]
            return None
        d = _Demande.from_address(adresse)
        if par_ligne and d.etape == _AVANT:
            return _DEMANDER_LIGNES
        if d.etape != (_AVANT_LIGNE if par_ligne else _AVANT):
            return None
        r = d.rect
        taille = wx.Size(r.right - r.left, r.bottom - r.top)
        if taille.width <= 0 or taille.height <= 0:
            return None
        image = wx.Bitmap(taille)
        dc = wx.MemoryDC(image)
        dc.SetFont(controle.GetFont())
        fonction(dc, taille, d.etat, *((d.ligne,) if par_ligne else ()))
        self.gdi.BitBlt(d.hdc, r.left, r.top, taille.width, taille.height,
                        dc.GetHandle(), 0, 0, _COPIE)
        dc.SelectObject(wx.NullBitmap)
        return _DEJA_FAIT


# ------------------------------------------------------------------ outils

def arrondi(dc, rect, rayon, fond=None, trait=None, epaisseur=1.0):
    """Un rectangle aux bords lissés."""
    gc = wx.GraphicsContext.Create(dc)
    gc.SetBrush(wx.Brush(wx.Colour(fond)) if fond else wx.TRANSPARENT_BRUSH)
    if trait:
        gc.SetPen(gc.CreatePen(wx.GraphicsPenInfo(
            wx.Colour(trait)).Width(epaisseur)))
    else:
        gc.SetPen(wx.TRANSPARENT_PEN)
    e = epaisseur / 2 if trait else 0
    x, y, w, h = rect
    gc.DrawRoundedRectangle(x + e, y + e, w - 2 * e, h - 2 * e, rayon)
    gc.Flush()


def touche(libelle) -> tuple:
    """« &Valider » -> (« Valider », 0) ; -1 sans lettre soulignée."""
    texte, rang, i = "", -1, 0
    while i < len(libelle):
        if libelle[i] == "&" and i + 1 < len(libelle):
            i += 1
            if libelle[i] != "&":
                rang = len(texte)
        texte += libelle[i]
        i += 1
    return texte, rang

"""
Notifications UI Automation : faire dire un texte au lecteur d'écran sans
déplacer le focus (Windows 10 version 1709 ou plus récent).

Windows ne transmet la notification que si elle vient d'un « fournisseur » qui
appartient à l'application. wxPython n'en donne pas : on en crée un, minimal,
rattaché à la fenêtre. Avec le fournisseur de la fenêtre elle-même
(UiaHostProviderFromHwnd), l'appel réussit mais rien n'est transmis.
"""

import ctypes
import sys
import uuid

_ACTION_TERMINEE = 2          # NotificationKind_ActionCompleted
_TOUT_LIRE = 2                # NotificationProcessing_All
_COTE_SERVEUR = 2             # ProviderOptions_ServerSideProvider
_SANS_INTERFACE = -2147467262                # E_NOINTERFACE

_INTERFACES = {uuid.UUID(texte).bytes_le for texte in (
    "00000000-0000-0000-c000-000000000046",      # IUnknown
    "d6dd68d1-86fd-4332-8666-9abedea2d24c",      # IRawElementProviderSimple
)}

# Fournisseurs déjà créés, par fenêtre. Windows peut les rappeler plus tard :
# ils ne sont jamais libérés (il y en a un par fenêtre, de quelques octets).
_fournisseurs: dict = {}
_systeme = None


def notifier(hwnd: int, message: str) -> bool:
    """Envoie le message. Faux si le système ne le permet pas."""
    global _systeme
    if sys.platform != "win32":
        return False
    try:
        if _systeme is None:
            _systeme = _Systeme()
        return _systeme.envoyer(hwnd, message)
    except (OSError, AttributeError):
        return False                             # Windows trop ancien


class _Systeme:
    """Les fonctions de Windows, et la table du fournisseur."""

    def __init__(self):
        c = ctypes
        self.uia = c.WinDLL("uiautomationcore")
        self.oleaut = c.WinDLL("oleaut32")
        self.oleaut.SysAllocString.argtypes = [c.c_wchar_p]
        self.oleaut.SysAllocString.restype = c.c_void_p
        self.oleaut.SysFreeString.argtypes = [c.c_void_p]
        self.uia.UiaHostProviderFromHwnd.argtypes = [c.c_void_p, c.c_void_p]
        self.uia.UiaRaiseNotificationEvent.argtypes = [
            c.c_void_p, c.c_int, c.c_int, c.c_void_p, c.c_void_p]

        fonction, long_, pointeur = c.WINFUNCTYPE, c.c_long, c.c_void_p
        sorties = c.POINTER(pointeur)
        # Dans l'ordre de l'interface IRawElementProviderSimple.
        self.methodes = [
            fonction(long_, pointeur, pointeur, sorties)(self._interface),
            fonction(c.c_ulong, pointeur)(lambda ce: 1),       # AddRef
            fonction(c.c_ulong, pointeur)(lambda ce: 1),       # Release
            fonction(long_, pointeur, c.POINTER(c.c_int))(self._options),
            fonction(long_, pointeur, c.c_int, sorties)(self._rien),
            fonction(long_, pointeur, c.c_int, pointeur)(self._sans_valeur),
            fonction(long_, pointeur, pointeur)(self._fenetre),
        ]
        self.table = (pointeur * len(self.methodes))(
            *(c.cast(m, pointeur).value for m in self.methodes))

    def envoyer(self, hwnd: int, message: str) -> bool:
        if hwnd not in _fournisseurs:
            # L'objet : l'adresse de la table, puis la fenêtre.
            _fournisseurs[hwnd] = (ctypes.c_void_p * 2)(
                ctypes.addressof(self.table), hwnd)
        texte = self.oleaut.SysAllocString(message)
        activite = self.oleaut.SysAllocString("TagWright")
        try:
            return self.uia.UiaRaiseNotificationEvent(
                ctypes.addressof(_fournisseurs[hwnd]), _ACTION_TERMINEE,
                _TOUT_LIRE, texte, activite) == 0
        finally:
            self.oleaut.SysFreeString(texte)
            self.oleaut.SysFreeString(activite)

    @staticmethod
    def _interface(ce, demande, sortie):
        connue = ctypes.string_at(demande, 16) in _INTERFACES
        sortie[0] = ce if connue else None
        return 0 if connue else _SANS_INTERFACE

    @staticmethod
    def _options(ce, sortie):
        sortie[0] = _COTE_SERVEUR
        return 0

    @staticmethod
    def _rien(ce, _motif, sortie):
        sortie[0] = None
        return 0

    @staticmethod
    def _sans_valeur(ce, _propriete, sortie):
        # Un VARIANT vide : 24 octets en 64 bits, 16 en 32 bits.
        ctypes.memset(sortie, 0, 8 + 2 * ctypes.sizeof(ctypes.c_void_p))
        return 0

    def _fenetre(self, ce, sortie):
        hwnd = (ctypes.c_void_p * 2).from_address(ce)[1]
        return self.uia.UiaHostProviderFromHwnd(hwnd, sortie)

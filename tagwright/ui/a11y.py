"""
Helpers d'accessibilité pour TagWright.

Centralise tout ce qui concerne l'accessibilité de l'interface :
- annonces vocales vers le lecteur d'écran (NVDA)
- noms accessibles cohérents

L'idée : si un jour on doit ajuster la façon dont on parle à NVDA,
on le fait ICI, à un seul endroit, plutôt que dispersé dans tout le code.
"""

import wx

from ..core.mots import accorder
from .notification import notifier


def announce(message: str) -> None:
    """
    Fait dire un message au lecteur d'écran, et l'écrit dans la barre d'état.

    Un changement de la barre d'état n'est pas lu tout seul. On envoie donc une
    notification UI Automation (Windows 10 version 1709 ou plus récent), que
    NVDA et le Narrateur lisent sans déplacer le focus.

    À réserver à ce que le lecteur d'écran ne dit pas déjà : pour un simple
    déplacement du focus, utiliser indiquer().
    """
    message = accorder(message)
    indiquer(message)
    fenetre = wx.GetActiveWindow()
    if fenetre is None and wx.GetApp() is not None:
        fenetre = wx.GetApp().GetTopWindow()
    if fenetre is not None:
        notifier(fenetre.GetHandle(), message)


def indiquer(message: str) -> None:
    """Écrit un message dans la barre d'état, sans le faire dire."""
    wx.LogStatus(accorder(message).replace("%", "%%"))


def boite(message: str, *args, **options) -> int:
    """wx.MessageBox, le texte accordé avec ses nombres."""
    return wx.MessageBox(accorder(message), *args, **options)


def set_accessible_name(window: wx.Window, name: str) -> None:
    """
    Définit le nom accessible d'un contrôle (ce que NVDA lira).

    Beaucoup de bugs d'accessibilité viennent d'un contrôle sans nom clair.
    On passe systématiquement par cette fonction pour ne jamais l'oublier.
    """
    window.SetName(name)
    # GetAccessible peut être None selon la plateforme ; on reste défensif.
    accessible = window.GetAccessible()
    if accessible is not None:
        try:
            accessible.SetName(name)
        except Exception:
            # Certains contrôles ne supportent pas SetName sur l'objet
            # accessible ; SetName sur la fenêtre suffit dans ce cas.
            pass


def touche_repetee(event) -> bool:
    """
    Vrai si la touche est gardée enfoncée : une longue pression sur Entrée ne
    doit pas appliquer plusieurs corrections. C'est le bit 30 de Windows ;
    event.IsAutoRepeat() n'est pas toujours initialisé.
    """
    return bool(event.GetRawKeyFlags() & 1 << 30)

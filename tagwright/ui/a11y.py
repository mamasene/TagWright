"""
Helpers d'accessibilité pour TagWright.

Centralise tout ce qui concerne l'accessibilité de l'interface :
- annonces vocales vers le lecteur d'écran (NVDA)
- noms accessibles cohérents

L'idée : si un jour on doit ajuster la façon dont on parle à NVDA,
on le fait ICI, à un seul endroit, plutôt que dispersé dans tout le code.
"""

import wx


def announce(message: str) -> None:
    """
    Annonce un message au lecteur d'écran (NVDA, Narrateur, JAWS...).

    Utilise wx.Accessible via une notification temporaire. La méthode la plus
    fiable et portable est de passer par un contrôle qui a le focus, mais pour
    une annonce simple "live region", on s'appuie sur le support natif.

    En pratique sous Windows, mettre à jour la barre d'état ou déplacer le focus
    déclenche déjà une annonce. Cette fonction est le point central pour faire
    évoluer cette stratégie sans toucher au reste du code.
    """
    # Sous Windows, wx ne fournit pas d'API "live region" directe et portable.
    # La stratégie retenue en Phase 0 : journaliser + s'appuyer sur le focus.
    # On garde la fonction pour que les phases suivantes aient un point d'entrée.
    wx.LogStatus(message)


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

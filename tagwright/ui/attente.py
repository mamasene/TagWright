"""Exécuter un travail long sans figer la fenêtre."""

import threading
import time

import wx


def executer_avec_attente(parent, message, travail):
    """
    Exécute travail() dans un fil séparé et renvoie son résultat ; une
    exception est transmise. Une boîte d'attente s'ouvre si cela dure.
    """
    issue: dict = {}

    def lancer():
        try:
            issue["resultat"] = travail()
        except BaseException as e:
            issue["erreur"] = e

    fil = threading.Thread(target=lancer, daemon=True)
    fil.start()
    fil.join(0.6)
    if fil.is_alive():
        boite = wx.ProgressDialog(
            "Veuillez patienter", message, parent=parent,
            style=wx.PD_APP_MODAL | wx.PD_ELAPSED_TIME)
        try:
            while fil.is_alive():
                boite.Pulse()
                time.sleep(0.1)
        finally:
            boite.Destroy()
    if "erreur" in issue:
        raise issue["erreur"]
    return issue.get("resultat")

"""
Application wxPython de TagWright.

Crée l'application et lance la fenêtre principale. C'est le point que
main.py et `python -m tagwright` appellent tous les deux.
"""

import wx
from .main_frame import MainFrame


def main():
    app = wx.App()
    frame = MainFrame()
    frame.Show()
    app.MainLoop()

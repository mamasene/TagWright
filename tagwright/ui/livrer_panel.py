"""Vue « Livrer » : enregistrer, valider avec veraPDF, exporter le rapport."""

import wx

from . import theme


class LivrerPanel(wx.Panel):

    def __init__(self, parent, creer_verapdf, enregistrer, exporter):
        """creer_verapdf : fonction(parent) -> VeraPDFPanel."""
        super().__init__(parent)
        s = wx.BoxSizer(wx.VERTICAL)
        s.Add(theme.soustitre(self, "Enregistrer et rendre compte"), 0,
              wx.EXPAND | wx.LEFT | wx.RIGHT, 8)
        self.etat = wx.StaticText(self, label="")
        s.Add(self.etat, 0, wx.EXPAND | wx.ALL, 8)
        ligne = wx.WrapSizer(wx.HORIZONTAL)
        self.b_enregistrer = theme.principal(
            wx.Button(self, label="Enregistrer sous…"))
        self.b_exporter = wx.Button(self, label="Exporter le rapport…")
        for bouton, action in ((self.b_enregistrer, enregistrer),
                               (self.b_exporter, exporter)):
            bouton.SetMinSize(self.FromDIP(wx.Size(-1, 34)))
            bouton.Bind(wx.EVT_BUTTON, lambda _e, a=action: a(None))
            ligne.Add(bouton, 0, wx.RIGHT, 8)
        s.Add(ligne, 0, wx.LEFT | wx.RIGHT, 8)
        s.AddSpacer(24)
        s.Add(theme.soustitre(self, "Valider avec veraPDF"), 0,
              wx.EXPAND | wx.LEFT | wx.RIGHT, 8)
        self.verapdf = creer_verapdf(self)
        s.Add(self.verapdf, 1, wx.EXPAND)
        self.SetSizer(s)

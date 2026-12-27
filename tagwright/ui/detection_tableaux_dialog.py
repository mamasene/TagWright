"""
Dialogue de détection des tableaux visuels non balisés.

Présente les grilles repérées dans le document et permet à l'auditeur de les
examiner. À ce stade, TagWright signale : il ne transforme rien. C'est déjà
utile, car un tableau non balisé est invisible dans l'arbre de structure — on
ne peut pas corriger ce qu'on ne voit pas.
"""

import wx
from ..core import detection_tableaux as detection
from .a11y import set_accessible_name, announce


class DetectionTableauxDialog(wx.Dialog):

    def __init__(self, parent, chemin_pdf, resultats):
        super().__init__(parent, title="Tableaux non balisés détectés",
                         size=(760, 560),
                         style=wx.DEFAULT_DIALOG_STYLE | wx.RESIZE_BORDER)
        self._resultats = resultats     # {index_page: [grilles]}
        self._entrees = []              # (page, grille) dans l'ordre affiché

        sizer = wx.BoxSizer(wx.VERTICAL)

        intro = wx.StaticText(
            self,
            label="Ces zones ressemblent à des tableaux mais ne sont pas "
                  "balisées comme tels. Un lecteur d'écran les lit comme du "
                  "texte ordinaire : la relation entre une valeur et son "
                  "en-tête est perdue.",
        )
        intro.Wrap(700)
        sizer.Add(intro, 0, wx.ALL, 10)

        lbl = wx.StaticText(self, label="&Grilles détectées :")
        sizer.Add(lbl, 0, wx.LEFT, 10)

        self.liste = wx.ListCtrl(self, style=wx.LC_REPORT | wx.LC_SINGLE_SEL)
        self.liste.InsertColumn(0, "Page", width=70)
        self.liste.InsertColumn(1, "Dimensions", width=160)
        self.liste.InsertColumn(2, "Fiabilité", width=100)
        self.liste.InsertColumn(3, "Première ligne", width=380)
        set_accessible_name(self.liste, "Grilles détectées dans le document")
        self.liste.Bind(wx.EVT_LIST_ITEM_SELECTED, self._on_selection)
        sizer.Add(self.liste, 1, wx.EXPAND | wx.ALL, 10)

        lbl2 = wx.StaticText(self, label="&Contenu de la grille sélectionnée :")
        sizer.Add(lbl2, 0, wx.LEFT, 10)
        self.apercu = wx.TextCtrl(
            self, style=wx.TE_MULTILINE | wx.TE_READONLY | wx.TE_DONTWRAP)
        set_accessible_name(self.apercu, "Contenu de la grille sélectionnée")
        sizer.Add(self.apercu, 1, wx.EXPAND | wx.ALL, 10)

        note = wx.StaticText(
            self,
            label="TagWright ne transforme pas encore ces zones en tableaux "
                  "balisés. Cette détection sert à les repérer, pour les "
                  "signaler dans un audit ou les corriger à la source.",
        )
        note.Wrap(700)
        sizer.Add(note, 0, wx.LEFT | wx.RIGHT, 10)

        ligne = wx.BoxSizer(wx.HORIZONTAL)
        ligne.AddStretchSpacer()
        ligne.Add(wx.Button(self, wx.ID_OK, "&Fermer"), 0)
        sizer.Add(ligne, 0, wx.EXPAND | wx.ALL, 10)

        self.SetSizer(sizer)
        self._remplir()

    def _remplir(self):
        index = 0
        for page in sorted(self._resultats):
            for grille in self._resultats[page]:
                premiere = " | ".join(
                    c[:22] for c in grille["grille"][0] if c)[:120]
                fiabilite = self._mot_fiabilite(grille["confiance"])
                self.liste.InsertItem(index, f"{page + 1}")
                self.liste.SetItem(
                    index, 1,
                    f"{grille['lignes']} lignes, {grille['colonnes']} colonnes")
                self.liste.SetItem(index, 2, fiabilite)
                self.liste.SetItem(index, 3, premiere)
                self._entrees.append((page, grille))
                index += 1

        if index:
            self.liste.Select(0)
            self.liste.Focus(0)

    def _mot_fiabilite(self, confiance) -> str:
        """Traduit la confiance en mot, plus parlant qu'un nombre."""
        if confiance >= 0.9:
            return "élevée"
        if confiance >= 0.7:
            return "moyenne"
        return "faible"

    def _on_selection(self, event):
        idx = event.GetIndex()
        if idx < 0 or idx >= len(self._entrees):
            return
        page, grille = self._entrees[idx]
        lignes = [f"Page {page + 1} — {grille['lignes']} lignes, "
                  f"{grille['colonnes']} colonnes "
                  f"(fiabilité {self._mot_fiabilite(grille['confiance'])})",
                  ""]
        for i, ligne in enumerate(grille["grille"], start=1):
            lignes.append(f"Ligne {i} :")
            for j, cellule in enumerate(ligne, start=1):
                lignes.append(f"   Colonne {j} : {cellule or '(vide)'}")
            lignes.append("")
        self.apercu.SetValue("\n".join(lignes))
        announce(f"Grille page {page + 1}, {grille['lignes']} lignes, "
                 f"{grille['colonnes']} colonnes.")

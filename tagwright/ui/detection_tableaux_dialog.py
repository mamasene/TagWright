"""
Dialogue de détection des tableaux visuels non balisés.

Présente les grilles repérées. L'auditeur choisit celles qui sont de vrais
tableaux, et TagWright les balise.
"""

import wx
from . import theme
from .a11y import indiquer, set_accessible_name
from .repos import Repos


class DetectionTableauxDialog(wx.Dialog):

    def __init__(self, parent, resultats, convertible=True):
        super().__init__(parent, title="Tableaux non balisés détectés",
                         size=(760, 640),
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
        self.repos = Repos(self.liste, self._montrer)
        self.liste.Bind(wx.EVT_LIST_ITEM_SELECTED, self._on_selection)
        sizer.Add(self.liste, 1, wx.EXPAND | wx.ALL, 10)

        lbl2 = wx.StaticText(self, label="&Contenu de la grille sélectionnée :")
        sizer.Add(lbl2, 0, wx.LEFT, 10)
        self.apercu = wx.TextCtrl(
            self, style=wx.TE_MULTILINE | wx.TE_READONLY | wx.TE_DONTWRAP)
        set_accessible_name(self.apercu, "Contenu de la grille sélectionnée")
        sizer.Add(self.apercu, 1, wx.EXPAND | wx.ALL, 10)

        if not convertible:
            sizer.Add(wx.StaticText(
                self, label="Le document n'est pas balisé. Créez d'abord le "
                            "balisage (menu Corriger) pour pouvoir créer ces "
                            "tableaux."), 0, wx.LEFT | wx.RIGHT, 10)
        self.case_colonnes = wx.CheckBox(
            self, label="La &première ligne contient les en-têtes")
        self.case_colonnes.SetValue(True)
        self.case_lignes = wx.CheckBox(
            self, label="La première c&olonne contient aussi des en-têtes")
        for case in (self.case_colonnes, self.case_lignes):
            case.Enable(convertible)
            sizer.Add(case, 0, wx.LEFT | wx.TOP, 10)

        ligne = wx.BoxSizer(wx.HORIZONTAL)
        ligne.AddStretchSpacer()
        creer = wx.Button(self, wx.ID_APPLY, "C&réer ce tableau")
        creer.Enable(convertible)
        creer.Bind(wx.EVT_BUTTON, lambda _e: self.EndModal(wx.ID_APPLY))
        ligne.Add(creer, 0, wx.RIGHT, 8)
        ligne.Add(wx.Button(self, wx.ID_CANCEL, "&Fermer"), 0)
        sizer.Add(ligne, 0, wx.EXPAND | wx.ALL, 10)

        self.SetSizer(sizer)
        theme.habiller(self)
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
            self.liste.SetFocus()

    def resultat(self) -> tuple:
        """(page, grille, en-têtes en 1re ligne, en-têtes en 1re colonne)"""
        page, grille = self._entrees[max(self.liste.GetFirstSelected(), 0)]
        return (page, grille, self.case_colonnes.GetValue(),
                self.case_lignes.GetValue())

    def _mot_fiabilite(self, confiance) -> str:
        """Traduit la confiance en mot, plus parlant qu'un nombre."""
        if confiance >= 0.9:
            return "élevée"
        if confiance >= 0.7:
            return "moyenne"
        return "faible"

    def _on_selection(self, event):
        idx = event.GetIndex()
        if 0 <= idx < len(self._entrees):
            self.repos.demander(self._entrees[idx])

    def _montrer(self, entree):
        page, grille = entree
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
        indiquer(f"Grille page {page + 1}, {grille['lignes']} lignes, "
                 f"{grille['colonnes']} colonnes.")

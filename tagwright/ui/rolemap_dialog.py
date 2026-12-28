"""
Dialogue de correction des types de structure non standard (clause 7.1).

Liste les types non standard non mappés du document et permet, pour chacun,
de choisir le type standard correspondant. Le choix relève du jugement de
l'auditeur ; le dialogue propose une suggestion mais ne l'impose pas.
"""

import wx
from ..core import rolemap
from . import theme
from .a11y import boite, indiquer, set_accessible_name


class RoleMapDialog(wx.Dialog):

    def __init__(self, parent, pdf, racine):
        super().__init__(parent, title="Corriger les types non standard",
                         size=(640, 480))
        self._pdf = pdf
        self._racine = racine
        self._modifie = False
        self._choix = {}  # type_source -> wx.Choice

        sizer = wx.BoxSizer(wx.VERTICAL)

        intro = wx.StaticText(
            self,
            label="Ces types de structure ne sont pas standard. Pour la "
                  "conformité PDF/UA, chacun doit correspondre à un type "
                  "standard. Choisissez la correspondance appropriée.",
        )
        intro.Wrap(600)
        sizer.Add(intro, 0, wx.ALL, 10)

        # Zone défilante contenant une ligne par type non mappé.
        self._panneau = wx.ScrolledWindow(self)
        self._panneau.SetScrollRate(0, 10)
        self._grille = wx.BoxSizer(wx.VERTICAL)
        self._panneau.SetSizer(self._grille)
        sizer.Add(self._panneau, 1, wx.EXPAND | wx.ALL, 10)

        self._remplir()

        # Boutons.
        ligne = wx.BoxSizer(wx.HORIZONTAL)
        self.btn_appliquer = wx.Button(self, wx.ID_OK,
                                       "&Appliquer les correspondances")
        self.btn_appliquer.Bind(wx.EVT_BUTTON, self._on_appliquer)
        ligne.Add(self.btn_appliquer, 0, wx.RIGHT, 8)
        btn_fermer = wx.Button(self, wx.ID_CANCEL, "&Fermer")
        ligne.Add(btn_fermer, 0)
        sizer.Add(ligne, 0, wx.ALL | wx.ALIGN_RIGHT, 10)

        self.SetSizer(sizer)
        theme.habiller(self)

    def _remplir(self):
        rm = rolemap.lire_role_map(self._pdf)
        non_mappes = rolemap.types_non_mappes(self._racine, rm)

        if not non_mappes:
            msg = wx.StaticText(
                self._panneau,
                label="Aucun type non standard à corriger : tous les types "
                      "utilisés sont standard ou déjà mappés.",
            )
            self._grille.Add(msg, 0, wx.ALL, 8)
            return

        # Liste ordonnée des types standard proposés dans les menus.
        cibles = sorted(rolemap.TYPES_STANDARD)

        for type_source, nb in sorted(non_mappes.items()):
            ligne = wx.BoxSizer(wx.HORIZONTAL)
            lbl = wx.StaticText(
                self._panneau,
                label=f"« {type_source} » ({nb} occurrence(s)) →",
            )
            ligne.Add(lbl, 0, wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, 8)

            choix = wx.Choice(self._panneau, choices=cibles)
            # Présélectionner la suggestion.
            suggestion = rolemap.suggestion_pour(type_source)
            idx = choix.FindString(suggestion)
            if idx != wx.NOT_FOUND:
                choix.SetSelection(idx)
            set_accessible_name(
                choix,
                f"Type standard correspondant à {type_source}"
            )
            ligne.Add(choix, 0)
            self._choix[type_source] = choix
            self._grille.Add(ligne, 0, wx.ALL, 6)

        self._panneau.Layout()
        self._panneau.FitInside()

    def _on_appliquer(self, event):
        if not self._choix:
            self.EndModal(wx.ID_CANCEL)
            return
        applique = []
        for type_source, choix in self._choix.items():
            sel = choix.GetStringSelection()
            if sel:
                try:
                    rolemap.definir_correspondance(self._pdf, type_source, sel)
                    applique.append(f"{type_source} → {sel}")
                    self._modifie = True
                except Exception as e:
                    boite(
                        f"Impossible de mapper « {type_source} » : {e}",
                        "Erreur", wx.OK | wx.ICON_ERROR,
                    )
        if applique:
            boite(
                "Correspondances ajoutées :\n\n" + "\n".join(applique) +
                "\n\nEnregistrez le document (Ctrl+S ou Ctrl+Maj+S), puis "
                "relancez la validation veraPDF pour confirmer.",
                "Correspondances appliquées", wx.OK | wx.ICON_INFORMATION,
            )
            indiquer("Correspondances de rôles appliquées.")
        self.EndModal(wx.ID_OK)

    def a_modifie(self):
        return self._modifie

"""
Panneau « Audit » : liste les constats d'accessibilité, en deux groupes.

Référentiel WCAG 2.2 AA + PDF/UA. Les constats sont séparés :
  - ERREURS SÛRES : défauts certains (la machine en est sûre).
  - À VÉRIFIER : points qui demandent le jugement d'un auditeur humain.

Une wx.ListCtrl en mode rapport (nativement accessible NVDA). Une colonne
« Catégorie » distingue les deux. Entrée sur une ligne reliée à un élément
renvoie au nœud dans l'arbre.
"""

import wx
from .a11y import set_accessible_name, announce
from ..core.structure import ERREUR, A_VERIFIER


class AuditPanel(wx.Panel):

    def __init__(self, parent, on_aller_au_noeud=None):
        super().__init__(parent)
        self._on_aller_au_noeud = on_aller_au_noeud
        self._problemes = []

        sizer = wx.BoxSizer(wx.VERTICAL)

        self.resume = wx.StaticText(
            self, label="Ouvrez un PDF pour lancer l'analyse."
        )
        f = self.resume.GetFont(); f.MakeBold(); self.resume.SetFont(f)
        sizer.Add(self.resume, 0, wx.ALL, 6)

        rappel = wx.StaticText(
            self,
            label="Référentiel : WCAG 2.2 AA et PDF/UA. Les « erreurs "
                  "sûres » sont certaines ; les « à vérifier » demandent "
                  "votre jugement.",
        )
        sizer.Add(rappel, 0, wx.LEFT | wx.RIGHT | wx.BOTTOM, 6)

        self.liste = wx.ListCtrl(self, style=wx.LC_REPORT | wx.LC_SINGLE_SEL)
        self.liste.InsertColumn(0, "Catégorie", width=130)
        self.liste.InsertColumn(1, "Critère", width=220)
        self.liste.InsertColumn(2, "Description", width=420)
        self.liste.InsertColumn(3, "Élément", width=180)
        set_accessible_name(self.liste, "Liste des constats d'accessibilité")
        sizer.Add(self.liste, 1, wx.EXPAND | wx.ALL, 6)

        aide = wx.StaticText(
            self,
            label="Entrée sur un constat : aller à l'élément concerné.",
        )
        sizer.Add(aide, 0, wx.ALL, 6)

        self.SetSizer(sizer)
        self.liste.Bind(wx.EVT_LIST_ITEM_ACTIVATED, self._on_active)

    def charger_rapport(self, rapport):
        self.liste.DeleteAllItems()
        # On ordonne : erreurs sûres d'abord, puis à vérifier.
        erreurs = [p for p in rapport.problemes if p.categorie == ERREUR]
        verifs = [p for p in rapport.problemes if p.categorie == A_VERIFIER]
        self._problemes = erreurs + verifs

        if not self._problemes:
            if getattr(rapport, "est_balise", False):
                self.resume.SetLabel(
                    "Aucun problème détecté automatiquement. "
                    "Une vérification humaine reste recommandée."
                )
            else:
                self.resume.SetLabel("Ouvrez un PDF pour lancer l'analyse.")
            return

        self.resume.SetLabel(
            f"{len(erreurs) + len(verifs)} problème(s) à traiter "
            f"({len(erreurs)} erreur(s) sûre(s), "
            f"{len(verifs)} à vérifier)."
        )

        for i, p in enumerate(self._problemes):
            cat = "Erreur sûre" if p.categorie == ERREUR else "À vérifier"
            self.liste.InsertItem(i, cat)
            self.liste.SetItem(i, 1, p.critere)
            self.liste.SetItem(i, 2, p.description)
            extrait = (p.texte[:26] + "…") if len(p.texte) > 26 else p.texte
            etiquette = p.role + (f" — {extrait}" if extrait else "")
            self.liste.SetItem(i, 3, etiquette)
            self.liste.SetItemData(i, i)
            if p.categorie == ERREUR:
                self.liste.SetItemTextColour(i, wx.Colour(180, 0, 0))
            else:
                self.liste.SetItemTextColour(i, wx.Colour(150, 90, 0))

    def _on_active(self, event):
        index = event.GetIndex()
        if 0 <= index < len(self._problemes):
            p = self._problemes[index]
            noeud = getattr(p, "_noeud", None)
            if self._on_aller_au_noeud and noeud is not None:
                self._on_aller_au_noeud(noeud)
            else:
                announce(f"{p.critere} : {p.description}")

    def focus_liste(self):
        self.liste.SetFocus()
        if self.liste.GetItemCount() > 0:
            self.liste.Focus(0)
            self.liste.Select(0)
        announce("Liste des constats d'accessibilité")

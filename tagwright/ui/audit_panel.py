"""
Panneau « Audit », en trois vues :
  - les problèmes à traiter, du plus grave au moins grave ;
  - les critères que seul l'auditeur peut juger ;
  - tous les contrôles, y compris ce qui est conforme ou non testé.

Une seule liste, dont une liste déroulante change le contenu. Le détail de la
ligne choisie est dans un champ de texte, juste après la liste.
"""

import wx

from ..core import grille, regles
from ..core.structure import ERREUR
from .a11y import indiquer, set_accessible_name

PROBLEMES, CRITERES, TOUT = range(3)


class AuditPanel(wx.Panel):

    def __init__(self, parent, on_aller_au_noeud=None, on_juger=None):
        super().__init__(parent)
        self._on_aller_au_noeud = on_aller_au_noeud
        self._on_juger = on_juger
        self._problemes = []
        self._criteres = []
        self._resultats = []
        self._entrees = []        # objets affichés, dans l'ordre des lignes

        s = wx.BoxSizer(wx.VERTICAL)
        self.resume = wx.StaticText(
            self, label="Ouvrez un PDF pour lancer l'analyse.")
        f = self.resume.GetFont()
        f.MakeBold()
        self.resume.SetFont(f)
        s.Add(self.resume, 0, wx.ALL, 6)
        self.couverture = wx.StaticText(self, label="")
        s.Add(self.couverture, 0, wx.LEFT | wx.RIGHT | wx.BOTTOM, 6)

        ligne = wx.BoxSizer(wx.HORIZONTAL)
        ligne.Add(wx.StaticText(self, label="Affic&her :"), 0,
                  wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, 6)
        self.vue = wx.Choice(self, choices=["", "", ""])
        set_accessible_name(self.vue, "Afficher")
        self.vue.Bind(wx.EVT_CHOICE, lambda _e: self._remplir())
        ligne.Add(self.vue, 1)
        s.Add(ligne, 0, wx.EXPAND | wx.ALL, 6)

        self.liste = wx.ListCtrl(self, style=wx.LC_REPORT | wx.LC_SINGLE_SEL)
        for i, (titre, largeur) in enumerate((
                ("État", 120), ("Description", 460), ("Élément", 200),
                ("Référence", 220))):
            self.liste.InsertColumn(i, titre, width=largeur)
        set_accessible_name(self.liste, "Résultats de l'audit")
        s.Add(self.liste, 2, wx.EXPAND | wx.ALL, 6)

        s.Add(wx.StaticText(self, label="Déta&il :"), 0, wx.LEFT, 6)
        self.detail = wx.TextCtrl(
            self, style=wx.TE_MULTILINE | wx.TE_READONLY)
        set_accessible_name(self.detail, "Détail de la ligne choisie")
        s.Add(self.detail, 1, wx.EXPAND | wx.ALL, 6)

        self.bouton = wx.Button(self, label="Entrée")
        self.bouton.Bind(wx.EVT_BUTTON, lambda _e: self._agir())
        s.Add(self.bouton, 0, wx.ALL, 6)
        self.SetSizer(s)

        self.liste.Bind(wx.EVT_LIST_ITEM_SELECTED, self._sur_selection)
        self.liste.Bind(wx.EVT_LIST_ITEM_ACTIVATED, lambda _e: self._agir())
        self._titrer_vues()
        self.vue.SetSelection(PROBLEMES)
        self._montrer_detail(None)

    # ----------------------------------------------------------- contenu
    def charger_rapport(self, rapport, validations=None):
        self._resultats = list(getattr(rapport, "resultats", []))
        # Du plus grave au moins grave ; les certitudes d'abord.
        self._problemes = sorted(
            rapport.problemes,
            key=lambda p: (p.categorie != ERREUR, p.priorite))
        self._criteres = grille.evaluer(rapport, validations) \
            if self._resultats else []
        if not self._resultats:
            self.resume.SetLabel("Ouvrez un PDF pour lancer l'analyse.")
            self.couverture.SetLabel("")
        else:
            certaines = sum(1 for p in self._problemes
                            if p.categorie == ERREUR)
            nb = len(self._problemes)
            self.resume.SetLabel(
                f"{nb} problème(s) à traiter ({certaines} erreur(s) "
                f"certaine(s), {nb - certaines} à vérifier)." if nb else
                "Aucun problème détecté par les contrôles effectués.")
            self.couverture.SetLabel(
                grille.couverture(rapport, self._criteres).phrase)
        self._titrer_vues()
        self._remplir(garder=True)
        self.Layout()

    def _titrer_vues(self):
        a_juger = sum(1 for c in self._criteres if c.a_juger)
        for i, texte in enumerate((
                f"Problèmes à traiter ({len(self._problemes)})",
                f"Critères à juger ({a_juger} sur {len(self._criteres)})",
                f"Tous les contrôles automatiques ({len(self._resultats)})")):
            if self.vue.GetString(i) != texte:
                choisi = self.vue.GetSelection()
                self.vue.SetString(i, texte)
                self.vue.SetSelection(choisi)

    def _remplir(self, garder=False):
        vue = self.vue.GetSelection()
        place = self.liste.GetFirstSelected() if garder else 0
        cle = getattr(self._choisi(), "cle", None) if garder else None
        if vue == CRITERES:
            # Ce qui reste à faire d'abord, puis le reste dans l'ordre.
            self._entrees = sorted(self._criteres,
                                   key=lambda c: not c.a_juger)
        elif vue == TOUT:
            self._entrees = list(self._resultats)
        else:
            self._entrees = list(self._problemes)
        self.liste.Freeze()
        self.liste.DeleteAllItems()
        for i, entree in enumerate(self._entrees):
            for colonne, texte in enumerate(self._colonnes(entree)):
                if colonne == 0:
                    self.liste.InsertItem(i, texte)
                else:
                    self.liste.SetItem(i, colonne, texte)
        self.liste.Thaw()
        if not self._entrees:
            self._montrer_detail(None)
            return
        # Un critère jugé descend dans la liste : on reste à la même place,
        # qui est désormais celle du critère suivant à juger.
        if vue == CRITERES and cle:
            suivant = self._entrees[min(max(place, 0),
                                        len(self._entrees) - 1)]
            if not suivant.a_juger:
                place = next((i for i, c in enumerate(self._entrees)
                              if c.cle == cle), place)
        self._choisir(place)

    def _choisir(self, place):
        place = min(max(place, 0), len(self._entrees) - 1)
        self.liste.Select(place)
        self.liste.Focus(place)
        self._montrer_detail(self._entrees[place])

    def _choisi(self):
        i = self.liste.GetFirstSelected()
        return self._entrees[i] if 0 <= i < len(self._entrees) else None

    @staticmethod
    def _colonnes(x):
        if isinstance(x, grille.Ligne):
            return (x.etat.capitalize(), f"{x.id} : {x.texte}", x.theme,
                    x.references)
        if isinstance(x, regles.Resultat):
            return (x.etat.capitalize(), x.regle.titre,
                    x.raison or (f"{len(x.constats)} constat(s)"
                                 if x.constats else ""),
                    f"{x.regle.id}, {x.regle.references}")
        etat = "Erreur certaine" if x.categorie == ERREUR else "À vérifier"
        extrait = x.texte[:40] + ("…" if len(x.texte) > 40 else "")
        element = " — ".join(b for b in (
            f"Page {x.page + 1}" if x.page is not None else "", x.role,
            extrait) if b)
        return etat, x.description, element, x.critere

    def _montrer_detail(self, x):
        self.bouton.Enable(x is not None and self._action(x) is not None)
        if x is None:
            self.detail.SetValue("")
            self.bouton.SetLabel("Aller à l'élément")
            return
        action = self._action(x)
        self.bouton.SetLabel({"juger": "Donner mon &jugement…",
                              }.get(action, "Aller à l'élémen&t"))
        self.bouton.SetSize(self.bouton.GetBestSize())
        lignes = [t for t in self._colonnes(x) if t]
        if isinstance(x, grille.Ligne):
            if x.raison:
                lignes.append(f"Justification : {x.raison}")
            if x.jugement.get("commentaire"):
                lignes.append(f"Commentaire : {x.jugement['commentaire']}")
        elif isinstance(x, regles.Resultat):
            lignes += [c.description for c in x.constats[:20]]
            if x.regle.correction and x.constats:
                lignes.append(f"Correction : {x.regle.correction}")
        else:
            lignes.append(f"Priorité : {regles.PRIORITES[x.priorite]}")
            if x.correction:
                lignes.append(f"Correction : {x.correction}")
            lignes.append(f"Source : {x.source}, règle {x.regle}")
        self.detail.SetValue("\n".join(lignes))

    # ----------------------------------------------------------- actions
    @staticmethod
    def _action(x):
        """Ce que fait Entrée : "juger", "aller", ou rien."""
        if isinstance(x, grille.Ligne):
            prouve = x.raison.startswith("défaut prouvé")
            return None if prouve else "juger"
        if isinstance(x, regles.Resultat):
            return None
        if x._noeud is not None:
            return "aller"
        return None if x.categorie == ERREUR else "juger"

    def _sur_selection(self, event):
        i = event.GetIndex()
        if 0 <= i < len(self._entrees):
            self._montrer_detail(self._entrees[i])

    def _agir(self):
        x = self._choisi()
        if x is None:
            return
        action = self._action(x)
        if action == "aller" and self._on_aller_au_noeud:
            self._on_aller_au_noeud(x._noeud)
        elif action == "juger" and self._on_juger:
            if isinstance(x, grille.Ligne):
                self._on_juger(x.cle, f"{x.id} : {x.texte}", x.raison)
            else:
                self._on_juger(f"regle:{x.regle}", x.description, "")
        else:
            # Rien à ouvrir : la correction est dans le détail.
            self.detail.SetFocus()

    def focus_liste(self):
        self.liste.SetFocus()
        if self._entrees:
            self._choisir(self.liste.GetFirstSelected())
        indiquer("Résultats de l'audit")

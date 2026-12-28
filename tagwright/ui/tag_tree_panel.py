"""
Panneau de l'arbre de balises (structure logique réelle du PDF).

Phase 3 : affiche le VRAI StructTreeRoot du PDF ouvert, lu par
core.structure. Chaque nœud annonce, pour NVDA :
   rôle + libellé + (si problème) un signal "problème accessibilité".

Les nœuds porteurs d'un problème (figure sans alt, saut de titre) sont
marqués pour être repérables au son comme à l'œil.
"""

import sys

import wx
from . import theme
from .a11y import indiquer, set_accessible_name


class TagTreePanel(wx.Panel):
    """Panneau contenant l'arbre de structure réel, navigable au clavier."""

    def __init__(self, parent, on_selection_changed=None, on_menu=None):
        super().__init__(parent)
        self._on_selection_changed = on_selection_changed
        self._on_menu = on_menu
        self._racine_item = None

        sizer = wx.BoxSizer(wx.VERTICAL)

        self.label = wx.StaticText(self, label="Arbre de balises")
        sizer.Add(self.label, 0, wx.ALL, 4)

        self.tree = wx.TreeCtrl(
            self,
            style=wx.TR_DEFAULT_STYLE | wx.TR_HAS_BUTTONS | wx.TR_LINES_AT_ROOT,
        )
        set_accessible_name(self.tree, "Arbre de balises du document")
        sizer.Add(self.tree, 1, wx.EXPAND | wx.ALL, 4)

        self.SetSizer(sizer)

        self.tree.Bind(wx.EVT_TREE_SEL_CHANGED, self._on_sel_changed)
        # Clic droit, touche Applications ou Maj+F10.
        self.tree.Bind(wx.EVT_TREE_ITEM_MENU, self._sur_menu)

        self._afficher_message("Ouvrez un PDF pour voir sa structure.")

    # --------------------------------------------------------- remplissage
    def charger_rapport(self, rapport):
        """
        Remplit l'arbre depuis un core.structure.RapportStructure.
        """
        # Après une correction, garder ouvertes les branches qui l'étaient.
        ouvertes = {n._objgen for i in self._items()
                    if (n := self.tree.GetItemData(i)) is not None
                    and self.tree.IsExpanded(i)} - {None}
        self.tree.DeleteAllItems()

        if not rapport.est_balise:
            self._afficher_message(
                "Ce PDF N'EST PAS BALISÉ : aucun arbre de structure. "
                "C'est l'obstacle le plus grave (voir la vue À corriger). "
                "Il faudra créer le balisage entièrement."
            )
            return

        if rapport.racine is None or not rapport.racine.enfants:
            self._afficher_message("Arbre de structure vide.")
            return

        racine = self.tree.AddRoot(self._texte_noeud(rapport.racine))
        self.tree.SetItemData(racine, rapport.racine)
        self._racine_item = racine
        for enfant in rapport.racine.enfants:
            self._ajouter(racine, enfant)
        for item in self._items():
            if self.tree.GetItemData(item)._objgen in ouvertes:
                self.tree.Expand(item)
        self.tree.Expand(racine)

        nb = len(rapport.a_traiter)
        mot = "problème à traiter" if nb <= 1 else "problèmes à traiter"
        self.label.SetLabel(f"Arbre de balises — {nb} {mot}")

    def _ajouter(self, parent_item, noeud):
        item = self.tree.AppendItem(parent_item, self._texte_noeud(noeud))
        self.tree.SetItemData(item, noeud)
        # Mettre en évidence visuellement les nœuds à problème.
        if noeud.a_probleme:
            self.tree.SetItemTextColour(item, wx.Colour(theme.ROUGE))
        for e in noeud.enfants:
            self._ajouter(item, e)

    @staticmethod
    def _texte_noeud(noeud):
        """
        Texte affiché ET lu par NVDA : rôle, puis libellé, puis signal de
        problème. Le rôle d'abord car c'est l'info prioritaire en audit.
        """
        parties = [noeud.role]
        if noeud.texte:
            extrait = noeud.texte[:60]
            parties.append(f": {extrait}")
        if noeud.a_probleme:
            # Texte explicite pour que NVDA l'annonce clairement.
            parties.append(f" — PROBLÈME : {' ; '.join(noeud.problemes)}")
        return " ".join(parties)

    def _afficher_message(self, message):
        """Affiche un message simple quand il n'y a pas d'arbre."""
        self.tree.DeleteAllItems()
        racine = self.tree.AddRoot(message)
        self.tree.SetItemData(racine, None)
        self._racine_item = racine
        self.label.SetLabel("Arbre de balises")

    # ------------------------------------------------------------ événements
    def _on_sel_changed(self, event):
        item = event.GetItem()
        if not item.IsOk():
            return
        data = self.tree.GetItemData(item)
        if data is not None and self._on_selection_changed:
            self._on_selection_changed(data)
        event.Skip()
        wx.CallAfter(self._montrer_le_debut)

    def _montrer_le_debut(self):
        """Un élément au texte long ferait glisser l'arbre vers la droite."""
        if self and sys.platform == "win32":
            import ctypes
            ctypes.windll.user32.SendMessageW(
                ctypes.c_void_p(self.tree.GetHandle()), 0x114, 6, 0)

    def _sur_menu(self, event):
        if event.GetItem().IsOk():
            self.tree.SelectItem(event.GetItem())
        if self._on_menu:
            self._on_menu()

    def noeud_choisi(self):
        item = self.tree.GetSelection()
        return self.tree.GetItemData(item) if item.IsOk() else None

    def focus_tree(self):
        self.tree.SetFocus()
        if self._racine_item and self._racine_item.IsOk():
            self.tree.SelectItem(self._racine_item)
        indiquer("Arbre de balises")

    def selectionner_noeud(self, noeud_cible):
        """Sélectionne dans l'arbre le nœud correspondant (depuis l'audit)."""
        trouve = self._chercher(self.tree.GetRootItem(), noeud_cible)
        if trouve and trouve.IsOk():
            self.tree.SelectItem(trouve)
            self.tree.EnsureVisible(trouve)
            self.tree.SetFocus()

    def _chercher(self, item, cible):
        if not item.IsOk():
            return None
        if self.tree.GetItemData(item) is cible:
            return item
        enfant, cookie = self.tree.GetFirstChild(item)
        while enfant.IsOk():
            r = self._chercher(enfant, cible)
            if r:
                return r
            enfant, cookie = self.tree.GetNextChild(item, cookie)
        return None

    def aller_figure_suivante_sans_alt(self):
        """
        Sélectionne la prochaine Figure sans texte alternatif après la
        sélection courante. Boucle au début si on atteint la fin.
        Renvoie True si une figure a été trouvée, False sinon.
        """
        # Construire la liste ordonnée de tous les items.
        ordre = []
        self._collecter_items(self.tree.GetRootItem(), ordre)
        if not ordre:
            return False

        courant = self.tree.GetSelection()
        try:
            depart = ordre.index(courant) + 1 if courant.IsOk() else 0
        except ValueError:
            depart = 0

        # Parcourir à partir de depart, puis reboucler depuis le début.
        n = len(ordre)
        for offset in range(n):
            item = ordre[(depart + offset) % n]
            noeud = self.tree.GetItemData(item)
            if noeud is not None and getattr(noeud, "role", "") == "Figure" \
                    and not getattr(noeud, "alt", None):
                self.tree.SelectItem(item)
                self.tree.EnsureVisible(item)
                self.tree.SetFocus()
                return True
        return False

    def _items(self) -> list:
        items: list = []
        self._collecter_items(self.tree.GetRootItem(), items)
        return items

    def _collecter_items(self, item, acc):
        if not item.IsOk():
            return
        acc.append(item)
        enfant, cookie = self.tree.GetFirstChild(item)
        while enfant.IsOk():
            self._collecter_items(enfant, acc)
            enfant, cookie = self.tree.GetNextChild(item, cookie)

    def rafraichir_noeud(self, noeud):
        """Met à jour l'affichage d'un nœud après édition (texte + couleur)."""
        item = self._chercher(self.tree.GetRootItem(), noeud)
        if item and item.IsOk():
            self.tree.SetItemText(item, self._texte_noeud(noeud))
            couleur = wx.Colour(theme.ROUGE) if noeud.a_probleme \
                else wx.Colour(0, 0, 0)
            self.tree.SetItemTextColour(item, couleur)

    def rafraichir_label(self, rapport):
        """
        Met à jour le compteur affiché en haut de l'arbre. Compteur UNIQUE :
        « X problème(s) à traiter » (erreurs + à vérifier non validés).
        """
        if not getattr(rapport, "est_balise", False):
            return
        nb = len(rapport.a_traiter)
        mot = "problème à traiter" if nb <= 1 else "problèmes à traiter"
        self.label.SetLabel(f"Arbre de balises — {nb} {mot}")

    def rafraichir_tout(self, rapport):
        """
        Rafraîchit le texte ET la couleur de TOUS les nœuds visibles, plus le
        label. Nécessaire car une seule édition (ex. changer un rôle de titre)
        peut modifier les problèmes de PLUSIEURS nœuds via la hiérarchie.
        """
        self.rafraichir_label(rapport)
        racine = self.tree.GetRootItem()
        if racine.IsOk():
            self._rafraichir_recursif(racine)

    def _rafraichir_recursif(self, item):
        if not item.IsOk():
            return
        noeud = self.tree.GetItemData(item)
        if noeud is not None:
            self.tree.SetItemText(item, self._texte_noeud(noeud))
            couleur = wx.Colour(theme.ROUGE) if noeud.a_probleme \
                else wx.Colour(0, 0, 0)
            self.tree.SetItemTextColour(item, couleur)
        enfant, cookie = self.tree.GetFirstChild(item)
        while enfant.IsOk():
            self._rafraichir_recursif(enfant)
            enfant, cookie = self.tree.GetNextChild(item, cookie)

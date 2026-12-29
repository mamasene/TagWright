"""
Panneau des propriétés du nœud sélectionné — ÉDITABLE (Phase 4).

Permet de modifier l'élément sélectionné dans l'arbre :
  - son rôle (liste déroulante)
  - son texte alternatif (champ de saisie)
  - le marquer comme artefact (bouton)
puis d'appliquer les changements (bouton « Appliquer », ou Entrée dans un
champ). Les modifications se font en mémoire ; il faut ensuite enregistrer
le PDF.

Tout est labellisé et utilisable au clavier pour NVDA.
"""

import wx
from wx.lib.scrolledpanel import ScrolledPanel
from . import assistant, theme
from .a11y import boite, indiquer, set_accessible_name
from ..core import edition, edition_texte


class PropertiesPanel(ScrolledPanel):

    def __init__(self, parent, on_modifie=None, on_applique=None,
                 on_validation=None, on_editer=None, on_artefact=None,
                 decrire=None, on_texte=None, on_proposer=None):
        super().__init__(parent)
        self._noeud = None
        self._on_modifie = on_modifie      # prévenir "document modifié"
        self._on_applique = on_applique    # rafraîchir arbre + audit
        self._on_validation = on_validation  # quand la case validé change
        self._on_editer = on_editer        # exécuter une édition annulable
        self._on_decoratif = on_artefact   # rendre un élément décoratif
        self._on_texte = on_texte          # modifier le texte affiché
        self._on_proposer = on_proposer    # demander une description
        self._decrire = decrire            # dire où est l'élément, et comment

        sizer = wx.BoxSizer(wx.VERTICAL)

        sizer.Add(theme.soustitre(self, "L'élément choisi"), 0,
                  wx.EXPAND | wx.ALL, 8)

        # L'étiquette au-dessus du champ : la colonne peut rester étroite.
        grille = wx.FlexGridSizer(cols=1, vgap=4, hgap=8)
        grille.AddGrowableCol(0, 1)

        # Rôle (éditable via liste déroulante)
        lbl_role = wx.StaticText(self, label="&Rôle :")
        self.choix_role = wx.Choice(self, choices=edition.ROLES_AUTORISES)
        set_accessible_name(self.choix_role, "Rôle de l'élément")
        self.choix_role.Bind(wx.EVT_CHOICE, self._sur_role_choisi)
        grille.Add(lbl_role, 0, wx.ALIGN_CENTER_VERTICAL)
        grille.Add(self.choix_role, 0, wx.EXPAND)

        # Libellé (lecture seule, pour situer)
        lbl_texte = wx.StaticText(self, label="Libellé :")
        self.val_texte = wx.TextCtrl(self, style=wx.TE_READONLY | wx.TE_MULTILINE)
        set_accessible_name(self.val_texte, "Libellé de l'élément (lecture seule)")
        grille.Add(lbl_texte, 0, wx.ALIGN_TOP)
        grille.Add(self.val_texte, 1, wx.EXPAND)

        # Ce qu'un auditeur voyant lit dans l'aperçu, en toutes lettres.
        lbl_ou = wx.StaticText(self, label="Emplacement et apparence :")
        self.val_ou = wx.TextCtrl(
            self, style=wx.TE_READONLY | wx.TE_MULTILINE)
        set_accessible_name(self.val_ou, "Emplacement et apparence")
        grille.Add(lbl_ou, 0, wx.ALIGN_TOP)
        grille.Add(self.val_ou, 1, wx.EXPAND)

        # Texte alternatif : proposé seulement pour les images.
        self.lbl_alt = wx.StaticText(self, label="Texte alter&natif :")
        self.champ_alt = wx.TextCtrl(self, style=wx.TE_MULTILINE | wx.TE_PROCESS_ENTER)
        set_accessible_name(
            self.champ_alt,
            "Texte alternatif de l'élément. Décrivez l'image en quelques mots."
        )
        self.champ_alt.Bind(wx.EVT_TEXT, self._signaler_modif)
        grille.Add(self.lbl_alt, 0, wx.ALIGN_TOP)
        grille.Add(self.champ_alt, 1, wx.EXPAND)

        sizer.Add(grille, 0, wx.EXPAND | wx.ALL, 6)

        # Boutons d'action
        boutons = wx.WrapSizer(wx.HORIZONTAL)
        self.btn_appliquer = theme.principal(
            wx.Button(self, label="A&ppliquer"))
        self.btn_appliquer.Bind(wx.EVT_BUTTON, self._on_appliquer)
        boutons.Add(self.btn_appliquer, 0, wx.RIGHT | wx.BOTTOM, 6)

        self.btn_gemini = wx.Button(self, label="Proposer avec &Gemini")
        self.btn_gemini.Bind(wx.EVT_BUTTON, lambda _e: self.proposer())
        boutons.Add(self.btn_gemini, 0, wx.RIGHT | wx.BOTTOM, 6)

        self.btn_texte = wx.Button(self, label="Modifier le te&xte…")
        self.btn_texte.Bind(
            wx.EVT_BUTTON, lambda _e: self._on_texte and self._on_texte())
        boutons.Add(self.btn_texte, 0, wx.RIGHT | wx.BOTTOM, 6)

        self.btn_artefact = wx.Button(self, label="Rendre déc&oratif…")
        self.btn_artefact.Bind(wx.EVT_BUTTON, self._on_artefact)
        boutons.Add(self.btn_artefact, 0)
        sizer.Add(boutons, 0, wx.EXPAND | wx.ALL, 6)

        # Case « validé par l'auditeur » : sort le point de la liste à vérifier.
        self.case_valide = wx.CheckBox(
            self,
            label="Validé par l'audi&teur",
        )
        set_accessible_name(
            self.case_valide,
            "Validé par l'auditeur. Cochez pour marquer ce point comme "
            "vérifié ; il sortira de la liste des points à vérifier."
        )
        self.case_valide.Bind(wx.EVT_CHECKBOX, self._on_valide)
        sizer.Add(self.case_valide, 0, wx.ALL, 6)

        # Problèmes
        lbl_pb = wx.StaticText(self, label="Problèmes détectés :")
        sizer.Add(lbl_pb, 0, wx.LEFT | wx.TOP, 6)
        self.val_problemes = wx.TextCtrl(self, style=wx.TE_READONLY | wx.TE_MULTILINE)
        set_accessible_name(self.val_problemes, "Problèmes détectés sur cet élément")
        sizer.Add(self.val_problemes, 1, wx.EXPAND | wx.ALL, 6)

        self.SetSizer(sizer)
        self.val_problemes.SetMinSize(self.FromDIP(wx.Size(-1, 48)))
        theme.defiler(self)
        self._charge_en_cours = False
        self.afficher(None)

    # ----------------------------------------------------------- affichage
    def afficher(self, noeud, est_valide=False):
        self._noeud = noeud
        self._charge_en_cours = True
        editable = noeud is not None and getattr(noeud, "_obj", None) is not None

        if noeud is None:
            self.choix_role.SetSelection(wx.NOT_FOUND)
            self.val_texte.SetValue("")
            self.champ_alt.SetValue("")
            self.val_problemes.SetValue("")
            self.case_valide.SetValue(False)
        else:
            idx = self.choix_role.FindString(noeud.role)
            self.choix_role.SetSelection(idx if idx != wx.NOT_FOUND else wx.NOT_FOUND)
            self.val_texte.SetValue(noeud.texte or "")
            self.champ_alt.SetValue(noeud.alt or "")
            pbs = getattr(noeud, "problemes", [])
            self.val_problemes.SetValue(
                "\n".join(f"• {p}" for p in pbs) if pbs else "(aucun)"
            )
            self.case_valide.SetValue(bool(est_valide))

        self.val_ou.SetValue(
            self._decrire(noeud) if self._decrire and noeud else "")

        # La case « validé » n'a de sens que pour un élément qui porte un
        # point à vérifier (titre, lien, tableau). On la masque sinon : décrire
        # une image la règle directement, sans validation.
        a_point_a_verifier = (
            noeud is not None and bool(getattr(noeud, "problemes", []))
        )
        # On l'affiche aussi si l'élément est déjà validé, pour pouvoir
        # décocher (sinon on ne pourrait plus annuler une validation).
        montrer_case = a_point_a_verifier or bool(est_valide)
        self.case_valide.Show(montrer_case)
        self._montrer_alt()

        for c in (self.choix_role, self.champ_alt,
                  self.btn_appliquer, self.btn_artefact):
            c.Enable(editable)
        self.case_valide.Enable(editable and montrer_case)
        self._charge_en_cours = False

    def _attend_un_alt(self) -> bool:
        """Vrai si l'élément est une image, ou va le devenir."""
        return self._noeud is not None and edition.est_image(
            self._noeud, self.choix_role.GetStringSelection() or None)

    def _montrer_alt(self):
        """Hors des images, le champ disparaît, aussi de la tabulation."""
        montrer = self._attend_un_alt()
        self.btn_gemini.Show(montrer)
        self.btn_texte.Show(self._noeud is not None and not montrer
                            and edition_texte.peut_etre_modifiable(
                                self._noeud))
        self.lbl_alt.Show(montrer)
        self.champ_alt.Show(montrer)
        self.Layout()

    def _sur_role_choisi(self, event):
        self._montrer_alt()
        event.Skip()

    def _on_valide(self, event):
        if self._noeud is not None and self._on_validation:
            # Lire l'état depuis l'événement (plus fiable que GetValue selon
            # le moment où wx met à jour le contrôle, surtout au clavier).
            valide = event.IsChecked()
            self._on_validation(self._noeud, valide)

    # ------------------------------------------------------------ actions
    def proposer(self):
        if self._on_proposer and self._attend_un_alt():
            texte = self._on_proposer(self._noeud)
            if texte:
                assistant.remplir(self.champ_alt, texte)
            else:
                self.champ_alt.SetFocus()

    def _on_appliquer(self, event):
        if self._noeud is None:
            return
        noeud = self._noeud
        role = self.choix_role.GetStringSelection()
        alt = self.champ_alt.GetValue()
        etait_image = edition.est_image(noeud)

        def editer():
            if role and role != noeud.role:
                edition.changer_role(noeud, role)
            if edition.est_image(noeud):
                if alt.strip() != (noeud.alt or ""):
                    edition.definir_alt(noeud, alt)
            elif etait_image and noeud.alt:
                # Ce n'est plus une image : sa description, devenue
                # invisible, serait lue à la place du texte.
                edition.definir_alt(noeud, "")

        try:
            if self._on_editer:
                self._on_editer("Modifier un élément", editer)
            else:
                editer()
        except edition.EditionError as e:
            boite(str(e), "Édition impossible", wx.OK | wx.ICON_ERROR)
            return
        # Synchroniser aussi l'état « validé » avec la case, pour que cocher la
        # case puis Appliquer donne un résultat cohérent (un seul flux).
        if self._on_validation:
            self._on_validation(self._noeud, self.case_valide.GetValue(),
                                rafraichir=False)
        indiquer(f"Modifications appliquées à l'élément {self._noeud.role}")
        if self._on_applique:
            self._on_applique(self._noeud)

    def _on_artefact(self, event):
        if self._noeud is None:
            return
        rep = boite(
            "Marquer cet élément comme décoratif (artefact) ?\n\n"
            "Il sera ignoré par les lecteurs d'écran et sortira de l'arbre. À "
            "réserver aux éléments purement décoratifs. Ctrl+Z annule.",
            "Confirmer", wx.YES_NO | wx.NO_DEFAULT | wx.ICON_QUESTION,
        )
        if rep != wx.YES:
            return
        if self._on_decoratif:
            self._on_decoratif(self._noeud)

    def _signaler_modif(self, event):
        if not self._charge_en_cours and self._on_modifie:
            self._on_modifie()
        event.Skip()

    def focus_premier(self):
        """Sans élément modifiable, le rôle est grisé : au champ suivant."""
        (self.choix_role if self.choix_role.IsEnabled()
         else self.val_texte).SetFocus()

    def focus_alt(self):
        """Place le focus sur le champ texte alternatif (pour l'édition rapide)."""
        if not (self._attend_un_alt() and self.champ_alt.IsEnabled()):
            return False
        self.champ_alt.SetFocus()
        return True

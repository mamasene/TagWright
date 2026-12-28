"""
Dialogue de correction d'un tableau (WCAG 1.3.1 / PDF/UA).

Présente la grille du tableau sous forme de liste navigable au clavier :
une entrée par cellule, avec son rôle (TH ou TD) et sa portée (Scope).
L'auditeur peut corriger cellule par cellule, ou appliquer une correction
automatique quand le tableau est régulier.
"""

import wx
from ..core import tableaux
from ..core.mots import accorder
from . import theme
from .a11y import boite, announce, indiquer, set_accessible_name
from .repos import Repos


class TableauDialog(wx.Dialog):

    def __init__(self, parent, pdf, noeud_table, textes):
        super().__init__(parent, title="Corriger le tableau",
                         size=(860, 600),
                         style=wx.DEFAULT_DIALOG_STYLE | wx.RESIZE_BORDER)
        self._textes = textes
        self._pdf = pdf
        self._noeud = noeud_table
        self._element = self._objet_vivant(noeud_table)
        self._cellules = []      # cellules dans l'ordre de la liste
        self._textes_page = {}   # texte affiché, par MCID
        self._modifie = False

        sizer = wx.BoxSizer(wx.VERTICAL)

        self.resume = wx.StaticText(self, label="")
        sizer.Add(self.resume, 0, wx.ALL, 8)

        lbl = wx.StaticText(self, label="&Cellules du tableau :")
        sizer.Add(lbl, 0, wx.LEFT | wx.TOP, 8)

        self.liste = wx.ListCtrl(self, style=wx.LC_REPORT | wx.LC_SINGLE_SEL)
        self.liste.InsertColumn(0, "Contenu", width=280)
        self.liste.InsertColumn(1, "Rôle", width=80)
        self.liste.InsertColumn(2, "Portée", width=100)
        self.liste.InsertColumn(3, "Position", width=90)
        set_accessible_name(self.liste, "Cellules du tableau, avec leur rôle "
                                        "et leur portée")
        sizer.Add(self.liste, 1, wx.EXPAND | wx.ALL, 8)

        # Édition de la cellule sélectionnée.
        grille = wx.FlexGridSizer(cols=2, vgap=6, hgap=10)
        grille.AddGrowableCol(1)

        grille.Add(wx.StaticText(self, label="&Rôle :"), 0,
                   wx.ALIGN_CENTER_VERTICAL)
        self.choix_role = wx.Choice(self, choices=["TD", "TH"])
        set_accessible_name(self.choix_role,
                            "Rôle de la cellule : TD pour une donnée, "
                            "TH pour un en-tête")
        grille.Add(self.choix_role, 0, wx.EXPAND)

        grille.Add(wx.StaticText(self, label="&Portée :"), 0,
                   wx.ALIGN_CENTER_VERTICAL)
        self.choix_scope = wx.Choice(
            self, choices=["(aucune)", "Column", "Row", "Both"])
        set_accessible_name(
            self.choix_scope,
            "Portée de l'en-tête : Column pour toute la colonne, Row pour "
            "toute la ligne, Both pour les deux. Obligatoire sur un TH.")
        grille.Add(self.choix_scope, 0, wx.EXPAND)
        self.etendues = []
        for etiquette, nom in (
                ("&Lignes occupées :", "Nombre de lignes occupées par la "
                                       "cellule, si elle est fusionnée"),
                ("C&olonnes occupées :", "Nombre de colonnes occupées par la "
                                         "cellule, si elle est fusionnée")):
            grille.Add(wx.StaticText(self, label=etiquette), 0,
                       wx.ALIGN_CENTER_VERTICAL)
            champ = wx.SpinCtrl(self, min=1, max=1000, initial=1)
            set_accessible_name(champ, nom)
            grille.Add(champ, 0)
            self.etendues.append(champ)
        sizer.Add(grille, 0, wx.EXPAND | wx.ALL, 8)

        ligne = wx.BoxSizer(wx.HORIZONTAL)
        self.btn_appliquer = wx.Button(self, label="Appli&quer à la cellule")
        self.btn_appliquer.Bind(wx.EVT_BUTTON, self._on_appliquer_cellule)
        ligne.Add(self.btn_appliquer, 0, wx.RIGHT, 8)

        self.btn_auto = wx.Button(self, label="Correction a&utomatique…")
        self.btn_auto.Bind(wx.EVT_BUTTON, self._on_auto)
        ligne.Add(self.btn_auto, 0, wx.RIGHT, 8)

        self.btn_verifier = wx.Button(self, label="&Vérifier la cohérence")
        self.btn_verifier.Bind(wx.EVT_BUTTON, self._on_verifier)
        ligne.Add(self.btn_verifier, 0, wx.RIGHT, 8)

        self.btn_headers = wx.Button(self, label="Relier au&x en-têtes")
        self.btn_headers.Bind(wx.EVT_BUTTON, self._on_headers)
        ligne.Add(self.btn_headers, 0, wx.RIGHT, 8)

        ligne.AddStretchSpacer()
        ligne.Add(wx.Button(self, wx.ID_OK, "&Fermer"), 0)
        sizer.Add(ligne, 0, wx.EXPAND | wx.ALL, 8)

        self.repos = Repos(self.liste, self._montrer)
        self.liste.Bind(wx.EVT_LIST_ITEM_SELECTED, self._on_selection)
        self.SetSizer(sizer)
        theme.habiller(self, action=self.btn_appliquer)
        self._remplir()
        if self._cellules:
            self.liste.Select(0)
            self.liste.Focus(0)

    # ------------------------------------------------------------- interne
    def _objet_vivant(self, noeud):
        """Objet pikepdf réellement rattaché à l'arbre, pour l'édition."""
        og = getattr(noeud, "_objgen", None)
        if og is not None:
            try:
                return self._pdf.get_object(og)
            except Exception:
                pass
        return getattr(noeud, "_obj", None)

    def _remplir(self):
        self.repos.annuler()
        self.liste.DeleteAllItems()
        self._cellules = []
        if self._element is None:
            self.resume.SetLabel("Ce tableau ne peut pas être analysé.")
            return

        infos = tableaux.decrire_tableau(self._element)
        grille = infos["grille"]

        # Récupérer le texte affiché de chaque cellule : sans lui, l'auditeur
        # ne peut pas décider quelle portée attribuer, faute de savoir ce que
        # contient la cellule.
        self._textes_page = tableaux.textes_cellules(
            self._pdf, grille, self._textes)

        message = (f"{infos['lignes']} ligne(s), {infos['colonnes']} "
                   f"colonne(s) — {infos['nb_th']} en-tête(s), "
                   f"{infos['nb_td']} cellule(s) de données")
        if infos["th_sans_scope"]:
            message += (f". {infos['th_sans_scope']} en-tête(s) sans portée : "
                        "la portée est obligatoire en PDF/UA")
        if infos["irregulier"]:
            message += (". Les lignes n'ont pas toutes le même nombre de "
                        "cellules : ce tableau comporte probablement des "
                        "fusions")
        self.resume.SetLabel(accorder(message) + ".")

        index = 0
        for i, ligne in enumerate(grille, start=1):
            for j, cellule in enumerate(ligne, start=1):
                role = str(cellule.get("/S") or "").lstrip("/")
                scope = tableaux.lire_scope(cellule) or ""
                texte = tableaux.texte_cellule(cellule, self._textes_page)
                # Le contenu vient en PREMIER : c'est l'information dont
                # l'auditeur a besoin pour décider, et le lecteur d'écran la
                # lit donc en tête de ligne.
                self.liste.InsertItem(index, texte[:60] or "(vide)")
                self.liste.SetItem(index, 1, role)
                self.liste.SetItem(index, 2, scope or "aucune")
                self.liste.SetItem(index, 3, f"L{i} C{j}")
                if role == "TH" and not scope:
                    self.liste.SetItemTextColour(index, wx.Colour(170, 0, 0))
                self._cellules.append(cellule)
                index += 1

    def _on_selection(self, event):
        idx = event.GetIndex()
        if 0 <= idx < len(self._cellules):
            self.repos.demander(self._cellules[idx])

    def _montrer(self, cellule):
        role = str(cellule.get("/S") or "").lstrip("/")
        self.choix_role.SetSelection(1 if role == "TH" else 0)
        scope = tableaux.lire_scope(cellule)
        cible = scope if scope in tableaux.SCOPES else "(aucune)"
        i = self.choix_scope.FindString(cible)
        self.choix_scope.SetSelection(i if i != wx.NOT_FOUND else 0)
        for champ, n in zip(self.etendues, tableaux.lire_etendue(cellule),
                            strict=True):
            champ.SetValue(n)

        # Annonce parlante : ce que contient la cellule et ce qui lui manque.
        texte = tableaux.texte_cellule(cellule, self._textes_page)
        if role == "TH" and not scope:
            indiquer(f"{texte or 'cellule'} : en-tête sans portée, à définir.")
        elif role == "TH":
            indiquer(f"{texte or 'cellule'} : en-tête, portée {scope}.")
        else:
            indiquer(f"{texte or 'cellule'} : donnée.")

    def _on_appliquer_cellule(self, event):
        idx = self.liste.GetFirstSelected()
        if idx < 0 or idx >= len(self._cellules):
            boite("Sélectionnez d'abord une cellule dans la liste.",
                          "Aucune cellule sélectionnée",
                          wx.OK | wx.ICON_INFORMATION)
            return
        cellule = self._cellules[idx]
        role = self.choix_role.GetStringSelection() or "TD"
        scope = self.choix_scope.GetStringSelection()

        try:
            if scope in tableaux.SCOPES:
                # definir_scope requalifie en TH, ce qu'exige la norme.
                tableaux.definir_scope(self._pdf, cellule, scope)
            else:
                tableaux.definir_role_cellule(cellule, role)
                tableaux.retirer_scope(cellule)
            tableaux.definir_etendue(
                self._pdf, cellule, *(c.GetValue() for c in self.etendues))
        except Exception as e:
            boite(f"Modification impossible : {e}",
                          "Erreur", wx.OK | wx.ICON_ERROR)
            return

        self._modifie = True
        self._remplir()
        if idx < self.liste.GetItemCount():
            self.liste.Select(idx)
            self.liste.Focus(idx)
        # Retour immédiat : signaler s'il reste des incohérences, pour
        # éviter de s'en apercevoir seulement à la fin.
        restantes = tableaux.verifier_coherence(self._element,
                                                self._textes_page)
        if restantes:
            announce(f"Cellule modifiée. {len(restantes)} point(s) "
                     "restant(s) à vérifier.")
        else:
            announce("Cellule modifiée. Tableau cohérent.")

    def _on_headers(self, event):
        """Écrit Headers sur chaque donnée, pour un tableau complexe."""
        if self._element is None:
            return
        try:
            n = tableaux.associer_entetes(self._pdf, self._element)
        except tableaux.TableauError as e:
            boite(str(e), "Impossible pour l'instant",
                          wx.OK | wx.ICON_INFORMATION)
            return
        self._modifie = True
        self._remplir()
        announce(f"{n} cellules reliées à leurs en-têtes.")

    def _on_verifier(self, event):
        """Signale les incohérences du tableau, sans rien corriger."""
        if self._element is None:
            return
        anomalies = tableaux.verifier_coherence(self._element,
                                                self._textes_page)
        if not anomalies:
            boite(
                "Aucune incohérence détectée : les en-têtes sont déclarés et "
                "leurs portées sont cohérentes avec leur position.\n\n"
                "Cette vérification est structurelle. Elle ne juge pas si le "
                "contenu du tableau a du sens : cela reste votre appréciation.",
                "Tableau cohérent", wx.OK | wx.ICON_INFORMATION,
            )
            indiquer("Aucune incohérence détectée.")
            return

        erreurs = [a for a in anomalies if a["niveau"] == "erreur"]
        avis = [a for a in anomalies if a["niveau"] != "erreur"]

        lignes = []
        if erreurs:
            lignes.append(f"{len(erreurs)} erreur(s) certaine(s) :")
            lignes.append("")
            for a in erreurs:
                repere = f"{a['position']} " if a["position"] else ""
                titre = f"« {a['texte']} »" if a["texte"] else ""
                lignes.append(f"• {repere}{titre}")
                lignes.append(f"  {a['message']}")
                lignes.append("")
        if avis:
            lignes.append(f"{len(avis)} point(s) à vérifier :")
            lignes.append("")
            for a in avis:
                repere = f"{a['position']} " if a["position"] else ""
                titre = f"« {a['texte']} »" if a["texte"] else ""
                lignes.append(f"• {repere}{titre}")
                lignes.append(f"  {a['message']}")
                lignes.append("")

        dlg = wx.Dialog(self, title="Cohérence du tableau", size=(660, 460))
        s = wx.BoxSizer(wx.VERTICAL)
        s.Add(wx.StaticText(
            dlg, label="Points relevés (aucune modification n'a été faite) :"),
            0, wx.ALL, 8)
        zone = wx.TextCtrl(dlg, value="\n".join(lignes),
                           style=wx.TE_MULTILINE | wx.TE_READONLY)
        set_accessible_name(zone, "Liste des incohérences du tableau")
        s.Add(zone, 1, wx.EXPAND | wx.ALL, 8)
        s.Add(wx.Button(dlg, wx.ID_OK, "Fermer"), 0,
              wx.ALL | wx.ALIGN_RIGHT, 8)
        dlg.SetSizer(s)
        theme.habiller(dlg)
        zone.SetFocus()
        indiquer(f"{len(erreurs)} erreur(s), {len(avis)} point(s) à vérifier.")
        dlg.ShowModal()
        dlg.Destroy()

    def _on_auto(self, event):
        if self._element is None:
            return
        prop = tableaux.proposer_corrections(self._element)
        if not prop["applicable"]:
            boite(
                prop["raison"] + "\n\nCorrigez les cellules une par une "
                "dans la liste.",
                "Correction automatique impossible",
                wx.OK | wx.ICON_INFORMATION,
            )
            return

        rep = boite(
            f"{len(prop['actions'])} cellule(s) à déclarer comme "
            "en-têtes, avec leur portée :\n\n"
            "• première ligne : en-têtes de colonne ;\n"
            "• première colonne : en-têtes de ligne ;\n"
            "• cellule d'angle : les deux.\n\n"
            "Cette convention convient aux tableaux simples. Vérifiez "
            "ensuite que le résultat correspond au sens réel du tableau.\n\n"
            "Appliquer ?",
            "Correction automatique", wx.YES_NO | wx.ICON_QUESTION,
        )
        if rep != wx.YES:
            return
        try:
            n = tableaux.appliquer_corrections(self._pdf, prop["actions"])
        except Exception as e:
            boite(f"La correction a échoué : {e}",
                          "Erreur", wx.OK | wx.ICON_ERROR)
            return
        self._modifie = True
        self._remplir()
        announce(f"{n} cellules corrigées.")

    def a_modifie(self):
        return self._modifie

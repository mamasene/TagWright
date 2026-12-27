"""
Fenêtre principale de TagWright.

Phase 3 : lecture du vrai arbre de structure + onglet Audit.
- Ouvrir un PDF : on lit ses métadonnées ET sa structure réelle.
- Onglet Métadonnées (Phase 1).
- Onglet Structure : l'arbre de balises réel + propriétés (lecture seule),
  les nœuds à problème sont signalés.
- Onglet Audit : la liste des problèmes détectés ; Entrée renvoie au nœud.
- Sauvegarde des métadonnées (deux modes) comme en Phase 1.
"""

import os
import wx

from .. import __version__
from ..core.document import Document, DocumentError
from ..core.structure import lire_structure
from .tag_tree_panel import TagTreePanel
from .properties_panel import PropertiesPanel
from .metadata_panel import MetadataPanel
from .audit_panel import AuditPanel
from .verapdf_panel import VeraPDFPanel
from .a11y import announce

# Balisage automatique du contenu et marquage des artefacts : désactivés, car
# ils peuvent déplacer ou altérer du texte et déclarer décoratives des images
# informatives (constats C1, C2 et C4 de docs/AUDIT.md). À réactiver quand le
# nouveau moteur respectera le critère de sortie de l'étape 1 (docs/PLAN.md).
BALISAGE_CONTENU_ACTIF = False

ID_FOCUS_META = wx.NewIdRef()
ID_FOCUS_ARBRE = wx.NewIdRef()
ID_FOCUS_AUDIT = wx.NewIdRef()
ID_FOCUS_VERAPDF = wx.NewIdRef()
ID_ENREGISTRER_SOUS = wx.NewIdRef()
ID_ECRASER = wx.NewIdRef()
ID_ANALYSER = wx.NewIdRef()
ID_ROLEMAP = wx.NewIdRef()
ID_CREER_BALISAGE = wx.NewIdRef()
ID_ARTEFACTS = wx.NewIdRef()
ID_RAPPORT_AUDIT = wx.NewIdRef()
ID_TABLEAUX = wx.NewIdRef()
ID_DETECTER_TABLEAUX = wx.NewIdRef()
ID_FIGURE_SUIVANTE = wx.NewIdRef()
ID_FOCUS_ALT = wx.NewIdRef()


class MainFrame(wx.Frame):

    def __init__(self):
        super().__init__(
            None,
            title="TagWright — éditeur de PDF accessible",
            size=(1100, 760),
        )
        self.doc = Document()
        self._modifie = False
        self._rapport = None

        self._construire_menus()
        self._construire_corps()
        self._construire_raccourcis()

        self.CreateStatusBar()
        self._maj_titre_fenetre()
        self.SetStatusText("Prêt — ouvrez un PDF avec Ctrl+O")

        # Adapter la fenêtre à l'écran : sur un portable en 1366×768, une
        # fenêtre de 1100×760 déborde. On se limite à 90 % de la zone
        # utilisable, sans jamais descendre sous une taille exploitable.
        zone = wx.Display().GetClientArea()
        largeur = min(1100, int(zone.width * 0.9))
        hauteur = min(760, int(zone.height * 0.9))
        self.SetSize((max(largeur, 800), max(hauteur, 600)))
        self.SetMinSize((800, 600))

        self.Centre()
        self.Bind(wx.EVT_CLOSE, self._sur_fermeture_fenetre)
        wx.CallAfter(self.notebook.SetFocus)

    # ------------------------------------------------------------------ menus
    def _construire_menus(self):
        barre = wx.MenuBar()

        menu_fichier = wx.Menu()
        menu_fichier.Append(wx.ID_OPEN, "&Ouvrir un PDF…\tCtrl+O")
        menu_fichier.AppendSeparator()
        menu_fichier.Append(ID_ENREGISTRER_SOUS,
                            "Enregistrer &sous…\tCtrl+Shift+S")
        menu_fichier.Append(ID_RAPPORT_AUDIT,
                            "&Exporter le rapport d'audit…")
        menu_fichier.Append(ID_ECRASER,
                            "&Écraser le fichier d'origine\tCtrl+S")
        menu_fichier.AppendSeparator()
        menu_fichier.Append(wx.ID_CLOSE, "&Fermer le PDF")
        menu_fichier.Append(wx.ID_EXIT, "&Quitter\tCtrl+Q")
        barre.Append(menu_fichier, "&Fichier")

        menu_outils = wx.Menu()
        menu_outils.Append(ID_ANALYSER,
                          "&Analyser l'accessibilité\tCtrl+R")
        menu_outils.Append(ID_FIGURE_SUIVANTE,
                          "&Figure suivante sans texte alternatif\tCtrl+G")
        menu_outils.Append(ID_FOCUS_ALT,
                          "Éditer le &texte alternatif\tCtrl+E")
        menu_outils.AppendSeparator()
        menu_outils.Append(ID_ROLEMAP,
                          "Corriger les types non standard (&rôles)…")
        menu_outils.Append(ID_CREER_BALISAGE,
                          "Créer le &balisage (PDF non balisé)…")
        menu_outils.Append(ID_ARTEFACTS,
                          "Marquer les éléments décoratifs "
                          "(&artefacts)…")
        menu_outils.Append(ID_TABLEAUX,
                          "Corriger les &tableaux…")
        menu_outils.Append(ID_DETECTER_TABLEAUX,
                          "Détecter les tableaux non &balisés…")
        barre.Append(menu_outils, "&Outils")

        menu_affichage = wx.Menu()
        menu_affichage.Append(ID_FOCUS_META, "Aller aux &métadonnées\tF5")
        menu_affichage.Append(ID_FOCUS_ARBRE, "Aller à l'&arbre\tF6")
        menu_affichage.Append(ID_FOCUS_AUDIT, "Aller à l'&audit\tF8")
        menu_affichage.Append(ID_FOCUS_VERAPDF,
                              "Aller à la &validation PDF/UA\tF9")
        barre.Append(menu_affichage, "&Affichage")

        menu_aide = wx.Menu()
        menu_aide.Append(wx.ID_ABOUT, "À &propos de TagWright")
        barre.Append(menu_aide, "&Aide")

        self.SetMenuBar(barre)

        self.Bind(wx.EVT_MENU, self._sur_ouvrir, id=wx.ID_OPEN)
        self.Bind(wx.EVT_MENU, self._sur_enregistrer_sous,
                  id=ID_ENREGISTRER_SOUS)
        self.Bind(wx.EVT_MENU, self._sur_ecraser, id=ID_ECRASER)
        self.Bind(wx.EVT_MENU, self._sur_fermer_pdf, id=wx.ID_CLOSE)
        self.Bind(wx.EVT_MENU, self._sur_quitter, id=wx.ID_EXIT)
        self.Bind(wx.EVT_MENU, self._sur_analyser, id=ID_ANALYSER)
        self.Bind(wx.EVT_MENU, self._sur_rolemap, id=ID_ROLEMAP)
        self.Bind(wx.EVT_MENU, self._sur_creer_balisage, id=ID_CREER_BALISAGE)
        self.Bind(wx.EVT_MENU, self._sur_artefacts, id=ID_ARTEFACTS)
        self.Bind(wx.EVT_MENU, self._sur_tableaux, id=ID_TABLEAUX)
        self.Bind(wx.EVT_MENU, self._sur_detecter_tableaux,
                  id=ID_DETECTER_TABLEAUX)
        self.Bind(wx.EVT_MENU, self._sur_rapport_audit,
                  id=ID_RAPPORT_AUDIT)
        self.Bind(wx.EVT_MENU, self._sur_figure_suivante, id=ID_FIGURE_SUIVANTE)
        self.Bind(wx.EVT_MENU, self._sur_focus_alt, id=ID_FOCUS_ALT)
        self.Bind(wx.EVT_MENU, self._sur_focus_meta, id=ID_FOCUS_META)
        self.Bind(wx.EVT_MENU, self._sur_focus_arbre, id=ID_FOCUS_ARBRE)
        self.Bind(wx.EVT_MENU, self._sur_focus_audit, id=ID_FOCUS_AUDIT)
        self.Bind(wx.EVT_MENU, self._sur_focus_verapdf, id=ID_FOCUS_VERAPDF)
        self.Bind(wx.EVT_MENU, self._sur_apropos, id=wx.ID_ABOUT)

    # ------------------------------------------------------------------- corps
    def _construire_corps(self):
        self.notebook = wx.Notebook(self)

        # Onglet 1 : Métadonnées
        self.metadata_panel = MetadataPanel(
            self.notebook, on_modifie=self._marquer_modifie
        )
        self.notebook.AddPage(self.metadata_panel, "Métadonnées")

        # Onglet 2 : Structure (arbre réel + propriétés)
        page_structure = wx.Panel(self.notebook)
        splitter = wx.SplitterWindow(page_structure, style=wx.SP_LIVE_UPDATE)
        self.tree_panel = TagTreePanel(
            splitter, on_selection_changed=self._sur_selection_arbre
        )
        self.props_panel = PropertiesPanel(
            splitter,
            on_modifie=self._marquer_modifie,
            on_applique=self._sur_edition_appliquee,
            on_validation=self._sur_validation,
        )
        splitter.SplitVertically(self.tree_panel, self.props_panel, 540)
        splitter.SetMinimumPaneSize(220)
        s = wx.BoxSizer(wx.VERTICAL)
        s.Add(splitter, 1, wx.EXPAND)
        page_structure.SetSizer(s)
        self.notebook.AddPage(page_structure, "Structure")

        # Onglet 3 : Audit
        self.audit_panel = AuditPanel(
            self.notebook, on_aller_au_noeud=self._aller_au_noeud
        )
        self.notebook.AddPage(self.audit_panel, "Audit")

        # Onglet 4 : Validation PDF/UA (veraPDF)
        self.verapdf_panel = VeraPDFPanel(
            self.notebook, get_chemin_pdf=self._chemin_pdf_enregistre,
            on_poser_marqueur=self._poser_marqueur_pdfua,
            get_rapport_structure=lambda: self._rapport,
            on_aller_au_noeud=self._aller_au_noeud,
        )
        self.notebook.AddPage(self.verapdf_panel, "Validation PDF/UA")

    # -------------------------------------------------------------- raccourcis
    def _construire_raccourcis(self):
        entrees = [
            wx.AcceleratorEntry(wx.ACCEL_CTRL, ord('O'), wx.ID_OPEN),
            wx.AcceleratorEntry(wx.ACCEL_CTRL, ord('S'), ID_ECRASER),
            wx.AcceleratorEntry(wx.ACCEL_CTRL | wx.ACCEL_SHIFT, ord('S'),
                                ID_ENREGISTRER_SOUS),
            wx.AcceleratorEntry(wx.ACCEL_NORMAL, wx.WXK_F5, ID_FOCUS_META),
            wx.AcceleratorEntry(wx.ACCEL_NORMAL, wx.WXK_F6, ID_FOCUS_ARBRE),
            wx.AcceleratorEntry(wx.ACCEL_NORMAL, wx.WXK_F8, ID_FOCUS_AUDIT),
            wx.AcceleratorEntry(wx.ACCEL_NORMAL, wx.WXK_F9, ID_FOCUS_VERAPDF),
            wx.AcceleratorEntry(wx.ACCEL_CTRL, ord('R'), ID_ANALYSER),
            wx.AcceleratorEntry(wx.ACCEL_CTRL, ord('G'), ID_FIGURE_SUIVANTE),
            wx.AcceleratorEntry(wx.ACCEL_CTRL, ord('E'), ID_FOCUS_ALT),
        ]
        self.SetAcceleratorTable(wx.AcceleratorTable(entrees))

    # ------------------------------------------------------------ gestionnaires
    def _sur_selection_arbre(self, noeud):
        est_valide = self.doc.validations.est_valide(noeud) \
            if self.doc.est_ouvert else False
        self.props_panel.afficher(noeud, est_valide=est_valide)
        role = getattr(noeud, "role", "")
        self.SetStatusText(f"Sélection : {role}")

    def _sur_ouvrir(self, event):
        if not self._verifier_modifs_avant_action():
            return
        with wx.FileDialog(
            self, "Ouvrir un PDF",
            wildcard="Fichiers PDF (*.pdf)|*.pdf",
            style=wx.FD_OPEN | wx.FD_FILE_MUST_EXIST,
        ) as dlg:
            if dlg.ShowModal() == wx.ID_CANCEL:
                return
            chemin = dlg.GetPath()
        try:
            self.doc.ouvrir(chemin)
        except DocumentError as e:
            wx.MessageBox(str(e), "Erreur d'ouverture", wx.OK | wx.ICON_ERROR)
            return

        # Le verdict veraPDF du document précédent ne vaut pas pour celui-ci.
        self.verapdf_panel.reinitialiser()
        # Métadonnées
        self.metadata_panel.charger(self.doc.lire_metadonnees())
        # Structure + audit
        self._analyser_et_charger()

        self._modifie = False
        self._maj_titre_fenetre()
        self.notebook.SetSelection(1)  # on montre la Structure
        wx.CallAfter(self.tree_panel.focus_tree)

        nb = len(self._rapport.a_traiter) if self._rapport else 0
        self.SetStatusText(
            f"Ouvert : {self.doc.nom_fichier} — "
            f"{self.doc.nombre_pages} page(s) — {nb} problème(s) à traiter"
        )
        announce(f"PDF ouvert. {nb} problème à traiter.")

    def _analyser_et_charger(self):
        """Lit la structure du PDF ouvert et remplit arbre + audit."""
        self._rapport = lire_structure(self.doc._pdf, self.doc.validations)
        self.tree_panel.charger_rapport(self._rapport)
        self.audit_panel.charger_rapport(self._rapport)

    def _recharger_rapport_apres_sauvegarde(self):
        """
        Après « Enregistrer sous » ou « Écraser », le Document a rouvert le
        PDF depuis le fichier sur disque : l'objet pikepdf a changé, donc
        l'arbre et le rapport en mémoire pointaient sur l'ancien objet (fermé).
        On reconstruit le rapport depuis le nouvel objet pour rester cohérent
        et permettre de continuer à éditer sans erreur.
        """
        if self.doc.est_ouvert:
            self._analyser_et_charger()
            # Le fichier a changé : un verdict antérieur ne vaut plus.
            self.verapdf_panel.marquer_perime()

    def _sur_rapport_audit(self, event):
        """Exporte un rapport d'audit lisible (HTML ou Markdown)."""
        if not self.doc.est_ouvert or self._rapport is None:
            self._dire_aucun_doc()
            return
        from ..core import rapport_audit

        base = os.path.splitext(self.doc.nom_fichier or "document")[0]
        with wx.FileDialog(
            self, "Exporter le rapport d'audit",
            defaultFile=f"{base}-audit.html",
            wildcard=("Page web accessible (*.html)|*.html|"
                      "Texte Markdown (*.md)|*.md"),
            style=wx.FD_SAVE | wx.FD_OVERWRITE_PROMPT,
        ) as dlg:
            if dlg.ShowModal() == wx.ID_CANCEL:
                return
            chemin = dlg.GetPath()

        # Reprendre le dernier verdict veraPDF s'il y en a un.
        rap_vera = getattr(self.verapdf_panel, "_dernier_rapport", None)

        try:
            donnees = rapport_audit.rassembler_donnees(
                self.doc, self._rapport,
                rapport_verapdf=rap_vera,
                validations=self.doc.validations,
                modifie=self._modifie,
            )
            rapport_audit.enregistrer(donnees, chemin)
        except Exception as e:
            wx.MessageBox(f"L'export du rapport a échoué : {e}",
                          "Erreur", wx.OK | wx.ICON_ERROR)
            return

        nb_err = len(donnees["erreurs"])
        nb_ver = len(donnees["a_verifier"])
        wx.MessageBox(
            f"Rapport enregistré :\n{chemin}\n\n"
            f"Il récapitule {nb_err} erreur(s) certaine(s) et {nb_ver} "
            f"point(s) à vérifier"
            + (", ainsi que le verdict veraPDF" if donnees["verapdf"] else "")
            + "."
            + ("\n\nLe verdict veraPDF n'est PAS inclus : il ne porte pas "
               "sur la version actuelle du document."
               if donnees["verapdf_perime"] else "")
            + "\n\nLe rapport est lui-même accessible : vous pouvez le "
            "relire au lecteur d'écran ou le transmettre tel quel.",
            "Rapport exporté", wx.OK | wx.ICON_INFORMATION,
        )
        announce("Rapport d'audit exporté.")

    def _sur_detecter_tableaux(self, event):
        """Repère les tableaux visuels qui ne sont pas balisés."""
        if not self.doc.est_ouvert or not self.doc.chemin:
            self._dire_aucun_doc()
            return
        from ..core import detection_tableaux as detection

        if self._modifie:
            rep = wx.MessageBox(
                "Des modifications ne sont pas enregistrées. La détection "
                "porte sur le fichier tel qu'il est sur le disque.\n\n"
                "Continuer ?",
                "Modifications non enregistrées",
                wx.YES_NO | wx.ICON_WARNING,
            )
            if rep != wx.YES:
                return

        self.SetStatusText("Analyse des pages en cours…")
        announce("Analyse en cours, veuillez patienter.")
        wx.BeginBusyCursor()
        try:
            resultats = detection.detecter_dans_document(self.doc.chemin)
        except detection.DetectionIndisponible as e:
            wx.EndBusyCursor()
            self.SetStatusText("")
            wx.MessageBox(str(e), "Fonction indisponible",
                          wx.OK | wx.ICON_INFORMATION)
            return
        except Exception as e:
            wx.EndBusyCursor()
            self.SetStatusText("")
            wx.MessageBox(f"L'analyse a échoué : {e}", "Erreur",
                          wx.OK | wx.ICON_ERROR)
            return
        wx.EndBusyCursor()
        self.SetStatusText("")

        if not resultats:
            wx.MessageBox(
                "Aucune zone ressemblant à un tableau n'a été détectée.\n\n"
                "Cela ne prouve pas qu'il n'y en a pas : la détection repose "
                "sur l'alignement du texte et peut manquer des mises en page "
                "irrégulières.",
                "Aucun tableau détecté", wx.OK | wx.ICON_INFORMATION,
            )
            return

        total = sum(len(g) for g in resultats.values())
        from .detection_tableaux_dialog import DetectionTableauxDialog
        announce(f"{total} grille détectée.")
        dlg = DetectionTableauxDialog(self, self.doc.chemin, resultats)
        dlg.ShowModal()
        dlg.Destroy()

    def _sur_tableaux(self, event):
        """Ouvre la correction des tableaux du document."""
        if not self.doc.est_ouvert or self._rapport is None:
            self._dire_aucun_doc()
            return
        from ..core import tableaux as mod_tableaux
        from .tableau_dialog import TableauDialog

        trouves = mod_tableaux.trouver_tableaux(self._rapport.racine)
        if not trouves:
            wx.MessageBox(
                "Ce document ne contient aucun tableau balisé.\n\n"
                "Si le document comporte visuellement des tableaux mais "
                "qu'aucun n'apparaît ici, c'est qu'ils ne sont pas balisés "
                "comme tels : un lecteur d'écran les lira comme du texte "
                "ordinaire.",
                "Aucun tableau", wx.OK | wx.ICON_INFORMATION,
            )
            return

        # S'il y a plusieurs tableaux, laisser choisir lequel corriger.
        if len(trouves) == 1:
            cible = trouves[0]
        else:
            libelles = []
            for i, n in enumerate(trouves, start=1):
                obj = None
                og = getattr(n, "_objgen", None)
                if og is not None:
                    try:
                        obj = self.doc._pdf.get_object(og)
                    except Exception:
                        obj = None
                if obj is not None:
                    infos = mod_tableaux.decrire_tableau(obj)
                    libelles.append(
                        f"Tableau {i} — {infos['lignes']} ligne(s), "
                        f"{infos['colonnes']} colonne(s), "
                        f"{infos['th_sans_scope']} en-tête(s) sans portée")
                else:
                    libelles.append(f"Tableau {i}")
            with wx.SingleChoiceDialog(
                self, "Quel tableau voulez-vous corriger ?",
                "Choisir un tableau", libelles) as dlg:
                if dlg.ShowModal() != wx.ID_OK:
                    return
                cible = trouves[dlg.GetSelection()]

        dlg = TableauDialog(self, self.doc._pdf, cible)
        dlg.ShowModal()
        if dlg.a_modifie():
            self._marquer_modifie()
            self._analyser_et_charger()
        dlg.Destroy()

    def _sur_artefacts(self, event):
        """Marque les éléments graphiques décoratifs comme artefacts."""
        if not self.doc.est_ouvert:
            self._dire_aucun_doc()
            return
        if not BALISAGE_CONTENU_ACTIF:
            self._dire_fonction_suspendue()
            return
        from ..core import balisage
        if not balisage.est_balise(self.doc._pdf):
            wx.MessageBox(
                "Ce document n'est pas balisé. Créez d'abord le balisage "
                "(menu Outils), puis revenez marquer les artefacts.",
                "Document non balisé", wx.OK | wx.ICON_INFORMATION,
            )
            return
        rep = wx.MessageBox(
            "La norme PDF/UA exige que tout le contenu d'une page soit soit "
            "balisé comme contenu réel, soit déclaré décoratif (artefact). "
            "Les filets, fonds et bordures qui n'apportent aucune "
            "information doivent être marqués comme artefacts, pour que les "
            "lecteurs d'écran les ignorent explicitement.\n\n"
            "TagWright va repérer les éléments purement graphiques et les "
            "marquer. Le rendu visuel du document n'est pas modifié.\n\n"
            "Marquer les artefacts maintenant ?",
            "Marquer les artefacts", wx.YES_NO | wx.ICON_QUESTION,
        )
        if rep != wx.YES:
            return
        try:
            r = balisage.marquer_artefacts(self.doc._pdf)
        except Exception as e:
            wx.MessageBox(f"Le marquage des artefacts a échoué : {e}",
                          "Erreur", wx.OK | wx.ICON_ERROR)
            return
        self._marquer_modifie()
        self._analyser_et_charger()
        if r["artefacts"] == 0:
            wx.MessageBox(
                "Aucun élément graphique à marquer n'a été trouvé. Le "
                "document ne contient peut-être que du texte, ou ses "
                "éléments décoratifs sont déjà marqués.",
                "Rien à marquer", wx.OK | wx.ICON_INFORMATION,
            )
            return
        wx.MessageBox(
            f"{r['artefacts']} élément(s) graphique(s) marqué(s) comme "
            f"artefacts sur {r['pages']} page(s).\n\n"
            "Par prudence, TagWright ne marque que les éléments qu'il peut "
            "isoler sans risque pour le rendu. Il peut en rester quelques-uns "
            "non marqués sur des mises en page complexes.\n\n"
            "Enregistrez le document, puis relancez la validation veraPDF.",
            "Artefacts marqués", wx.OK | wx.ICON_INFORMATION,
        )
        announce(f"{r['artefacts']} artefacts marqués.")

    def _sur_creer_balisage(self, event):
        """
        Crée le balisage. Gère trois situations :
          - aucun socle : on crée le socle, puis on propose le contenu ;
          - socle présent mais contenu non balisé : on propose directement
            de baliser le contenu (cas d'un document repris en cours) ;
          - déjà entièrement balisé : rien à faire ici.
        """
        if not self.doc.est_ouvert:
            self._dire_aucun_doc()
            return
        from ..core import balisage

        etat = balisage.etat_balisage(self.doc._pdf)

        # Cas 3 : déjà balisé, contenu compris.
        if etat["socle"] and etat["contenu_balise"]:
            nb_titres = etat.get("nb_titres", 0)
            if nb_titres == 0:
                # Document balisé mais sans aucun titre : on peut l'améliorer
                # en détectant les titres d'après les tailles de police.
                rep = wx.MessageBox(
                    f"Ce document est balisé ({etat['nb_elements']} "
                    "éléments), mais il ne contient aucun titre : tous les "
                    "éléments sont des paragraphes. Un lecteur d'écran ne "
                    "peut donc pas naviguer de section en section.\n\n"
                    "TagWright peut détecter les titres d'après les tailles "
                    "de police et requalifier les éléments concernés. Le "
                    "contenu du document n'est pas modifié : seuls les rôles "
                    "changent.\n\n"
                    "Détecter et appliquer les titres maintenant ?",
                    "Améliorer le balisage", wx.YES_NO | wx.ICON_QUESTION,
                )
                if rep == wx.YES:
                    self._executer_amelioration_roles()
                return

            wx.MessageBox(
                f"Ce document est déjà balisé : {etat['nb_elements']} "
                f"élément(s) de structure, dont {nb_titres} titre(s), sur "
                f"{etat['pages_marquees']} page(s) marquée(s).\n\n"
                "Pour l'améliorer, utilisez l'onglet Structure (ajuster les "
                "rôles, ajouter des descriptions) et l'audit.",
                "Document déjà balisé", wx.OK | wx.ICON_INFORMATION,
            )
            return

        if not BALISAGE_CONTENU_ACTIF:
            self._dire_fonction_suspendue()
            return

        # Cas 2 : le socle existe mais le contenu n'est pas balisé.
        if etat["socle"] and not etat["contenu_balise"]:
            rep = wx.MessageBox(
                "Ce document possède déjà le socle de balisage, mais son "
                "contenu n'est pas encore relié à la structure.\n\n"
                "TagWright peut baliser le contenu : chaque bloc de texte "
                "sera rattaché à un élément de structure (paragraphe). Vous "
                "ajusterez ensuite les rôles dans l'onglet Structure.\n\n"
                "Baliser le contenu maintenant ?",
                "Baliser le contenu", wx.YES_NO | wx.ICON_QUESTION,
            )
            if rep != wx.YES:
                return
            self._executer_marquage_contenu()
            return

        # Cas 1 : aucun socle.
        rep = wx.MessageBox(
            "Ce document n'est pas balisé : il n'a aucune structure "
            "accessible.\n\n"
            "TagWright va créer le socle d'un document balisé (déclaration, "
            "racine de structure, table des parents, éléments de page). "
            "C'est la fondation indispensable ; le contenu lui-même sera "
            "balisé juste après.\n\n"
            "Créer le socle de balisage maintenant ?",
            "Créer le balisage", wx.YES_NO | wx.ICON_QUESTION,
        )
        if rep != wx.YES:
            return

        try:
            rapport = balisage.creer_socle(self.doc._pdf)
        except Exception as e:
            wx.MessageBox(f"La création du balisage a échoué : {e}",
                          "Erreur", wx.OK | wx.ICON_ERROR)
            return

        anomalies = balisage.verifier_socle(self.doc._pdf)
        self._marquer_modifie()

        if anomalies:
            self._analyser_et_charger()
            wx.MessageBox(
                "Le socle a été créé mais des anomalies subsistent :\n\n"
                + "\n".join(f"• {a}" for a in anomalies),
                "Socle créé avec réserves", wx.OK | wx.ICON_WARNING,
            )
            return

        rep2 = wx.MessageBox(
            f"Socle de balisage créé sur {rapport['pages']} page(s).\n\n"
            "TagWright peut maintenant baliser le contenu : chaque bloc de "
            "texte sera relié à un élément de structure (paragraphe).\n\n"
            "Ce balisage est volontairement simple à ce stade : tous les "
            "blocs deviennent des paragraphes. Vous pourrez ensuite ajuster "
            "les rôles (titres, etc.) dans l'onglet Structure.\n\n"
            "Baliser le contenu maintenant ?",
            "Baliser le contenu", wx.YES_NO | wx.ICON_QUESTION,
        )
        if rep2 == wx.YES:
            self._executer_marquage_contenu()
        else:
            self._analyser_et_charger()
            announce("Socle de balisage créé. Vous pourrez baliser le "
                     "contenu plus tard par le même menu.")

    def _executer_amelioration_roles(self):
        """Détecte les titres et requalifie les éléments d'un document balisé."""
        from ..core import balisage
        try:
            r = balisage.ameliorer_roles(self.doc._pdf)
        except Exception as e:
            wx.MessageBox(f"L'amélioration a échoué : {e}",
                          "Erreur", wx.OK | wx.ICON_ERROR)
            return
        self._marquer_modifie()
        self._analyser_et_charger()

        if r["modifies"] == 0:
            wx.MessageBox(
                "Aucun titre n'a pu être détecté. Le document utilise "
                "peut-être une taille de police uniforme, auquel cas la "
                "détection automatique ne peut rien déduire.\n\n"
                "Vous pouvez définir les titres manuellement dans l'onglet "
                "Structure.",
                "Aucun titre détecté", wx.OK | wx.ICON_INFORMATION,
            )
            return

        ordre = ["H1", "H2", "H3", "H4", "H5", "H6", "P"]
        detail = ", ".join(f"{r['roles'][x]} {x}" for x in ordre
                           if x in r["roles"])
        corres = ", ".join(f"{t} pt → {ro}" for t, ro
                           in sorted(r["niveaux"].items(), reverse=True))
        wx.MessageBox(
            f"{r['modifies']} élément(s) requalifié(s) en titre.\n\n"
            f"Structure obtenue : {detail}.\n\n"
            f"Détection par taille de police : corps à {r['corps']} pt ; "
            f"{corres}.\n\n"
            "Remarque : sur un document déjà balisé, TagWright conserve le "
            "découpage existant. Si un titre et son paragraphe étaient "
            "regroupés dans un même élément, ils le restent — la détection "
            "est alors moins fine qu'un balisage créé de zéro.\n\n"
            "Relisez la structure et corrigez si besoin, puis enregistrez.",
            "Titres détectés", wx.OK | wx.ICON_INFORMATION,
        )
        announce(f"{r['modifies']} titres détectés et appliqués.")

    def _executer_marquage_contenu(self):
        """Balise le contenu de toutes les pages, avec détection des titres."""
        from ..core import balisage
        try:
            r = balisage.baliser_avec_titres(self.doc._pdf)
        except Exception as e:
            self._analyser_et_charger()
            wx.MessageBox(f"Le balisage du contenu a échoué : {e}",
                          "Erreur", wx.OK | wx.ICON_ERROR)
            return
        self._marquer_modifie()
        self._analyser_et_charger()
        if r["segments"] == 0:
            wx.MessageBox(
                "Aucun bloc de texte à baliser n'a été trouvé. Les pages sont "
                "peut-être déjà marquées, ou le document ne contient pas de "
                "texte (document scanné, par exemple).",
                "Rien à baliser", wx.OK | wx.ICON_INFORMATION,
            )
            return

        # Marquer les éléments graphiques restants comme artefacts : la norme
        # exige que tout le contenu soit soit balisé, soit déclaré décoratif.
        try:
            art = balisage.marquer_artefacts(self.doc._pdf)
        except Exception:
            art = {"artefacts": 0}

        # Détail des rôles attribués, du plus structurant au moins.
        ordre = ["H1", "H2", "H3", "H4", "H5", "H6", "P"]
        detail = ", ".join(
            f"{r['roles'][role]} {role}" for role in ordre
            if role in r["roles"]
        )
        info_tailles = ""
        if r.get("corps") is not None and r.get("niveaux"):
            corres = ", ".join(
                f"{taille} pt → {role}"
                for taille, role in sorted(r["niveaux"].items(), reverse=True)
            )
            info_tailles = (
                f"\n\nDétection des titres par taille de police :\n"
                f"corps du texte à {r['corps']} pt ; {corres}."
            )

        info_artefacts = ""
        if art.get("artefacts"):
            info_artefacts = (
                f"\n\n{art['artefacts']} élément(s) graphique(s) "
                "(filets, fonds décoratifs) marqué(s) comme artefacts, pour "
                "que les lecteurs d'écran les ignorent."
            )

        wx.MessageBox(
            f"{r['segments']} élément(s) balisé(s) sur {r['pages']} page(s) :\n"
            f"{detail}.{info_tailles}{info_artefacts}\n\n"
            "Cette détection est une aide, pas une vérité : relisez la "
            "structure et corrigez les rôles qui ne conviennent pas dans "
            "l'onglet Structure.\n\n"
            "Enregistrez le document pour conserver ce travail.",
            "Contenu balisé", wx.OK | wx.ICON_INFORMATION,
        )
        announce(f"{r['segments']} éléments balisés, dont "
                 f"{sum(n for role, n in r['roles'].items() if role.startswith('H'))} titres.")

    def _sur_rolemap(self, event):
        """Ouvre le dialogue de correction des types de structure non standard."""
        if not self.doc.est_ouvert or self._rapport is None:
            self._dire_aucun_doc()
            return
        from .rolemap_dialog import RoleMapDialog
        dlg = RoleMapDialog(self, self.doc._pdf, self._rapport.racine)
        dlg.ShowModal()
        if dlg.a_modifie():
            self._marquer_modifie()
        dlg.Destroy()

    def _sur_analyser(self, event):
        if not self.doc.est_ouvert:
            self._dire_aucun_doc()
            return
        self._analyser_et_charger()
        nb = len(self._rapport.a_traiter)
        self.SetStatusText(f"Analyse terminée : {nb} problème(s) à traiter.")
        self.notebook.SetSelection(2)
        wx.CallAfter(self.audit_panel.focus_liste)

    def _aller_au_noeud(self, noeud):
        """Depuis l'audit : bascule sur la Structure et sélectionne le nœud."""
        self.notebook.SetSelection(1)
        wx.CallAfter(self.tree_panel.selectionner_noeud, noeud)

    def _poser_marqueur_pdfua(self):
        """Pose le marqueur d'identification PDF/UA-1 sur le document ouvert."""
        from ..core import metadata
        if not self.doc.est_ouvert:
            raise RuntimeError("Aucun document ouvert.")
        metadata.definir_marqueur_pdfua(self.doc._pdf, 1)
        self._marquer_modifie()

    def _chemin_pdf_enregistre(self):
        """
        Renvoie le chemin du PDF sur disque pour veraPDF, ou None.

        veraPDF lit un fichier disque, pas la mémoire. Si des modifications
        ne sont pas enregistrées, on prévient l'utilisateur : le verdict
        porterait sur l'ancienne version. On renvoie quand même le chemin
        (l'utilisateur peut vouloir valider l'état enregistré).
        """
        if not self.doc.est_ouvert or not self.doc.chemin:
            return None
        if self._modifie:
            rep = wx.MessageBox(
                "Des modifications ne sont pas enregistrées. veraPDF "
                "validera la DERNIÈRE version enregistrée sur le disque, pas "
                "vos changements en cours.\n\nValider quand même l'état "
                "enregistré ?",
                "Modifications non enregistrées",
                wx.YES_NO | wx.NO_DEFAULT | wx.ICON_WARNING,
            )
            if rep != wx.YES:
                return None
        return self.doc.chemin

    def _sur_validation(self, noeud, valide, rafraichir=True):
        """L'auditeur coche/décoche « validé » sur un élément."""
        from ..core.structure import recalculer_rapport
        self.doc.validations.definir(noeud, valide)
        try:
            self.doc.enregistrer_validations()
        except Exception:
            pass
        if not rafraichir:
            return  # l'appelant (ex. Appliquer) fera le rafraîchissement
        if self._rapport is not None:
            recalculer_rapport(self._rapport, self.doc._pdf,
                               self.doc.validations)
            self.audit_panel.charger_rapport(self._rapport)
            self.tree_panel.rafraichir_tout(self._rapport)
        # Réafficher les propriétés pour refléter l'état validé (la case reste
        # visible tant que l'élément est validé, pour pouvoir décocher).
        self.props_panel.afficher(noeud, est_valide=valide)
        nb = len(self._rapport.a_traiter) if self._rapport else 0
        if valide:
            announce(f"Point validé. {nb} problème à traiter.")
        else:
            announce(f"Validation retirée. {nb} problème à traiter.")

    def _sur_edition_appliquee(self, noeud):
        """
        Appelé après une édition (alt, rôle, artefact). On recalcule les
        problèmes sur l'arbre EXISTANT (sans le reconstruire, pour ne pas
        désynchroniser l'arbre affiché et l'audit), puis on rafraîchit
        l'affichage du nœud, l'audit et les compteurs.
        """
        from ..core.structure import recalculer_rapport
        self._marquer_modifie()

        # Recalcule tout le rapport sur place : les nœuds que l'arbre wx
        # affiche sont les MÊMES objets, donc tout reste cohérent.
        if self._rapport is not None:
            recalculer_rapport(self._rapport, self.doc._pdf,
                               self.doc.validations)

        # Rafraîchir TOUT l'arbre : une édition (ex. changement de rôle d'un
        # titre) peut modifier les problèmes de plusieurs nœuds via la
        # hiérarchie, pas seulement le nœud édité.
        self.tree_panel.rafraichir_tout(self._rapport)
        # Rafraîchir aussi la zone propriétés (problèmes + état validé).
        self.props_panel.afficher(
            noeud, est_valide=self.doc.validations.est_valide(noeud))
        # Recharger l'audit depuis le rapport recalculé.
        self.audit_panel.charger_rapport(self._rapport)

        nb = len(self._rapport.a_traiter) if self._rapport else 0
        self.SetStatusText(f"Modifié. {nb} problème(s) à traiter.")
        announce(f"Appliqué. {nb} problème à traiter.")

    def _sur_figure_suivante(self, event):
        if not self.doc.est_ouvert:
            self._dire_aucun_doc()
            return
        self.notebook.SetSelection(1)
        trouve = self.tree_panel.aller_figure_suivante_sans_alt()
        if trouve:
            announce("Figure sans texte alternatif. "
                     "Appuyez sur Ctrl+E pour saisir le texte.")
        else:
            announce("Aucune figure sans texte alternatif. Tout est décrit.")
            self.SetStatusText("Aucune figure sans texte alternatif restante.")

    def _sur_focus_alt(self, event):
        self.notebook.SetSelection(1)
        self.props_panel.focus_alt()

    def _sur_enregistrer_sous(self, event):
        if not self.doc.est_ouvert:
            self._dire_aucun_doc()
            return
        with wx.FileDialog(
            self, "Enregistrer sous", defaultFile=self._nom_propose(),
            wildcard="Fichiers PDF (*.pdf)|*.pdf",
            style=wx.FD_SAVE | wx.FD_OVERWRITE_PROMPT,
        ) as dlg:
            if dlg.ShowModal() == wx.ID_CANCEL:
                return
            chemin = dlg.GetPath()
        self.doc.appliquer_metadonnees(self.metadata_panel.recuperer())
        try:
            avertissements = self.doc.enregistrer_sous(chemin)
        except DocumentError as e:
            wx.MessageBox(str(e), "Erreur", wx.OK | wx.ICON_ERROR)
            return
        # Le PDF a été rouvert depuis le nouveau fichier : l'arbre et le
        # rapport pointaient sur l'ancien objet pikepdf (désormais fermé).
        # On reconstruit pour rester cohérent et permettre d'éditer la suite.
        self._recharger_rapport_apres_sauvegarde()
        self._modifie = False
        self._maj_titre_fenetre()
        self.SetStatusText(f"Enregistré sous : {os.path.basename(chemin)}")
        announce("Enregistré sous un nouveau fichier")
        self._dire_avertissements(avertissements)

    def _sur_ecraser(self, event):
        if not self.doc.est_ouvert:
            self._dire_aucun_doc()
            return
        reponse = wx.MessageBox(
            f"Remplacer le fichier d'origine ?\n\n"
            f"{self.doc.nom_fichier}\n\n"
            "La version précédente sera conservée à côté, avec l'extension "
            ".bak.\n\nContinuer ?",
            "Confirmer l'écrasement",
            wx.YES_NO | wx.NO_DEFAULT | wx.ICON_WARNING,
        )
        if reponse != wx.YES:
            return
        self.doc.appliquer_metadonnees(self.metadata_panel.recuperer())
        try:
            avertissements = self.doc.ecraser_original()
        except DocumentError as e:
            wx.MessageBox(str(e), "Erreur", wx.OK | wx.ICON_ERROR)
            return
        self._recharger_rapport_apres_sauvegarde()
        self._modifie = False
        self._maj_titre_fenetre()
        self.SetStatusText(f"Fichier d'origine écrasé : {self.doc.nom_fichier}")
        announce("Fichier d'origine enregistré")
        self._dire_avertissements(avertissements)

    def _sur_fermer_pdf(self, event):
        if not self.doc.est_ouvert:
            return
        if not self._verifier_modifs_avant_action():
            return
        self.doc.fermer()
        self.metadata_panel.activer(False)
        self.tree_panel.charger_rapport(_RapportVide())
        self.audit_panel.charger_rapport(_RapportVide())
        self.verapdf_panel.reinitialiser()
        self._rapport = None
        self._modifie = False
        self._maj_titre_fenetre()
        self.SetStatusText("PDF fermé.")

    def _sur_focus_meta(self, event):
        self.notebook.SetSelection(0)
        if self.doc.est_ouvert:
            self.metadata_panel.focus_premier()
            announce("Métadonnées du document")
        else:
            announce("Aucun PDF ouvert. Ouvrez-en un avec Ctrl+O.")

    def _sur_focus_arbre(self, event):
        self.notebook.SetSelection(1)
        self.tree_panel.focus_tree()

    def _sur_focus_audit(self, event):
        self.notebook.SetSelection(2)
        self.audit_panel.focus_liste()

    def _sur_focus_verapdf(self, event):
        self.notebook.SetSelection(3)
        self.verapdf_panel.focus_bouton()
        announce("Validation PDF/UA avec veraPDF")

    def _sur_apropos(self, event):
        wx.MessageBox(
            "TagWright\n"
            "Éditeur de PDF accessible, pensé pour NVDA dès le départ.\n\n"
            f"Version {__version__}. On peut "
            "ajouter les textes alternatifs, changer les rôles, marquer des "
            "images comme décoratives, sur les PDF déjà balisés.\n"
            "Référentiel : WCAG 2.2 AA + PDF/UA.\n"
            "Le balisage automatique des PDF non balisés est suspendu.\n\n"
            "Licence Apache 2.0.",
            "À propos de TagWright",
            wx.OK | wx.ICON_INFORMATION,
        )

    def _sur_quitter(self, event):
        self.Close()

    def _sur_fermeture_fenetre(self, event):
        if not self._verifier_modifs_avant_action():
            event.Veto()
            return
        self.doc.fermer()
        event.Skip()

    # --------------------------------------------------------------- helpers
    def _marquer_modifie(self):
        if getattr(self.metadata_panel, "_charge_en_cours", False):
            return
        self.verapdf_panel.marquer_perime()
        if not self._modifie:
            self._modifie = True
            self._maj_titre_fenetre()

    def _verifier_modifs_avant_action(self) -> bool:
        if not self._modifie:
            return True
        return wx.MessageBox(
            "Des modifications n'ont pas été enregistrées.\n\n"
            "Continuer et les perdre ?",
            "Modifications non enregistrées",
            wx.YES_NO | wx.NO_DEFAULT | wx.ICON_WARNING,
        ) == wx.YES

    def _nom_propose(self):
        base = self.doc.nom_fichier or "document.pdf"
        racine, ext = os.path.splitext(base)
        return f"{racine}_accessible{ext}"

    def _maj_titre_fenetre(self):
        base = "TagWright — éditeur de PDF accessible"
        if self.doc.est_ouvert:
            marque = " *" if self._modifie else ""
            self.SetTitle(f"{self.doc.nom_fichier}{marque} — {base}")
        else:
            self.SetTitle(base)

    def _dire_avertissements(self, avertissements):
        if avertissements:
            wx.MessageBox("\n\n".join(avertissements), "Avertissement",
                          wx.OK | wx.ICON_WARNING)

    def _dire_fonction_suspendue(self):
        wx.MessageBox(
            "Cette fonction est suspendue dans cette version.\n\n"
            "Des essais ont montré qu'elle pouvait déplacer ou altérer le "
            "texte de certains documents, et déclarer décoratives des images "
            "qui portent une information. Elle reviendra avec un nouveau "
            "moteur qui contrôlera chaque page.\n\n"
            "Votre document n'a pas été modifié.",
            "Fonction suspendue", wx.OK | wx.ICON_INFORMATION,
        )
        announce("Fonction suspendue. Document non modifié.")

    def _dire_aucun_doc(self):
        wx.MessageBox("Aucun PDF n'est ouvert.", "Information",
                      wx.OK | wx.ICON_INFORMATION)


class _RapportVide:
    """Rapport vide pour réinitialiser les panneaux à la fermeture."""
    est_balise = False
    racine = None
    problemes = []
    inventaire = {}
    erreurs = []
    a_verifier = []

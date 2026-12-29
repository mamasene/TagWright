"""
Fenêtre principale de TagWright.

Un onglet par vue (vues.py). Les opérations qui touchent au
contenu des pages passent par _executer (contrôle du texte et du rendu) ; les petites éditions par _editer. Toutes sont annulables.
"""

import os
from pathlib import Path

import wx

from .. import __version__
from ..core.mots import accorder
from ..core.document import Document, DocumentError
from ..core import contenu, contraste, reglages
from ..core.regles import BLOQUANT
from ..core.structure import ERREUR, lire_structure
from .tag_tree_panel import TagTreePanel
from .properties_panel import PropertiesPanel
from .document_panel import DocumentPanel
from .livrer_panel import LivrerPanel
from .actions_corriger import ActionsCorriger
from . import accueil_panel, theme
from .audit_panel import AuditPanel
from .contrastes_dialog import ContrastesPanel
from .corriger_panel import CorrigerPanel
from .verapdf_panel import VeraPDFPanel
from .a11y import boite, announce, indiquer
from .apercu_panel import ApercuPanel
from .assistant import Assistant
from .attente import executer_avec_attente
from .corrections import Corrections
from .fil_panel import icone
from .lecture_panel import LecturePanel
from .vues import (
    COULEURS, CORRIGER, DOCUMENT, JUGER, LECTURE, LIVRER, STRUCTURE, Vues)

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
ID_ANNULER = wx.NewIdRef()
ID_RETABLIR = wx.NewIdRef()
ID_APERCU = wx.NewIdRef()
ID_PARCOURS = wx.NewIdRef()
ID_LIENS = wx.NewIdRef()
ID_LISTES = wx.NewIdRef()
ID_SIGNETS = wx.NewIdRef()
ID_CONTRASTES = wx.NewIdRef()
ID_DOSSIER = wx.NewIdRef()
ID_GEMINI = wx.NewIdRef()
ID_PROPOSER = wx.NewIdRef()
ID_ZONE_SUIVANTE = wx.NewIdRef()
ID_ZONE_PRECEDENTE = wx.NewIdRef()

# Vue, libellé du menu, touche de fonction gardée des versions précédentes.
VUES = (
    (DOCUMENT, "&Document", wx.WXK_F5), (CORRIGER, "À &corriger", wx.WXK_F3),
    (JUGER, "À &juger", wx.WXK_F8), (STRUCTURE, "&Structure", None),
    (LECTURE, "&Lecture", wx.WXK_F7), (COULEURS, "C&ouleurs", None),
    (LIVRER, "Li&vrer", wx.WXK_F9))


class _Depot(wx.FileDropTarget):
    """Un PDF déposé dans la fenêtre s'ouvre."""

    def __init__(self, ouvrir):
        super().__init__()
        self._ouvrir = ouvrir

    def OnDropFiles(self, x, y, fichiers):
        pdf = next((f for f in fichiers if f.lower().endswith(".pdf")), None)
        if pdf is not None:
            wx.CallAfter(self._ouvrir, pdf)
        return pdf is not None


class MainFrame(wx.Frame):

    def __init__(self):
        super().__init__(
            None,
            title="TagWright — éditeur de PDF accessible",
            size=(1280, 820),
        )
        # Un peu plus grand que le réglage de Windows, qu'on suit toujours.
        self.SetFont(self.GetFont().Scaled(1.1))
        self.SetIcons(icone())
        self.doc = Document()
        self.doc.validations.auditeur = reglages.lire("auditeur", "") or ""
        self._modifie = False
        self._rapport = None
        self._lecture_a_jour = False
        self._fil_a_jour = True             # rien à dessiner sans document
        self.corrections = Corrections(self)
        self.assistant = Assistant(self)

        self._ids_vues = {rang: wx.NewIdRef() for rang, _, _ in VUES}
        self._construire_menus()
        self._construire_corps()
        self._construire_raccourcis()

        self.CreateStatusBar()
        self._maj_titre_fenetre()
        self.SetStatusText("Prêt — ouvrez un PDF avec Ctrl+O")

        # Adapter la fenêtre à l'écran : sur un portable en 1366×768, une
        # fenêtre de 1280×820 déborde. On se limite à 90 % de la zone
        # utilisable, sans jamais descendre sous une taille exploitable.
        zone = wx.Display().GetClientArea()
        largeur = min(1280, int(zone.width * 0.9))
        hauteur = min(820, int(zone.height * 0.9))
        self.SetSize((max(largeur, 800), max(hauteur, 600)))
        self.SetMinSize((800, 600))

        self.Centre()
        self.Bind(wx.EVT_CLOSE, self._sur_fermeture_fenetre)
        self.SetDropTarget(_Depot(self.ouvrir_chemin))
        wx.CallAfter(self._focus_de_depart)

    def SetStatusText(self, texte, *args):
        super().SetStatusText(accorder(texte), *args)

    # ------------------------------------------------------------------ menus
    def _construire_menus(self):
        barre = wx.MenuBar()

        menu_fichier = wx.Menu()
        menu_fichier.Append(wx.ID_OPEN, "&Ouvrir un PDF…\tCtrl+O")
        self._menu_recents = wx.Menu()
        menu_fichier.AppendSubMenu(self._menu_recents, "Documents &récents")
        menu_fichier.Append(ID_DOSSIER, "Auditer un &dossier…")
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

        menu_edition = wx.Menu()
        self._item_annuler = menu_edition.Append(
            ID_ANNULER, "&Annuler\tCtrl+Z")
        self._item_retablir = menu_edition.Append(
            ID_RETABLIR, "&Rétablir\tCtrl+Y")
        menu_edition.AppendSeparator()
        menu_edition.Append(ID_GEMINI, "Assistant &Gemini…")
        barre.Append(menu_edition, "É&dition")
        self.Bind(wx.EVT_MENU_OPEN, self._sur_ouverture_menu)

        barre.Append(self._menu_structure(), "&Structure")

        # Ce qui manque au document, puis ce qui s'y trouve déjà.
        menu_corriger = wx.Menu()
        for ligne in (
                (ID_CREER_BALISAGE, "Créer le &balisage (expérimental)…"),
                (ID_DETECTER_TABLEAUX, "Créer les tableaux &non balisés…"),
                (ID_LISTES, "Créer les listes et so&mmaires…"),
                (ID_SIGNETS, "Créer les &signets…"),
                None,
                (ID_FIGURE_SUIVANTE,
                 "&Figure suivante sans texte alternatif\tCtrl+G"),
                (ID_FOCUS_ALT, "Éditer le te&xte alternatif\tCtrl+E"),
                (ID_PROPOSER, "&Proposer un texte alternatif avec Gemini"
                              "\tCtrl+Shift+G"),
                (ID_ARTEFACTS, "&Images et éléments décoratifs…"),
                (ID_TABLEAUX, "Corriger les &tableaux…"),
                (ID_LIENS, "&Liens et champs de formulaire…"),
                (ID_ROLEMAP, "Corriger les types non standard (&rôles)…")):
            if ligne is None:
                menu_corriger.AppendSeparator()
            else:
                menu_corriger.Append(*ligne)
        barre.Append(menu_corriger, "&Corriger")

        menu_verifier = wx.Menu()
        menu_verifier.Append(ID_PARCOURS, "&Parcours guidé…\tF4")
        menu_verifier.Append(ID_ANALYSER,
                             "&Analyser l'accessibilité\tCtrl+R")
        menu_verifier.Append(ID_CONTRASTES, "&Contrastes des couleurs…")
        barre.Append(menu_verifier, "&Vérifier")

        menu_affichage = wx.Menu()
        for i, (rang, libelle, _) in enumerate(VUES, start=1):
            menu_affichage.Append(self._ids_vues[rang],
                                  f"{libelle}\tCtrl+{i}")
            self.Bind(wx.EVT_MENU, lambda _e, v=rang: self.aller(v),
                      id=self._ids_vues[rang])
        menu_affichage.AppendSeparator()
        menu_affichage.Append(ID_ZONE_SUIVANTE, "&Zone suivante\tF6")
        menu_affichage.Append(ID_ZONE_PRECEDENTE,
                              "Zone p&récédente\tShift+F6")
        menu_affichage.AppendSeparator()
        self._item_apercu = menu_affichage.AppendCheckItem(
            ID_APERCU, "Afficher l'a&perçu de la page")
        barre.Append(menu_affichage, "&Affichage")

        menu_aide = wx.Menu()
        menu_aide.Append(wx.ID_ABOUT, "À &propos de TagWright")
        barre.Append(menu_aide, "Aid&e")

        self.SetMenuBar(barre)

        self.Bind(wx.EVT_MENU, self._sur_ouvrir, id=wx.ID_OPEN)
        self.Bind(wx.EVT_MENU, self._sur_enregistrer_sous,
                  id=ID_ENREGISTRER_SOUS)
        self.Bind(wx.EVT_MENU, self._sur_ecraser, id=ID_ECRASER)
        self.Bind(wx.EVT_MENU, self._sur_fermer_pdf, id=wx.ID_CLOSE)
        self.Bind(wx.EVT_MENU, self._sur_quitter, id=wx.ID_EXIT)
        self.Bind(wx.EVT_MENU, lambda _e: self._annuler_ou_retablir(True),
                  id=ID_ANNULER)
        self.Bind(wx.EVT_MENU, lambda _e: self._annuler_ou_retablir(False),
                  id=ID_RETABLIR)
        self.Bind(wx.EVT_MENU, self._sur_analyser, id=ID_ANALYSER)
        self.Bind(wx.EVT_MENU, self._sur_rolemap, id=ID_ROLEMAP)
        self.Bind(wx.EVT_MENU, self._sur_creer_balisage, id=ID_CREER_BALISAGE)
        self.Bind(wx.EVT_MENU, self._sur_artefacts, id=ID_ARTEFACTS)
        self.Bind(wx.EVT_MENU, self._sur_tableaux, id=ID_TABLEAUX)
        self.Bind(wx.EVT_MENU,
                  lambda _e: self.corrections.detecter_tableaux(),
                  id=ID_DETECTER_TABLEAUX)
        self.Bind(wx.EVT_MENU, self._sur_rapport_audit,
                  id=ID_RAPPORT_AUDIT)
        self.Bind(wx.EVT_MENU, self._sur_figure_suivante, id=ID_FIGURE_SUIVANTE)
        self.Bind(wx.EVT_MENU, self._sur_focus_alt, id=ID_FOCUS_ALT)
        self.Bind(wx.EVT_MENU, self._sur_apropos, id=wx.ID_ABOUT)
        self.Bind(wx.EVT_MENU, self._sur_apercu, id=ID_APERCU)
        for identifiant, action in (
                (ID_DOSSIER, self._auditer_dossier),
                (ID_ZONE_SUIVANTE, lambda: self.vues.zone_suivante(1)),
                (ID_ZONE_PRECEDENTE, lambda: self.vues.zone_suivante(-1)),
                (ID_PARCOURS, self.corrections.parcours),
                (ID_LISTES, self.corrections.detecter_listes),
                (ID_LIENS, self.corrections.liens),
                (ID_SIGNETS, self.corrections.signets),
                (ID_CONTRASTES, self._voir_couleurs),
                (ID_GEMINI, self.assistant.regler),
                (ID_PROPOSER, self._proposer_un_alt)):
            self.Bind(wx.EVT_MENU, lambda _e, a=action: a(), id=identifiant)

    def _menu_structure(self, raccourcis=True):
        """
        Les actions sur l'élément choisi : dans la barre de menus, et en menu
        contextuel dans l'arbre.
        """
        c = self.corrections
        menu = wx.Menu()
        for ligne in (
                ("Modifier le &texte…", "F2", c.modifier_texte),
                None,
                ("&Monter avant le précédent", "Alt+Shift+Up",
                 lambda: c.deplacer(True)),
                ("&Descendre après le suivant", "Alt+Shift+Down",
                 lambda: c.deplacer(False)),
                ("&Sortir d'un niveau", "Alt+Shift+Left", c.sortir),
                ("&Placer dans le précédent", "Alt+Shift+Right", c.entrer),
                None,
                ("&Envelopper dans un nouvel élément…", "", c.envelopper),
                ("&Fusionner avec les suivants…", "", c.fusionner),
                ("S&cinder…", "", c.scinder),
                ("Supprimer ce &niveau, garder son contenu", "",
                 c.retirer_niveau),
                ("Transformer en &liste…", "", c.en_liste)):
            if ligne is None:
                menu.AppendSeparator()
                continue
            libelle, touche, action = ligne
            item = menu.Append(wx.ID_ANY, libelle + (
                f"\t{touche}" if touche and raccourcis else ""))
            # Le menu contextuel emporte ses liaisons quand il disparaît.
            (self if raccourcis else menu).Bind(
                wx.EVT_MENU, lambda _e, a=action: a(), item)
        return menu

    def _menu_contextuel(self):
        menu = self._menu_structure(raccourcis=False)
        self.PopupMenu(menu)
        menu.Destroy()

    # ------------------------------------------------------------------- corps
    def _construire_corps(self):
        self.vues = v = Vues(self, self._creer_accueil, self._sur_vue)

        self.document_panel = DocumentPanel(
            v.livre, self._marquer_modifie, self.corrections.parcours)
        self.metadata_panel = self.document_panel.metadonnees
        v.AddPage(self.document_panel, "Document", zones=(
                      (self.document_panel, self.document_panel.focus_action),
                  ))

        self.corriger_panel = c = CorrigerPanel(v.livre, ActionsCorriger(self))
        v.AddPage(c, "À corriger", zones=(
                      (c.liste, c.focus_liste), (c.droite, c.focus_correction)))

        self.audit_panel = a = AuditPanel(v.livre, on_juger=self._consigner)
        v.AddPage(a, "À juger", zones=(
                      (a.liste, a.focus_liste), (a.droite, a.focus_verdict)))

        page = self._creer_structure(v.livre)
        v.AddPage(page, "Structure",
                  "L'arbre que parcourt un lecteur d'écran", (
                      (self.tree_panel, self.tree_panel.focus_tree),
                      (self.droite, self.props_panel.focus_premier)))

        self.lecture_panel = LecturePanel(
            v.livre, on_aller_au_noeud=self._aller_au_noeud)
        v.AddPage(self.lecture_panel, "Lecture",
                  "Ce que dit un lecteur d'écran, dans l'ordre", (
                      (self.lecture_panel, self.lecture_panel.texte.SetFocus),
                  ))

        self.couleurs_panel = ContrastesPanel(
            v.livre, self.corrections.aller_a_la_mesure)
        v.AddPage(self.couleurs_panel, "Couleurs", zones=(
                      (self.couleurs_panel, self.couleurs_panel.focus_premier),
                  ))

        self.livrer_panel = LivrerPanel(
            v.livre, self._creer_verapdf, self._sur_enregistrer_sous,
            self._sur_rapport_audit, self.aller)
        v.AddPage(self.livrer_panel, "Livrer", zones=(
                      (self.livrer_panel, self.livrer_panel.focus_liste),))
        v.habiller()
        v.ouvert(False)

        if reglages.lire("apercu", True):
            self._item_apercu.Check(True)
            self._montrer_apercu(True)

    def _creer_accueil(self, parent):
        self.accueil = accueil_panel.AccueilPanel(
            parent, lambda: self._sur_ouvrir(None), self.ouvrir_chemin,
            self._auditer_dossier, self.corrections.contrastes)
        return self.accueil

    def _creer_structure(self, parent):
        page = wx.Panel(parent)
        splitter = wx.SplitterWindow(page, style=wx.SP_LIVE_UPDATE)
        self.tree_panel = TagTreePanel(
            splitter, on_selection_changed=self._sur_selection_arbre,
            on_menu=self._menu_contextuel,
        )
        self.droite = wx.SplitterWindow(splitter, style=wx.SP_LIVE_UPDATE)
        self.droite.SetMinimumPaneSize(self.FromDIP(160))
        self.droite.SetSashGravity(0.5)
        self.apercu = ApercuPanel(self.droite)
        self.apercu.Hide()
        self.props_panel = PropertiesPanel(
            self.droite,
            decrire=self.corrections.decrire,
            on_texte=self.corrections.modifier_texte,
            on_proposer=self.assistant.proposer,
            on_modifie=self._marquer_modifie,
            on_applique=self._sur_edition_appliquee,
            on_validation=self._sur_validation,
            on_editer=self._editer,
            on_artefact=self._rendre_decoratif,
        )
        self.droite.Initialize(self.props_panel)
        self._apercu_voulu = False
        self._ajuster_apercu = theme.deux_colonnes(
            self.droite, self.props_panel, self.apercu, 0.54,
            lambda: self._apercu_voulu, 440)
        splitter.SplitVertically(self.tree_panel, self.droite)
        splitter.SetMinimumPaneSize(220)
        theme.partager(splitter, 0.36)
        s = wx.BoxSizer(wx.VERTICAL)
        s.Add(splitter, 1, wx.EXPAND)
        page.SetSizer(s)
        return page

    def _creer_verapdf(self, parent):
        self.verapdf_panel = VeraPDFPanel(
            parent, get_chemin_pdf=self._chemin_pdf_enregistre,
            on_poser_marqueur=self._poser_marqueur_pdfua,
            get_rapport_structure=lambda: self._rapport,
            on_aller_au_noeud=self._aller_au_noeud,
            numeros_fiables=self._numeros_verapdf_fiables,
            on_validation=self._sur_validation_verapdf,
            verdict_actuel=self._verdict_actuel,
        )
        return self.verapdf_panel

    # ---------------------------------------------------- aller à une vue
    def _focus_de_depart(self):
        if self and self.vues.accueil.IsShown():
            self.accueil.focus()

    def aller(self, vue):
        """Montre une vue et y place le focus."""
        if not self.doc.est_ouvert:
            announce("Aucun PDF ouvert. Ouvrez-en un avec Ctrl+O.")
            return
        self.vues.SetSelection(vue)
        self.vues.entrer()

    def aller_aux_informations(self):
        self.aller(DOCUMENT)
        if self.doc.est_ouvert:
            self.metadata_panel.focus_premier()

    def _voir_couleurs(self):
        if self.doc.est_ouvert:
            self.aller(COULEURS)
        else:
            self.corrections.contrastes()

    def _sur_vue(self, vue):
        if vue == LECTURE:
            self._charger_lecture()
        elif vue == DOCUMENT:
            self._charger_fil()

    # ------------------------------------------------- ce qu'il reste à faire
    def _conseil(self):
        """(constat, conseil, bouton, action) : le plus utile maintenant."""
        nb = len(self._rapport.problemes)
        a_juger = self.audit_panel.a_juger
        if not self._rapport.est_balise:
            return ("Ce document n'est pas balisé",
                    "Un lecteur d'écran n'y trouve ni titres, ni images, ni "
                    "tableaux.",
                    "Créer le balisage…",
                    lambda: self._sur_creer_balisage(None))
        if nb:
            return (f"{nb} problème{'s' if nb > 1 else ''} à corriger",
                    "Chaque problème se corrige sur place, du plus grave au "
                    "moins grave.",
                    f"Corriger les {nb} problèmes" if nb > 1
                    else "Corriger le dernier problème",
                    lambda: self.aller(CORRIGER))
        if a_juger:
            return ("À vous de juger",
                    "Plus rien à corriger parmi les contrôles effectués. Le "
                    "reste demande votre avis.",
                    f"Juger {a_juger} critère{'s' if a_juger > 1 else ''}",
                    lambda: self.aller(JUGER))
        if self._modifie:
            return ("Prêt à enregistrer",
                    "Tout est corrigé et jugé. Votre travail n'est pas "
                    "encore enregistré.", "Enregistrer sous…",
                    lambda: self._sur_enregistrer_sous(None))
        return ("Prêt à livrer", "Tout est corrigé, jugé et enregistré.",
                "Valider et livrer", lambda: self.aller(LIVRER))

    def _maj_vues(self):
        """Le document, ce qu'il reste à faire, et la suite conseillée."""
        if not self.doc.est_ouvert or self._rapport is None:
            return
        problemes = self._rapport.problemes
        bloquants = sum(p.categorie == ERREUR and p.priorite == BLOQUANT
                        for p in problemes)
        a_juger = self.audit_panel.a_juger
        mesures = [m for m in getattr(self._rapport.contrastes, "mesures", ())
                   if m.lisible]
        faibles = sum(not p.pire.suffisant for p in contraste.paires(mesures))
        verdict = self._verdict_actuel()
        sauve = "Modifications non enregistrées" if self._modifie \
            else "Enregistré"
        self.vues.compter(CORRIGER, len(problemes))
        self.vues.compter(JUGER, a_juger)
        self.vues.compter(COULEURS, faibles)
        self.vues.presenter(self.doc.nom_fichier, sauve, self._modifie)
        self.livrer_panel.presenter((
            ("Problèmes", f"{len(problemes)} à corriger" if problemes
             else "aucun parmi les contrôles effectués", not problemes,
             CORRIGER),
            ("Critères humains", f"{a_juger} à juger" if a_juger
             else "tous jugés", not a_juger, JUGER),
            ("Fichier", sauve.lower(), not self._modifie, None),
            ("veraPDF", "pas de verdict pour cette version" if verdict is None
             else "conforme PDF/UA" if verdict.conforme
             else "non conforme PDF/UA", bool(verdict and verdict.conforme),
             None)))
        pages = self.doc.nombre_pages
        self.document_panel.presenter(*self._conseil(), "\n".join((
            f"{pages} page{'s' if pages > 1 else ''}, "
            f"{'balisé' if self._rapport.est_balise else 'non balisé'}.",
            f"{_a_traiter(len(problemes))}, dont {bloquants} "
            f"bloquant{'s' if bloquants > 1 else ''}." if problemes else
            "Aucun problème parmi les contrôles effectués.",
            f"{a_juger} critère{'s' if a_juger > 1 else ''} à juger.",
            "veraPDF : " + (
                "pas de verdict pour cette version." if verdict is None else
                "conforme PDF/UA." if verdict.conforme else
                "non conforme PDF/UA."),
            sauve + ".")))

    # ------------------------------------------------- lecture et aperçu
    def _charger_lecture(self):
        if not self._lecture_a_jour:
            self.lecture_panel.charger(self.corrections.lignes_de_lecture())
            self._lecture_a_jour = True

    def _charger_fil(self):
        if not self._fil_a_jour:
            self.document_panel.montrer_page(
                self.doc.chemin, *self.corrections.fil_de_lecture())
            self._fil_a_jour = True

    def _sur_apercu(self, event):
        reglages.ecrire("apercu", event.IsChecked())
        self._montrer_apercu(event.IsChecked())

    def _montrer_apercu(self, montrer):
        self._apercu_voulu = montrer
        self._ajuster_apercu()
        self._situer(self.props_panel._noeud)

    def _situer(self, noeud):
        if self.droite.IsSplit():
            self.apercu.montrer(*self.corrections.localiser(noeud))

    # -------------------------------------------------------------- raccourcis
    def _construire_raccourcis(self):
        entrees = [
            *(wx.AcceleratorEntry(wx.ACCEL_NORMAL, touche,
                                  self._ids_vues[vue])
              for vue, _, touche in VUES if touche is not None),
            wx.AcceleratorEntry(wx.ACCEL_CTRL, ord('O'), wx.ID_OPEN),
            wx.AcceleratorEntry(wx.ACCEL_CTRL, ord('S'), ID_ECRASER),
            wx.AcceleratorEntry(wx.ACCEL_CTRL | wx.ACCEL_SHIFT, ord('S'),
                                ID_ENREGISTRER_SOUS),
            wx.AcceleratorEntry(wx.ACCEL_CTRL, ord('R'), ID_ANALYSER),
            wx.AcceleratorEntry(wx.ACCEL_CTRL, ord('G'), ID_FIGURE_SUIVANTE),
            wx.AcceleratorEntry(wx.ACCEL_CTRL, ord('E'), ID_FOCUS_ALT),
            wx.AcceleratorEntry(wx.ACCEL_CTRL, ord('Z'), ID_ANNULER),
            wx.AcceleratorEntry(wx.ACCEL_CTRL, ord('Y'), ID_RETABLIR),
        ]
        self.SetAcceleratorTable(wx.AcceleratorTable(entrees))

    # ------------------------------------------------------------ gestionnaires
    def _sur_selection_arbre(self, noeud):
        est_valide = self.doc.validations.est_valide(noeud) \
            if self.doc.est_ouvert else False
        self.props_panel.afficher(noeud, est_valide=est_valide)
        self._situer(noeud)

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
        self._charger_pdf(chemin)

    def ouvrir_chemin(self, chemin):
        """Un document récent, ou déposé dans la fenêtre."""
        if self._verifier_modifs_avant_action():
            self._charger_pdf(chemin)

    def _charger_pdf(self, chemin):
        try:
            self.doc.ouvrir(chemin)
        except DocumentError as e:
            boite(str(e), "Erreur d'ouverture", wx.OK | wx.ICON_ERROR)
            return

        # Le verdict veraPDF du document précédent ne vaut pas pour celui-ci.
        self.verapdf_panel.reinitialiser()
        # Métadonnées
        self.metadata_panel.charger(self.doc.lire_metadonnees())
        # Structure + audit
        self._analyser_et_charger()

        self._modifie = False
        self._maj_titre_fenetre()
        accueil_panel.retenir(chemin)
        self.vues.SetSelection(DOCUMENT)
        wx.CallAfter(self.document_panel.focus_action)

        nb = len(self._rapport.a_traiter) if self._rapport else 0
        self.SetStatusText(
            f"Ouvert : {self.doc.nom_fichier} — "
            f"{self.doc.nombre_pages} page(s) — {nb} problème(s) à traiter"
        )
        wx.CallAfter(announce, f"PDF ouvert. {_a_traiter(nb)}.")
        if self.doc.validations.fichier_modifie:
            boite(
                "Ce PDF a changé depuis vos derniers jugements. Ils sont "
                "conservés, mais marqués « à revoir » : ils ne comptent plus "
                "tant que vous ne les avez pas confirmés.",
                "Jugements à revoir", wx.OK | wx.ICON_INFORMATION)

    def _analyser_et_charger(self):
        """Lit la structure du PDF ouvert et remplit arbre + audit."""
        self._lecture_a_jour = False
        try:
            analyse = executer_avec_attente(
                self, "Lecture du contenu des pages…", self.doc.analyse)
            textes = self.doc.textes()
        except Exception:
            # L'arbre reste utilisable, sans le texte. Les règles qui lisent
            # les pages s'afficheront « non testées ».
            analyse, textes = None, {}
        try:
            contrastes = executer_avec_attente(
                self, "Mesure des contrastes…", self.doc.contrastes) \
                if analyse else None
        except Exception:
            contrastes = None
        self._rapport = lire_structure(
            self.doc._pdf, self.doc.validations, textes, analyse,
            self._verdict_actuel(), contrastes)
        self.tree_panel.charger_rapport(self._rapport)
        self.apercu.ouvrir(self.doc.chemin)
        self.couleurs_panel.charger(getattr(contrastes, "mesures", ()))
        self._charger_audit()
        if self.doc.aspect_modifie:
            donnees = contenu.octets(self.doc._pdf)
            for apercu in (self.apercu, self.corriger_panel.apercu,
                           self.document_panel.fil):
                apercu.actualiser(donnees)
        self.vues.ouvert(True)
        if self.vues.GetSelection() == LECTURE:
            self._charger_lecture()

    def _charger_audit(self):
        self.audit_panel.charger_rapport(self._rapport, self.doc.validations)
        self.corriger_panel.charger(self._rapport.problemes, self.doc.chemin)
        self._fil_a_jour = False
        if self.vues.GetSelection() == DOCUMENT:
            self._charger_fil()
        self._maj_vues()

    def _verdict_actuel(self):
        """Le verdict veraPDF s'il vaut pour l'état actuel, sinon None."""
        from ..core.verapdf import verdict_a_jour
        rap = self.verapdf_panel._dernier_rapport
        return rap if verdict_a_jour(rap, self.doc.chemin, self._modifie) \
            else None

    def _recalculer_audit(self):
        """Refait l'audit sans reconstruire l'arbre affiché."""
        from ..core.structure import recalculer_rapport
        if self._rapport is None:
            return
        recalculer_rapport(self._rapport, self.doc._pdf, self.doc.validations,
                           self._verdict_actuel())
        self.tree_panel.rafraichir_tout(self._rapport)
        self._charger_audit()

    def _sur_validation_verapdf(self):
        """veraPDF vient de répondre : ses échecs rejoignent l'audit."""
        self._recalculer_audit()

    def _juger(self, cle, question, details):
        """L'auditeur se prononce sur un critère, ou sur tout le document."""
        from .jugement_dialog import JugementDialog
        validations = self.doc.validations
        with JugementDialog(self, question, details,
                            validations.jugement(cle),
                            validations.auditeur) as dlg:
            if dlg.ShowModal() != wx.ID_OK:
                return
            self._consigner(cle, *dlg.resultat())

    def _consigner(self, cle, verdict, commentaire, auditeur):
        """Garde le jugement, sur le disque aussi, et refait l'audit."""
        validations = self.doc.validations
        if auditeur != validations.auditeur:
            validations.auditeur = auditeur
            reglages.ecrire("auditeur", auditeur)
        validations.juger(cle, verdict, commentaire)
        self._enregistrer_jugements()
        self._recalculer_audit()

    def _enregistrer_jugements(self):
        try:
            self.doc.enregistrer_validations()
        except OSError as e:
            boite(
                f"Votre jugement n'a pas pu être enregistré à côté du PDF : "
                f"{e}\n\nIl reste valable tant que le document est ouvert.",
                "Jugement non enregistré", wx.OK | wx.ICON_WARNING)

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
                      "Texte Markdown (*.md)|*.md|"
                      "Tableur, une ligne par problème (*.csv)|*.csv|"
                      "Données complètes (*.json)|*.json"),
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
            boite(f"L'export du rapport a échoué : {e}",
                          "Erreur", wx.OK | wx.ICON_ERROR)
            return

        nb_err = len(donnees["erreurs"])
        nb_ver = len(donnees["a_verifier"])
        boite(
            f"Rapport enregistré :\n{chemin}\n\n"
            f"Il récapitule {nb_err} erreur(s) certaine(s) et {nb_ver} "
            f"point(s) à vérifier. {donnees['couverture'].a_juger} critère(s) "
            "attendent encore votre jugement"
            + (", ainsi que le verdict veraPDF" if donnees["verapdf"] else "")
            + "."
            + ("\n\nLe verdict veraPDF n'est PAS inclus : il ne porte pas "
               "sur la version actuelle du document."
               if donnees["verapdf_perime"] else "")
            + "\n\nLe rapport est lui-même accessible : vous pouvez le "
            "relire au lecteur d'écran ou le transmettre tel quel.",
            "Rapport exporté", wx.OK | wx.ICON_INFORMATION,
        )
        indiquer("Rapport d'audit exporté.")

    def _sur_tableaux(self, event):
        """Ouvre la correction des tableaux du document."""
        if not self.doc.est_ouvert or self._rapport is None:
            self._dire_aucun_doc()
            return
        from ..core import tableaux as mod_tableaux

        trouves = mod_tableaux.trouver_tableaux(self._rapport.racine)
        if not trouves:
            boite(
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
                    libelles.append(accorder(
                        f"Tableau {i} — {infos['lignes']} ligne(s), "
                        f"{infos['colonnes']} colonne(s), "
                        f"{infos['th_sans_scope']} en-tête(s) sans portée"))
                else:
                    libelles.append(f"Tableau {i}")
            with wx.SingleChoiceDialog(
                self, "Quel tableau voulez-vous corriger ?",
                "Choisir un tableau", libelles) as dlg:
                if dlg.ShowModal() != wx.ID_OK:
                    return
                cible = trouves[dlg.GetSelection()]
        self._corriger_tableau(cible)

    def _corriger_tableau(self, cible):
        from .tableau_dialog import TableauDialog
        avant = self.doc.capturer()
        dlg = TableauDialog(self, self.doc._pdf, cible, self.doc.textes())
        dlg.ShowModal()
        if dlg.a_modifie():
            self.doc.memoriser(avant, "Corriger un tableau")
            self._marquer_modifie()
            self._analyser_et_charger()
        dlg.Destroy()

    # ------------------------------------------------ modifier et annuler
    def _executer(self, libelle, operation, par_page=False,
                  pages_intactes=False):
        """
        Exécute une opération sous contrôle du texte et du rendu. En cas
        d'échec, le document revient à son état précédent et on l'explique.
        Renvoie (réussi, résultat).
        """
        def travail():
            if par_page:
                return self.doc.executer_par_page(libelle, operation)
            return self.doc.executer(libelle, operation, pages_intactes)
        try:
            resultat = executer_avec_attente(
                self, f"{libelle} et contrôle de chaque page…", travail)
        except Exception as e:
            self._recharger_structure()
            boite(
                f"{e}\n\nVotre document n'a pas été modifié.",
                "Opération annulée", wx.OK | wx.ICON_ERROR)
            return False, None
        self._marquer_modifie()
        self._recharger_structure()
        return True, resultat

    def _editer(self, libelle, action):
        """Exécute une petite édition et la rend annulable."""
        avant = self.doc.capturer()
        action()
        self.doc.memoriser(avant, libelle)

    def _rendre_decoratif(self, noeud):
        from ..core import edition
        reussi, _ = self._executer(
            "Rendre un élément décoratif",
            lambda pdf: edition.marquer_artefact(noeud))
        if reussi:
            self._selectionner_chemin(noeud._chemin)
            announce("Élément rendu décoratif et retiré de l'arbre.")

    def _recharger_structure(self):
        self._analyser_et_charger()
        self.props_panel.afficher(None)

    def _selectionner_chemin(self, chemin):
        """Sélectionne l'élément à cette place, ou le plus proche."""
        noeud = self._rapport.racine if self._rapport else None
        if noeud is None:
            return
        for rang in (int(r) for r in chemin.split("/") if r):
            if not noeud.enfants:
                break
            noeud = noeud.enfants[min(rang, len(noeud.enfants) - 1)]
        self._aller_au_noeud(noeud)

    def _annuler_ou_retablir(self, annuler):
        # Dans un champ de saisie, Ctrl+Z concerne la frappe.
        champ = wx.Window.FindFocus()
        if isinstance(champ, wx.TextCtrl) and champ.IsEditable() and (
                self._frappe_a_annuler(champ, annuler)
                or not self.corriger_panel.contient(champ)):
            if annuler and champ.CanUndo():
                champ.Undo()
            elif not annuler and champ.CanRedo():
                champ.Redo()
            return
        if not self.doc.est_ouvert:
            self._dire_aucun_doc()
            return
        if not (self.doc.libelle_annuler if annuler
                else self.doc.libelle_retablir):
            message = "Rien à annuler." if annuler else "Rien à rétablir."
            self.SetStatusText(message)
            announce(message)
            return
        noeud = self.props_panel._noeud
        signales = self.corriger_panel.places()
        metadonnees = self.doc.lire_metadonnees()
        libelle = self.doc.annuler() if annuler else self.doc.retablir()
        # La vue Document est écrite à l'enregistrement : sans cela, elle
        # remettrait ce qu'on vient d'annuler.
        self.metadata_panel.reporter(metadonnees,
                                     self.doc.lire_metadonnees())
        self._marquer_modifie()
        self._recharger_structure()
        if self.vues.GetSelection() == CORRIGER:
            self.corriger_panel.montrer_retour(signales)
        if self.vues.GetSelection() == STRUCTURE:
            self._selectionner_chemin(noeud._chemin if noeud else "")
        message = f"{'Annulé' if annuler else 'Rétabli'} : {libelle}"
        self.SetStatusText(message)
        announce(message)

    @staticmethod
    def _frappe_a_annuler(champ, annuler) -> bool:
        return champ.CanUndo() if annuler else champ.CanRedo()

    def _sur_ouverture_menu(self, event):
        if event.GetMenu() is self._menu_recents \
                or event.GetMenu() == self.GetMenuBar().GetMenu(0):
            self._maj_recents()
        for item, mot, libelle in (
                (self._item_annuler, "&Annuler", self.doc.libelle_annuler),
                (self._item_retablir, "&Rétablir", self.doc.libelle_retablir)):
            touche = "Ctrl+Z" if item is self._item_annuler else "Ctrl+Y"
            detail = f" : {libelle}" if libelle else ""
            item.SetItemLabel(f"{mot}{detail}\t{touche}")
        event.Skip()

    def _maj_recents(self):
        menu = self._menu_recents
        for item in list(menu.GetMenuItems()):
            menu.Delete(item)
        chemins = accueil_panel.recents()
        for i, chemin in enumerate(chemins, start=1):
            nom = os.path.basename(chemin).replace("&", "&&")
            item = menu.Append(wx.ID_ANY, f"&{i} {nom}")
            self.Bind(wx.EVT_MENU,
                      lambda _e, c=chemin: self.ouvrir_chemin(c), item)
        if not chemins:
            menu.Append(wx.ID_ANY, "Aucun document récent").Enable(False)

    def _auditer_dossier(self):
        """Audite tous les PDF d'un dossier et écrit un rapport pour chacun."""
        from .. import lots
        with wx.DirDialog(self, "Dossier contenant les PDF à auditer",
                          style=wx.DD_DIR_MUST_EXIST) as dlg:
            if dlg.ShowModal() != wx.ID_OK:
                return
            source = dlg.GetPath()
        with wx.DirDialog(self, "Dossier où écrire les rapports",
                          style=wx.DD_DEFAULT_STYLE) as dlg:
            if dlg.ShowModal() != wx.ID_OK:
                return
            sortie = dlg.GetPath()
        try:
            donnees = executer_avec_attente(
                self, "Audit des documents du dossier…",
                lambda: lots.auditer([source], sortie))
        except (lots.LotError, OSError) as e:
            boite(str(e), "Audit impossible", wx.OK | wx.ICON_ERROR)
            return
        r = donnees["resume"]
        index = os.path.join(sortie, "index.html")
        if boite(
                f"{r['documents']} document(s) audité(s) : "
                f"{r['avec_erreurs']} avec des erreurs certaines, "
                f"{r['echecs']} en échec.\n\nOuvrir le tableau de bord dans "
                "le navigateur ?", "Audit terminé",
                wx.YES_NO | wx.ICON_INFORMATION) == wx.YES:
            wx.LaunchDefaultBrowser(Path(index).as_uri())

    def _numeros_verapdf_fiables(self):
        from ..core.verapdf import verdict_a_jour
        return self.doc.numeros_du_disque and verdict_a_jour(
            self.verapdf_panel._dernier_rapport, self.doc.chemin)

    # ------------------------------------------------- images et décorations
    def _sur_artefacts(self, event):
        """Fait décider du sort des images et tracés non balisés."""
        if not self.doc.est_ouvert:
            self._dire_aucun_doc()
            return
        from ..core import balisage
        if not balisage.est_balise(self.doc._pdf):
            boite(
                "Ce document n'est pas balisé. Créez d'abord le balisage "
                "(menu Corriger).",
                "Document non balisé", wx.OK | wx.ICON_INFORMATION)
            return
        if not self._qualifier_graphiques():
            boite(
                "Toutes les images et tous les tracés que TagWright sait lire "
                "sont déjà balisés ou déclarés décoratifs.\n\n"
                "Pour rendre décorative une image déjà balisée, sélectionnez-"
                "la dans la vue Structure.",
                "Rien à décider", wx.OK | wx.ICON_INFORMATION)

    def _qualifier_graphiques(self) -> bool:
        """Ouvre le dialogue de décision. Faux s'il n'y a rien à décider."""
        from ..core import balisage
        from .graphiques_dialog import GraphiquesDialog
        graphiques = executer_avec_attente(
            self, "Recherche des images et tracés…",
            lambda: balisage.graphiques_non_qualifies(self.doc._pdf))
        if not graphiques:
            return False
        with GraphiquesDialog(self, graphiques) as dlg:
            if dlg.ShowModal() != wx.ID_OK:
                return True
            decisions = dlg.decisions()
        reussi, r = self._executer(
            "Qualifier les images et tracés",
            lambda pdf: balisage.qualifier_graphiques(pdf, decisions))
        if reussi:
            boite(
                f"{r['figures']} figure(s) ajoutée(s) à l'arbre, à décrire : "
                "Ctrl+G passe de l'une à l'autre.\n"
                f"{r['artefacts']} élément(s) décoratif(s).",
                "Décisions appliquées", wx.OK | wx.ICON_INFORMATION)
        return True

    def _sur_creer_balisage(self, event):
        """Balise les pages qui ne le sont pas, ou propose des titres."""
        if not self.doc.est_ouvert:
            self._dire_aucun_doc()
            return
        from ..core import balisage

        etat = balisage.etat_balisage(self.doc._pdf)
        if etat["contenu_balise"] and etat["nb_titres"] == 0:
            rep = boite(
                f"Ce document est balisé ({etat['nb_elements']} éléments), "
                "mais sans aucun titre. Un lecteur d'écran ne peut donc pas "
                "naviguer de section en section.\n\n"
                "TagWright peut transformer en titres les paragraphes écrits "
                "en plus grand. Seuls des rôles changent, et Ctrl+Z annule."
                "\n\nDétecter les titres maintenant ?",
                "Améliorer le balisage", wx.YES_NO | wx.ICON_QUESTION)
            if rep == wx.YES:
                self._executer_amelioration_roles()
            return
        if etat["contenu_balise"] \
                and etat["pages_marquees"] == etat["total_pages"]:
            boite(
                f"Ce document est déjà balisé : {etat['nb_elements']} "
                f"élément(s), dont {etat['nb_titres']} titre(s).\n\n"
                "Pour l'améliorer, utilisez la vue Structure et l'audit.",
                "Document déjà balisé", wx.OK | wx.ICON_INFORMATION)
            return

        reste = etat["total_pages"] - etat["pages_marquees"]
        rep = boite(
            f"{reste} page(s) sur {etat['total_pages']} ne sont pas balisées."
            "\n\n"
            "TagWright va regrouper leur texte en paragraphes et proposer des "
            "titres d'après la taille des caractères. Listes, tableaux et "
            "liens deviennent d'abord des paragraphes : le parcours guidé "
            "(F4) propose ensuite de les créer.\n\n"
            "Cette fonction est expérimentale. TagWright compare chaque page "
            "avant et après : si le texte ou l'apparence change, la page est "
            "laissée intacte. Ctrl+Z annule l'opération.\n\n"
            "Créer le balisage maintenant ?",
            "Créer le balisage (expérimental)", wx.YES_NO | wx.ICON_QUESTION)
        if rep != wx.YES:
            return
        langue = self._demander_langue()
        if langue is None:
            return
        self._executer_marquage_contenu(langue)

    def _demander_langue(self):
        """
        Langue du document : celle des métadonnées, sinon on la demande. Une
        langue supposée ferait lire le texte avec une mauvaise prononciation.
        Renvoie None si l'utilisateur renonce, "" s'il ne sait pas.
        """
        langue = self.metadata_panel.champ_langue.GetValue().strip()
        if langue:
            return langue
        choix = [("Français", "fr-FR"), ("Anglais (États-Unis)", "en-US"),
                 ("Anglais (Royaume-Uni)", "en-GB"), ("Espagnol", "es-ES"),
                 ("Allemand", "de-DE"), ("Italien", "it-IT"),
                 ("Portugais", "pt-PT"), ("Néerlandais", "nl-NL"),
                 ("Arabe", "ar"), ("Wolof", "wo"),
                 ("Autre langue : je l'indiquerai dans les métadonnées", "")]
        with wx.SingleChoiceDialog(
                self, "Quelle est la langue principale du document ?",
                "Langue du document", [nom for nom, _ in choix]) as dlg:
            if dlg.ShowModal() != wx.ID_OK:
                return None
            langue = choix[dlg.GetSelection()][1]
        if langue:
            self.metadata_panel.champ_langue.SetValue(langue)
        return langue

    def _executer_amelioration_roles(self):
        """Détecte les titres et requalifie les éléments d'un document balisé."""
        from ..core import balisage
        reussi, r = self._executer(
            "Détecter les titres", balisage.ameliorer_roles)
        if not reussi:
            return

        if r["modifies"] == 0:
            boite(
                "Aucun titre n'a pu être détecté. Le document utilise "
                "peut-être une taille de police uniforme, auquel cas la "
                "détection automatique ne peut rien déduire.\n\n"
                "Vous pouvez définir les titres manuellement dans la vue "
                "Structure.",
                "Aucun titre détecté", wx.OK | wx.ICON_INFORMATION,
            )
            return

        ordre = ["H1", "H2", "H3", "H4", "H5", "H6", "P"]
        detail = ", ".join(f"{r['roles'][x]} {x}" for x in ordre
                           if x in r["roles"])
        corres = ", ".join(f"{t} pt → {ro}" for t, ro
                           in sorted(r["niveaux"].items(), reverse=True))
        boite(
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
        indiquer(f"{r['modifies']} titres détectés et appliqués.")

    def _executer_marquage_contenu(self, langue):
        """Balise le texte sous contrôle, puis fait décider des images."""
        from ..core import balisage

        def operation(pdf, exclues):
            balisage.creer_socle(pdf, langue)
            return balisage.baliser_avec_titres(pdf, exclues)

        reussi, r = self._executer(
            "Créer le balisage", operation, par_page=True)
        if not reussi:
            return

        ordre = ["H1", "H2", "H3", "H4", "H5", "H6", "P"]
        detail = ", ".join(f"{r['roles'][role]} {role}" for role in ordre
                           if role in r["roles"])
        if r["segments"]:
            message = (f"{r['segments']} élément(s) créé(s) : {detail}.\n\n"
                       "Relisez l'arbre et corrigez les rôles qui ne "
                       "conviennent pas : la détection est une aide.")
        else:
            message = ("Aucun texte à baliser n'a été trouvé. Le document est "
                       "peut-être une image numérisée : il faut alors une "
                       "reconnaissance de caractères.")
        if r["refus"]:
            message += (f"\n\n{len(r['refus'])} page(s) laissée(s) intacte(s) "
                        "et NON balisée(s) :\n"
                        + "\n".join(f"page {n} : {raison}"
                                    for n, raison in r["refus"][:10]))
            if len(r["refus"]) > 10:
                message += f"\net {len(r['refus']) - 10} autre(s)."
        boite(message, "Balisage du texte",
                      wx.OK | wx.ICON_INFORMATION)
        self._qualifier_graphiques()

    def _sur_rolemap(self, event):
        """Ouvre le dialogue de correction des types de structure non standard."""
        if not self.doc.est_ouvert or self._rapport is None:
            self._dire_aucun_doc()
            return
        from .rolemap_dialog import RoleMapDialog
        avant = self.doc.capturer()
        dlg = RoleMapDialog(self, self.doc._pdf, self._rapport.racine)
        dlg.ShowModal()
        if dlg.a_modifie():
            self.doc.memoriser(avant, "Corriger les types non standard")
            self._marquer_modifie()
            self._analyser_et_charger()
        dlg.Destroy()

    def _sur_analyser(self, event):
        if not self.doc.est_ouvert:
            self._dire_aucun_doc()
            return
        self._analyser_et_charger()
        nb = len(self._rapport.a_traiter)
        self.SetStatusText(f"Analyse terminée : {nb} problème(s) à traiter.")
        self.aller(CORRIGER)
        announce(f"Analyse terminée. {_a_traiter(nb)}.")

    def _aller_au_noeud(self, noeud):
        """Depuis l'audit : bascule sur la Structure et sélectionne le nœud."""
        self.vues.SetSelection(STRUCTURE)
        wx.CallAfter(self.tree_panel.selectionner_noeud, noeud)

    def _poser_marqueur_pdfua(self):
        """Pose le marqueur d'identification PDF/UA-1 sur le document ouvert."""
        from ..core import metadata
        if not self.doc.est_ouvert:
            raise RuntimeError("Aucun document ouvert.")
        self._editer("Ajouter le marqueur PDF/UA",
                     lambda: metadata.definir_marqueur_pdfua(self.doc._pdf, 1))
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
            rep = boite(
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
        self.doc.validations.definir(noeud, valide)
        self._enregistrer_jugements()
        if not rafraichir:
            return  # l'appelant (ex. Appliquer) fera le rafraîchissement
        self._recalculer_audit()
        # Réafficher les propriétés pour refléter l'état validé (la case reste
        # visible tant que l'élément est validé, pour pouvoir décocher).
        self.props_panel.afficher(noeud, est_valide=valide)
        nb = len(self._rapport.a_traiter) if self._rapport else 0
        if valide:
            announce(f"Point validé. {_a_traiter(nb)}.")
        else:
            announce(f"Validation retirée. {_a_traiter(nb)}.")

    def _sur_edition_appliquee(self, noeud):
        """
        Appelé après une édition (alt, rôle, artefact). On recalcule les
        problèmes sur l'arbre EXISTANT (sans le reconstruire, pour ne pas
        désynchroniser l'arbre affiché et l'audit), puis on rafraîchit
        l'affichage du nœud, l'audit et les compteurs.
        """
        self._apres_edition(noeud)
        nb = len(self._rapport.a_traiter) if self._rapport else 0
        self.SetStatusText(f"Modifié. {nb} problème(s) à traiter.")
        announce(f"Appliqué. {_a_traiter(nb)}.")

    def _apres_edition(self, noeud):
        """Refait l'audit et met à jour toutes les vues, sans rien dire."""
        self._marquer_modifie()
        # TOUT l'arbre : changer le rôle d'un titre peut modifier les problèmes
        # des titres voisins.
        self._lecture_a_jour = False
        self._recalculer_audit()
        # Rafraîchir aussi la zone propriétés (problèmes + état validé).
        self.props_panel.afficher(
            noeud, est_valide=noeud is not None
            and self.doc.validations.est_valide(noeud))

    def _sur_figure_suivante(self, event):
        if not self.doc.est_ouvert:
            self._dire_aucun_doc()
            return
        self.vues.SetSelection(STRUCTURE)
        trouve = self.tree_panel.aller_figure_suivante_sans_alt()
        if trouve:
            indiquer("Figure sans texte alternatif. "
                     "Appuyez sur Ctrl+E pour saisir le texte.")
        else:
            announce("Aucune figure sans texte alternatif. Tout est décrit.")
            self.SetStatusText("Aucune figure sans texte alternatif restante.")

    def _proposer_un_alt(self):
        if not self.doc.est_ouvert:
            self._dire_aucun_doc()
        elif self.vues.GetSelection() == CORRIGER:
            self.corriger_panel.proposer()
        elif self.props_panel._attend_un_alt():
            self.vues.SetSelection(STRUCTURE)
            self.props_panel.proposer()
        else:
            announce("Choisissez d'abord une image. Ctrl+G va à la prochaine "
                     "image à décrire.")

    def _sur_focus_alt(self, event):
        if not self.doc.est_ouvert:
            self._dire_aucun_doc()
            return
        self.vues.SetSelection(STRUCTURE)
        if not self.props_panel.focus_alt():
            announce("Le texte alternatif ne concerne que les images. "
                     "Ctrl+G va à la prochaine image à décrire.")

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
            boite(str(e), "Erreur", wx.OK | wx.ICON_ERROR)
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
        reponse = boite(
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
            boite(str(e), "Erreur", wx.OK | wx.ICON_ERROR)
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
        self.corriger_panel.charger([], None)
        self._modifie = False
        self._lecture_a_jour = False
        self.lecture_panel.charger([])
        self.couleurs_panel.charger(())
        self.accueil.actualiser()
        self.vues.ouvert(False)
        self.accueil.focus()
        self.apercu.ouvrir(None)
        self.props_panel.afficher(None)
        self._maj_titre_fenetre()
        self.SetStatusText("PDF fermé.")

    def _sur_apropos(self, event):
        boite(
            "TagWright\n"
            "Éditeur de PDF accessible, pensé pour NVDA dès le départ.\n\n"
            f"Version {__version__}. Le parcours guidé (F4) mène de "
            "l'ouverture du document à sa validation.\n"
            "Référentiel : WCAG 2.2 AA + PDF/UA.\n"
            "Le balisage automatique est expérimental : relisez son résultat."
            "\n\n"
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
        self.verapdf_panel.annuler()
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
        return boite(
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
        self._maj_vues()

    def _dire_avertissements(self, avertissements):
        if avertissements:
            boite("\n\n".join(avertissements), "Avertissement",
                          wx.OK | wx.ICON_WARNING)

    def _dire_aucun_doc(self):
        boite("Aucun PDF n'est ouvert.", "Information",
                      wx.OK | wx.ICON_INFORMATION)


def _a_traiter(nb) -> str:
    return f"{nb} problème{'s' if nb > 1 else ''} à traiter"


class _RapportVide:
    """Rapport vide pour réinitialiser les panneaux à la fermeture."""
    est_balise = False
    racine = None
    problemes = []
    contrastes = None
    inventaire = {}
    erreurs = []
    a_verifier = []

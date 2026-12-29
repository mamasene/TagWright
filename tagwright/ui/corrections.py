"""
Les corrections de structure, côté interface : menus Structure et Outils.

Chaque méthode pose les questions, puis passe par MainFrame._executer, qui
contrôle, rend annulable et explique un refus.
"""

import wx

from ..core import (
    arbre, balisage, detection_tableaux, edition, emplacement, fil,
    interactifs, lecture, listes, parcours, signets)
from ..core.structure import trouver_noeud_par_objgen
from .a11y import boite, announce
from .attente import executer_avec_attente
from .vues import JUGER, LECTURE, LIVRER


class Corrections:

    def __init__(self, fenetre):
        self.f = fenetre
        self._lieux = (None, None, {})   # (pages, rapport, {objet: lieu})

    # -------------------------------------------------------------- outils
    @property
    def doc(self):
        return self.f.doc

    def _pages(self):
        return self.doc.analyse()[0]

    def _pret(self, balise=True) -> bool:
        if not self.doc.est_ouvert or self.f._rapport is None:
            self.f._dire_aucun_doc()
            return False
        if balise and not self.f._rapport.est_balise:
            self._dire("Ce document n'est pas balisé. Créez d'abord le "
                       "balisage (menu Corriger).", "Document non balisé")
            return False
        return True

    def _dire(self, message, titre):
        boite(message, titre, wx.OK | wx.ICON_INFORMATION, self.f)

    def _choisi(self):
        """L'élément sélectionné dans l'arbre, ou None après explication."""
        if not self._pret():
            return None
        noeud = self.f.tree_panel.noeud_choisi()
        if noeud is None or noeud._objgen is None:
            self._dire("Choisissez d'abord un élément dans l'arbre de "
                       "la vue Structure (Ctrl+4).", "Aucun élément choisi")
            return None
        return noeud

    def _sur_element(self, libelle, noeud, operation, intactes=True):
        """
        operation(pdf, élément) renvoie un message ou un élément. On
        resélectionne l'élément renvoyé, sinon celui de départ.
        """
        cle, chemin = noeud._objgen, noeud._chemin

        def travail(pdf):
            r = operation(pdf, pdf.get_object(cle))
            return r if isinstance(r, str) else r.objgen

        reussi, r = self.f._executer(libelle, travail,
                                     pages_intactes=intactes)
        if not reussi:
            self.f._selectionner_chemin(chemin)
            return
        cible = trouver_noeud_par_objgen(
            self.f._rapport.racine, cle if isinstance(r, str) else r)
        if cible is not None:
            self.f._aller_au_noeud(cible)
        else:
            self.f._selectionner_chemin(chemin)
        message = f"{r}." if isinstance(r, str) else f"{libelle} : fait."
        self.f.SetStatusText(message)
        wx.CallAfter(announce, message)

    def _voisins(self, noeud) -> list:
        """Nœuds de l'élément et des suivants, sans interruption."""
        objets = arbre.suivants(self.doc._pdf, edition._exiger_obj(noeud))
        return [n for o in objets if (n := trouver_noeud_par_objgen(
            self.f._rapport.racine, o.objgen)) is not None]

    @staticmethod
    def _nommer(n) -> str:
        return f"{n.role} : {n.texte[:80]}" if n.texte else n.role

    # --------------------------------------------------------------- texte
    def _noeud_a(self, chemin):
        noeud = self.f._rapport.racine
        for rang in (int(r) for r in chemin.split("/") if r):
            if noeud is None or rang >= len(noeud.enfants):
                return None
            noeud = noeud.enfants[rang]
        return noeud

    def modifier_texte(self):
        """Seule opération qui change ce qu'on voit dans le document."""
        from ..core.edition_texte import TexteNonModifiable
        from .texte_dialog import TexteDialog
        noeud = self._choisi()
        if not noeud:
            return
        chemin, saisi = noeud._chemin, None
        while True:
            try:
                texte = self.doc.texte_modifiable(noeud._obj)
            except TexteNonModifiable as e:
                self._dire(f"TagWright ne peut pas modifier ce texte : {e}",
                           "Modifier le texte")
                return
            except Exception as e:
                self._dire(f"Ce texte n'a pas pu être lu : {e}",
                           "Modifier le texte")
                return
            with TexteDialog(self.f, noeud.role,
                             texte if saisi is None else saisi) as dlg:
                if dlg.ShowModal() != wx.ID_OK:
                    return
                saisi = dlg.resultat()
            if " ".join(saisi.split()) == texte:
                return
            refus = None
            try:
                fait = executer_avec_attente(
                    self.f, "Modification du texte et contrôle de chaque "
                    "page…", lambda n=noeud, s=saisi:
                    self.doc.modifier_texte(n._obj, s))
            except Exception as e:
                refus = e
            # Le document a été relu, même en cas de refus.
            self.f._recharger_structure()
            self.f._selectionner_chemin(chemin)
            if refus is None:
                break
            debut = "Le texte n'a pas été modifié : " \
                if isinstance(refus, TexteNonModifiable) else ""
            self._dire(f"{debut}{refus}", "Modifier le texte")
            noeud = self._noeud_a(chemin)
            if noeud is None:
                return
        self.f._marquer_modifie()
        message = "Texte modifié."
        if fait["polices"]:
            message += (" Une police proche remplace celle du document pour "
                        "les mots dont il lui manquait des lettres.")
        if noeud.type.startswith("H") and signets.compter(self.doc._pdf):
            message += " Pensez à recréer les signets."
        self.f.SetStatusText(message)
        wx.CallAfter(announce, message)

    # --------------------------------------------------------------- arbre
    def deplacer(self, avant):
        noeud = self._choisi()
        if noeud:
            self._sur_element("Déplacer un élément", noeud,
                              lambda pdf, e: arbre.deplacer(pdf, e, avant))

    def sortir(self):
        noeud = self._choisi()
        if noeud:
            self._sur_element("Sortir d'un niveau", noeud, arbre.sortir)

    def entrer(self):
        noeud = self._choisi()
        if noeud:
            self._sur_element("Placer dans le précédent", noeud, arbre.entrer)

    def retirer_niveau(self):
        noeud = self._choisi()
        if noeud:
            self._sur_element("Supprimer un niveau", noeud,
                              arbre.retirer_niveau)

    def _demander_groupe(self, titre, explication, noeud, minimum,
                         titre_choix="", choix=()):
        from .groupe_dialog import GroupeDialog
        voisins = self._voisins(noeud)
        if len(voisins) < minimum:
            self._dire("Aucun élément ne suit celui-ci à ce niveau.", titre)
            return None
        with GroupeDialog(self.f, titre, explication,
                          [self._nommer(n) for n in voisins], minimum,
                          titre_choix, choix) as dlg:
            if dlg.ShowModal() != wx.ID_OK:
                return None
            nombre, rang = dlg.resultat()
        return voisins[:nombre], rang

    def envelopper(self):
        noeud = self._choisi()
        choix = noeud and self._demander_groupe(
            "Envelopper dans un nouvel élément",
            "Réunit des éléments qui se suivent dans un nouvel élément, par "
            "exemple une section. Leur ordre ne change pas.", noeud, 1,
            "&Rôle du nouvel élément :", arbre.ROLES_ENVELOPPE)
        if choix:
            voisins, rang = choix
            self._sur_element(
                "Envelopper", noeud, lambda pdf, e: arbre.envelopper(
                    pdf, e, len(voisins), arbre.ROLES_ENVELOPPE[rang]))

    def fusionner(self):
        noeud = self._choisi()
        choix = noeud and self._demander_groupe(
            "Fusionner avec les suivants",
            "Réunit plusieurs éléments en un seul, qui garde le rôle du "
            "premier. Utile quand un paragraphe a été coupé.", noeud, 2)
        if choix:
            self._sur_element("Fusionner", noeud, lambda pdf, e:
                              arbre.fusionner(pdf, e, len(choix[0])))

    def scinder(self):
        noeud = self._choisi()
        if not noeud:
            return
        points = arbre.points_de_coupe(
            self.doc._pdf, edition._exiger_obj(noeud), self._pages())
        if not points:
            self._dire("Cet élément tient sur une seule ligne et n'a pas "
                       "d'enfant : il n'y a nulle part où le couper.",
                       "Scinder")
            return
        with wx.SingleChoiceDialog(
                self.f, "Le second élément commencera à :",
                "Scinder l'élément", [p[0] for p in points]) as dlg:
            if dlg.ShowModal() != wx.ID_OK:
                return
            coupure = points[dlg.GetSelection()][1]
        self._sur_element(
            "Scinder", noeud, lambda pdf, e: arbre.scinder(
                pdf, e, coupure, self._pages()),
            intactes=coupure[1] is None)

    # ----------------------------------------------------- listes, sommaire
    def en_liste(self):
        noeud = self._choisi()
        noms = [*listes.NUMEROTATIONS, "Table des matières"]
        choix = noeud and self._demander_groupe(
            "Transformer en liste",
            "Chaque paragraphe devient un élément de la liste.", noeud, 1,
            "&Genre de liste :", noms)
        if not choix:
            return
        voisins, rang = choix
        cles = [n._objgen for n in voisins]

        def operation(pdf, _e):
            elements = [pdf.get_object(c) for c in cles]
            if noms[rang] == "Table des matières":
                return listes.creer_sommaire(pdf, elements)
            return listes.creer_liste(
                pdf, elements, listes.NUMEROTATIONS[noms[rang]],
                self._pages())
        self._sur_element("Transformer en liste", noeud, operation,
                          intactes=False)

    def detecter_listes(self):
        if not self._pret():
            return
        from .propositions_dialog import PropositionsDialog
        trouvees = listes.detecter(self.f._rapport.racine)
        if not trouvees:
            self._dire(
                "Aucune suite de paragraphes ne commence par des puces ou des "
                "numéros.\n\nSi vous repérez une liste, choisissez son premier "
                "élément dans l'arbre, puis menu Structure, « Transformer en "
                "liste ».", "Aucune liste détectée")
            return
        with PropositionsDialog(
                self.f, "Listes et tables des matières",
                "Ces paragraphes ressemblent à des listes. Un lecteur d'écran "
                "pourra annoncer leur nombre d'éléments.",
                [p.description for p in trouvees]) as dlg:
            if dlg.ShowModal() != wx.ID_OK:
                return
            gardees = [p for p, oui in zip(trouvees, dlg.decisions(),
                                           strict=True) if oui]
        if not gardees:
            return

        def operation(pdf):
            listes.creer(pdf, gardees, self._pages())
        if self.f._executer("Créer les listes", operation)[0]:
            announce(f"{len(gardees)} liste(s) créée(s).")

    # ------------------------------------------------------ liens et champs
    def liens(self):
        if not self._pret():
            return
        from .interactifs_dialog import InteractifsDialog
        presents = interactifs.lister(self.doc._pdf, self._pages())
        if not presents:
            self._dire("Ce document n'a ni lien, ni champ, ni annotation.",
                       "Liens et champs")
            return
        with InteractifsDialog(self.f, presents) as dlg:
            if dlg.ShowModal() != wx.ID_OK:
                return
            descriptions = dlg.descriptions()
        reussi, r = self.f._executer(
            "Baliser les liens et champs", lambda pdf: interactifs.baliser(
                pdf, self._pages(), descriptions))
        if not reussi:
            return
        message = (f"{r['balises']} élément(s) balisé(s), "
                   f"{r['decrits']} description(s) écrite(s).")
        if r["sans_texte"]:
            message += (
                f"\n\n{r['sans_texte']} lien(s) non relié(s) à "
                "leur texte, dessiné d'un seul bloc avec ce qui l'entoure. "
                "Ils sont annoncés par leur description, après ce texte.")
        self._dire(message, "Liens et champs")

    # ------------------------------------------------------------ tableaux
    def detecter_tableaux(self):
        if not self._pret(balise=False):
            return
        from .detection_tableaux_dialog import DetectionTableauxDialog
        premiere = True
        while True:
            try:
                resultats = detection_tableaux.detecter(
                    self.doc._pdf, executer_avec_attente(
                        self.f, "Lecture du contenu des pages…", self._pages))
            except Exception as e:
                boite(f"L'analyse a échoué : {e}", "Erreur",
                              wx.OK | wx.ICON_ERROR)
                return
            if not resultats:
                if premiere:
                    self._dire(
                        "Aucune zone ressemblant à un tableau non balisé n'a "
                        "été détectée.\n\nCela ne prouve pas qu'il n'y en a "
                        "pas : la détection repose sur l'alignement du texte.",
                        "Aucun tableau détecté")
                return
            premiere = False
            with DetectionTableauxDialog(
                    self.f, resultats,
                    balisage.est_balise(self.doc._pdf)) as dlg:
                if dlg.ShowModal() != wx.ID_APPLY:
                    return
                page, grille, colonnes, lignes = dlg.resultat()
            reussi, _ = self.f._executer(
                "Créer un tableau",
                lambda pdf, p=page, g=grille, c=colonnes, r=lignes:
                detection_tableaux.convertir(
                    pdf, self._pages(), p, g["cellules"], c, r) and None)
            if not reussi:
                return
            announce("Tableau créé.")

    # ------------------------------------------------------------- signets
    def signets(self):
        if not self._pret():
            return
        plan = signets.titres(self.f._rapport.racine)
        if not plan:
            self._dire("Ce document n'a aucun titre balisé : les signets se "
                       "construisent à partir des titres.", "Signets")
            return
        presents = signets.compter(self.doc._pdf)
        rep = boite(
            f"Créer {len(plan)} signet(s), un par titre ?\n\n"
            + (f"{presents} signet(s) actuel(s) : remplacement."
               if presents else "Le document n'a pas encore de signets."),
            "Signets", wx.YES_NO | wx.ICON_QUESTION, self.f)
        if rep != wx.YES:
            return
        reussi, n = self.f._executer(
            "Créer les signets", lambda pdf: signets.creer(
                pdf, self.f._rapport.racine, self._pages()),
            pages_intactes=True)
        if reussi:
            announce(f"{n} signet(s) créé(s).")

    # ------------------------------------------------- lecture et aperçu
    def lignes_de_lecture(self) -> list:
        if not self.doc.est_ouvert or self.f._rapport is None:
            return [("Aucun PDF ouvert.", None)]
        try:
            textes, pages = self.doc.textes(), self._pages()
        except Exception:
            textes, pages = {}, None
        return lecture.lire(self.doc._pdf, self.f._rapport.racine,
                            textes, pages)

    def fil_de_lecture(self) -> tuple:
        """
        (page, étapes) à montrer dans la vue Document : la page du premier
        problème, sinon la première.
        """
        rapport = self.f._rapport
        fautifs = [p._noeud for p in rapport.problemes
                   if p._noeud is not None and p._noeud._objgen]
        page = next((p for n in fautifs
                     if (p := self.localiser(n)[0]) is not None), 0)
        try:
            return page, fil.lire(self.doc._pdf, rapport.racine,
                                  self._pages(), page,
                                  [n._objgen for n in fautifs])
        except Exception:
            return page, []                      # un dessin, rien de plus

    def _lieu(self, noeud):
        """emplacement.situer(), gardé tant que le document ne change pas."""
        pages, rapport = self._pages(), self.f._rapport
        if self._lieux[0] is not pages or self._lieux[1] is not rapport:
            self._lieux = (pages, rapport, {})
        connus, cle = self._lieux[2], noeud._obj.objgen
        if cle == (0, 0):                    # objet direct : sans numéro
            return emplacement.situer(self.doc._pdf, noeud._obj, pages)
        if cle not in connus:
            connus[cle] = emplacement.situer(self.doc._pdf, noeud._obj, pages)
        return connus[cle]

    def decrire(self, noeud) -> str:
        if noeud is None or noeud._obj is None:
            return ""
        try:
            pages = self._pages()
            return emplacement.decrire(
                self.doc._pdf, noeud._obj, pages,
                self._lieu(noeud) if pages is not None else None)
        except Exception:
            return "Emplacement inconnu."

    def localiser(self, noeud) -> tuple:
        """(page, boîte), ou (None, None)."""
        if noeud is None or noeud._obj is None:
            return None, None
        try:
            lieu = self._lieu(noeud)
        except Exception:
            return None, None
        return (lieu[0][0], lieu[1]) if lieu else (None, None)

    # ------------------------------------------------------------ parcours
    def parcours(self):
        """Rouvre la liste après chaque étape qui se fait dans un dialogue."""
        if not self._pret(balise=False):
            return
        from .parcours_dialog import ParcoursDialog
        f = self.f
        dans_un_dialogue = {
            "balisage": lambda: f._sur_creer_balisage(None),
            "tableaux": self._etape_tableaux,
            "listes": self.detecter_listes,
            "liens": self.liens,
            "signets": self.signets,
            "enregistrer": lambda: f._sur_enregistrer_sous(None)}
        ailleurs = {
            "metadonnees": f.aller_aux_informations,
            "images": self._etape_images,
            "titres": self._etape_titres,
            "lecture": lambda: f.aller(LECTURE),
            "verapdf": lambda: f.aller(LIVRER),
            "criteres": self._etape_criteres}
        courante = None
        while True:
            try:
                analyse = self.doc.analyse()
            except Exception:
                analyse = None
            etapes = parcours.etapes(
                self.doc._pdf, f._rapport, analyse, f._verdict_actuel(),
                f._modifie)
            with ParcoursDialog(f, etapes, courante) as dlg:
                if dlg.ShowModal() != wx.ID_OK:
                    return
                courante = dlg.choisie()
            if courante in ailleurs:
                ailleurs[courante]()
                return
            dans_un_dialogue[courante]()

    def _etape_tableaux(self):
        from ..core import tableaux
        if tableaux.trouver_tableaux(self.f._rapport.racine) and any(
                p.regle.startswith("TAB") for p in self.f._rapport.problemes):
            self.f._sur_tableaux(None)
        else:
            self.detecter_tableaux()

    def contrastes(self):
        """Les couleurs du document, ou l'évaluateur seul sans document."""
        from .contrastes_dialog import ContrastesDialog
        mesures = getattr(getattr(self.f._rapport, "contrastes", None),
                          "mesures", None)
        with ContrastesDialog(self.f, mesures) as dlg:
            if dlg.ShowModal() != wx.ID_OK or dlg.choisie is None:
                return
            m = dlg.choisie
        self.aller_a_la_mesure(m)

    def aller_a_la_mesure(self, m):
        noeud = self._noeud_de(m)
        if noeud is not None:
            self.f._aller_au_noeud(noeud)
        else:
            announce(f"Ce texte, page {m.page + 1}, n'est pas dans l'arbre.")

    def _noeud_de(self, mesure):
        """L'élément de l'arbre qui contient aujourd'hui ce passage."""
        from ..core import contraste, regles
        contexte = regles.Contexte(self.doc._pdf, self.f._rapport.racine)
        page = self.doc.analyse()[0][mesure.page]
        for e in page.elements:
            if e.affichage is not None and any(
                    contraste.cle(page.index, c) == mesure.origine
                    for c in e.affichage.caracteres):
                return contexte.mcids.get((page.index, e.mcid))
        return None

    def _etape_images(self):
        if balisage.est_balise(self.doc._pdf):
            self.f._qualifier_graphiques()
        self.f._sur_figure_suivante(None)

    def _etape_titres(self):
        fautes = [p for p in self.f._rapport.problemes
                  if p.regle.startswith("TIT") and p._noeud is not None]
        if fautes:
            self.f._aller_au_noeud(fautes[0]._noeud)
        else:
            self.f.aller(LECTURE)

    def _etape_criteres(self):
        from .audit_panel import CRITERES
        self.f.audit_panel.vue.SetSelection(CRITERES)
        self.f.audit_panel._remplir()
        self.f.aller(JUGER)

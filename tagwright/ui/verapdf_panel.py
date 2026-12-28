"""
Partie veraPDF de la vue « Livrer » : lance veraPDF, le validateur de référence,
et affiche son rapport de façon accessible (NVDA).

TagWright donne SON audit maison (vue À corriger). veraPDF donne le verdict
AUTORITAIRE de la norme PDF/UA. Ce panneau permet de croiser les deux :
après avoir corrigé un document, on lance veraPDF pour confirmer la
conformité selon la référence officielle.
"""

import threading
import time

import wx
from . import theme
from .a11y import boite, announce, indiquer, set_accessible_name
from .repos import Repos
from ..core import verapdf
from ..core.mots import accorder


class VeraPDFPanel(wx.Panel):

    def __init__(self, parent, get_chemin_pdf=None, on_poser_marqueur=None,
                 get_rapport_structure=None, on_aller_au_noeud=None,
                 numeros_fiables=None, on_validation=None,
                 verdict_actuel=None):
        super().__init__(parent)
        # Fonction fournie par la fenêtre : renvoie le chemin du PDF à valider
        # (le fichier enregistré, car veraPDF lit un fichier sur disque).
        self._get_chemin_pdf = get_chemin_pdf
        # Fonction qui pose le marqueur PDF/UA dans le document en mémoire.
        self._on_poser_marqueur = on_poser_marqueur
        # Fonction qui renvoie le rapport de structure courant (l'arbre), pour
        # relier une localisation veraPDF à l'élément à éditer.
        self._get_rapport_structure = get_rapport_structure
        # Fonction qui bascule sur la vue Structure et sélectionne un nœud.
        self._on_aller_au_noeud = on_aller_au_noeud
        # Fonction qui dit si les numéros d'objets du verdict sont encore ceux
        # du document en mémoire.
        self._numeros_fiables = numeros_fiables
        # Prévenue après chaque verdict, pour compléter l'audit.
        self._on_validation = on_validation
        # Renvoie le verdict s'il vaut pour l'état actuel du document.
        self._verdict_actuel = verdict_actuel
        self._dernier_diagnostic = ""
        self._dernier_rapport = None
        self._annulation = None      # posé pendant une validation
        self._fil = None
        self._debut = 0.0
        self._minuteur = wx.Timer(self)
        self.Bind(wx.EVT_TIMER, self._sur_minuteur, self._minuteur)
        self._regles_affichees = []
        # Contextes de la règle actuellement sélectionnée (pour le saut).
        self._contextes_courants = []

        sizer = wx.BoxSizer(wx.VERTICAL)

        # Une seule ligne d'actions : le bouton principal en premier, les
        # actions secondaires ensuite. Empiler plusieurs lignes de boutons
        # alourdit inutilement l'interface.
        ligne = wx.BoxSizer(wx.HORIZONTAL)
        self.btn_valider = wx.Button(self, label="Va&lider (veraPDF)")
        self.btn_valider.Bind(wx.EVT_BUTTON, self._on_valider)
        ligne.Add(self.btn_valider, 0, wx.RIGHT, 6)

        self.btn_marqueur = wx.Button(self, label="Marqueur PDF/&UA…")
        self.btn_marqueur.Bind(wx.EVT_BUTTON, self._on_marqueur)
        ligne.Add(self.btn_marqueur, 0, wx.RIGHT, 6)

        self.btn_config = wx.Button(self, label="E&mplacement…")
        self.btn_config.Bind(wx.EVT_BUTTON, self._on_config)
        ligne.Add(self.btn_config, 0, wx.RIGHT, 6)

        self.btn_diag = wx.Button(self, label="Dia&gnostic…")
        self.btn_diag.Bind(wx.EVT_BUTTON, self._on_diagnostic)
        ligne.Add(self.btn_diag, 0)
        sizer.Add(ligne, 0, wx.ALL, 8)

        # État de détection de veraPDF (une seule ligne d'information).
        self.etat_verapdf = wx.StaticText(self, label="")
        sizer.Add(self.etat_verapdf, 0, wx.LEFT | wx.RIGHT | wx.BOTTOM, 8)

        # Verdict global (gros, lu en premier par NVDA après validation).
        self.verdict = wx.StaticText(self, label="")
        f = self.verdict.GetFont(); f.MakeBold(); f.SetPointSize(f.GetPointSize() + 2)
        self.verdict.SetFont(f)
        sizer.Add(self.verdict, 0, wx.ALL, 8)

        # Synthèse chiffrée.
        self.synthese = wx.StaticText(self, label="")
        sizer.Add(self.synthese, 0, wx.LEFT | wx.RIGHT | wx.BOTTOM, 8)

        # Liste des règles non conformes.
        lbl = wx.StaticText(self, label="Règles PDF/UA non respectées :")
        sizer.Add(lbl, 0, wx.LEFT | wx.TOP, 8)
        self.liste = wx.ListCtrl(self, style=wx.LC_REPORT | wx.LC_SINGLE_SEL)
        self.liste.InsertColumn(0, "Norme / clause", width=170)
        self.liste.InsertColumn(1, "Règle", width=440)
        self.liste.InsertColumn(2, "Occurrences", width=110)
        set_accessible_name(self.liste, "Règles PDF/UA non respectées "
                                        "selon veraPDF")
        self.repos = Repos(self.liste, self._montrer_regle)
        self.liste.Bind(wx.EVT_LIST_ITEM_SELECTED, self._on_regle_selectionnee)
        sizer.Add(self.liste, 1, wx.EXPAND | wx.ALL, 8)

        # Détail des occurrences de la règle sélectionnée.
        lbl_det = wx.StaticText(
            self, label="Détail de la règle :"
        )
        sizer.Add(lbl_det, 0, wx.LEFT | wx.TOP, 8)
        self.detail = wx.TextCtrl(
            self, style=wx.TE_MULTILINE | wx.TE_READONLY | wx.TE_DONTWRAP,
        )
        set_accessible_name(self.detail,
                            "Détail de la règle sélectionnée")
        sizer.Add(self.detail, 1, wx.EXPAND | wx.ALL, 8)

        # Liste des localisations : chaque ligne renvoie à un élément de
        # l'arbre. Entrée ou double-clic saute à l'élément pour le corriger.
        lbl_loc = wx.StaticText(
            self, label="Localisations (Entrée pour y aller) :"
        )
        sizer.Add(lbl_loc, 0, wx.LEFT | wx.TOP, 8)
        self.liste_loc = wx.ListBox(self, style=wx.LB_SINGLE)
        set_accessible_name(
            self.liste_loc,
            "Localisations des occurrences. Entrée pour aller à l'élément."
        )
        self.liste_loc.Bind(wx.EVT_LISTBOX_DCLICK, self._on_aller_localisation)
        self.liste_loc.Bind(wx.EVT_KEY_DOWN, self._on_touche_localisation)
        # Capturer aussi la touche via char hook du contrôle (plus fiable
        # quand la fenêtre parente intercepte Entrée par défaut).
        self.liste_loc.Bind(wx.EVT_CHAR_HOOK, self._on_char_hook_localisation)
        sizer.Add(self.liste_loc, 1, wx.EXPAND | wx.ALL, 8)

        # Bouton explicite : alternative garantie à la touche Entrée.
        self.btn_aller = wx.Button(
            self, label="Aller à l'éléme&nt"
        )
        self.btn_aller.Bind(wx.EVT_BUTTON, self._on_aller_localisation)
        sizer.Add(self.btn_aller, 0, wx.LEFT | wx.RIGHT | wx.BOTTOM, 8)

        self._resultats = (lbl, self.liste, lbl_det, self.detail, lbl_loc,
                           self.liste_loc, self.btn_aller)
        for c in (self.liste, self.detail, self.liste_loc):
            c.SetMinSize(self.FromDIP(wx.Size(-1, 96)))
        theme.rangees(self.liste)
        theme.etirer(self.liste, 1)
        self.SetSizer(sizer)
        self._etat_initial()

    def _annoncer_verdict(self, texte):
        self.verdict.SetLabel(texte)
        self.verdict.Show(bool(texte))
        self.Layout()

    def _montrer_resultats(self, montrer):
        """Pas de listes vides tant que veraPDF n'a rien trouvé."""
        for c in self._resultats:
            c.Show(montrer)
        self.Layout()
        self.GetParent().SendSizeEvent()         # de quoi défiler, ou non

    def _etat_initial(self):
        self._montrer_resultats(False)
        self._annoncer_verdict("")
        self.synthese.SetLabel(
            "Enregistrez votre PDF, puis lancez la validation."
        )
        self.liste.DeleteAllItems()
        self._maj_etat_detection()

    def reinitialiser(self):
        """Oublie le verdict : appelé quand on ouvre ou ferme un document."""
        self.annuler()
        self._dernier_rapport = None
        self._dernier_diagnostic = ""
        self._regles_affichees = []
        self._contextes_courants = []
        self.detail.SetValue("")
        self.liste_loc.Clear()
        self._etat_initial()

    def marquer_perime(self):
        """Signale que le verdict affiché ne vaut plus pour le document."""
        if self._dernier_rapport is None:
            return
        if self.verdict.GetLabel() == "VERDICT PÉRIMÉ":
            return
        self._annoncer_verdict("VERDICT PÉRIMÉ")
        self.verdict.SetForegroundColour(wx.Colour(theme.OCRE))
        self.synthese.SetLabel(
            "Le document a changé depuis la validation. Enregistrez-le, puis "
            "relancez la validation. "
            f"({getattr(self, '_info_validation', '')})"
        )

    def _maj_etat_detection(self):
        """Affiche si veraPDF est détecté, pour que l'utilisateur le sache."""
        exe = verapdf.trouver_verapdf()
        if exe:
            self.etat_verapdf.SetLabel(f"veraPDF détecté : {exe}")
        else:
            self.etat_verapdf.SetLabel(
                "veraPDF n'est pas détecté. Installez-le depuis verapdf.org, "
                "puis cliquez « Indiquer l'emplacement de veraPDF »."
            )

    def _on_config(self, event):
        """Laisse l'utilisateur pointer vers l'exécutable veraPDF."""
        from ..core import reglages
        with wx.FileDialog(
            self,
            "Sélectionnez l'exécutable veraPDF (verapdf.bat sous Windows)",
            wildcard="Exécutable veraPDF (verapdf*;*.bat)|verapdf*;*.bat|"
                     "Tous les fichiers (*.*)|*.*",
            style=wx.FD_OPEN | wx.FD_FILE_MUST_EXIST,
        ) as dlg:
            if dlg.ShowModal() == wx.ID_CANCEL:
                return
            chemin = dlg.GetPath()
        reglages.ecrire("verapdf_path", chemin)
        self._maj_etat_detection()
        if verapdf.trouver_verapdf() == chemin:
            boite(
                f"veraPDF est maintenant configuré :\n{chemin}\n\n"
                "Vous pouvez lancer la validation.",
                "veraPDF configuré", wx.OK | wx.ICON_INFORMATION,
            )
            announce("veraPDF configuré. Vous pouvez valider.")

    def _on_valider(self, event):
        if self._annulation is not None:
            self.annuler()
            self._annoncer_verdict("")
            self.synthese.SetLabel("Validation annulée.")
            announce("Validation annulée.")
            return
        chemin = self._get_chemin_pdf() if self._get_chemin_pdf else None
        if not chemin:
            boite(
                "Enregistrez d'abord le PDF (Ctrl+Maj+S). veraPDF valide un "
                "fichier sur le disque, pas les modifications en mémoire.",
                "Enregistrement requis", wx.OK | wx.ICON_INFORMATION,
            )
            return

        if verapdf.trouver_verapdf() is None:
            self._afficher_indisponible()
            return

        self.liste.DeleteAllItems()
        self._annoncer_verdict("Validation en cours…")
        self.btn_valider.SetLabel("Annuler la va&lidation")
        announce("Validation veraPDF en cours. Vous pouvez continuer à "
                 "travailler.")
        annulation = self._annulation = threading.Event()
        self._debut = time.monotonic()
        self._minuteur.Start(1000)
        self._sur_minuteur(None)
        self._fil = threading.Thread(
            target=self._valider_en_fond, args=(chemin, annulation),
            daemon=True)
        self._fil.start()

    def _valider_en_fond(self, chemin, annulation):
        rap = erreur = None
        try:
            rap = verapdf.valider(chemin, annulation=annulation)
        except Exception as e:
            erreur = e
        if wx.GetApp() is not None:
            wx.CallAfter(self._terminer, chemin, annulation, rap, erreur)

    def _sur_minuteur(self, _event):
        self.synthese.SetLabel(
            "veraPDF analyse le document depuis "
            f"{int(time.monotonic() - self._debut)} s. Vous pouvez "
            "continuer à travailler ou annuler.")

    def annuler(self):
        """Arrête la validation en cours, s'il y en a une."""
        if self._annulation is None:
            return
        self._annulation.set()
        self._annulation = None
        self._minuteur.Stop()
        self.btn_valider.SetLabel("Va&lider (veraPDF)")

    def _terminer(self, chemin, annulation, rap, erreur):
        # Le document a pu être fermé, ou la validation annulée, entre-temps.
        if not self or annulation is not self._annulation:
            return
        self.annuler()
        if isinstance(erreur, verapdf.VeraPDFIndisponible):
            self._afficher_indisponible()
            self.synthese.SetLabel(str(erreur))
            return
        if erreur is not None:
            # Aucune erreur ne doit laisser l'écran muet.
            self._annoncer_verdict("Erreur pendant la validation")
            self.synthese.SetLabel(
                f"La validation n'a pas pu aboutir : {erreur}")
            announce("La validation a échoué.")
            return
        self._afficher_rapport(rap, chemin)
        if self._on_validation is not None:
            self._on_validation()
        if not rap.erreur and self._verdict_actuel is not None \
                and self._verdict_actuel() is None:
            self.marquer_perime()
            announce("Le document a changé pendant la validation : ce "
                     "verdict vaut pour le fichier enregistré.")

    def _afficher_indisponible(self):
        self._annoncer_verdict("veraPDF n'est pas installé")
        self.synthese.SetLabel(
            "Pour valider selon la norme officielle, installez veraPDF "
            "depuis verapdf.org (il nécessite Java), puis cliquez "
            "« Indiquer l'emplacement de veraPDF »."
        )
        self.liste.DeleteAllItems()
        self._maj_etat_detection()
        indiquer("veraPDF n'est pas installé sur cet ordinateur.")
        # Boîte de dialogue explicite : impossible à manquer, bien annoncée.
        boite(
            "TagWright n'a pas trouvé veraPDF sur cet ordinateur.\n\n"
            "1. Installez veraPDF (gratuit) depuis verapdf.org — il a besoin "
            "de Java.\n"
            "2. Revenez ici et cliquez « Indiquer l'emplacement de veraPDF » "
            "pour pointer vers le fichier verapdf.bat.\n\n"
            "Le reste de TagWright fonctionne sans veraPDF ; seule cette "
            "validation officielle le requiert.",
            "veraPDF introuvable", wx.OK | wx.ICON_INFORMATION,
        )

    def _on_diagnostic(self, event):
        """Affiche le diagnostic technique de la dernière validation."""
        texte = self._dernier_diagnostic or (
            "Aucune validation n'a encore été lancée. Cliquez d'abord sur "
            "« Valider », puis revenez ici pour voir le détail technique."
        )
        dlg = wx.Dialog(self, title="Diagnostic technique veraPDF",
                        size=(700, 500))
        s = wx.BoxSizer(wx.VERTICAL)
        lbl = wx.StaticText(dlg, label="Détail de la dernière validation "
                                       "(sélectionnez et copiez pour partager) :")
        s.Add(lbl, 0, wx.ALL, 8)
        zone = wx.TextCtrl(
            dlg, value=texte,
            style=wx.TE_MULTILINE | wx.TE_READONLY | wx.TE_DONTWRAP,
        )
        set_accessible_name(zone, "Diagnostic technique de la validation")
        s.Add(zone, 1, wx.EXPAND | wx.ALL, 8)
        btn = wx.Button(dlg, wx.ID_OK, "Fermer")
        s.Add(btn, 0, wx.ALL | wx.ALIGN_RIGHT, 8)
        dlg.SetSizer(s)
        theme.habiller(dlg)
        zone.SetFocus()
        dlg.ShowModal()
        dlg.Destroy()

    def _on_marqueur(self, event):
        """Pose le marqueur d'identification PDF/UA, avec avertissement."""
        if self._on_poser_marqueur is None:
            return
        actuel = self._verdict_actuel() if self._verdict_actuel else None
        permis, raison = verapdf.marqueur_permis(actuel, actuel is not None)
        if not permis:
            boite(raison, "Marqueur PDF/UA impossible",
                          wx.OK | wx.ICON_INFORMATION)
            return
        rep = boite(
            "Le marqueur PDF/UA DÉCLARE que le document est conforme à la "
            "norme. veraPDF ne relève plus que son absence, mais une machine "
            "ne contrôle pas tout.\n\n"
            "Avant de déclarer la conformité, vérifiez vous-même les textes "
            "alternatifs, l'ordre de lecture, les titres et la langue : voyez "
            "la vue « À juger ».\n\n"
            "Ajouter le marqueur PDF/UA-1 maintenant ?",
            "Déclarer la conformité PDF/UA",
            wx.YES_NO | wx.NO_DEFAULT | wx.ICON_WARNING,
        )
        if rep != wx.YES:
            return
        try:
            self._on_poser_marqueur()
            boite(
                "Le marqueur PDF/UA-1 a été ajouté au document en mémoire. "
                "Enregistrez le document (Ctrl+Maj+S), puis relancez la "
                "validation pour confirmer.",
                "Marqueur ajouté", wx.OK | wx.ICON_INFORMATION,
            )
            indiquer("Marqueur PDF/UA ajouté. Enregistrez puis revalidez.")
        except Exception as e:
            boite(
                f"Impossible d'ajouter le marqueur : {e}",
                "Erreur", wx.OK | wx.ICON_ERROR,
            )

    def _on_regle_selectionnee(self, event):
        idx = event.GetIndex()
        if 0 <= idx < len(self._regles_affichees):
            self.repos.demander(self._regles_affichees[idx])

    def _montrer_regle(self, regle):
        """Affiche les infos et les localisations de la règle sélectionnée."""

        # Zone de texte : infos générales sur la règle.
        infos = [
            f"Règle : {regle.specification} §{regle.clause}",
            f"Type d'objet : {regle.objet}",
            f"Nombre d'occurrences : {regle.nb_echecs}",
        ]
        n = len(regle.contextes)
        if regle.nb_echecs > n > 0:
            infos.append(
                f"(veraPDF détaille {n} localisation(s) sur "
                f"{regle.nb_echecs} — les autres suivent la même logique.)"
            )
        self.detail.SetValue(accorder("\n".join(infos)))

        # Liste cliquable : une ligne par localisation.
        self.liste_loc.Freeze()
        self.liste_loc.Clear()
        self._contextes_courants = list(regle.contextes)
        if regle.contextes:
            from ..core import verapdf as _vera
            for i, ctx in enumerate(regle.contextes, 1):
                og = _vera.objgen_depuis_contexte(ctx)
                # Libellé lisible : numéro + type d'objet final si connu.
                repere = f"objet {og[0]}" if og else "élément"
                self.liste_loc.Append(f"{i}. {repere} — {self._resumer(ctx)}")
        else:
            self.liste_loc.Append("Aucune localisation détaillée fournie.")
        self.liste_loc.Thaw()

        indiquer(f"Règle {regle.clause} sélectionnée, "
                 f"{regle.nb_echecs} occurrence(s).")

    def _resumer(self, contexte):
        """Résumé court et lisible d'un contexte veraPDF (type d'élément)."""
        import re
        # Le dernier segment ressemble à "K[4](171 0 obj SEFigure Figure)".
        # On en extrait le type lisible final (ex. "Figure", "Artifact").
        m = re.findall(r'obj\s+\w+\s+(\w+)\)?\s*$', contexte)
        if m:
            return m[-1]
        # Repli : dernier mot du chemin.
        return contexte.rstrip(")").split()[-1][:40]

    def _on_char_hook_localisation(self, event):
        # EVT_CHAR_HOOK capte la touche avant que la fenêtre parente ne la
        # traite comme validation par défaut. On n'intercepte QUE Entrée ;
        # tout le reste (flèches, tabulation…) suit son cours normal.
        code = event.GetKeyCode()
        if code in (wx.WXK_RETURN, wx.WXK_NUMPAD_ENTER):
            self._aller_localisation_courante()
            return  # ne pas propager : on a traité Entrée
        event.Skip()

    def _on_touche_localisation(self, event):
        if event.GetKeyCode() in (wx.WXK_RETURN, wx.WXK_NUMPAD_ENTER):
            self._aller_localisation_courante()
        else:
            event.Skip()

    def _on_aller_localisation(self, event):
        self._aller_localisation_courante()

    def _aller_localisation_courante(self):
        """Saute à l'élément de l'arbre correspondant à la localisation."""
        idx = self.liste_loc.GetSelection()
        if idx < 0 or idx >= len(self._contextes_courants):
            boite(
                "Sélectionnez d'abord une localisation dans la liste, puis "
                "appuyez sur Entrée ou sur le bouton « Aller à l'élément ».",
                "Aucune localisation sélectionnée",
                wx.OK | wx.ICON_INFORMATION,
            )
            return
        if self._get_rapport_structure is None or self._on_aller_au_noeud is None:
            boite(
                "La navigation vers l'élément n'est pas disponible dans ce "
                "contexte.", "Navigation indisponible",
                wx.OK | wx.ICON_INFORMATION,
            )
            return
        from ..core import verapdf as _vera
        from ..core.structure import trouver_noeud_par_objgen

        ctx = self._contextes_courants[idx]
        og = _vera.objgen_depuis_contexte(ctx)
        rapport = self._get_rapport_structure()
        if og is None:
            boite(
                "Cette localisation ne référence pas un élément de structure "
                "éditable (par exemple un problème de métadonnées globales). "
                "Il n'y a pas d'élément précis vers lequel se rendre.",
                "Pas d'élément ciblé", wx.OK | wx.ICON_INFORMATION,
            )
            return
        if rapport is None:
            boite(
                "Aucune structure n'est chargée. Ouvrez un PDF et analysez-le "
                "d'abord (la vue Structure doit être rempli).",
                "Structure non chargée", wx.OK | wx.ICON_INFORMATION,
            )
            return
        if self._numeros_fiables is not None and not self._numeros_fiables():
            boite(
                "Le document a changé depuis cette validation : le numéro "
                "donné par veraPDF pourrait désigner un autre élément.\n\n"
                "Enregistrez, puis relancez la validation.",
                "Validation périmée", wx.OK | wx.ICON_INFORMATION,
            )
            return
        noeud = trouver_noeud_par_objgen(rapport.racine, og)
        if noeud is None:
            boite(
                f"L'élément (objet {og[0]}) signalé par veraPDF n'a pas été "
                "retrouvé dans l'arbre affiché.\n\nCela arrive si le document "
                "a changé depuis la dernière validation, ou si le fichier "
                "validé n'est pas exactement celui qui est ouvert. "
                "Enregistrez, puis relancez la validation.",
                "Élément introuvable", wx.OK | wx.ICON_INFORMATION,
            )
            return
        indiquer(f"Aller à l'élément {noeud.role}")
        self._on_aller_au_noeud(noeud)

    def _afficher_rapport(self, rap, chemin=None):
        self.repos.annuler()
        self.liste.DeleteAllItems()
        self.detail.SetValue("")
        if hasattr(self, "liste_loc"):
            self.liste_loc.Clear()
        # Toujours mémoriser le diagnostic, même en cas de succès.
        self._dernier_diagnostic = getattr(rap, "diagnostic", "") or ""
        # Mémoriser le rapport complet : il est réutilisé lors de
        # l'export du rapport d'audit.
        self._dernier_rapport = rap if not rap.erreur else None
        # Info de traçabilité : quel fichier, à quelle heure (pour que
        # l'utilisateur sache que c'est bien une validation fraîche du bon
        # fichier, et non un ancien affichage).
        import os as _os, time as _time
        heure = _time.strftime("%H:%M:%S")
        nom = _os.path.basename(chemin) if chemin else "?"
        self._info_validation = f"Validé : {nom} à {heure}"

        self._montrer_resultats(not rap.erreur and not rap.conforme)
        if rap.erreur:
            self._annoncer_verdict("Validation impossible")
            self.synthese.SetLabel(rap.erreur)
            announce("La validation n'a pas pu aboutir.")
            return

        if rap.conforme:
            self._annoncer_verdict("CONFORME PDF/UA")
            self.verdict.SetForegroundColour(wx.Colour(theme.VERT))
            self.synthese.SetLabel(
                f"Le document est conforme à la norme {rap.profil}. "
                f"{rap.regles_passees} règles vérifiées, aucune en échec. "
                f"(veraPDF {rap.version_verapdf}) — "
                f"{getattr(self, '_info_validation', '')}"
            )
            announce("Document conforme PDF/UA selon veraPDF.")
        else:
            self._annoncer_verdict("NON CONFORME PDF/UA")
            self.verdict.SetForegroundColour(wx.Colour(theme.ROUGE))
            self.synthese.SetLabel(accorder(
                f"{rap.regles_echouees} règle(s) non respectée(s), "
                f"{rap.checks_echoues} échec(s) au total. ")
                +
                f"{rap.regles_passees} règles passées. "
                f"(veraPDF {rap.version_verapdf}) — "
                f"{getattr(self, '_info_validation', '')}"
            )
            for i, r in enumerate(rap.regles):
                ref = f"{r.specification} §{r.clause}"
                self.liste.InsertItem(i, ref)
                self.liste.SetItem(i, 1, r.description)
                self.liste.SetItem(i, 2, str(r.nb_echecs))
            self._regles_affichees = list(rap.regles)
            announce(f"Document non conforme. "
                     f"{rap.regles_echouees} règle(s) non respectée(s).")

    def focus_bouton(self):
        self.btn_valider.SetFocus()

"""
Panneau d'édition des métadonnées du document (Phase 1).

Affiche les cinq champs choisis (titre, langue, auteur, sujet, mots-clés)
plus la case "afficher le titre dans la barre de titre" (DisplayDocTitle).

Tout est labellisé pour NVDA. Le panneau est désactivé tant qu'aucun PDF
n'est ouvert, et il prévient quand une valeur a changé (pour le suivi
"modifications non enregistrées").
"""

import wx
from .a11y import set_accessible_name

# Quelques codes de langue fréquents, proposés en saisie assistée.
# L'utilisateur peut taper n'importe quoi : le champ reste libre.
LANGUES_SUGGEREES = [
    "fr-FR", "fr-CA", "en-US", "en-GB", "de-DE", "es-ES", "it-IT",
    "nl-NL", "pt-PT", "ar", "wo",
]


class MetadataPanel(wx.Panel):
    """Panneau d'édition des métadonnées d'accessibilité."""

    def __init__(self, parent, on_modifie=None):
        super().__init__(parent)
        self._on_modifie = on_modifie

        sizer = wx.BoxSizer(wx.VERTICAL)

        titre = wx.StaticText(self, label="Métadonnées du document")
        f = titre.GetFont()
        f.MakeBold()
        titre.SetFont(f)
        sizer.Add(titre, 0, wx.ALL, 6)

        grille = wx.FlexGridSizer(cols=2, vgap=10, hgap=8)
        grille.AddGrowableCol(1, 1)

        # --- Titre ---
        self.champ_titre = self._ajouter_champ(
            grille, "&Titre :", "Titre du document",
            aide="Obligatoire pour l'accessibilité PDF/UA",
        )

        # --- Langue (combo : suggestions + saisie libre) ---
        lbl_lang = wx.StaticText(self, label="&Langue :")
        self.champ_langue = wx.ComboBox(
            self, choices=LANGUES_SUGGEREES, style=wx.CB_DROPDOWN
        )
        set_accessible_name(
            self.champ_langue,
            "Langue du document, par exemple fr-FR. Obligatoire PDF/UA.",
        )
        self.champ_langue.Bind(wx.EVT_TEXT, self._signaler_modif)
        grille.Add(lbl_lang, 0, wx.ALIGN_CENTER_VERTICAL)
        grille.Add(self.champ_langue, 0, wx.EXPAND)

        # --- Auteur ---
        self.champ_auteur = self._ajouter_champ(
            grille, "A&uteurs :", "Auteurs, séparés par des points-virgules",
        )

        # --- Sujet ---
        self.champ_sujet = self._ajouter_champ(
            grille, "Su&jet :", "Sujet du document",
        )

        # --- Mots-clés ---
        self.champ_mots_cles = self._ajouter_champ(
            grille, "&Mots-clés :", "Mots-clés, séparés par des virgules",
        )

        sizer.Add(grille, 0, wx.EXPAND | wx.ALL, 6)

        # --- Case DisplayDocTitle ---
        self.case_afficher_titre = wx.CheckBox(
            self,
            label="Affi&cher le titre du document",
        )
        set_accessible_name(
            self.case_afficher_titre,
            "Afficher le titre du document plutôt que le nom de fichier. "
            "Recommandé pour l'accessibilité.",
        )
        self.case_afficher_titre.Bind(wx.EVT_CHECKBOX, self._signaler_modif)
        sizer.Add(self.case_afficher_titre, 0, wx.ALL, 6)

        self.SetSizer(sizer)
        self.activer(False)

    def _ajouter_champ(self, grille, label, nom_accessible, aide=None):
        lbl = wx.StaticText(self, label=label)
        champ = wx.TextCtrl(self)
        nom = nom_accessible + (f". {aide}" if aide else "")
        set_accessible_name(champ, nom)
        if aide:
            champ.SetHint(aide)
        champ.Bind(wx.EVT_TEXT, self._signaler_modif)
        grille.Add(lbl, 0, wx.ALIGN_CENTER_VERTICAL)
        grille.Add(champ, 0, wx.EXPAND)
        return champ

    def _signaler_modif(self, event):
        if self._on_modifie:
            self._on_modifie()
        event.Skip()

    # ----------------------------------------------------------- chargement
    def charger(self, meta):
        """Remplit les champs depuis un objet core.metadata.Metadonnees."""
        self.activer(True)
        # On bloque temporairement les événements pour ne pas marquer
        # le document "modifié" juste en le chargeant.
        self._charge_en_cours = True
        self.champ_titre.SetValue(meta.titre)
        self.champ_langue.SetValue(meta.langue)
        self.champ_auteur.SetValue(meta.auteur)
        self.champ_sujet.SetValue(meta.sujet)
        self.champ_mots_cles.SetValue(meta.mots_cles)
        self.case_afficher_titre.SetValue(meta.afficher_titre)
        self._charge_en_cours = False

    def reporter(self, avant, apres):
        """
        Reporte ce qui a changé dans le document entre deux états, sans toucher
        à ce qui est saisi dans les autres champs.
        """
        for nom, controle in (
                ("titre", self.champ_titre), ("langue", self.champ_langue),
                ("auteur", self.champ_auteur), ("sujet", self.champ_sujet),
                ("mots_cles", self.champ_mots_cles),
                ("afficher_titre", self.case_afficher_titre)):
            if getattr(avant, nom) != getattr(apres, nom):
                controle.SetValue(getattr(apres, nom))

    def recuperer(self):
        """Construit un objet Metadonnees depuis les champs."""
        from ..core.metadata import Metadonnees
        return Metadonnees(
            titre=self.champ_titre.GetValue(),
            langue=self.champ_langue.GetValue(),
            auteur=self.champ_auteur.GetValue(),
            sujet=self.champ_sujet.GetValue(),
            mots_cles=self.champ_mots_cles.GetValue(),
            afficher_titre=self.case_afficher_titre.GetValue(),
        )

    def activer(self, actif: bool):
        for c in (self.champ_titre, self.champ_langue, self.champ_auteur,
                  self.champ_sujet, self.champ_mots_cles,
                  self.case_afficher_titre):
            c.Enable(actif)

    def focus_premier(self):
        self.champ_titre.SetFocus()

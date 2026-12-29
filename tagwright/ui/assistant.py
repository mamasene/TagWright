"""
L'assistant Gemini, côté interface : réglages, accord, proposition.

Il ne fait que remplir un champ. Appliquer reste un geste de l'auditeur.
"""

import wx

from ..core import coffre, contenu, gemini, reglages
from . import theme
from .a11y import announce, boite, set_accessible_name
from .attente import executer_avec_attente

PAGE_CLES = "https://aistudio.google.com/apikey"
_EXPLICATION = (
    "Gemini, de Google, peut proposer le texte alternatif d'une image. Vous le "
    "relisez toujours avant de l'appliquer.\n\n"
    "À chaque demande, TagWright envoie à Google l'image choisie, et le texte "
    "voisin si vous l'acceptez. Rien d'autre ne part.\n\n"
    "Pour des documents de clients, utilisez une clé dont la facturation est "
    "active. Avec une clé gratuite, Google peut relire les images et s'en "
    "servir pour améliorer ses produits. En Europe, les conditions de Google "
    "demandent une clé payante.")


def modele() -> str:
    return reglages.lire("gemini_modele", "") or gemini.MODELES[0]


def joindre_le_texte() -> bool:
    return bool(reglages.lire("gemini_contexte", True))


class GeminiDialog(wx.Dialog):
    """Enregistrer sa clé et choisir le modèle."""

    def __init__(self, parent):
        super().__init__(parent, title="Assistant Gemini", size=(660, 500),
                         style=wx.DEFAULT_DIALOG_STYLE | wx.RESIZE_BORDER)
        s = wx.BoxSizer(wx.VERTICAL)
        texte = wx.StaticText(self, label=_EXPLICATION)
        texte.Wrap(self.FromDIP(610))
        s.Add(texte, 0, wx.ALL, 10)

        presente = bool(gemini.cle())
        libelle = "&Nouvelle clé (une clé est déjà enregistrée) :" \
            if presente else "&Clé API Gemini :"
        s.Add(wx.StaticText(self, label=libelle), 0, wx.LEFT, 10)
        self.cle = wx.TextCtrl(self, style=wx.TE_PASSWORD)
        set_accessible_name(self.cle, libelle.replace("&", "").rstrip(" :"))
        s.Add(self.cle, 0, wx.EXPAND | wx.ALL, 10)

        s.Add(wx.StaticText(self, label="&Modèle :"), 0, wx.LEFT, 10)
        self.modele = wx.ComboBox(self, value=modele(),
                                  choices=list(gemini.MODELES),
                                  style=wx.CB_DROPDOWN)
        set_accessible_name(self.modele, "Modèle")
        s.Add(self.modele, 0, wx.EXPAND | wx.ALL, 10)

        self.contexte = wx.CheckBox(
            self, label="&Joindre le texte voisin, pour une meilleure "
                        "description")
        self.contexte.SetValue(joindre_le_texte())
        s.Add(self.contexte, 0, wx.ALL, 10)

        autres = wx.WrapSizer(wx.HORIZONTAL)
        obtenir = wx.Button(self, label="&Obtenir une clé chez Google…")
        obtenir.Bind(wx.EVT_BUTTON,
                     lambda _e: wx.LaunchDefaultBrowser(PAGE_CLES))
        autres.Add(obtenir, 0, wx.RIGHT | wx.BOTTOM, 8)
        self.b_effacer = wx.Button(self, label="&Effacer la clé enregistrée")
        self.b_effacer.Bind(wx.EVT_BUTTON, self._effacer)
        self.b_effacer.Show(presente)
        autres.Add(self.b_effacer, 0, wx.RIGHT | wx.BOTTOM, 8)
        s.Add(autres, 0, wx.EXPAND | wx.LEFT | wx.RIGHT, 10)
        s.AddStretchSpacer()

        bas = wx.StdDialogButtonSizer()
        ok = wx.Button(self, wx.ID_OK, "Enregistrer")
        ok.Bind(wx.EVT_BUTTON, self._enregistrer)
        bas.AddButton(ok)
        bas.AddButton(wx.Button(self, wx.ID_CANCEL, "Annuler"))
        bas.Realize()
        s.Add(bas, 0, wx.ALL | wx.ALIGN_RIGHT, 10)
        self.SetSizer(s)
        theme.habiller(self)
        self.cle.SetFocus()

    def _enregistrer(self, _event):
        nouvelle, choisi = self.cle.GetValue().strip(), self.modele.GetValue()
        secret = nouvelle or gemini.cle()
        try:
            if secret:
                executer_avec_attente(
                    self, "Vérification de la clé auprès de Google…",
                    lambda: gemini.verifier(secret, choisi))
            if nouvelle:
                coffre.ecrire(gemini.NOM_CLE, nouvelle)
        except (gemini.GeminiError, coffre.CoffreError) as e:
            boite(str(e), "Clé non enregistrée", wx.OK | wx.ICON_WARNING, self)
            self.cle.SetFocus()
            return
        reglages.ecrire("gemini_modele", choisi.strip())
        reglages.ecrire("gemini_contexte", self.contexte.GetValue())
        self.EndModal(wx.ID_OK)

    def _effacer(self, _event):
        if boite("Effacer la clé Gemini enregistrée sur cet ordinateur ?",
                 "Effacer la clé", wx.YES_NO | wx.NO_DEFAULT
                 | wx.ICON_QUESTION, self) != wx.YES:
            return
        try:
            coffre.effacer(gemini.NOM_CLE)
        except coffre.CoffreError as e:
            boite(str(e), "Clé non effacée", wx.OK | wx.ICON_WARNING, self)
            return
        self.EndModal(wx.ID_CANCEL)
        announce("Clé Gemini effacée.")


class Assistant:

    def __init__(self, fenetre):
        self.f = fenetre
        self._accordes: set = set()         # documents, pour cette session

    def regler(self) -> bool:
        with GeminiDialog(self.f) as dlg:
            enregistre = dlg.ShowModal() == wx.ID_OK
        if enregistre:
            announce("Assistant Gemini prêt." if gemini.cle()
                     else "Réglages enregistrés. Il manque encore la clé.")
        return enregistre and bool(gemini.cle())

    def _accord(self) -> bool:
        chemin = self.f.doc.chemin
        if chemin in self._accordes:
            return True
        quoi = "l'image choisie et quelques phrases autour d'elle" \
            if joindre_le_texte() else "l'image choisie, sans texte"
        if boite(f"À chaque demande, TagWright enverra à Google {quoi}.\n\n"
                 "Avez-vous le droit d'envoyer des images de ce document, et "
                 "voulez-vous continuer ?", "Envoyer à Google",
                 wx.YES_NO | wx.NO_DEFAULT | wx.ICON_QUESTION,
                 self.f) != wx.YES:
            return False
        self._accordes.add(chemin)
        return True

    def proposer(self, noeud):
        """Un texte à relire, ou None si rien n'a été obtenu."""
        f = self.f
        if noeud is None or noeud._obj is None:
            announce("Choisissez d'abord une image.")
            return None
        if not gemini.cle() and not self.regler():
            return None
        if not self._accord():
            return None
        page, zone = f.corrections.localiser(noeud)
        if zone is None:
            boite("L'image n'a pas été trouvée dans la page.",
                  "Assistant Gemini", wx.OK | wx.ICON_INFORMATION, f)
            return None
        pdf = f.doc._pdf
        cadre = contenu.cadre_visible(pdf.pages[page])
        donnees = contenu.octets(pdf)
        autour = gemini.texte_autour(f._rapport.racine, noeud) \
            if joindre_le_texte() else ""
        langue = f.doc.lire_metadonnees().langue
        try:
            return executer_avec_attente(
                f, "Gemini regarde l'image…", lambda: gemini.decrire(
                    gemini.image_de(donnees, page, zone, cadre),
                    gemini.cle(), modele(), langue, autour))
        except gemini.GeminiError as e:
            boite(str(e), "Assistant Gemini", wx.OK | wx.ICON_WARNING, f)
        return None


def remplir(champ, texte):
    """Met la proposition dans un champ et la fait relire."""
    champ.SetValue(texte)
    champ.SetFocus()
    champ.SetInsertionPoint(0)
    wx.CallAfter(announce, "Proposition de Gemini, à relire : " + texte)

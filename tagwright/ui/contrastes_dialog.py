"""
Les couleurs du document et leur contraste, avec un évaluateur.

L'évaluateur sert aussi seul, sans document : on saisit deux couleurs, le
résultat se lit dans le champ suivant.
"""

import wx
from wx.lib.scrolledpanel import ScrolledPanel

from ..core import contraste
from ..core.emplacement import nommer_couleur
from ..core.mots import accorder
from . import theme
from .a11y import announce, set_accessible_name
from .repos import Repos


def decrire_couleur(couleur) -> str:
    """« #767676, gris clair »"""
    nom = nommer_couleur(tuple(v / 255 for v in couleur))
    return contraste.en_hexa(couleur) + (f", {nom}" if nom else "")


def juger(valeur) -> list:
    """Les quatre verdicts WCAG d'un contraste."""
    return [f"{nom} : {'suffisant' if valeur >= seuil else 'INSUFFISANT'} "
            f"(minimum {seuil:g})".replace(".", ",")
            for nom, seuil in (
                ("Texte courant", contraste.NORMAL),
                ("Grand texte, 18 points ou 14 en gras", contraste.GRAND),
                ("Niveau renforcé AAA, texte courant",
                 contraste.NORMAL_AAA),
                ("Niveau renforcé AAA, grand texte",
                 contraste.GRAND_AAA))]


class ContrastesPanel(ScrolledPanel):
    """Les associations de couleurs du document, puis l'évaluateur."""

    def __init__(self, parent, sur_aller=None):
        super().__init__(parent)
        self._seuil = contraste.NORMAL
        self._paires = []
        s = wx.BoxSizer(wx.VERTICAL)
        self._construire_liste(s, sur_aller)
        self._construire_evaluateur(s)
        self.SetSizer(s)
        theme.defiler(self)
        self.charger(())

    def charger(self, mesures):
        self._paires = contraste.paires([m for m in mesures if m.lisible])
        mauvais = sum(not p.pire.suffisant for p in self._paires)
        nb = len(self._paires)
        self.titre.SetLabel(accorder(
            f"{mauvais} contraste(s) insuffisant(s) sur {nb}" if mauvais
            else "Tous les contrastes suffisent"))
        self.liste.DeleteAllItems()
        for i, p in enumerate(self._paires):
            m = p.pire
            self.liste.InsertItem(
                i, "Suffisant" if m.suffisant else "Insuffisant",
                theme.SANS if m.suffisant else theme.GRAVE)
            for colonne, valeur in enumerate((
                    contraste.en_francais(m.contraste),
                    decrire_couleur(m.couleur),
                    decrire_couleur(m.fond)
                    + ("" if m.uni else " (fond varié)"),
                    f"{p.ou}, {p.style}"), start=1):
                self.liste.SetItem(i, colonne, valeur)
        for c in self._de_la_liste:
            c.Show(bool(self._paires))
        if self._paires:
            self.liste.Select(0)
            self.liste.Focus(0)
            self._montrer(self._paires[0])
        else:
            self.texte.SetValue("#000000")
            self.fond.SetValue("#FFFFFF")
        self.Layout()

    def focus_premier(self):
        (self.liste if self._paires else self.texte).SetFocus()

    def choisie(self):
        """La Mesure de la ligne choisie."""
        return self._paires[max(self.liste.GetFirstSelected(), 0)].pire \
            if self._paires else None

    # ------------------------------------------------------ construction
    def _construire_liste(self, s, sur_aller):
        self.titre = theme.titre(self, taille=1.5)
        s.Add(self.titre, 0, wx.EXPAND | wx.LEFT | wx.RIGHT, 8)
        portee = wx.StaticText(self, label=(
            "Mesuré sur le texte des pages, pas sur celui des images ni des "
            "champs."))
        s.Add(portee, 0, wx.ALL, 8)
        etiquette = wx.StaticText(self, label=(
            "Ass&ociations, de la moins à la plus contrastée :"))
        s.Add(etiquette, 0, wx.LEFT, 8)
        self.liste = wx.ListCtrl(self, style=wx.LC_REPORT | wx.LC_SINGLE_SEL)
        set_accessible_name(self.liste, "Associations de couleurs")
        for i, (nom, largeur) in enumerate((
                ("Verdict", 110), ("Contraste", 100), ("Texte", 160),
                ("Fond", 160), ("Où", 280))):
            self.liste.InsertColumn(i, nom, width=self.FromDIP(largeur))
        theme.rangees(self.liste)
        theme.etirer(self.liste, 4)
        self.repos = Repos(self.liste, self._montrer)
        self.liste.Bind(wx.EVT_LIST_ITEM_SELECTED, self._sur_selection)
        s.Add(self.liste, 2, wx.EXPAND | wx.ALL, 10)
        exemples = wx.StaticText(self, label=(
            "Exe&mples de textes concernés :"))
        s.Add(exemples, 0, wx.LEFT, 8)
        self.exemples = wx.TextCtrl(
            self, style=wx.TE_MULTILINE | wx.TE_READONLY)
        set_accessible_name(self.exemples, "Exemples de textes concernés")
        self.liste.SetMinSize(self.FromDIP(wx.Size(-1, 96)))
        self.exemples.SetMinSize(self.FromDIP(wx.Size(-1, 48)))
        ligne = wx.BoxSizer(wx.HORIZONTAL)
        ligne.Add(self.exemples, 1, wx.EXPAND | wx.RIGHT, 8)
        self.b_aller = wx.Button(self, label="Aller à ce te&xte")
        ligne.Add(self.b_aller, 0)
        s.Add(ligne, 1, wx.EXPAND | wx.ALL, 8)
        if sur_aller is not None:
            self.b_aller.Bind(wx.EVT_BUTTON,
                              lambda _e: sur_aller(self.choisie()))
            self.liste.Bind(wx.EVT_LIST_ITEM_ACTIVATED,
                            lambda _e: sur_aller(self.choisie()))
        self._de_la_liste = (self.titre, portee, etiquette, self.liste, exemples,
                             self.exemples, self.b_aller)

    def _construire_evaluateur(self, s):
        s.Add(theme.soustitre(self, "Essayer deux couleurs"), 0,
              wx.EXPAND | wx.LEFT | wx.TOP, 8)
        ligne = wx.WrapSizer(wx.HORIZONTAL)
        self.texte = self._champ(ligne, "Couleur du &texte :",
                                 "Couleur du texte, par exemple #767676")
        self.fond = self._champ(ligne, "Couleur du fo&nd :",
                                "Couleur du fond, par exemple #FFFFFF")
        self.proposer = wx.Button(self, label="&Proposer un texte plus "
                                              "contrasté")
        self.proposer.Bind(wx.EVT_BUTTON, self._sur_proposer)
        ligne.Add(self.proposer, 0, wx.ALIGN_CENTER_VERTICAL)
        s.Add(ligne, 0, wx.EXPAND | wx.ALL, 10)

        ligne = wx.BoxSizer(wx.HORIZONTAL)
        colonne = wx.BoxSizer(wx.VERTICAL)
        colonne.Add(wx.StaticText(self, label="&Résultat :"), 0)
        self.resultat = wx.TextCtrl(
            self, style=wx.TE_MULTILINE | wx.TE_READONLY, size=(-1, 92))
        set_accessible_name(self.resultat, "Résultat")
        colonne.Add(self.resultat, 1, wx.EXPAND)
        ligne.Add(colonne, 2, wx.EXPAND | wx.RIGHT, 10)
        self.echantillon = _Echantillon(self)
        ligne.Add(self.echantillon, 1, wx.EXPAND)
        s.Add(ligne, 0, wx.EXPAND | wx.ALL, 10)
        for champ in (self.texte, self.fond):
            champ.Bind(wx.EVT_TEXT, self._sur_couleur)

    def _champ(self, ligne, etiquette, nom):
        ligne.Add(wx.StaticText(self, label=etiquette), 0,
                  wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, 6)
        champ = wx.TextCtrl(self, size=(100, -1))
        set_accessible_name(champ, nom)
        ligne.Add(champ, 0, wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, 14)
        return champ

    # ------------------------------------------------------------ actions
    def _sur_selection(self, event):
        if event.GetIndex() < len(self._paires):
            self.repos.demander(self._paires[event.GetIndex()])

    def _montrer(self, paire):
        self.repos.annuler()
        m = paire.pire
        self._seuil = m.seuil
        vus = dict.fromkeys(f"Page {x.page + 1} : {x.texte}"
                            for x in paire.mesures)
        lignes = list(vus)[:50]
        if len(vus) > 50:
            lignes.append(f"… et {len(vus) - 50} autre(s).")
        self.exemples.SetValue("\n".join(lignes))
        self.texte.SetValue(contraste.en_hexa(m.couleur))
        self.fond.SetValue(contraste.en_hexa(m.fond))

    def _couleurs(self):
        return (contraste.lire_hexa(self.texte.GetValue()),
                contraste.lire_hexa(self.fond.GetValue()))

    def _sur_couleur(self, event):
        event.Skip()
        texte, fond = self._couleurs()
        self.proposer.Enable(texte is not None and fond is not None)
        if texte is None or fond is None:
            self.resultat.SetValue(
                "Écrivez chaque couleur avec six chiffres hexadécimaux, par "
                "exemple #1A5FB4.")
            return
        valeur = contraste.rapport(texte, fond)
        self.resultat.SetValue("\n".join(
            [f"Contraste : {contraste.en_francais(valeur)}"]
            + juger(valeur)))
        self.echantillon.montrer(texte, fond)

    def _sur_proposer(self, _event):
        texte, fond = self._couleurs()
        if texte is None or fond is None:
            return
        trouvee = contraste.proposer(texte, fond, self._seuil)
        if trouvee == texte:
            announce("Ce contraste suffit déjà.")
        elif trouvee is not None:
            self.texte.SetValue(contraste.en_hexa(trouvee))
            announce(f"Texte : {decrire_couleur(trouvee)}. Contraste : "
                     + contraste.en_francais(contraste.rapport(trouvee, fond)))


class ContrastesDialog(wx.Dialog):
    """Le même panneau, ouvert depuis un problème ou sans document."""

    def __init__(self, parent, mesures=None):
        super().__init__(
            parent, title="Contrastes des couleurs", size=(900, 720),
            style=wx.DEFAULT_DIALOG_STYLE | wx.RESIZE_BORDER)
        self.choisie = None         # la Mesure à montrer dans l'arbre
        s = wx.BoxSizer(wx.VERTICAL)
        self.panneau = ContrastesPanel(self, self._sur_aller)
        self.panneau.charger(mesures or ())
        s.Add(self.panneau, 1, wx.EXPAND | wx.ALL, 4)
        s.Add(wx.Button(self, wx.ID_CANCEL, "Fermer"), 0,
              wx.ALL | wx.ALIGN_RIGHT, 10)
        self.SetSizer(s)
        theme.habiller(self)
        self.panneau.focus_premier()

    def _sur_aller(self, mesure):
        self.choisie = mesure
        self.EndModal(wx.ID_OK)


class _Echantillon(wx.Panel):
    """Aperçu pour les personnes voyantes ; tout est dit dans le résultat."""

    def __init__(self, parent):
        super().__init__(parent, style=wx.BORDER_SIMPLE)
        self.SetBackgroundStyle(wx.BG_STYLE_PAINT)
        self._couleurs = (0, 0, 0), (255, 255, 255)
        self.Bind(wx.EVT_PAINT, self._peindre)
        self.DisableFocusFromKeyboard()

    def montrer(self, texte, fond):
        self._couleurs = texte, fond
        self.Refresh()

    def _peindre(self, _event):
        dc = wx.AutoBufferedPaintDC(self)
        texte, fond = self._couleurs
        dc.SetBackground(wx.Brush(wx.Colour(*fond)))
        dc.Clear()
        dc.SetTextForeground(wx.Colour(*texte))
        y = 12
        for taille, mots in ((18, "Grand texte"), (11, "Texte courant")):
            police = self.GetFont()
            police.SetPointSize(taille)
            dc.SetFont(police)
            dc.DrawText(mots, 14, y)
            y += dc.GetCharHeight() + 8

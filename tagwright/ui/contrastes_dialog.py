"""
Les couleurs du document et leur contraste, avec un évaluateur.

L'évaluateur sert aussi seul, sans document : on saisit deux couleurs, le
résultat se lit dans le champ suivant.
"""

import wx

from ..core import contraste
from ..core.emplacement import nommer_couleur
from .a11y import announce, set_accessible_name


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


class ContrastesDialog(wx.Dialog):

    def __init__(self, parent, mesures=None):
        super().__init__(
            parent, title="Contrastes des couleurs", size=(860, 680),
            style=wx.DEFAULT_DIALOG_STYLE | wx.RESIZE_BORDER)
        self.choisie = None         # la Mesure à montrer dans l'arbre
        self._seuil = contraste.NORMAL
        self._paires = contraste.paires(
            [m for m in mesures or () if m.lisible])
        s = wx.BoxSizer(wx.VERTICAL)
        self.liste = None
        if self._paires:
            self._construire_liste(s)
        self._construire_evaluateur(s)

        bas = wx.StdDialogButtonSizer()
        if self._paires:
            aller = wx.Button(self, wx.ID_OK, "&Aller à ce texte")
            aller.Bind(wx.EVT_BUTTON, self._sur_aller)
            bas.AddButton(aller)
        bas.AddButton(wx.Button(self, wx.ID_CANCEL, "Fermer"))
        bas.Realize()
        s.Add(bas, 0, wx.ALL | wx.ALIGN_RIGHT, 10)
        self.SetSizer(s)

        if self.liste is not None:
            self.liste.Select(0)
            self.liste.Focus(0)
            self.liste.SetFocus()
        else:
            self.texte.SetValue("#000000")
            self.fond.SetValue("#FFFFFF")
            self.texte.SetFocus()

    # ------------------------------------------------------ construction
    def _construire_liste(self, s):
        mauvais = sum(not p.pire.suffisant for p in self._paires)
        intro = wx.StaticText(self, label=(
            f"{len(self._paires)} association(s) de couleurs dans ce "
            f"document, dont {mauvais} au contraste insuffisant. Mesuré sur "
            "le texte des pages, pas sur celui des images ni des champs."))
        intro.Wrap(820)
        s.Add(intro, 0, wx.ALL, 10)
        s.Add(wx.StaticText(self, label="Asso&ciations, de la moins à la "
                                        "plus contrastée :"), 0, wx.LEFT, 10)
        self.liste = wx.ListCtrl(self, style=wx.LC_REPORT | wx.LC_SINGLE_SEL)
        set_accessible_name(self.liste, "Associations de couleurs")
        for i, (nom, largeur) in enumerate((
                ("Verdict", 100), ("Contraste", 100), ("Texte", 160),
                ("Fond", 160), ("Où", 280))):
            self.liste.InsertColumn(i, nom, width=largeur)
        for i, p in enumerate(self._paires):
            m = p.pire
            self.liste.InsertItem(
                i, "Suffisant" if m.suffisant else "Insuffisant")
            for colonne, valeur in enumerate((
                    contraste.en_francais(m.contraste),
                    decrire_couleur(m.couleur),
                    decrire_couleur(m.fond)
                    + ("" if m.uni else " (fond varié)"),
                    f"{p.ou}, {p.style}"), start=1):
                self.liste.SetItem(i, colonne, valeur)
        self.liste.Bind(wx.EVT_LIST_ITEM_SELECTED, self._sur_selection)
        s.Add(self.liste, 2, wx.EXPAND | wx.ALL, 10)
        s.Add(wx.StaticText(self, label="Exe&mples de textes concernés :"),
              0, wx.LEFT, 10)
        self.exemples = wx.TextCtrl(
            self, style=wx.TE_MULTILINE | wx.TE_READONLY)
        set_accessible_name(self.exemples, "Exemples de textes concernés")
        s.Add(self.exemples, 1, wx.EXPAND | wx.ALL, 10)

    def _construire_evaluateur(self, s):
        titre = wx.StaticText(self, label="Essayer deux couleurs")
        police = titre.GetFont()
        police.MakeBold()
        titre.SetFont(police)
        s.Add(titre, 0, wx.LEFT | wx.TOP, 10)
        ligne = wx.BoxSizer(wx.HORIZONTAL)
        self.texte = self._champ(ligne, "Couleur du &texte :",
                                 "Couleur du texte, par exemple #767676")
        self.fond = self._champ(ligne, "Couleur du f&ond :",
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
            self, style=wx.TE_MULTILINE | wx.TE_READONLY, size=(-1, 110))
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
        paire = self._paires[event.GetIndex()]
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

    def _sur_aller(self, _event):
        self.choisie = self._paires[
            max(self.liste.GetFirstSelected(), 0)].pire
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

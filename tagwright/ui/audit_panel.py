"""
Vue « À juger ». Une liste, et deux contenus au choix :
  - les critères que seul l'auditeur peut juger ;
  - tous les contrôles, y compris ce qui est conforme ou non testé.

Sous la liste, la question choisie et les verdicts. Entrée va aux verdicts ; en
donner un l'enregistre et passe au critère suivant ; Échap revient à la liste.
"""

import wx

from ..core import grille, reglages
from ..core.mots import accorder
from ..core.validations import CONFORME, NON_APPLICABLE, NON_CONFORME
from . import theme
from .a11y import announce, indiquer, set_accessible_name, touche_repetee
from .repos import Repos

CRITERES, TOUT = range(2)
VERDICTS = ((CONFORME, "C&onforme"), (NON_CONFORME, "&Non conforme"),
            (NON_APPLICABLE, "Non applica&ble"))


class AuditPanel(wx.Panel):

    def __init__(self, parent, on_juger=None):
        super().__init__(parent)
        self._on_juger = on_juger
        self._criteres = []
        self._resultats = []
        self._entrees = []        # objets affichés, dans l'ordre des lignes

        s = wx.BoxSizer(wx.VERTICAL)
        self.resume = theme.titre(self, taille=1.5)
        s.Add(self.resume, 0, wx.EXPAND | wx.LEFT | wx.RIGHT, 8)
        self.couverture = wx.StaticText(self, label="", style=(
            wx.ST_NO_AUTORESIZE | wx.ST_ELLIPSIZE_END))
        s.Add(self.couverture, 0, wx.EXPAND | wx.LEFT | wx.RIGHT | wx.TOP, 8)

        ligne = wx.BoxSizer(wx.HORIZONTAL)
        ligne.Add(wx.StaticText(self, label="Affic&her :"), 0,
                  wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, 6)
        self.vue = wx.Choice(self, choices=["", ""])
        set_accessible_name(self.vue, "Afficher")
        self.vue.Bind(wx.EVT_CHOICE, lambda _e: self._remplir())
        ligne.Add(self.vue, 1)
        s.Add(ligne, 0, wx.EXPAND | wx.ALL, 8)

        s.Add(wx.StaticText(self, label="Critères, Entrée pour juger :"), 0,
              wx.LEFT, 8)
        self.liste = wx.ListCtrl(self, style=wx.LC_REPORT | wx.LC_SINGLE_SEL)
        for i, (titre, largeur) in enumerate((
                ("État", 120), ("Critère", 300), ("Thème", 170),
                ("Référence", 160))):
            self.liste.InsertColumn(i, titre, width=self.FromDIP(largeur))
        theme.rangees(self.liste)
        theme.etirer(self.liste, 1)
        set_accessible_name(self.liste, "Critères, Entrée pour juger")
        s.Add(self.liste, 1, wx.EXPAND | wx.ALL, 8)

        self._construire_droite()
        s.Add(self.droite, 0, wx.EXPAND)
        self.SetSizer(s)
        theme.au_plus_juste(self.droite, self.liste)

        self.repos = Repos(self.liste, self._montrer_detail)
        self.liste.Bind(wx.EVT_LIST_ITEM_SELECTED, self._sur_selection)
        self.liste.Bind(wx.EVT_LIST_ITEM_ACTIVATED, lambda _e: self.focus_verdict())
        self.Bind(wx.EVT_CHAR_HOOK, self._sur_touche)
        self.Bind(wx.EVT_SIZE, self._sur_taille)
        self._titrer_vues()
        self.vue.SetSelection(CRITERES)
        self._montrer_detail(None)

    def _construire_droite(self):
        """La question choisie, le commentaire et les verdicts."""
        self.droite = p = wx.Panel(self)
        s = wx.BoxSizer(wx.VERTICAL)
        s.Add(wx.StaticText(p, label="Déta&il :"), 0, wx.LEFT, 8)
        self.detail = wx.TextCtrl(
            p, style=wx.TE_MULTILINE | wx.TE_READONLY, size=(-1, 92))
        set_accessible_name(self.detail, "Détail de la ligne choisie")
        s.Add(self.detail, 0, wx.EXPAND | wx.ALL, 8)

        champs = wx.FlexGridSizer(cols=2, vgap=4, hgap=16)
        champs.AddGrowableCol(0, 2)
        champs.AddGrowableCol(1, 1)
        lbl_c = wx.StaticText(p, label="Co&mmentaire (preuve, page…) :")
        self.commentaire = wx.TextCtrl(p)
        lbl_a = wx.StaticText(p, label="Nom de l'a&uditeur, facultatif :")
        self.auditeur = wx.TextCtrl(
            p, value=reglages.lire("auditeur", "") or "")
        set_accessible_name(self.commentaire, "Commentaire (preuve, page…)")
        set_accessible_name(self.auditeur, "Nom de l'auditeur, facultatif")
        # Deux colonnes, chacune son étiquette puis son champ : l'ordre du
        # clavier et de lecture est celui de la création.
        for lbl, champ in ((lbl_c, self.commentaire), (lbl_a, self.auditeur)):
            colonne = wx.BoxSizer(wx.VERTICAL)
            colonne.Add(lbl, 0, wx.BOTTOM, 4)
            colonne.Add(champ, 0, wx.EXPAND)
            champs.Add(colonne, 1, wx.EXPAND)
        s.Add(champs, 0, wx.EXPAND | wx.LEFT | wx.RIGHT, 8)

        boutons = wx.WrapSizer(wx.HORIZONTAL)
        self.verdicts = {}
        for verdict, libelle in (*VERDICTS, (None, "Effacer &jugement")):
            b = wx.Button(p, label=libelle)
            b.Bind(wx.EVT_BUTTON, lambda _e, v=verdict: self._juger(v))
            boutons.Add(b, 0, wx.RIGHT | wx.BOTTOM, 8)
            self.verdicts[verdict] = b
        theme.principal(self.verdicts[CONFORME])
        s.Add(boutons, 0, wx.EXPAND | wx.ALL, 8)
        p.SetSizer(s)

    def _sur_taille(self, event):
        # Fenêtre basse : la place va aux critères. Le menu « Afficher »
        # donne les mêmes nombres.
        self.couverture.Show(event.GetSize().height > self.FromDIP(450))
        event.Skip()

    # ----------------------------------------------------------- contenu
    def charger_rapport(self, rapport, validations=None):
        self._resultats = list(getattr(rapport, "resultats", []))
        self._criteres = grille.evaluer(rapport, validations) \
            if self._resultats else []
        if not self._resultats:
            self.resume.SetLabel("Ouvrez un PDF pour lancer l'analyse.")
        else:
            nb = self.a_juger
            self.resume.SetLabel(
                f"{nb} critère{'s' if nb > 1 else ''} à juger" if nb
                else "Tous les critères sont jugés")
            self.couverture.SetLabel(
                grille.couverture(rapport, self._criteres).phrase)
        self._titrer_vues()
        self._remplir(garder=True)
        self.Layout()

    @property
    def a_juger(self) -> int:
        return sum(1 for c in self._criteres if c.a_juger)

    def _titrer_vues(self):
        for i, texte in enumerate((
                f"Critères à juger ({self.a_juger} sur {len(self._criteres)})",
                f"Tous les contrôles automatiques ({len(self._resultats)})")):
            if self.vue.GetString(i) != texte:
                choisi = self.vue.GetSelection()
                self.vue.SetString(i, texte)
                self.vue.SetSelection(choisi)

    def _remplir(self, garder=False):
        vue = self.vue.GetSelection()
        place = self.liste.GetFirstSelected() if garder else 0
        cle = getattr(self._choisi(), "cle", None) if garder else None
        if vue == CRITERES:
            # Ce qui reste à faire d'abord, puis le reste dans l'ordre.
            self._entrees = sorted(self._criteres,
                                   key=lambda c: not c.a_juger)
        else:
            self._entrees = list(self._resultats)
        self.liste.Freeze()
        self.liste.DeleteAllItems()
        for i, entree in enumerate(self._entrees):
            for colonne, texte in enumerate(self._colonnes(entree)):
                if colonne == 0:
                    self.liste.InsertItem(i, texte)
                else:
                    self.liste.SetItem(i, colonne, texte)
        self.liste.Thaw()
        if not self._entrees:
            self._montrer_detail(None)
            return
        # Un critère jugé descend dans la liste : on reste à la même place,
        # qui est désormais celle du critère suivant à juger.
        if vue == CRITERES and cle:
            suivant = self._entrees[min(max(place, 0),
                                        len(self._entrees) - 1)]
            if not suivant.a_juger:
                place = next((i for i, c in enumerate(self._entrees)
                              if c.cle == cle), place)
        self._choisir(place)

    def _choisir(self, place):
        place = min(max(place, 0), len(self._entrees) - 1)
        self.liste.Select(place)
        self.liste.Focus(place)
        self._montrer_detail(self._entrees[place])

    def _choisi(self):
        i = self.liste.GetFirstSelected()
        return self._entrees[i] if 0 <= i < len(self._entrees) else None

    @staticmethod
    def _colonnes(x):
        if isinstance(x, grille.Ligne):
            return (x.etat.capitalize(), f"{x.id} : {x.texte}", x.theme,
                    x.references)
        return (x.etat.capitalize(), x.regle.titre,
                x.raison or (accorder(f"{len(x.constats)} constat(s)")
                             if x.constats else ""),
                f"{x.regle.id}, {x.regle.references}")

    def _montrer_detail(self, x):
        self.repos.annuler()
        jugeable = self._jugeable(x)
        for c in (self.commentaire, self.auditeur, *self.verdicts.values()):
            c.Enable(jugeable)
        jugement = x.jugement if jugeable else {}
        self.verdicts[None].Enable(bool(jugement.get("verdict")))
        self.commentaire.ChangeValue(jugement.get("commentaire", ""))
        if x is None:
            self.detail.SetValue("")
            return
        lignes = [t for t in self._colonnes(x) if t]
        if isinstance(x, grille.Ligne):
            if x.raison:
                lignes.append(f"Justification : {x.raison}")
            if x.jugement.get("commentaire"):
                lignes.append(f"Commentaire : {x.jugement['commentaire']}")
        else:
            lignes += [c.description for c in x.constats[:20]]
            if x.regle.correction and x.constats:
                lignes.append(f"Correction : {x.regle.correction}")
        self.detail.SetValue("\n".join(lignes))

    # ----------------------------------------------------------- actions
    @staticmethod
    def _jugeable(x) -> bool:
        """Un critère, sauf si TagWright a prouvé un défaut."""
        return isinstance(x, grille.Ligne) \
            and not x.raison.startswith("défaut prouvé")

    def _sur_selection(self, event):
        i = event.GetIndex()
        if 0 <= i < len(self._entrees):
            self.repos.demander(self._entrees[i])

    def _sur_touche(self, event):
        touche, ou = event.GetKeyCode(), wx.Window.FindFocus()
        entree = touche in (wx.WXK_RETURN, wx.WXK_NUMPAD_ENTER)
        if entree and touche_repetee(event):
            return            # touche gardée enfoncée : un seul jugement
        if touche == wx.WXK_ESCAPE and self.droite.IsDescendant(ou):
            self.focus_liste()
        else:
            event.Skip()

    def _juger(self, verdict):
        x = self._choisi()
        if not self._jugeable(x) or self._on_juger is None:
            return
        self._on_juger(x.cle, verdict, self.commentaire.GetValue().strip(),
                       self.auditeur.GetValue().strip())
        # La liste a avancé : son focus dit le critère suivant.
        self.focus_liste()
        mot = next((nom.replace("&", "") for v, nom in VERDICTS
                    if v == verdict), "Jugement effacé")
        n = self.a_juger
        message = f"{mot}. " + (
            f"Reste {n} critère{'s' if n > 1 else ''} à juger." if n
            else "Tous les critères sont jugés.")
        indiquer(message)
        wx.CallAfter(announce, message)

    def focus_verdict(self):
        """Le premier verdict ; sinon le détail, qui dit quoi corriger."""
        self.repos.finir()
        (self.verdicts[CONFORME] if self._jugeable(self._choisi())
         else self.detail).SetFocus()

    def focus_liste(self):
        self.liste.SetFocus()
        if self._entrees:
            self._choisir(self.liste.GetFirstSelected())

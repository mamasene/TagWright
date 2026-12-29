"""
Vue « À corriger » : un problème, son emplacement et sa correction ensemble.

À gauche, la liste. Entrée va au contrôle qui corrige le problème choisi ; là,
Entrée applique et passe au problème suivant, et Échap revient à la liste.
"""

import sys
from collections import Counter

import wx

from ..core import edition, regles, remedes
from ..core.structure import ERREUR
from . import assistant, theme
from .a11y import (
    announce, indiquer, set_accessible_name, touche_repetee)
from .apercu_panel import ApercuPanel
from .metadata_panel import LANGUES_SUGGEREES
from .repos import Repos

_CB_GETDROPPEDSTATE = 0x157


def nombre(n) -> str:
    return "Plus aucun problème à corriger" if not n else \
        f"Reste {n} problème{'s' if n > 1 else ''}"


class CorrigerPanel(wx.Panel):

    def __init__(self, parent, actions):
        """actions : ActionsCorriger, ce que la vue peut faire au document."""
        super().__init__(parent)
        self._actions = actions
        self._problemes = []
        self._cles = []
        self._courant = None         # Probleme affiché à droite
        self._montre = None          # le même, si la fiche est à jour
        self._remede = remedes.Remede(remedes.AUCUN)

        s = wx.BoxSizer(wx.VERTICAL)
        # À gauche, la liste puis la correction ; à droite, la page en grand.
        partage = wx.SplitterWindow(self, style=wx.SP_LIVE_UPDATE)
        partage.SetMinimumPaneSize(self.FromDIP(200))
        partage.SetSashGravity(0.6)
        travail = wx.Panel(partage)
        t = wx.BoxSizer(wx.VERTICAL)
        self.resume = theme.titre(travail, taille=1.5)
        t.Add(self.resume, 0, wx.EXPAND | wx.LEFT | wx.RIGHT | wx.BOTTOM, 8)
        t.Add(self._construire_liste(travail), 1, wx.EXPAND)
        t.Add(self._construire_droite(travail), 0, wx.EXPAND)
        travail.SetSizer(t)
        self._ajuster = theme.au_plus_juste(self.droite, self.liste)
        self.apercu = ApercuPanel(partage)
        partage.SplitVertically(travail, self.apercu)
        theme.partager(partage, 0.6)
        theme.deux_colonnes(partage, travail, self.apercu, 0.6)
        s.Add(partage, 1, wx.EXPAND | wx.RIGHT, 8)
        self.SetSizer(s)
        self.Bind(wx.EVT_CHAR_HOOK, self._sur_touche)
        self.charger([], None)

    # ------------------------------------------------------ construction
    def _construire_liste(self, parent):
        p = wx.Panel(parent)
        s = wx.BoxSizer(wx.VERTICAL)
        s.Add(wx.StaticText(p, label="&Problèmes, Entrée pour corriger :"),
              0, wx.LEFT, 8)
        self.liste = wx.ListCtrl(p, style=wx.LC_REPORT | wx.LC_SINGLE_SEL)
        set_accessible_name(self.liste, "Problèmes, Entrée pour corriger")
        for i, (nom, largeur) in enumerate((
                ("Problème", 240), ("Où", 150), ("Gravité", 110))):
            self.liste.InsertColumn(i, nom, width=self.FromDIP(largeur))
        theme.rangees(self.liste)
        theme.etirer(self.liste, 0)
        self.repos = Repos(self.liste, self._afficher)
        self.liste.Bind(wx.EVT_LIST_ITEM_SELECTED, self._sur_selection)
        self.liste.Bind(wx.EVT_LIST_ITEM_ACTIVATED,
                        lambda _e: self.focus_correction())
        s.Add(self.liste, 1, wx.EXPAND | wx.ALL, 8)
        p.SetSizer(s)
        return p

    def _construire_droite(self, parent):
        self.droite = p = wx.Panel(parent)
        s = wx.BoxSizer(wx.VERTICAL)
        s.Add(wx.StaticText(p, label="Le problème cho&isi :"), 0,
              wx.LEFT, 8)
        self.detail = wx.TextCtrl(
            p, style=wx.TE_MULTILINE | wx.TE_READONLY, size=(-1, 76))
        set_accessible_name(self.detail, "Le problème choisi")
        s.Add(self.detail, 0, wx.EXPAND | wx.ALL, 8)

        # Une étiquette par contrôle, juste avant lui : c'est elle que lit le
        # lecteur d'écran.
        self.lbl_texte = wx.StaticText(p, label="")
        self.texte = wx.TextCtrl(p, style=wx.TE_MULTILINE, size=(-1, 56))
        self.lbl_langue = wx.StaticText(p, label="")
        self.langue = wx.ComboBox(p, choices=LANGUES_SUGGEREES,
                                  style=wx.CB_DROPDOWN)
        self.lbl_role = wx.StaticText(p, label="&Rôle de l'élément :")
        self.role = wx.Choice(p, choices=edition.ROLES_AUTORISES)
        set_accessible_name(self.role, "Rôle de l'élément")
        for c in (self.lbl_texte, self.lbl_langue, self.lbl_role):
            s.Add(c, 0, wx.LEFT | wx.TOP, 8)
            controle = {self.lbl_texte: self.texte,
                        self.lbl_langue: self.langue,
                        self.lbl_role: self.role}[c]
            s.Add(controle, 0, wx.EXPAND | wx.ALL, 8)

        boutons = wx.WrapSizer(wx.HORIZONTAL)
        self.b_appliquer = theme.principal(self._bouton(
            boutons, "Appli&quer et continuer", self.appliquer))
        self.b_gemini = self._bouton(boutons, "Proposer avec &Gemini",
                                     self.proposer)
        self.b_outil = theme.principal(self._bouton(
            boutons, "Corriger…", self._ouvrir_outil))
        self.b_decoratif = self._bouton(boutons, "I&mage décorative",
                                        self._rendre_decoratif)
        self.b_correct = self._bouton(boutons, "C'est c&orrect",
                                      self._valider)
        self.b_arbre = self._bouton(boutons, "Voir dans l'ar&bre",
                                    self._voir_dans_arbre)
        s.Add(boutons, 0, wx.EXPAND | wx.ALL, 8)
        p.SetSizer(s)
        return p

    def _bouton(self, sizer, libelle, action):
        b = wx.Button(self.droite, label=libelle)
        b.Bind(wx.EVT_BUTTON, lambda _e: action())
        sizer.Add(b, 0, wx.RIGHT | wx.BOTTOM, 8)
        return b

    # ----------------------------------------------------------- contenu
    def charger(self, problemes, chemin):
        """Remplit la liste ; le problème choisi le reste s'il existe encore."""
        cle = self._cle_choisie()
        self._montre = None              # tout peut avoir changé
        self._problemes = sorted(
            problemes, key=lambda p: (p.categorie != ERREUR, p.priorite))
        self._cles = _cles(self._problemes)
        if chemin != self.apercu._chemin:
            self.apercu.ouvrir(chemin)
        self.liste.Freeze()
        self.liste.DeleteAllItems()
        for i, p in enumerate(self._problemes):
            self.liste.InsertItem(
                i, remedes.resumer(p),
                theme.GRAVE if p.categorie == ERREUR else theme.A_VOIR)
            self.liste.SetItem(i, 1, _ou(p))
            self.liste.SetItem(i, 2, _gravite(p))
        self.liste.Thaw()
        surs = sum(p.categorie == ERREUR for p in self._problemes)
        nb = len(self._problemes)
        self.resume.SetLabel(
            "Ouvrez un PDF avec Ctrl+O." if chemin is None else
            _bilan(surs, nb - surs) if nb else
            "Aucun problème à corriger parmi les contrôles effectués.")
        if nb:
            self._choisir(self._cles.index(cle) if cle in self._cles else 0)
        else:
            self._afficher(None)

    def _cle_choisie(self):
        i = self.liste.GetFirstSelected()
        return self._cles[i] if 0 <= i < len(self._cles) else None

    def _choisir(self, i):
        self.liste.Select(i)
        self.liste.Focus(i)
        self.liste.EnsureVisible(i)
        self._afficher(self._problemes[i])

    def _sur_selection(self, event):
        i = event.GetIndex()
        if 0 <= i < len(self._problemes):
            self.repos.demander(self._problemes[i])

    def _afficher(self, p):
        self.repos.annuler()
        if p is not None and p is self._courant and p is self._montre:
            return
        self._courant = self._montre = p
        r = self._remede = self._actions.remede(p) if p is not None \
            else remedes.Remede(remedes.AUCUN)
        genre = r.genre
        self._montrer((self.lbl_texte, self.texte), genre in (
            remedes.ALT, remedes.TITRE, remedes.DESCRIPTION))
        self._montrer((self.lbl_langue, self.langue), genre == remedes.LANGUE)
        self._montrer((self.lbl_role, self.role), genre == remedes.ROLE)
        if self.texte.IsShown():
            self._etiqueter(self.lbl_texte, self.texte, "&" + r.libelle)
            self.texte.ChangeValue(r.valeur)
        elif self.langue.IsShown():
            self._etiqueter(self.lbl_langue, self.langue, "&" + r.libelle)
            self.langue.ChangeValue(r.valeur)
        elif self.role.IsShown():
            self.role.SetStringSelection(r.valeur)
        self.b_appliquer.Show(genre in remedes.SAISIES)
        self.b_gemini.Show(genre == remedes.ALT)
        self.b_outil.Show(genre in (remedes.OUTIL, remedes.OPTION_TITRE))
        if self.b_outil.IsShown():
            self.b_outil.SetLabel(r.libelle)
            theme.aerer(self.b_outil)
        self.b_decoratif.Show(r.decoratif)
        self.b_correct.Show(p is not None and p.categorie != ERREUR)
        self.b_arbre.Show(p is not None and p._noeud is not None)
        self.detail.SetValue(self._decrire(p))
        self.apercu.montrer(*(self._actions.localiser(p) if p is not None
                              else (None, None)))
        self._ajuster()

    @staticmethod
    def _montrer(controles, montrer):
        for c in controles:
            c.Show(montrer)

    @staticmethod
    def _etiqueter(etiquette, controle, texte):
        etiquette.SetLabel(texte + " :")
        set_accessible_name(controle, texte.replace("&", ""))

    def _decrire(self, p) -> str:
        if p is None:
            return self._actions.quand_tout_est_corrige()
        lignes = [p.description]
        ou = self._actions.decrire(p)
        if ou:
            lignes.append(ou)
        if p.texte and p.texte not in p.description:
            lignes.append(f"Texte : {p.texte[:200]}")
        if self._remede.genre in (remedes.ARBRE, remedes.AUCUN) \
                or p.regle == "CTR-01":
            # Rien à faire ici : dire où cela se corrige.
            lignes.append(f"Correction : {p.correction}" if p.correction
                          else "TagWright ne sait pas corriger ce point. Il "
                               "faut repartir du document d'origine.")
        lignes.append(f"{_gravite(p)}. {p.critere}")
        return "\n".join(lignes)

    # ------------------------------------------------------------- focus
    def _controle(self):
        """Le contrôle qui corrige le problème choisi."""
        for c in (self.texte, self.langue, self.role, self.b_outil,
                  self.b_correct, self.b_arbre):
            if c.IsShown():
                return c
        return self.detail

    def focus_liste(self):
        (self.liste if self._problemes else self.detail).SetFocus()

    def focus_correction(self):
        self.repos.finir()
        c = self._controle()
        c.SetFocus()
        if c is self.texte:
            c.SetInsertionPointEnd()

    def _sur_touche(self, event):
        touche, ou = event.GetKeyCode(), wx.Window.FindFocus()
        a_droite = ou is not None and self.droite.IsDescendant(ou)
        entree = touche in (wx.WXK_RETURN, wx.WXK_NUMPAD_ENTER)
        if not a_droite or event.HasAnyModifiers() \
                or _deroulee(self.langue) or _deroulee(self.role):
            event.Skip()
        elif touche == wx.WXK_ESCAPE:
            self.focus_liste()
        elif entree and self._dans_la_saisie(ou):
            if not touche_repetee(event):
                self.appliquer()
        else:
            event.Skip()

    def _dans_la_saisie(self, ou) -> bool:
        # Le champ d'une liste modifiable est une fenêtre à part.
        return ou in (self.texte, self.langue, self.role) \
            or ou.GetParent() is self.langue

    # ----------------------------------------------------------- actions
    def appliquer(self):
        genre = self._remede.genre
        valeur = {remedes.LANGUE: self.langue.GetValue,
                  remedes.ROLE: self.role.GetStringSelection,
                  }.get(genre, self.texte.GetValue)()
        raison = remedes.refus(genre, valeur)
        if raison:
            announce(raison)
            self.focus_correction()
            return
        self._faire(lambda: self._actions.appliquer(
            self._courant, self._remede, valeur.strip()), "Appliqué")

    def proposer(self):
        """Remplit le champ ; l'auditeur relit, puis applique."""
        self.repos.finir()
        if self._remede.genre != remedes.ALT:
            announce("Choisissez d'abord une image sans texte alternatif.")
            return
        texte = self._actions.proposer(self._courant)
        if texte:
            assistant.remplir(self.texte, texte)
        else:
            self.focus_correction()

    def _ouvrir_outil(self):
        if self._remede.genre == remedes.OPTION_TITRE:
            self._faire(lambda: self._actions.appliquer(
                self._courant, self._remede, ""), "Appliqué")
        elif self._remede.outil == "verapdf":
            self._actions.ouvrir("verapdf", self._courant)
        else:
            self._faire(lambda: self._actions.ouvrir(
                self._remede.outil, self._courant), "Fait", dialogue=True)

    def _rendre_decoratif(self):
        self._faire(lambda: self._actions.rendre_decoratif(self._courant),
                    "Rendu décoratif")

    def _valider(self):
        self._faire(lambda: self._actions.valider(self._courant), "Validé",
                    dialogue=self._courant._noeud is None)

    def _voir_dans_arbre(self):
        self._actions.voir_dans_arbre(self._courant)

    def _faire(self, action, mot, dialogue=False):
        """Agit, puis passe au problème suivant et dit ce qui reste."""
        avant, i, traite = self._cles, self.liste.GetFirstSelected(), \
            self._courant
        if action() is False:
            self.focus_correction()
            return
        if dialogue and self._cles == avant:
            self.focus_liste()                    # abandonné, ou sans effet
            return
        if not self._problemes:
            self.focus_liste()
            self._dire(f"{mot}. {nombre(0)}.")
            return
        reste = self._encore_signale(traite, avant[i])
        if reste is not None:
            self._choisir(reste)
            self.focus_correction()
            self._dire("Ce point est encore signalé : "
                       + self._courant.description)
            return
        suivant = next((self._cles.index(c) for c in avant[i + 1:]
                        if c in self._cles), None)
        if suivant is None:
            suivant = min(i, len(self._problemes) - 1)
        self._choisir(suivant)
        message = f"{mot}. {nombre(len(self._problemes))}."
        if self._courant.regle == traite.regle \
                and self._remede.genre in remedes.SAISIES:
            # Même travail : on reste dans le champ. Le focus ne bouge pas,
            # donc rien d'autre ne dirait qu'on a changé d'élément.
            self.focus_correction()
            message += f" Suivant : {remedes.resumer(self._courant)}, " \
                       f"{_ou(self._courant)}"
        else:
            self.focus_liste()
        self._dire(message)

    def _encore_signale(self, traite, cle):
        """Rang du même problème, s'il est toujours là, sinon None."""
        if traite._noeud is None:
            return self._cles.index(cle) if cle in self._cles else None
        objet = traite._noeud._objgen
        return next((i for i, p in enumerate(self._problemes)
                     if p.regle == traite.regle and p._noeud is not None
                     and p._noeud._objgen == objet
                     and (p.objet == traite.objet)), None)

    @staticmethod
    def _dire(message):
        # Après l'annonce du contrôle qui vient de recevoir le focus.
        indiquer(message)
        wx.CallAfter(announce, message)

    # -------------------------------------------------------- annulation
    def places(self) -> list:
        """
        Repères pour montrer_retour(). Annuler relit le document et change les
        numéros d'objets : on se fie à la place dans l'arbre.
        """
        return [(p.regle, p.page, p.description,
                 p._noeud._chemin if p._noeud is not None else None)
                for p in self._problemes]

    def montrer_retour(self, avant):
        """Après une annulation : va au problème qui vient de réapparaître."""
        i = next((i for i, place in enumerate(self.places())
                  if place not in avant), None)
        if i is not None:
            self._choisir(i)
        self.focus_liste()

    def contient(self, controle) -> bool:
        return self.IsDescendant(controle)


def _cles(problemes) -> list:
    """Une clé par problème, stable d'une analyse à l'autre."""
    vus: Counter = Counter()
    resultat = []
    for p in problemes:
        cle = (p.regle, p._noeud._objgen if p._noeud is not None else None,
               p.objet, p.page, p.description)
        resultat.append((*cle, vus[cle]))
        vus[cle] += 1
    return resultat


def _bilan(surs, a_verifier) -> str:
    s = "s" if surs > 1 else ""
    return ", ".join(b for b in (
        f"{surs} erreur{s} certaine{s}" if surs else "",
        f"{a_verifier} point{'s' if a_verifier > 1 else ''} à vérifier"
        if a_verifier else "") if b)


def _gravite(p) -> str:
    mot = regles.PRIORITES[p.priorite].capitalize()
    return mot if p.categorie == ERREUR else f"À vérifier, {mot.lower()}"


def _ou(p) -> str:
    extrait = p.texte[:40] + ("…" if len(p.texte) > 40 else "")
    return ", ".join(b for b in (
        f"page {p.page + 1}" if p.page is not None else "",
        f"« {extrait} »" if extrait else "") if b) or "tout le document"


def _deroulee(controle) -> bool:
    """Liste ouverte : Entrée et Échap servent alors à la refermer."""
    if sys.platform != "win32" or not controle.IsShown():
        return False
    import ctypes
    return bool(ctypes.windll.user32.SendMessageW(
        ctypes.c_void_p(controle.GetHandle()), _CB_GETDROPPEDSTATE, 0, 0))

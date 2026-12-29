"""Ce que la vue « À corriger » fait au document, par la fenêtre principale."""

from dataclasses import replace

from pikepdf import Dictionary, String

from ..core import edition, interactifs, remedes, tableaux
from ..core.mots import accorder
from .vues import LIVRER


class ActionsCorriger:

    def __init__(self, fenetre):
        self.f = fenetre
        self._presents = (None, [])       # (rapport, liens et champs)

    # ----------------------------------------------------------- lecture
    def _interactifs(self) -> list:
        try:
            if self._presents[0] is not self.f._rapport:
                self._presents = (self.f._rapport, interactifs.lister(
                    self.f.doc._pdf, self.f.doc.analyse()[0]))
        except Exception:
            return []
        return self._presents[1]

    def remede(self, p):
        presents = self._interactifs() if p.objet is not None else ()
        r = remedes.proposer(p, self.f._rapport.racine, presents)
        m = self.f.metadata_panel
        if r.genre == remedes.LANGUE and p._noeud is None:
            r.valeur = m.champ_langue.GetValue()
        elif r.genre == remedes.TITRE:
            r.valeur = m.champ_titre.GetValue()
        return r

    def localiser(self, p) -> tuple:
        if p._noeud is not None:
            page, boite = self.f.corrections.localiser(p._noeud)
            if page is not None:
                return page, boite
        return p.page, None

    def decrire(self, p) -> str:
        return self.f.corrections.decrire(p._noeud)

    def quand_tout_est_corrige(self) -> str:
        if self.f._rapport is None:
            return "Aucun PDF ouvert. Ctrl+O pour en ouvrir un."
        from ..core import grille
        reste = sum(c.a_juger for c in grille.evaluer(
            self.f._rapport, self.f.doc.validations))
        return accorder(
            f"Plus rien à corriger ici. Il reste {reste} critère(s) à juger "
            "(Ctrl+3), puis la validation veraPDF (Ctrl+7). Pensez à "
            "enregistrer.")

    # ----------------------------------------------------------- actions
    def appliquer(self, p, remede, valeur):
        """Faux si rien n'a pu être fait ; l'explication est déjà donnée."""
        f, noeud = self.f, p._noeud
        if remede.genre == remedes.DESCRIPTION:
            cible = remedes.annotation(p, self._interactifs())
            return f._executer(
                "Décrire un lien ou un champ",
                lambda pdf: interactifs.decrire(
                    pdf, cible.page, cible.rang, valeur),
                pages_intactes=True)[0]
        if remede.genre == remedes.ALT:
            return self._editer(noeud, "Écrire un texte alternatif",
                                lambda: edition.definir_alt(noeud, valeur))
        if remede.genre == remedes.ROLE:
            return self._editer(noeud, "Changer un rôle",
                                lambda: edition.changer_role(noeud, valeur))
        if remede.genre == remedes.LANGUE and noeud is not None:
            def ecrire():
                edition._exiger_obj(noeud).Lang = String(valeur)
            return self._editer(noeud, "Changer la langue d'un élément",
                                ecrire)
        return self._metadonnees(remede.genre, valeur)

    def _editer(self, noeud, libelle, action):
        try:
            self.f._editer(libelle, action)
        except edition.EditionError as e:
            self.f.corrections._dire(str(e), "Édition impossible")
            return False
        self.f._apres_edition(self.f.props_panel._noeud)
        return True

    def _metadonnees(self, genre, valeur):
        """
        Ne change qu'une valeur. La vue Document la reçoit aussi : c'est
        lui qui est écrit à l'enregistrement.
        """
        libelle, champ, nouvelle = {
            remedes.LANGUE: ("Déclarer la langue", "langue", valeur),
            remedes.TITRE: ("Donner un titre au document", "titre", valeur),
        }.get(genre, ("Afficher le titre du document", "afficher_titre",
                      True))
        doc = self.f.doc
        avant = doc.lire_metadonnees()
        apres = replace(avant, **{champ: nouvelle})
        reussi = self._editer(None, libelle,
                              lambda: doc.appliquer_metadonnees(apres))
        self.f.metadata_panel.reporter(avant, apres)
        return reussi

    def proposer(self, p):
        return self.f.assistant.proposer(p._noeud)

    def rendre_decoratif(self, p):
        noeud = p._noeud
        return self.f._executer(
            "Rendre un élément décoratif",
            lambda pdf: edition.marquer_artefact(noeud))[0]

    def valider(self, p):
        f = self.f
        if p._noeud is None:
            f._juger(f"regle:{p.regle}", p.description, "")
            return True
        f.doc.validations.definir(p._noeud, True)
        f._enregistrer_jugements()
        f._recalculer_audit()
        return True

    def voir_dans_arbre(self, p):
        self.f._aller_au_noeud(p._noeud)

    def ouvrir(self, outil, p):
        f = self.f
        if outil == "declarer":
            def declarer():
                f.doc._pdf.Root.MarkInfo = Dictionary(Marked=True)
            self._editer(None, "Déclarer le document balisé", declarer)
            return
        if outil == "tableau":
            cible = remedes.tableau_de(
                p._noeud, tableaux.trouver_tableaux(f._rapport.racine))
            if cible is not None:
                f._corriger_tableau(cible)
            else:
                f._sur_tableaux(None)
            return
        {"balisage": lambda: f._sur_creer_balisage(None),
         "decoratifs": lambda: f._sur_artefacts(None),
         "roles": lambda: f._sur_rolemap(None),
         "signets": f.corrections.signets,
         "contrastes": f.corrections.contrastes,
         "liens": f.corrections.liens,
         "verapdf": lambda: f.aller(LIVRER)}[outil]()
